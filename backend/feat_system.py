"""Rising Star — Feat Contract System v1.

Powers `/api/negotiations/...` (feat contracts between the player and NPCs).
The player can:

  1. compose a song (Studio)
  2. open Messages, create a feat negotiation
  3. pick an eligible (not-yet-recorded) song
  4. pick an NPC (categorised available / difficult / unavailable)
  5. submit an offer (low / fair / premium / custom)
  6. on advance_week the World Engine evaluates the proposal
  7. response lands as a new career_message (accept / decline / counter)
  8. player can confirm an accepted deal (debits money, attaches feat to song)

This module is intentionally decoupled from the World Engine simulator — it
just reads existing NPC + plan state and writes its own collections:

  - db.career_messages        (via `career_messages.create_career_message`)
  - db.feat_negotiations      (the actual contract objects)

Message ownership lives in `career_messages.py`. This file only *emits*
messages related to feat negotiations; it does not own the inbox, listing,
enrichment, or action dispatcher anymore.

Song schema is augmented (lazily) with:
  - featured_artists          List[{npc_id, npc_name, fee}]
  - collaboration_status      "none" | "pending" | "accepted" | "confirmed" | "declined"
  - pending_feat_negotiations List[str]
  - feature_cost              Total $ paid for confirmed feats on this song
  - feature_hype_bonus        +hype applied at release time
  - feature_stream_bonus      multiplier on first-week streams
  - feature_quality_modifier  ±points added to final_quality at record time
"""
from __future__ import annotations

import random
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from world_engine import enrich_legacy_npc, compute_market_value
from world_engine_sim import (
    would_accept_feat,
    year_and_week_of_year,
)
import career_messages
import game_core
import economy_service
import market_engine
import message_types as MT
from collab_utils import format_feat_title
from collab_economy_reality import (
    COLLAB_ECONOMY_VERSION,
    can_receive_inbound_invite,
    get_inbound_appearance_offer,
    get_npc_outbound_asking_price,
)


def now_utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# CATEGORIES & PRICING
# ---------------------------------------------------------------------------
OFFER_TIERS = {
    "low":     {"label": "Oferta baixa",   "factor": 0.65, "accept_bias": -18},
    "fair":    {"label": "Oferta justa",   "factor": 1.00, "accept_bias": 0},
    "premium": {"label": "Oferta premium", "factor": 1.45, "accept_bias": +12},
}
FRONTEND_FEAT_QUOTE_VERSION = "3.0D5.2C-frontend-feat-quote-v1"


def availability_for(npc: Dict[str, Any], decision: Dict[str, Any],
                     plan: Optional[Dict[str, Any]]) -> Tuple[str, Optional[str]]:
    """Bucket an NPC into available / difficult / unavailable.

    Returns (status, reason).
    """
    if plan and plan.get("era") == "cold" and not plan.get("comeback"):
        return "unavailable", "Em hiato profundo"
    rel = (npc.get("relationship_with_player") or "stranger").lower()
    if rel == "enemy":
        return "unavailable", "Recusa colaborações por inimizade"
    score = int(decision.get("score", 50))
    if score < 25:
        return "unavailable", "Compatibilidade muito baixa"
    if score < 50:
        return "difficult", "Difícil — exigirá oferta forte"
    return "available", None


def compute_offer_amount(npc: Dict[str, Any], tier: str, asking_price: Optional[int] = None) -> int:
    asking = int(asking_price if asking_price is not None else compute_market_value(npc))
    factor = OFFER_TIERS.get(tier, OFFER_TIERS["fair"])["factor"]
    return int(max(250, round(asking * factor / 50.0) * 50))


def acceptance_chance(npc: Dict[str, Any], decision: Dict[str, Any],
                      offered_fee: int, asking_price: int,
                      tier_bias: int = 0) -> int:
    """Final acceptance probability 0-100, considering price ratio."""
    base = int(decision.get("score", 50))
    if asking_price <= 0:
        ratio = 1.0
    else:
        ratio = offered_fee / asking_price

    if ratio >= 1.45:
        bonus = 22
    elif ratio >= 1.10:
        bonus = 12
    elif ratio >= 0.85:
        bonus = 0
    elif ratio >= 0.65:
        bonus = -12
    elif ratio >= 0.45:
        bonus = -25
    else:
        bonus = -40
    return max(0, min(100, base + bonus + tier_bias))


# ---------------------------------------------------------------------------
# DECISION ENGINE — called from advance_week per pending negotiation.
# ---------------------------------------------------------------------------
def decide_response(npc: Dict[str, Any], decision: Dict[str, Any],
                    offered_fee: int, asking_price: int,
                    has_countered_once: bool) -> Dict[str, Any]:
    """Return one of: accepted / declined / countered.

    Algorithm:
      1. compute acceptance chance from compatibility + price ratio.
      2. high chance → accept.
      3. moderate chance + offer well below asking and not yet countered →
         counter at the midpoint between offer and asking.
      4. otherwise decline.
    """
    chance = acceptance_chance(npc, decision, offered_fee, asking_price)
    roll = random.randint(1, 100)
    ratio = offered_fee / max(1, asking_price)

    if roll <= chance:
        return {
            "status": "accepted",
            "final_fee": offered_fee,
            "chance": chance,
            "reason": "A equipe aceitou a proposta nos termos oferecidos.",
        }

    # Counter logic: medium interest, price too low, only one counter allowed.
    if (not has_countered_once
            and 25 <= chance < 75
            and ratio < 0.95
            and ratio > 0.30):
        counter = int(round((offered_fee + asking_price) / 2.0 / 50) * 50)
        # Counter slightly above midpoint when chance is lower.
        if chance < 50:
            counter = int(counter * 1.08)
        counter = max(offered_fee + 500, counter)
        return {
            "status": "countered",
            "counter_fee": counter,
            "chance": chance,
            "reason": "A equipe gostou da música mas pediu um valor maior.",
        }

    # Declined paths with a human-readable reason.
    if ratio < 0.5:
        reason = "Proposta abaixo do valor de mercado do artista."
    elif chance < 30:
        reason = (npc.get("name") or "O artista") + " não está aceitando colaborações no momento."
    else:
        reason = "A agenda do artista está fechada para essa janela."
    return {"status": "declined", "chance": chance, "reason": reason}


# ---------------------------------------------------------------------------
# FEAT BONUS APPLIED AT RECORD / RELEASE TIME
# ---------------------------------------------------------------------------
def compute_feat_bonus(npc: Dict[str, Any], song_quality: int) -> Dict[str, int]:
    """Bonus block stored on the song so /songs/record + chart calcs can pick it up.

    Conservative numbers — feat helps but never guarantees a hit.
    """
    enrich_legacy_npc(npc)
    tier = (npc.get("base_tier") or npc.get("career_tier") or "mid").lower()
    tier_factor = {"emerging": 0.6, "mid": 1.0, "big": 1.2, "established": 1.4,
                   "superstar": 1.7, "legend": 2.0}.get(tier, 1.0)

    hype = float(npc.get("hype", 50))
    legacy = float(npc.get("legacy_score", 100))
    loyalty = float(npc.get("fan_loyalty", 60))
    fatigue = float(npc.get("career_fatigue", 20))
    fatigue_factor = max(0.6, 1 - (max(0, fatigue - 30) / 200))

    hype_bonus = int(round(min(12, (hype / 10) * tier_factor * fatigue_factor)))
    # First-week stream multiplier (1.0 = no change). Cap at 2.6×.
    stream_bonus = round(min(2.6, 1.0 + (tier_factor * 0.25)
                              + (loyalty / 400)
                              + (legacy / 2500)), 3)
    # Quality nudge: small positive if compatibility ok; can be negative when
    # NPC tier is way above song quality (overshadowing effect).
    base_quality_delta = 4 if tier in ("emerging", "mid") else 6
    if tier in ("superstar", "legend") and song_quality < 50:
        base_quality_delta -= 5  # less coherent
    quality_modifier = max(-3, min(8, base_quality_delta))

    return {
        "feature_hype_bonus": hype_bonus,
        "feature_stream_bonus": stream_bonus,
        "feature_quality_modifier": quality_modifier,
    }


# ---------------------------------------------------------------------------
# MESSAGE HELPERS
# ---------------------------------------------------------------------------
async def _post_message(db, *, artist_id: str, thread_id: str, sender_type: str,
                        sender_name: str, body: str, message_type: str = "feat_request",
                        target_npc_id: Optional[str] = None,
                        related_song_id: Optional[str] = None,
                        related_negotiation_id: Optional[str] = None,
                        created_week: int = 1, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Feat-specific wrapper around career_messages.create_career_message.

    Kept as a thin shim because feat negotiation code already passes the
    exact set of kwargs it needs — the shim just forwards to the canonical
    creator so all inserts share the same shape and defaults.
    """
    return await career_messages.create_career_message(
        db,
        artist_id=artist_id,
        thread_id=thread_id,
        message_type=message_type,
        sender_type=sender_type,
        sender_name=sender_name,
        body=body,
        target_npc_id=target_npc_id,
        related_song_id=related_song_id,
        related_negotiation_id=related_negotiation_id,
        created_week=int(created_week),
        metadata=metadata or {},
    )


async def _log_feat_event(db, artist_id: str, week: int, *, kind: str,
                          description: str, npc_id: Optional[str] = None,
                          npc_name: Optional[str] = None,
                          related_song_id: Optional[str] = None,
                          extra: Optional[Dict[str, Any]] = None) -> None:
    """Append to db.event_logs using the same shape the World Engine uses."""
    year, _ = year_and_week_of_year(week)
    doc = {
        "id": str(uuid.uuid4()),
        "artist_id": artist_id,
        "week": week,
        "year": year,
        "kind": kind,
        "npc_id": npc_id,
        "npc_name": npc_name,
        "title": None,
        "description": description[:300],
        "hype_impact": 0,
        "related_song_id": related_song_id,
        "created_at": now_utc_iso(),
    }
    if extra:
        doc.update({k: v for k, v in extra.items() if k not in doc})
    await db.event_logs.insert_one(doc.copy())


# ---------------------------------------------------------------------------
# INCOMING FEAT INVITES — NPC PROJECT → PLAYER FEATURE
# ---------------------------------------------------------------------------
async def _cursor_to_list(cursor, limit: int = 250) -> List[Dict[str, Any]]:
    """Small compatibility helper for Motor cursors and lightweight fakes."""
    if cursor is None:
        return []
    if isinstance(cursor, list):
        return [dict(x) for x in cursor[:limit]]
    if hasattr(cursor, "to_list"):
        rows = await cursor.to_list(length=limit)
        return [dict(x) for x in rows]
    out: List[Dict[str, Any]] = []
    async for item in cursor:
        out.append(dict(item))
        if len(out) >= limit:
            break
    return out


def _tier_weight(npc: Dict[str, Any]) -> int:
    tier = (npc.get("base_tier") or npc.get("career_tier") or "mid").lower()
    return {
        "emerging": 8,
        "mid": 12,
        "big": 16,
        "established": 18,
        "superstar": 22,
        "legend": 24,
    }.get(tier, 12)


def _incoming_invite_seed(*parts: Any) -> random.Random:
    seed = "|".join(str(p or "") for p in parts)
    return random.Random(seed)


def _player_weekly_streams_view(player_artist: Dict[str, Any]) -> int:
    return int(
        player_artist.get("weekly_streams")
        or player_artist.get("streams_this_week")
        or player_artist.get("last_week_streams")
        or 0
    )


def _player_reality_context(
    *,
    artist: Dict[str, Any],
    state: Optional[Dict[str, Any]] = None,
    week: Optional[int] = None,
    released_count: int = 0,
) -> Dict[str, Any]:
    """Small, read-only context for Core/Collab Economy.

    We intentionally avoid fake defaults like hype=40/popularity=40 here.
    If the player has no audience, the Core must see no audience.
    """
    state = state or {}
    return {
        "current_week": int(week or state.get("week") or 1),
        "weekly_streams": _player_weekly_streams_view(artist),
        "has_recent_release": released_count > 0,
        "recent_releases": [{}] if released_count > 0 else [],
        "active_playlists": [],
        "press_active_count": 0,
        "completed_press_recent": 0,
        "marketing_spend": 0,
        "gig_recent_reach": 0,
    }


async def _has_recent_incoming_invite(db, artist_id: str, week: int) -> bool:
    """Throttle NPC → player invites so Messages does not become spam."""
    recent = await db.feat_negotiations.find_one({
        "artist_id": artist_id,
        "negotiation_type": "feat_invite",
        "direction": "npc_to_player",
        "created_week": {"$gte": max(1, int(week) - 5)},
        "status": {"$in": ["invited", "negotiating", "accepted", "confirmed"]},
    }, {"_id": 0})
    return bool(recent)


def _generate_npc_project_title(npc: Dict[str, Any], week: int) -> str:
    """Generate a title for the NPC-owned project without creating a release yet."""
    genre = npc.get("main_genre") or npc.get("genre") or "Pop"
    taken: set = set()
    try:
        import streamify_world_v1  # local import keeps this module decoupled at import time
        return streamify_world_v1.generate_npc_title(
            genre, "single", taken, artist=npc, current_week=week,
            deterministic_seed=f"feat-invite|{npc.get('id') or npc.get('name')}|{week}",
        )
    except Exception:
        rng = _incoming_invite_seed(npc.get("id"), npc.get("name"), week, genre)
        words = [
            "Afterglow", "Pressure", "Midnight", "Wildfire", "Heartbeat",
            "No Rules", "Mirror", "Rush", "Electric", "Fever",
        ]
        return rng.choice(words)


def _appearance_fee_for_invite(
    npc: Dict[str, Any],
    player_artist: Dict[str, Any],
    *,
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Conservative player appearance fee for NPC-owned features.

    Sprint 2.1D fixes the old bug: inbound payouts are anchored to the
    PLAYER'S actual commercial value, not to the NPC's market value.
    A legendary NPC gives exposure; it does not automatically pay millions to
    an unknown player.
    """
    return get_inbound_appearance_offer(player_artist, npc, context=context or {})


async def _player_has_inbound_feat_readiness(db, artist_id: str, player_view: Dict[str, Any]) -> bool:
    """Gate NPC → player invites until real career traction exists.

    A released song alone is not enough anymore. The player needs some real
    audience signal (fans/listeners/weekly streams/regional traction) or the
    Core must classify them above early local value.
    """
    released_count = 0
    releases = getattr(db, "releases", None)
    if releases is not None and hasattr(releases, "count_documents"):
        try:
            released_count = int(await releases.count_documents({
                "artist_id": artist_id,
                "status": "released",
            }))
        except Exception:
            released_count = 0

    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
    context = _player_reality_context(
        artist=artist,
        state=state,
        week=int(state.get("week", 1) or 1),
        released_count=released_count,
    )
    decision = can_receive_inbound_invite(artist, context=context)
    return bool(decision.get("allowed"))


async def _select_incoming_invite_candidate(
    db,
    *,
    artist_id: str,
    week: int,
    force: bool = False,
) -> Optional[Tuple[Dict[str, Any], Dict[str, Any], int, Dict[str, Any]]]:
    """Pick one real NPC-owned collaboration opportunity.

    Correct direction:
      NPC project → player is invited as a featured artist.

    This does NOT require a composed player song and never attaches an NPC to a
    player song. The existing outbound feat system still handles:
      player project → NPC is invited onto the player's song.
    """
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
    released_count = 0
    try:
        released_count = int(await db.releases.count_documents({"artist_id": artist_id, "status": "released"}))
    except Exception:
        released_count = 0
    player_context = _player_reality_context(
        artist=artist,
        state=state,
        week=week,
        released_count=released_count,
    )
    player_view = {
        "primary_genre": artist.get("primary_genre"),
        "genre": artist.get("primary_genre"),
        "hype": int(artist.get("hype", state.get("hype", 0)) or 0),
        "popularity": int(artist.get("popularity", state.get("popularity", 0)) or 0),
        "reputation": int(artist.get("reputation", state.get("reputation", 0)) or 0),
    }

    npc_rows = await _cursor_to_list(db.npc_artists.find({"artist_id": artist_id}, {"_id": 0}), limit=260)
    candidates: List[Tuple[int, Dict[str, Any], Dict[str, Any]]] = []
    year, _ = year_and_week_of_year(week)
    for npc in npc_rows:
        if not npc.get("id"):
            continue
        enrich_legacy_npc(npc)
        # Avoid stacking multiple active invites from the same NPC/project lane.
        active = await db.feat_negotiations.find_one({
            "artist_id": artist_id,
            "target_npc_id": npc["id"],
            "negotiation_type": "feat_invite",
            "direction": "npc_to_player",
            "status": {"$in": ["invited", "negotiating", "accepted", "confirmed"]},
        }, {"_id": 0})
        if active:
            continue
        inbound_gate = can_receive_inbound_invite(artist, npc, context=player_context)
        if not force and not inbound_gate.get("allowed"):
            continue
        plan = await db.npc_annual_plans.find_one(
            {"artist_id": artist_id, "npc_id": npc["id"], "year": year}, {"_id": 0}
        )
        decision = would_accept_feat(npc, player_view, current_week=week, plan=plan)
        compat = int(decision.get("score", 50))
        if compat < 52:
            continue
        player_momentum = int(player_view["hype"] * 0.35 + player_view["reputation"] * 0.25)
        score = compat + _tier_weight(npc) + player_momentum
        candidates.append((score, npc, decision))
    if not candidates:
        return None
    candidates.sort(key=lambda x: x[0], reverse=True)
    score, npc, decision = candidates[0]
    project_title = _generate_npc_project_title(npc, week)
    scheduled_release_week = int(week) + _incoming_invite_seed(artist_id, npc.get("id"), week).randint(2, 5)
    project = {
        "project_id": str(uuid.uuid4()),
        "title": project_title,
        "release_type": "single",
        "genre": npc.get("main_genre") or npc.get("genre") or "Pop",
        "scheduled_release_week": scheduled_release_week,
        "appearance_fee": _appearance_fee_for_invite(npc, artist, context=player_context)["appearance_fee"],
        "appearance_fee_profile": _appearance_fee_for_invite(npc, artist, context=player_context),
    }
    return npc, decision, score, project


async def generate_incoming_feat_invites(
    db,
    artist_id: str,
    week: int,
    *,
    force: bool = False,
) -> int:
    """Generate at most one real NPC → player feat invite.

    Called from advance_week. It only creates invitations backed by existing
    game state: an existing NPC artist and an NPC-owned project shell. No
    manager, label, festival or fake team system is created.
    """
    week = int(week)
    if not force:
        if week < 3:
            return 0
        if await _has_recent_incoming_invite(db, artist_id, week):
            return 0
        artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
        state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
        player_view = {
            "hype": int(artist.get("hype", state.get("hype", 0)) or 0),
            "reputation": int(artist.get("reputation", state.get("reputation", 0)) or 0),
        }
        if not await _player_has_inbound_feat_readiness(db, artist_id, player_view):
            return 0

    candidate = await _select_incoming_invite_candidate(db, artist_id=artist_id, week=week, force=force)
    if not candidate:
        return 0
    npc, decision, score, project = candidate

    rng = _incoming_invite_seed(artist_id, project["project_id"], npc.get("id"), week)
    if not force:
        invite_chance = max(16, min(58, int(score / 3)))
        if rng.randint(1, 100) > invite_chance:
            return 0

    neg_id = str(uuid.uuid4())
    thread_id = str(uuid.uuid4())
    expires_week = week + 4
    neg = {
        "id": neg_id,
        "artist_id": artist_id,
        "thread_id": thread_id,
        "negotiation_type": "feat_invite",
        "direction": "npc_to_player",
        "related_song_id": None,
        "song_title": None,
        "npc_project_id": project["project_id"],
        "npc_project_title": project["title"],
        "npc_project_release_type": project["release_type"],
        "npc_project_genre": project["genre"],
        "scheduled_release_week": project["scheduled_release_week"],
        "target_npc_id": npc.get("id"),
        "target_npc_name": npc.get("name"),
        "status": "invited",
        "offered_fee": int(project["appearance_fee"]),
        "asking_price": 0,
        "counter_fee": None,
        "final_fee": int(project["appearance_fee"]),
        "economy_version": COLLAB_ECONOMY_VERSION,
        "economy_profile": project.get("appearance_fee_profile"),
        "compatibility_score": int(decision.get("score", 50)),
        "acceptance_chance": 100,
        "decision_reason": "NPC invited the player to feature on an NPC-owned project.",
        "created_week": week,
        "response_week": None,
        "expires_week": expires_week,
        "confirmed_week": None,
        "metadata": {
            "source_system": "feat_invite_v1",
            "role": "featured_artist_on_npc_project",
            "project_owner": "npc",
            "world_engine_decision": decision,
        },
        "created_at": now_utc_iso(),
    }
    await db.feat_negotiations.insert_one(neg.copy())

    body = (
        f"{npc.get('name')} wants you as a featured artist on their upcoming single "
        f"\"{project['title']}\". If accepted, the track remains {npc.get('name')}'s "
        f"release and you receive feature exposure when it drops."
    )
    await career_messages.create_career_message(
        db,
        artist_id=artist_id,
        thread_id=thread_id,
        message_type=MT.FEAT_INVITE,
        sender_type=MT.SENDER_NPC_TEAM,
        sender_name=f"{npc.get('name')} Collaboration",
        body=body,
        target_npc_id=npc.get("id"),
        related_song_id=None,
        related_negotiation_id=neg_id,
        created_week=week,
        priority=MT.PRIORITY_HIGH,
        expires_week=expires_week,
        action_type=MT.ACTION_FEAT_INVITE_ACCEPT,
        action_payload={
            "negotiation_id": neg_id,
            "npc_project_id": project["project_id"],
            "npc_id": npc.get("id"),
            "actions": [
                MT.ACTION_FEAT_INVITE_ACCEPT,
                MT.ACTION_NEGOTIATE,
                MT.ACTION_FEAT_INVITE_DECLINE,
            ],
        },
        metadata={
            "source_system": "feat_system",
            "status": "action_required",
            "title": "Collaboration Request",
            "organization": f"{npc.get('name')} Collaboration",
            "artist_name": npc.get("name"),
            "project_owner": "npc",
            "player_role": "Featured Artist",
            "project_name": project["title"],
            "payout": int(project["appearance_fee"]),
            "economy_version": COLLAB_ECONOMY_VERSION,
            "economy_profile": project.get("appearance_fee_profile"),
            "exposure": "NPC-owned release with player feature credit",
            "hype_gain": 2,
            "reputation_gain": max(1, int(decision.get("score", 50)) // 35),
            "scheduled_release_week": int(project["scheduled_release_week"]),
            "expires_week": expires_week,
            "negotiation_id": neg_id,
            "npc_project_id": project["project_id"],
            "npc_id": npc.get("id"),
        },
    )
    await _log_feat_event(
        db, artist_id, week,
        kind="feat_invite_received",
        description=f"{npc.get('name')} convidou o player para participar em '{project['title']}'",
        npc_id=npc.get("id"), npc_name=npc.get("name"),
        related_song_id=None,
        extra={"negotiation_id": neg_id, "npc_project_id": project["project_id"], "project_owner": "npc"},
    )
    return 1


async def _get_incoming_invite(db, *, artist_id: str, negotiation_id: str) -> Dict[str, Any]:
    neg = await db.feat_negotiations.find_one({
        "id": negotiation_id,
        "artist_id": artist_id,
        "negotiation_type": "feat_invite",
        "direction": "npc_to_player",
    }, {"_id": 0})
    if not neg:
        raise ValueError("Convite de colaboração não encontrado.")
    return neg


async def accept_incoming_invite(db, *, artist_id: str, negotiation_id: str) -> Dict[str, Any]:
    """Accept an NPC-owned project invite.

    Correct consequence: the player is attached as a featured artist on the
    NPC's project. We do not mutate the player's own songs here.
    """
    neg = await _get_incoming_invite(db, artist_id=artist_id, negotiation_id=negotiation_id)
    if neg.get("status") not in ("invited", "negotiating"):
        raise ValueError(f"Status {neg.get('status')} não pode ser aceito.")
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    week = int(state.get("week", neg.get("created_week", 1)))
    if neg.get("expires_week") and week > int(neg["expires_week"]):
        await db.feat_negotiations.update_one({"id": negotiation_id}, {"$set": {"status": "expired", "response_week": week}})
        raise ValueError("Este convite de colaboração expirou.")

    npc = await db.npc_artists.find_one({"id": neg["target_npc_id"], "artist_id": artist_id}, {"_id": 0})
    if not npc:
        raise ValueError("Artista NPC não encontrado.")
    enrich_legacy_npc(npc)

    project_id = neg.get("npc_project_id") or str(uuid.uuid4())
    project = {
        "id": project_id,
        "artist_id": artist_id,
        "negotiation_id": negotiation_id,
        "thread_id": neg.get("thread_id"),
        "npc_id": npc["id"],
        "npc_name": npc["name"],
        "player_artist_id": artist_id,
        "player_stage_name": artist.get("stage_name", "Você"),
        "title": neg.get("npc_project_title") or _generate_npc_project_title(npc, week),
        "release_type": neg.get("npc_project_release_type") or "single",
        "genre": neg.get("npc_project_genre") or npc.get("main_genre") or npc.get("genre") or "Pop",
        "scheduled_release_week": int(neg.get("scheduled_release_week") or week + 2),
        "appearance_fee": int(neg.get("final_fee") or neg.get("offered_fee") or 0),
        "status": "accepted",
        "created_week": int(neg.get("created_week") or week),
        "accepted_week": week,
        "released_week": None,
        "created_at": now_utc_iso(),
    }
    await db.npc_feat_projects.update_one(
        {"id": project_id, "artist_id": artist_id},
        {"$set": project},
        upsert=True,
    )
    await db.feat_negotiations.update_one(
        {"id": negotiation_id},
        {"$set": {
            "status": "confirmed",
            "response_week": week,
            "confirmed_week": week,
            "npc_project_id": project_id,
            "decision_reason": "Player accepted NPC-owned collaboration invite.",
        }},
    )
    await _post_message(
        db,
        artist_id=artist_id,
        thread_id=neg["thread_id"],
        sender_type="system",
        sender_name="Collaboration Desk",
        body=(
            f"Collaboration confirmed. You are now listed as a featured artist on "
            f"{npc['name']}'s upcoming single \"{project['title']}\"."
        ),
        message_type=MT.FEAT_RESPONSE,
        target_npc_id=npc["id"],
        related_song_id=None,
        related_negotiation_id=negotiation_id,
        created_week=week,
        metadata={"status": "completed", "project": project, "source_system": "feat_system"},
    )
    await _log_feat_event(
        db, artist_id, week,
        kind="feat_invite_accepted",
        description=f"Feat aceito: player vai participar em '{project['title']}' de {npc['name']}",
        npc_id=npc["id"], npc_name=npc["name"],
        related_song_id=None,
        extra={
            "negotiation_id": negotiation_id,
            "npc_project_id": project_id,
            "title": project["title"],
            "project_owner": "npc",
        },
    )
    return {
        "ok": True,
        "status": "confirmed",
        "negotiation_id": negotiation_id,
        "npc_project_id": project_id,
        "project_title": project["title"],
        "npc_name": npc["name"],
        "scheduled_release_week": project["scheduled_release_week"],
    }


async def decline_incoming_invite(db, *, artist_id: str, negotiation_id: str) -> Dict[str, Any]:
    neg = await _get_incoming_invite(db, artist_id=artist_id, negotiation_id=negotiation_id)
    if neg.get("status") not in ("invited", "negotiating"):
        raise ValueError(f"Status {neg.get('status')} não pode ser recusado.")
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
    week = int(state.get("week", neg.get("created_week", 1)))
    await db.feat_negotiations.update_one(
        {"id": negotiation_id},
        {"$set": {
            "status": "declined",
            "response_week": week,
            "decision_reason": "Player declined NPC-owned collaboration invite.",
        }},
    )
    await _post_message(
        db,
        artist_id=artist_id,
        thread_id=neg["thread_id"],
        sender_type="system",
        sender_name="Collaboration Desk",
        body="Collaboration request declined. No project was added to your career.",
        message_type=MT.FEAT_RESPONSE,
        target_npc_id=neg.get("target_npc_id"),
        related_song_id=None,
        related_negotiation_id=negotiation_id,
        created_week=week,
        metadata={"status": "declined", "source_system": "feat_system"},
    )
    return {"ok": True, "status": "declined", "negotiation_id": negotiation_id}


async def negotiate_incoming_invite(db, *, artist_id: str, negotiation_id: str) -> Dict[str, Any]:
    neg = await _get_incoming_invite(db, artist_id=artist_id, negotiation_id=negotiation_id)
    if neg.get("status") not in ("invited",):
        raise ValueError(f"Status {neg.get('status')} não pode ser negociado.")
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
    week = int(state.get("week", neg.get("created_week", 1)))
    await db.feat_negotiations.update_one(
        {"id": negotiation_id},
        {"$set": {
            "status": "negotiating",
            "response_week": week,
            "decision_reason": "Player asked to negotiate the NPC-owned invite.",
        }},
    )
    await _post_message(
        db,
        artist_id=artist_id,
        thread_id=neg["thread_id"],
        sender_type=MT.SENDER_NPC_TEAM,
        sender_name=f"{neg.get('target_npc_name', 'Artist')} Collaboration",
        body="We received the negotiation request. For V1 this holds the NPC project invite as pending; accept or decline before it expires.",
        message_type=MT.FEAT_RESPONSE,
        target_npc_id=neg.get("target_npc_id"),
        related_song_id=None,
        related_negotiation_id=negotiation_id,
        created_week=week,
        metadata={"status": "negotiating", "source_system": "feat_system"},
    )
    return {"ok": True, "status": "negotiating", "negotiation_id": negotiation_id}


async def _create_released_npc_feat_project(db, *, project: Dict[str, Any], week: int) -> Optional[Dict[str, Any]]:
    """Materialize an accepted NPC-owned feat project into npc_releases."""
    existing = await db.npc_releases.find_one({
        "artist_id": project["artist_id"],
        "source_negotiation_id": project["negotiation_id"],
    }, {"_id": 0})
    if existing:
        return None

    npc = await db.npc_artists.find_one(
        {"artist_id": project["artist_id"], "id": project["npc_id"]},
        {"_id": 0},
    )
    artist = await db.artists.find_one({"id": project["artist_id"]}, {"_id": 0}) or {}
    if not npc:
        return None
    enrich_legacy_npc(npc)
    rel_id = str(uuid.uuid4())
    title = project.get("title") or _generate_npc_project_title(npc, week)
    genre = project.get("genre") or npc.get("main_genre") or npc.get("genre") or "Pop"
    release_type = project.get("release_type") or "single"
    try:
        from world_engine_sim import expected_release_streams
        weekly = expected_release_streams(npc, release_type, season_bonus=0)
    except Exception:
        weekly = max(5_000, int(npc.get("market_value", 100_000) or 100_000) // 5)
    # Player feature adds a small but real cross-audience lift.
    weekly = int(weekly * 1.08)
    market_weekly_streams = market_engine.distribute_npc_release_streams(
        npc, weekly, release={"genre": genre, "release_type": release_type}
    )
    market_top = market_engine.top_markets(market_weekly_streams, limit=5)

    cover_template = None
    cover_asset_fields: Dict[str, Any] = {}
    try:
        import streamify_world_v1
        cover_template = streamify_world_v1.build_template_cover(
            rel_id, title=title, artist_name=npc.get("name"),
            genre=genre, release_type=release_type,
        )
        cover_asset_fields = streamify_world_v1.ensure_npc_cover_asset_fields(
            {"id": rel_id, "title": title, "npc_id": npc["id"]},
            artist_id=npc["id"],
            recent_asset_ids=[],
        )
    except Exception:
        pass

    player_stage_name = artist.get("stage_name") or "You"
    feature_entry = {
        "artist_id": project["artist_id"],
        "artist_name": player_stage_name,
        "name": player_stage_name,
        "role": "featured",
        "source_system": "feat_invite_v1",
    }
    display_title = format_feat_title(title, [player_stage_name])
    track_artist = f"{npc.get('name')} feat. {player_stage_name}"
    tracks = [{
        "id": str(uuid.uuid4()),
        "title": title,
        "display_title": display_title,
        "track_number": 1,
        "order": 1,
        "duration_ms": 190000,
        "duration": "3:10",
        "streams": weekly,
        "artist_name": track_artist,
        "featured_artists": [player_stage_name],
        "featured_artist_entries": [feature_entry],
        "featured_player": True,
        "player_artist_id": project["artist_id"],
    }]
    rel = {
        "id": rel_id,
        "artist_id": project["artist_id"],
        "npc_id": npc["id"],
        "npc_name": npc["name"],
        "title": title,
        "display_title": display_title,
        "artist_credit": track_artist,
        "featured_artists": [feature_entry],
        "release_type": release_type,
        "genre": genre,
        "weekly_streams": weekly,
        "total_streams": weekly,
        "market_weekly_streams": market_weekly_streams,
        "market_total_streams": dict(market_weekly_streams),
        "region_breakdown": dict(market_weekly_streams),
        "primary_market": market_top[0]["market"] if market_top else npc.get("home_market"),
        "top_markets": market_top,
        "global_streams": weekly,
        "release_week": int(week),
        "cover_b64": None,
        "cover_color": (cover_template or {}).get("primary", "#222222"),
        "cover_template": cover_template,
        **cover_asset_fields,
        "tracks": tracks,
        "featured_player": True,
        "player_artist_id": project["artist_id"],
        "player_stage_name": player_stage_name,
        "source_system": "feat_invite_v1",
        "source_negotiation_id": project["negotiation_id"],
        "npc_feat_project_id": project["id"],
        "created_at": now_utc_iso(),
    }
    await db.npc_releases.insert_one(rel.copy())
    fee = int(project.get("appearance_fee") or 0)
    rep_gain = 1
    hype_gain = 2
    await db.game_states.update_one(
        {"artist_id": project["artist_id"]},
        {"$inc": {"hype": hype_gain, "reputation": rep_gain}},
    )
    await db.artists.update_one(
        {"id": project["artist_id"]},
        {"$inc": {"hype": hype_gain, "reputation": rep_gain}},
    )
    if fee > 0:
        economy_service.bind_db(db)
        await economy_service.apply_transaction(
            project["artist_id"],
            int(week),
            "income",
            fee,
            f"Feature appearance on {npc['name']} - {title}",
            category="feat_income",
            related_negotiation_id=project["negotiation_id"],
            idempotency_key=f"npc-feat-income:{project['id']}",
            domain="collaboration",
            action="appearance_fee",
            metadata={
                "source_system": "feat_invite_v1",
                "npc_release_id": rel_id,
                "npc_id": npc.get("id"),
                "npc_name": npc.get("name"),
            },
        )
    await db.npc_feat_projects.update_one(
        {"id": project["id"]},
        {"$set": {"status": "released", "released_week": int(week), "npc_release_id": rel_id}},
    )
    await db.feat_negotiations.update_one(
        {"id": project["negotiation_id"]},
        {"$set": {"status": "released", "released_week": int(week), "npc_release_id": rel_id}},
    )
    await _post_message(
        db,
        artist_id=project["artist_id"],
        thread_id=str(project.get("thread_id") or project["negotiation_id"]),
        sender_type="system",
        sender_name="Collaboration Desk",
        body=f"{npc['name']} released \"{display_title}\" with you as a featured artist.",
        message_type=MT.FEAT_RESPONSE,
        target_npc_id=npc["id"],
        related_song_id=None,
        related_negotiation_id=project["negotiation_id"],
        created_week=week,
        metadata={"status": "released", "npc_release_id": rel_id, "fee": fee, "source_system": "feat_system"},
    )
    await _log_feat_event(
        db, project["artist_id"], int(week),
        kind="feat_release_published",
        description=f"{npc['name']} lançou '{display_title}' com o player como feat",
        npc_id=npc["id"], npc_name=npc["name"],
        related_song_id=None,
        extra={
            "negotiation_id": project["negotiation_id"],
            "npc_release_id": rel_id,
            "title": title,
            "project_owner": "npc",
        },
    )
    return rel


async def process_accepted_npc_feat_projects(db, artist_id: str, week: int) -> int:
    """Release accepted NPC-owned feat projects when their scheduled week arrives."""
    cursor = db.npc_feat_projects.find({
        "artist_id": artist_id,
        "status": "accepted",
        "scheduled_release_week": {"$lte": int(week)},
    }, {"_id": 0})
    projects = await _cursor_to_list(cursor, limit=25)
    created = 0
    for project in projects:
        rel = await _create_released_npc_feat_project(db, project=project, week=int(week))
        if rel:
            created += 1
    return created



# ---------------------------------------------------------------------------
# EXPOSED HIGH-LEVEL FUNCTIONS (called from server.py routes)
# ---------------------------------------------------------------------------
async def list_eligible_songs(db, artist_id: str) -> List[Dict[str, Any]]:
    """Songs that can still receive a feat (composed, not recorded, not deleted)."""
    cursor = db.songs.find(
        {"artist_id": artist_id, "is_deleted": False, "stage": "composed"},
        {"_id": 0},
    )
    songs: List[Dict[str, Any]] = []
    async for s in cursor:
        # Block double-pending: only one active feat negotiation per song at a time.
        active_neg = await db.feat_negotiations.find_one({
            "artist_id": artist_id,
            "related_song_id": s["id"],
            "status": {"$in": ["pending", "countered", "accepted"]},
        }, {"_id": 0})
        s["collaboration_status"] = (
            "confirmed" if s.get("confirmed_feat_negotiations")
            else ("pending" if active_neg else "none")
        )
        s["active_negotiation_id"] = active_neg["id"] if active_neg else None
        s["featured_artists"] = s.get("featured_artists", [])
        songs.append(s)
    songs.sort(key=lambda x: x.get("created_week", 0), reverse=True)
    return songs


async def list_eligible_npcs(db, artist_id: str, song_id: Optional[str] = None) -> Dict[str, Any]:
    """Categorised NPC list with availability + asking price + chance."""
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0})
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0})
    if not artist or not state:
        return {"available": [], "difficult": [], "unavailable": []}

    year, _ = year_and_week_of_year(state["week"])
    player_view = {
        "primary_genre": artist.get("primary_genre"),
        "hype": int(artist.get("hype", 0) or 0),
        "popularity": int(artist.get("popularity", 0) or 0),
    }

    npcs = await db.npc_artists.find({"artist_id": artist_id}, {"_id": 0}).to_list(400)
    available, difficult, unavailable = [], [], []
    for npc in npcs:
        enrich_legacy_npc(npc)
        plan = await db.npc_annual_plans.find_one(
            {"artist_id": artist_id, "npc_id": npc["id"], "year": year}, {"_id": 0},
        )
        decision = would_accept_feat(npc, player_view, current_week=state["week"], plan=plan)
        bucket, reason = availability_for(npc, decision, plan)
        cold_era = bool(plan and plan.get("era") == "cold")
        asking_profile = get_npc_outbound_asking_price(
            npc, player_artist=artist, relationship=npc.get("relationship_with_player"), cold_era=cold_era
        )
        asking = int(asking_profile["asking_price"])
        row = {
            "npc_id": npc["id"],
            "name": npc["name"],
            "main_genre": npc.get("main_genre"),
            "base_tier": npc.get("base_tier") or npc.get("career_tier"),
            "career_tier": npc.get("base_tier") or npc.get("career_tier"),
            "hype": int(npc.get("hype", 50)),
            "monthly_listeners": int(npc.get("monthly_listeners", 0)),
            "popularity": int(npc.get("popularity", 50)),
            "relationship_with_player": npc.get("relationship_with_player", "stranger"),
            "compatibility_score": int(decision.get("score", 50)),
            "asking_price": asking,
            "economy_version": COLLAB_ECONOMY_VERSION,
            "economy_profile": asking_profile,
            "estimated_chance_pct": int(decision.get("score", 50)),
            "status": bucket,
            "reason": reason,
            "fan_loyalty": int(npc.get("fan_loyalty", 60)),
            "legacy_score": int(npc.get("legacy_score", 100)),
            "career_fatigue": int(npc.get("career_fatigue", 20)),
            "cover_color": (npc.get("visual_palette") or {}).get("primary"),
        }
        if bucket == "available":
            available.append(row)
        elif bucket == "difficult":
            difficult.append(row)
        else:
            unavailable.append(row)

    # Sort for nice browsing: available by acceptance chance desc, difficult by
    # compatibility desc, unavailable alphabetical.
    available.sort(key=lambda x: -x["estimated_chance_pct"])
    difficult.sort(key=lambda x: -x["compatibility_score"])
    unavailable.sort(key=lambda x: x["name"])
    return {"available": available, "difficult": difficult, "unavailable": unavailable}


async def _prepare_feat_quote(
    db,
    *,
    artist_id: str,
    song_id: str,
    npc_id: str,
    offer_tier: str,
    custom_fee: Optional[int] = None,
) -> Dict[str, Any]:
    """Build the exact backend quote used by preview and feat creation."""
    if offer_tier not in OFFER_TIERS and offer_tier != "custom":
        raise ValueError("Tipo de oferta inválido.")
    if offer_tier == "custom" and custom_fee is None:
        raise ValueError("Informe o valor customizado.")

    song = await db.songs.find_one({"id": song_id, "artist_id": artist_id}, {"_id": 0})
    npc = await db.npc_artists.find_one({"id": npc_id, "artist_id": artist_id}, {"_id": 0})
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0})
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0})
    if not song or not npc or not state or not artist:
        raise ValueError("Recurso não encontrado")
    if song.get("stage") != "composed":
        raise ValueError("Música não está disponível para feat (deve estar composta e não gravada).")

    active = await db.feat_negotiations.find_one({
        "artist_id": artist_id, "related_song_id": song_id,
        "status": {"$in": ["pending", "countered", "accepted"]},
    }, {"_id": 0})
    if active:
        raise ValueError("Já existe uma negociação ativa para essa música.")

    enrich_legacy_npc(npc)
    year, _ = year_and_week_of_year(state["week"])
    plan = await db.npc_annual_plans.find_one(
        {"artist_id": artist_id, "npc_id": npc_id, "year": year}, {"_id": 0},
    )
    cold_era = bool(plan and plan.get("era") == "cold")
    asking_profile = get_npc_outbound_asking_price(
        npc, player_artist=artist, relationship=npc.get("relationship_with_player"), cold_era=cold_era
    )
    asking = int(asking_profile["asking_price"])
    offered = (
        max(500, int(custom_fee or 0))
        if offer_tier == "custom"
        else compute_offer_amount(npc, offer_tier, asking)
    )

    player_view = {
        "primary_genre": artist.get("primary_genre"),
        "hype": int(artist.get("hype", 0) or 0),
        "popularity": int(artist.get("popularity", 0) or 0),
    }
    decision = would_accept_feat(npc, player_view, current_week=state["week"], plan=plan)
    chance = acceptance_chance(npc, decision, offered, asking)
    status, status_reason = availability_for(npc, decision, plan)
    balance = int(round(float(state.get("money", 0) or 0)))
    tier_quotes = [
        {
            "id": tier_id,
            "label": tier["label"],
            "offered_fee": compute_offer_amount(npc, tier_id, asking),
        }
        for tier_id, tier in OFFER_TIERS.items()
    ]
    return {
        "version": FRONTEND_FEAT_QUOTE_VERSION,
        "read_only": True,
        "artist_id": artist_id,
        "song_id": song_id,
        "song_title": song.get("title", ""),
        "npc_id": npc_id,
        "npc_name": npc.get("name", ""),
        "offer_tier": offer_tier,
        "asking_price": asking,
        "offered_fee": offered,
        "acceptance_chance": chance,
        "compatibility_score": int(decision.get("score", 50)),
        "availability": status,
        "availability_reason": status_reason,
        "current_balance": balance,
        "balance_after_acceptance": balance - offered,
        "can_afford": balance >= offered,
        "tier_quotes": tier_quotes,
        "economy_version": COLLAB_ECONOMY_VERSION,
        "economy_profile": asking_profile,
        "world_engine_decision": decision,
        "current_week": int(state["week"]),
        "artist_stage_name": artist.get("stage_name", "Artista"),
    }


async def preview_negotiation(
    db,
    *,
    artist_id: str,
    song_id: str,
    npc_id: str,
    offer_tier: str,
    custom_fee: Optional[int] = None,
) -> Dict[str, Any]:
    """Read-only feat quote exposed to the frontend."""
    return await _prepare_feat_quote(
        db,
        artist_id=artist_id,
        song_id=song_id,
        npc_id=npc_id,
        offer_tier=offer_tier,
        custom_fee=custom_fee,
    )


async def create_negotiation(db, *, artist_id: str, song_id: str, npc_id: str,
                             offer_tier: str, custom_fee: Optional[int] = None) -> Dict[str, Any]:
    """Create a fresh feat_request negotiation in 'pending' state."""
    quote = await _prepare_feat_quote(
        db,
        artist_id=artist_id,
        song_id=song_id,
        npc_id=npc_id,
        offer_tier=offer_tier,
        custom_fee=custom_fee,
    )
    asking = int(quote["asking_price"])
    offered = int(quote["offered_fee"])
    chance = int(quote["acceptance_chance"])
    decision = dict(quote["world_engine_decision"])
    asking_profile = dict(quote["economy_profile"])
    now_week = int(quote["current_week"])
    npc_name = str(quote["npc_name"])
    song_title = str(quote["song_title"])
    artist_stage_name = str(quote["artist_stage_name"])

    thread_id = str(uuid.uuid4())
    neg_id = str(uuid.uuid4())
    neg = {
        "id": neg_id,
        "artist_id": artist_id,
        "thread_id": thread_id,
        "negotiation_type": "feat_request",
        "related_song_id": song_id,
        "song_title": song_title,
        "target_npc_id": npc_id,
        "target_npc_name": npc_name,
        "status": "pending",
        "offered_fee": offered,
        "asking_price": asking,
        "counter_fee": None,
        "final_fee": None,
        "compatibility_score": int(decision.get("score", 50)),
        "acceptance_chance": chance,
        "decision_reason": None,
        "created_week": now_week,
        "response_week": None,
        "expires_week": now_week + 6,
        "confirmed_week": None,
        "metadata": {
            "offer_tier": offer_tier,
            "world_engine_decision": decision,
            "economy_version": COLLAB_ECONOMY_VERSION,
            "economy_profile": asking_profile,
        },
        "created_at": now_utc_iso(),
    }
    await db.feat_negotiations.insert_one(neg.copy())

    # Mark the song as having a pending negotiation
    await db.songs.update_one(
        {"id": song_id},
        {
            "$set": {"collaboration_status": "pending"},
            "$addToSet": {"pending_feat_negotiations": neg_id},
        },
    )

    # Outgoing message from the player
    msg_body = (
        f"Olá! Gostaríamos de convidar {npc_name} para participar da faixa "
        f"\"{song_title}\" como featured artist. A proposta inclui um pagamento "
        f"inicial de ${offered:,} pela colaboração."
    )
    await _post_message(
        db,
        artist_id=artist_id, thread_id=thread_id,
        sender_type="player", sender_name=artist_stage_name,
        body=msg_body, target_npc_id=npc_id,
        related_song_id=song_id, related_negotiation_id=neg_id,
        created_week=now_week,
        metadata={"offered_fee": offered, "asking_price": asking, "economy_version": COLLAB_ECONOMY_VERSION, "economy_profile": asking_profile},
    )
    # System framing message for context
    await _post_message(
        db,
        artist_id=artist_id, thread_id=thread_id,
        sender_type="system", sender_name="Career Outreach",
        body=f"Proposta enviada à equipe de {npc_name}. Avance a semana para receber a resposta.",
        message_type="system", target_npc_id=npc_id,
        related_song_id=song_id, related_negotiation_id=neg_id,
        created_week=now_week,
    )
    await _log_feat_event(
        db, artist_id, now_week,
        kind="feat_request_sent",
        description=f"Proposta de feat enviada para {npc_name} (faixa: {song_title})",
        npc_id=npc_id, npc_name=npc_name, related_song_id=song_id,
        extra={"negotiation_id": neg_id, "offered_fee": offered},
    )
    return neg


async def process_pending_negotiations(db, artist_id: str, new_week: int) -> None:
    """Called inside advance_week — drives pending feat negotiations forward."""
    cursor = db.feat_negotiations.find({
        "artist_id": artist_id,
        "status": {"$in": ["pending", "countered"]},
    }, {"_id": 0})
    async for neg in cursor:
        npc = await db.npc_artists.find_one(
            {"id": neg["target_npc_id"], "artist_id": artist_id}, {"_id": 0},
        )
        if not npc:
            await db.feat_negotiations.update_one(
                {"id": neg["id"]},
                {"$set": {"status": "expired",
                          "decision_reason": "Artista indisponível",
                          "response_week": new_week}},
            )
            continue

        enrich_legacy_npc(npc)
        # Pending → evaluate; Countered → wait for player decision (don't auto-expire
        # but expire if past expires_week)
        if neg["status"] == "countered":
            if new_week >= int(neg.get("expires_week", new_week + 6)):
                await db.feat_negotiations.update_one(
                    {"id": neg["id"]},
                    {"$set": {"status": "expired",
                              "decision_reason": "Contraproposta expirou",
                              "response_week": new_week}},
                )
                await db.songs.update_one(
                    {"id": neg["related_song_id"]},
                    {"$set": {"collaboration_status": "none"},
                     "$pull": {"pending_feat_negotiations": neg["id"]}},
                )
            continue

        # `pending` → evaluate against current World Engine state.
        artist = await db.artists.find_one({"id": artist_id}, {"_id": 0})
        year, _ = year_and_week_of_year(new_week)
        plan = await db.npc_annual_plans.find_one(
            {"artist_id": artist_id, "npc_id": npc["id"], "year": year}, {"_id": 0},
        )
        player_view = {
            "primary_genre": (artist or {}).get("primary_genre"),
            "hype": int((artist or {}).get("hype", 0) or 0),
            "popularity": int((artist or {}).get("popularity", 0) or 0),
        }
        decision = would_accept_feat(npc, player_view, current_week=new_week, plan=plan)
        outcome = decide_response(
            npc, decision,
            neg["offered_fee"], neg["asking_price"],
            has_countered_once=False,
        )

        npc_team = f"Equipe de {npc['name']}"
        if outcome["status"] == "accepted":
            await db.feat_negotiations.update_one(
                {"id": neg["id"]},
                {"$set": {
                    "status": "accepted",
                    "final_fee": outcome["final_fee"],
                    "decision_reason": outcome["reason"],
                    "response_week": new_week,
                }},
            )
            await db.songs.update_one(
                {"id": neg["related_song_id"]},
                {"$set": {"collaboration_status": "accepted"}},
            )
            body = (
                f"{npc['name']} aceitou participar da faixa \"{neg['song_title']}\". "
                f"Confirme os termos para anexar o feat à música."
            )
            await _post_message(
                db, artist_id=artist_id, thread_id=neg["thread_id"],
                sender_type="npc_team", sender_name=npc_team,
                body=body, target_npc_id=npc["id"],
                related_song_id=neg["related_song_id"],
                related_negotiation_id=neg["id"],
                created_week=new_week,
                metadata={"final_fee": outcome["final_fee"]},
            )
            await _log_feat_event(
                db, artist_id, new_week, kind="feat_request_accepted",
                description=f"{npc['name']} aceitou colaborar em '{neg['song_title']}'",
                npc_id=npc["id"], npc_name=npc["name"],
                related_song_id=neg["related_song_id"],
                extra={"negotiation_id": neg["id"]},
            )
        elif outcome["status"] == "countered":
            await db.feat_negotiations.update_one(
                {"id": neg["id"]},
                {"$set": {
                    "status": "countered",
                    "counter_fee": outcome["counter_fee"],
                    "decision_reason": outcome["reason"],
                    "response_week": new_week,
                    "expires_week": new_week + 4,
                }},
            )
            body = (
                f"Obrigada pela proposta. {npc['name']} gostou da música, mas o valor "
                f"oferecido está abaixo do esperado. Nossa contraproposta é "
                f"${outcome['counter_fee']:,}."
            )
            await _post_message(
                db, artist_id=artist_id, thread_id=neg["thread_id"],
                sender_type="npc_team", sender_name=npc_team,
                body=body, target_npc_id=npc["id"],
                related_song_id=neg["related_song_id"],
                related_negotiation_id=neg["id"],
                created_week=new_week,
                metadata={"counter_fee": outcome["counter_fee"]},
            )
            await _log_feat_event(
                db, artist_id, new_week, kind="feat_counter_offer",
                description=f"{npc['name']} fez contraproposta de ${outcome['counter_fee']:,}",
                npc_id=npc["id"], npc_name=npc["name"],
                related_song_id=neg["related_song_id"],
                extra={"negotiation_id": neg["id"], "counter_fee": outcome["counter_fee"]},
            )
        else:  # declined
            await db.feat_negotiations.update_one(
                {"id": neg["id"]},
                {"$set": {
                    "status": "declined",
                    "decision_reason": outcome["reason"],
                    "response_week": new_week,
                }},
            )
            await db.songs.update_one(
                {"id": neg["related_song_id"]},
                {"$set": {"collaboration_status": "none"},
                 "$pull": {"pending_feat_negotiations": neg["id"]}},
            )
            body = (
                f"Recebemos a proposta, mas {npc['name']} não está aceitando "
                f"a colaboração no momento. {outcome['reason']}"
            )
            await _post_message(
                db, artist_id=artist_id, thread_id=neg["thread_id"],
                sender_type="npc_team", sender_name=npc_team,
                body=body, target_npc_id=npc["id"],
                related_song_id=neg["related_song_id"],
                related_negotiation_id=neg["id"],
                created_week=new_week,
            )
            await _log_feat_event(
                db, artist_id, new_week, kind="feat_request_declined",
                description=f"{npc['name']} recusou o feat em '{neg['song_title']}'",
                npc_id=npc["id"], npc_name=npc["name"],
                related_song_id=neg["related_song_id"],
                extra={"negotiation_id": neg["id"]},
            )


async def confirm_negotiation(db, *, artist_id: str, negotiation_id: str) -> Dict[str, Any]:
    """Player confirms an accepted (or accepted-counter) deal.

    - validates balance
    - debits money + writes finance tx
    - attaches feat to song with bonus block
    - logs event + drops a confirmation message
    """
    neg = await db.feat_negotiations.find_one({"id": negotiation_id, "artist_id": artist_id}, {"_id": 0})
    if not neg:
        raise ValueError("Negociação não encontrada.")
    if neg["status"] not in ("accepted",):
        raise ValueError(f"Status {neg['status']} não pode ser confirmado.")

    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0})
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0})
    npc = await db.npc_artists.find_one({"id": neg["target_npc_id"], "artist_id": artist_id}, {"_id": 0})
    song = await db.songs.find_one({"id": neg["related_song_id"]}, {"_id": 0})
    if not state or not artist or not npc or not song:
        raise ValueError("Recurso ausente — não foi possível confirmar.")

    # BUG FIX: cannot attach a feat to a song that's already been recorded,
    # released, or scheduled. This prevents free post-production exploits
    # and money-no-pay glitches.
    locked_stages = ("recorded", "released", "scheduled")
    if song.get("stage") in locked_stages:
        raise ValueError(
            "Esta música já foi gravada e não pode receber novos feats."
        )

    fee = int(neg.get("final_fee") or neg.get("counter_fee") or neg["offered_fee"])
    money = float(state.get("money", 0))
    if money < fee:
        raise ValueError(f"Saldo insuficiente. Necessário: ${fee:,}, disponível: ${int(money):,}.")

    enrich_legacy_npc(npc)
    bonus = compute_feat_bonus(npc, int(song.get("composition_quality", 50)))

    # Mutate song: attach featured artist + bonus block
    feature_entry = {
        "npc_id": npc["id"],
        "npc_name": npc["name"],
        "fee": fee,
        "confirmed_week": int(state["week"]),
    }
    await db.songs.update_one(
        {"id": song["id"]},
        {
            "$set": {
                "collaboration_status": "confirmed",
                "feature_cost": int(song.get("feature_cost", 0)) + fee,
                "feature_hype_bonus": int(song.get("feature_hype_bonus", 0)) + bonus["feature_hype_bonus"],
                "feature_stream_bonus": max(float(song.get("feature_stream_bonus", 1.0)), bonus["feature_stream_bonus"]),
                "feature_quality_modifier": int(song.get("feature_quality_modifier", 0)) + bonus["feature_quality_modifier"],
            },
            "$addToSet": {
                "featured_artists": feature_entry,
                "confirmed_feat_negotiations": negotiation_id,
            },
            "$pull": {"pending_feat_negotiations": negotiation_id},
        },
    )
    # Mark negotiation as confirmed
    await db.feat_negotiations.update_one(
        {"id": negotiation_id},
        {"$set": {"status": "confirmed",
                  "final_fee": fee,
                  "confirmed_week": int(state["week"])}},
    )
    # Debit through the central economy authority. Affordable bad deals remain
    # allowed; only spending above the available cash is blocked.
    economy_service.bind_db(db)
    await economy_service.apply_transaction(
        artist_id,
        int(state["week"]),
        "expense",
        fee,
        f"Feat com {npc['name']} em '{song.get('title','')}'",
        category="feat_fee",
        related_song_id=song["id"],
        related_negotiation_id=negotiation_id,
        idempotency_key=f"feat-fee:{negotiation_id}",
        domain="collaboration",
        action="confirm_feat",
        metadata={"source_system": "feat_system", "npc_name": npc["name"]},
    )

    npc_team = f"Equipe de {npc['name']}"
    await _post_message(
        db, artist_id=artist_id, thread_id=neg["thread_id"],
        sender_type="system", sender_name=npc_team,
        body=f"Contrato confirmado! ${fee:,} processados. {npc['name']} está anexado à faixa.",
        message_type="feat_confirmation",
        target_npc_id=npc["id"], related_song_id=song["id"],
        related_negotiation_id=negotiation_id,
        created_week=int(state["week"]),
        metadata={"fee": fee, "bonus": bonus},
    )
    await _log_feat_event(
        db, artist_id, int(state["week"]), kind="feat_deal_confirmed",
        description=f"Feat confirmado: {npc['name']} em '{song.get('title','')}' por ${fee:,}",
        npc_id=npc["id"], npc_name=npc["name"], related_song_id=song["id"],
        extra={"negotiation_id": negotiation_id, "fee": fee},
    )
    return {"ok": True, "fee": fee, "bonus": bonus}


async def accept_counter(db, *, artist_id: str, negotiation_id: str) -> Dict[str, Any]:
    """Player accepts a counter offer — promotes negotiation to 'accepted' so
    `confirm_negotiation` can finalise it. We do NOT debit money here; the
    player still has to call `confirm` next.
    """
    neg = await db.feat_negotiations.find_one({"id": negotiation_id, "artist_id": artist_id}, {"_id": 0})
    if not neg:
        raise ValueError("Negociação não encontrada.")
    if neg["status"] != "countered":
        raise ValueError("Esta negociação não tem contraproposta para aceitar.")
    counter = int(neg["counter_fee"])
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0})
    week = int((state or {}).get("week", 1))
    await db.feat_negotiations.update_one(
        {"id": negotiation_id},
        {"$set": {"status": "accepted",
                  "final_fee": counter,
                  "offered_fee": counter,
                  "response_week": week}},
    )
    await db.songs.update_one(
        {"id": neg["related_song_id"]},
        {"$set": {"collaboration_status": "accepted"}},
    )
    npc_name = neg["target_npc_name"]
    await _post_message(
        db, artist_id=artist_id, thread_id=neg["thread_id"],
        sender_type="player", sender_name="Artista",
        body=f"Aceito a contraproposta de ${counter:,}.",
        related_song_id=neg["related_song_id"],
        related_negotiation_id=negotiation_id,
        created_week=week,
    )
    await _post_message(
        db, artist_id=artist_id, thread_id=neg["thread_id"],
        sender_type="npc_team", sender_name=f"Equipe de {npc_name}",
        body=f"Perfeito. Confirme o acordo para anexar {npc_name} à faixa.",
        related_song_id=neg["related_song_id"],
        related_negotiation_id=negotiation_id,
        created_week=week,
    )
    return {"ok": True, "final_fee": counter}


async def decline_counter(db, *, artist_id: str, negotiation_id: str) -> Dict[str, Any]:
    neg = await db.feat_negotiations.find_one({"id": negotiation_id, "artist_id": artist_id}, {"_id": 0})
    if not neg:
        raise ValueError("Negociação não encontrada.")
    if neg["status"] != "countered":
        raise ValueError("Negociação não está em contraproposta.")
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0})
    week = int((state or {}).get("week", 1))
    await db.feat_negotiations.update_one(
        {"id": negotiation_id},
        {"$set": {"status": "declined",
                  "decision_reason": "Player declined counter offer",
                  "response_week": week}},
    )
    await db.songs.update_one(
        {"id": neg["related_song_id"]},
        {"$set": {"collaboration_status": "none"},
         "$pull": {"pending_feat_negotiations": negotiation_id}},
    )
    npc_name = neg["target_npc_name"]  # noqa: F841
    await _post_message(
        db, artist_id=artist_id, thread_id=neg["thread_id"],
        sender_type="player", sender_name="Artista",
        body="Vamos passar dessa vez. Obrigado.",
        related_song_id=neg["related_song_id"],
        related_negotiation_id=negotiation_id,
        created_week=week,
    )
    return {"ok": True}


async def cancel_negotiation(db, *, artist_id: str, negotiation_id: str) -> Dict[str, Any]:
    neg = await db.feat_negotiations.find_one({"id": negotiation_id, "artist_id": artist_id}, {"_id": 0})
    if not neg:
        raise ValueError("Negociação não encontrada.")
    if neg["status"] in ("confirmed", "declined", "expired"):
        raise ValueError("Esta negociação já foi encerrada.")
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0})
    week = int((state or {}).get("week", 1))
    await db.feat_negotiations.update_one(
        {"id": negotiation_id},
        {"$set": {"status": "cancelled", "response_week": week}},
    )
    await db.songs.update_one(
        {"id": neg["related_song_id"]},
        {"$set": {"collaboration_status": "none"},
         "$pull": {"pending_feat_negotiations": negotiation_id}},
    )
    return {"ok": True}


async def list_threads(db, artist_id: str) -> List[Dict[str, Any]]:
    """Aggregated Messages inbox view (one row per thread, latest message preview)."""
    pipeline = [
        {"$match": {"artist_id": artist_id}},
        {"$sort": {"created_at": -1}},
        {"$group": {
            "_id": "$thread_id",
            "last_message": {"$first": "$$ROOT"},
            "message_count": {"$sum": 1},
            "unread_count": {"$sum": {"$cond": [{"$eq": ["$read", False]}, 1, 0]}},
        }},
        {"$sort": {"last_message.created_at": -1}},
    ]
    rows = await db.career_messages.aggregate(pipeline).to_list(200)
    out = []
    for r in rows:
        lm = r["last_message"]
        # Join with negotiation status (if any)
        neg = None
        if lm.get("related_negotiation_id"):
            neg = await db.feat_negotiations.find_one(
                {"id": lm["related_negotiation_id"]}, {"_id": 0}
            )
        out.append({
            "thread_id": r["_id"],
            "message_count": r["message_count"],
            "unread_count": r["unread_count"],
            "last_body": lm["body"],
            "last_created_at": lm["created_at"],
            "last_created_week": lm.get("created_week"),
            "last_sender_type": lm["sender_type"],
            "last_sender_name": lm["sender_name"],
            "message_type": lm.get("message_type", "feat_request"),
            "target_npc_id": lm.get("target_npc_id"),
            "target_npc_name": (neg or {}).get("target_npc_name"),
            "related_negotiation_id": lm.get("related_negotiation_id"),
            "related_song_id": lm.get("related_song_id"),
            "negotiation_status": (neg or {}).get("status"),
        })
    return out


async def get_thread(db, artist_id: str, thread_id: str) -> Dict[str, Any]:
    msgs = await db.career_messages.find(
        {"artist_id": artist_id, "thread_id": thread_id}, {"_id": 0}
    ).sort("created_at", 1).to_list(500)
    # Mark thread read
    await db.career_messages.update_many(
        {"artist_id": artist_id, "thread_id": thread_id, "read": False},
        {"$set": {"read": True}},
    )
    neg = None
    related_neg_id = next((m["related_negotiation_id"] for m in msgs if m.get("related_negotiation_id")), None)
    if related_neg_id:
        neg = await db.feat_negotiations.find_one({"id": related_neg_id}, {"_id": 0})
    return {
        "thread_id": thread_id,
        "messages": [{k: v for k, v in m.items() if k != "_id"} for m in msgs],
        "negotiation": neg,
    }
