"""Press Calendar / Media System for Sprint 2.7.

Sprint 2.1 introduced the first career-publicity loop; Sprint 2.7 upgrades it without turning
`server.py` into a feature file. This module owns pure-ish press opportunity
logic plus small database helpers; route handlers live in the already-mounted
career_actions_router and weekly processing is called from game_loop_router.

Design rules:
- Press is a Career system, not a Social app.
- Opportunities are backed by real state: releases, streams, playlist impact,
  market movement, Billbowl momentum and current artist size.
- Accepting/declining has real consequence. Accepted opportunities complete on
  the next advance-week and apply controlled hype/reputation/stream/market
  impact. No manager/label/tour/awards fiction is generated here.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import hashlib
import random
import uuid

import career_messages
import message_types as MT
import market_engine
import core_reality_engine
from system_agents import press_agent

PRESS_STATUS_PENDING = "pending"
PRESS_STATUS_ACCEPTED = "accepted"  # legacy save compatibility
PRESS_STATUS_SCHEDULED = "scheduled"
PRESS_STATUS_CANCELLED = "cancelled"
PRESS_STATUS_COMPLETED = "completed"
PRESS_STATUS_DECLINED = "declined"
PRESS_STATUS_EXPIRED = "expired"

MAX_PENDING_OPPORTUNITIES = 3
MAX_NEW_OPPORTUNITIES_PER_WEEK = 2

# Sprint 2.1B — Core Reality gates. Early-career press must be scarce.
# The global constants above remain public caps; these per-stage values are
# stricter and are read from the Core snapshot each week.
PRESS_LIMITS_BY_STAGE: Dict[str, Dict[str, int]] = {
    "unknown": {"pending": 1, "new_per_week": 1, "cooldown_weeks": 5, "max_tier": 1},
    "local": {"pending": 1, "new_per_week": 1, "cooldown_weeks": 4, "max_tier": 2},
    "emerging": {"pending": 2, "new_per_week": 1, "cooldown_weeks": 3, "max_tier": 3},
    "rising": {"pending": 2, "new_per_week": 2, "cooldown_weeks": 2, "max_tier": 4},
    "breakthrough": {"pending": 3, "new_per_week": 2, "cooldown_weeks": 1, "max_tier": 5},
    "mainstream": {"pending": 3, "new_per_week": 2, "cooldown_weeks": 1, "max_tier": 5},
    "superstar": {"pending": 3, "new_per_week": 2, "cooldown_weeks": 1, "max_tier": 5},
}
PRESS_COLLECTION = "press_opportunities"
PRESS_AGENT_VERSION = press_agent.PRESS_AGENT_VERSION
PRESS_HISTORY_LIMIT = 200
PRESS_FATIGUE_DECAY_PER_WEEK = 8.0

MEDIA_CATALOG: List[Dict[str, Any]] = [
    {
        "id": "indie_blog_interview", "outlet": "Indie Wave Blog", "kind": "written_interview",
        "type_label": "Written Interview", "tier": 1, "market_scope": "local",
        "headline_template": "A first conversation about {release_title}",
        "description": "A small independent blog wants to introduce the release to early local listeners.",
        "requirements": {"recent_release": True, "min_weekly_streams": 0, "min_fame": 0},
        "core_gate": "can_get_obscure_blog", "energy_cost": 5, "duration_weeks": 1,
        "outlet_cooldown_weeks": 7, "format_cooldown_weeks": 3,
        "impact": {"hype": 2, "reputation": 1, "fame": 0, "stream_pct": 0.025, "market_pop": 0.15},
    },
    {
        "id": "local_radio_intro", "outlet": "City Signal Radio", "kind": "radio",
        "type_label": "Local Radio Interview", "tier": 1, "market_scope": "local",
        "headline_template": "Local radio introduction for {release_title}",
        "description": "A local station is considering a short interview and first-play segment.",
        "requirements": {"recent_release": True, "min_weekly_streams": 80, "min_fame": 0},
        "core_gate": "can_get_obscure_blog", "energy_cost": 6, "duration_weeks": 1,
        "outlet_cooldown_weeks": 8, "format_cooldown_weeks": 3,
        "impact": {"hype": 2, "reputation": 1, "fame": 0, "stream_pct": 0.03, "market_pop": 0.18},
    },
    {
        "id": "niche_podcast", "outlet": "Off The Record Podcast", "kind": "podcast",
        "type_label": "Podcast Appearance", "tier": 2, "market_scope": "genre",
        "headline_template": "A niche podcast conversation around {release_title}",
        "description": "A genre podcast wants to discuss the sound, rollout and early listener response.",
        "requirements": {"recent_release": True, "min_weekly_streams": 750, "min_fame": 0},
        "core_gate": "can_get_niche_podcast", "energy_cost": 8, "duration_weeks": 1,
        "outlet_cooldown_weeks": 8, "format_cooldown_weeks": 3,
        "impact": {"hype": 3, "reputation": 2, "fame": 0, "stream_pct": 0.045, "market_pop": 0.25},
    },
    {
        "id": "genre_site_profile", "outlet": "Frequency Journal", "kind": "artist_profile",
        "type_label": "Niche Artist Profile", "tier": 2, "market_scope": "genre",
        "headline_template": "Artist profile: the world around {release_title}",
        "description": "A respected niche publication sees the beginning of a story worth following.",
        "requirements": {"recent_release": True, "min_weekly_streams": 1200, "min_fame": 2},
        "core_gate": "can_get_niche_podcast", "energy_cost": 8, "duration_weeks": 1,
        "outlet_cooldown_weeks": 10, "format_cooldown_weeks": 4,
        "impact": {"hype": 3, "reputation": 3, "fame": 0, "stream_pct": 0.04, "market_pop": 0.28},
    },
    {
        "id": "regional_radio_spot", "outlet": "Regional Radio Network", "kind": "radio",
        "type_label": "Regional Radio Interview", "tier": 3, "market_scope": "regional",
        "headline_template": "Regional radio spotlight for {release_title}",
        "description": "A regional radio slot can expand awareness in the release's strongest market.",
        "requirements": {"recent_release": True, "min_weekly_streams": 2500, "min_fame": 5},
        "core_gate": "can_get_regional_radio", "energy_cost": 10, "duration_weeks": 1,
        "outlet_cooldown_weeks": 10, "format_cooldown_weeks": 3,
        "impact": {"hype": 4, "reputation": 2, "fame": 1, "stream_pct": 0.075, "market_pop": 0.45},
    },
    {
        "id": "digital_magazine_review", "outlet": "Daily Music Review", "kind": "release_review",
        "type_label": "Digital Magazine Review", "tier": 3, "market_scope": "national",
        "headline_template": "Review feature: {release_title}",
        "description": "A digital music magazine wants to review the release and place its momentum in context.",
        "requirements": {"recent_release": True, "min_weekly_streams": 5000, "min_fame": 8},
        "core_gate": "can_get_regional_radio", "energy_cost": 9, "duration_weeks": 1,
        "outlet_cooldown_weeks": 12, "format_cooldown_weeks": 4,
        "impact": {"hype": 4, "reputation": 4, "fame": 1, "stream_pct": 0.085, "market_pop": 0.35},
    },
    {
        "id": "regional_tv_segment", "outlet": "Metro Music Desk", "kind": "tv",
        "type_label": "Regional TV Segment", "tier": 3, "market_scope": "regional",
        "headline_template": "Regional TV segment for the {release_title} campaign",
        "description": "A regional culture show wants a short profile tied to measurable local growth.",
        "requirements": {"recent_release": True, "min_weekly_streams": 8000, "min_fame": 10},
        "core_gate": "can_get_regional_radio", "energy_cost": 12, "duration_weeks": 2,
        "outlet_cooldown_weeks": 12, "format_cooldown_weeks": 5,
        "impact": {"hype": 5, "reputation": 4, "fame": 1, "stream_pct": 0.10, "market_pop": 0.55},
    },
    {
        "id": "national_radio_interview", "outlet": "National Pop Radio", "kind": "radio",
        "type_label": "National Radio Interview", "tier": 4, "market_scope": "national",
        "headline_template": "National radio interview for {release_title}",
        "description": "A major station wants an interview after clear streaming, playlist or chart traction.",
        "requirements": {"recent_release": True, "min_weekly_streams": 25000, "min_fame": 18},
        "core_gate": "can_get_national_media", "energy_cost": 13, "duration_weeks": 2,
        "outlet_cooldown_weeks": 14, "format_cooldown_weeks": 4,
        "impact": {"hype": 6, "reputation": 4, "fame": 2, "stream_pct": 0.13, "market_pop": 0.65},
    },
    {
        "id": "tv_appearance", "outlet": "Late Night Music Desk", "kind": "tv",
        "type_label": "National TV Appearance", "tier": 4, "market_scope": "national",
        "headline_template": "Television appearance for the {release_title} rollout",
        "description": "A national television segment can lift awareness but requires a real public story.",
        "requirements": {"recent_release": True, "min_weekly_streams": 35000, "min_fame": 22},
        "core_gate": "can_get_national_media", "energy_cost": 15, "duration_weeks": 2,
        "outlet_cooldown_weeks": 16, "format_cooldown_weeks": 5,
        "impact": {"hype": 8, "reputation": 5, "fame": 3, "stream_pct": 0.16, "market_pop": 0.8},
    },
    {
        "id": "industry_roundtable", "outlet": "The Music Exchange", "kind": "roundtable",
        "type_label": "Industry Roundtable", "tier": 4, "market_scope": "national",
        "headline_template": "Industry roundtable: the campaign behind {release_title}",
        "description": "A trade-facing discussion offers reputation more than immediate mass attention.",
        "requirements": {"recent_release": True, "min_weekly_streams": 45000, "min_fame": 24},
        "core_gate": "can_get_national_media", "energy_cost": 14, "duration_weeks": 2,
        "outlet_cooldown_weeks": 18, "format_cooldown_weeks": 6,
        "impact": {"hype": 5, "reputation": 7, "fame": 2, "stream_pct": 0.09, "market_pop": 0.5},
    },
    {
        "id": "global_profile_piece", "outlet": "Global Music Review", "kind": "global_profile",
        "type_label": "Global Profile Feature", "tier": 5, "market_scope": "global",
        "headline_template": "Global profile: the story behind {release_title}",
        "description": "A premium profile appears only when the career has clear international momentum.",
        "requirements": {"recent_release": True, "min_weekly_streams": 120000, "min_fame": 35},
        "core_gate": "can_get_premium_global_media", "energy_cost": 18, "duration_weeks": 2,
        "outlet_cooldown_weeks": 24, "format_cooldown_weeks": 8,
        "impact": {"hype": 10, "reputation": 8, "fame": 4, "stream_pct": 0.22, "market_pop": 1.1},
    },
    {
        "id": "premium_cover_feature", "outlet": "Vanguard Culture", "kind": "cover_feature",
        "type_label": "Premium Cover Feature", "tier": 5, "market_scope": "global",
        "headline_template": "Cover feature: {release_title} and the new era",
        "description": "A rare premium cover story reserved for major current demand, not legacy alone.",
        "requirements": {"recent_release": True, "min_weekly_streams": 180000, "min_fame": 50},
        "core_gate": "can_get_premium_global_media", "energy_cost": 20, "duration_weeks": 3,
        "outlet_cooldown_weeks": 32, "format_cooldown_weeks": 12,
        "impact": {"hype": 12, "reputation": 9, "fame": 5, "stream_pct": 0.24, "market_pop": 1.2},
    },
]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _strip(doc: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in (doc or {}).items() if k != "_id"}


def _stable_float(*parts: Any, low: float = 0.0, high: float = 1.0) -> float:
    raw = "|".join(str(p) for p in parts)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    n = int(digest[:10], 16) / float(16 ** 10 - 1)
    return low + (high - low) * n


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value or 0))
    except Exception:
        return default


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value or 0)
    except Exception:
        return default


def _market_map(value: Any) -> Dict[str, float]:
    try:
        return market_engine.clean_market_map(value or {})
    except Exception:
        out: Dict[str, float] = {}
        if isinstance(value, dict):
            for k, v in value.items():
                out[str(k)] = _safe_float(v)
        return out


def _top_market_from_release_or_artist(release: Dict[str, Any], artist: Dict[str, Any]) -> str:
    for item in release.get("top_markets") or []:
        if isinstance(item, dict) and item.get("market"):
            return str(item.get("market"))
    weekly = release.get("market_weekly_streams") or release.get("region_breakdown") or {}
    if isinstance(weekly, dict) and weekly:
        pairs = sorted(((str(k), _safe_float(v)) for k, v in weekly.items()), key=lambda x: -x[1])
        if pairs and pairs[0][1] > 0:
            return pairs[0][0]
    return str(artist.get("primary_market") or artist.get("home_market") or "USA")



def _press_state_from_artist(artist: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "press_agent_version": artist.get("press_agent_version") or PRESS_AGENT_VERSION,
        "press_fatigue": max(0.0, min(100.0, _safe_float(artist.get("press_fatigue")))),
        "press_fatigue_last_processed_week": _safe_int(artist.get("press_fatigue_last_processed_week")),
        "outlet_relationships": dict(artist.get("press_outlet_relationships") or {}),
        "press_history_count": _safe_int(artist.get("press_history_count")),
    }


def _relationship_for_outlet(artist: Dict[str, Any], outlet_id: str) -> Dict[str, Any]:
    relationships = dict(artist.get("press_outlet_relationships") or {})
    row = dict(relationships.get(str(outlet_id)) or {})
    score = max(-40.0, min(100.0, _safe_float(row.get("score"))))
    return {
        "score": score,
        "state": press_agent.relationship_state(score),
        "last_interaction_week": _safe_int(row.get("last_interaction_week")),
        "last_completed_week": _safe_int(row.get("last_completed_week")),
        "cooldown_until": _safe_int(row.get("cooldown_until")),
        "accepted_count": _safe_int(row.get("accepted_count")),
        "declined_count": _safe_int(row.get("declined_count")),
        "completed_count": _safe_int(row.get("completed_count")),
    }


async def _ensure_press_state(db, artist_id: str, artist: Dict[str, Any], week: int) -> Dict[str, Any]:
    """Migrate old saves and decay fatigue exactly once per playable week."""
    state = _press_state_from_artist(artist)
    last = int(state.get("press_fatigue_last_processed_week") or 0)
    current = max(1, int(week))
    fatigue = float(state.get("press_fatigue") or 0.0)
    if last <= 0:
        decayed = fatigue
    else:
        elapsed = max(0, current - last)
        decayed = max(0.0, fatigue - elapsed * PRESS_FATIGUE_DECAY_PER_WEEK)
    update = {
        "press_agent_version": PRESS_AGENT_VERSION,
        "press_fatigue": round(decayed, 2),
        "press_fatigue_last_processed_week": current,
        "press_history_count": int(state.get("press_history_count") or 0),
    }
    if not isinstance(artist.get("press_outlet_relationships"), dict):
        update["press_outlet_relationships"] = {}
    await db.artists.update_one({"id": artist_id}, {"$set": update})
    artist.update(update)
    if "press_outlet_relationships" in update:
        artist["press_outlet_relationships"] = {}
    return _press_state_from_artist(artist)


async def _recent_press_rows(db, artist_id: str, week: int, *, lookback_weeks: int = 16) -> List[Dict[str, Any]]:
    return await db.press_opportunities.find(
        {
            "artist_id": artist_id,
            "created_week": {"$gte": max(1, int(week) - int(lookback_weeks) + 1)},
        },
        {"_id": 0},
    ).sort("created_week", -1).limit(PRESS_HISTORY_LIMIT).to_list(PRESS_HISTORY_LIMIT)


async def _update_outlet_relationship(
    db,
    artist_id: str,
    *,
    outlet_id: str,
    week: int,
    score_delta: float,
    cooldown_until: Optional[int] = None,
    accepted_delta: int = 0,
    declined_delta: int = 0,
    completed_delta: int = 0,
) -> Dict[str, Any]:
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    current = _relationship_for_outlet(artist, outlet_id)
    score = max(-40.0, min(100.0, float(current.get("score") or 0.0) + float(score_delta or 0.0)))
    row = {
        **current,
        "score": round(score, 2),
        "state": press_agent.relationship_state(score),
        "last_interaction_week": int(week),
        "cooldown_until": max(int(current.get("cooldown_until") or 0), int(cooldown_until or 0)),
        "accepted_count": int(current.get("accepted_count") or 0) + int(accepted_delta),
        "declined_count": int(current.get("declined_count") or 0) + int(declined_delta),
        "completed_count": int(current.get("completed_count") or 0) + int(completed_delta),
    }
    if completed_delta:
        row["last_completed_week"] = int(week)
    await db.artists.update_one(
        {"id": artist_id},
        {"$set": {
            f"press_outlet_relationships.{outlet_id}": row,
            "press_agent_version": PRESS_AGENT_VERSION,
        }},
    )
    return row


def _press_fatigue_gain(tier: int, media_kind: str) -> float:
    base = {1: 6.0, 2: 9.0, 3: 13.0, 4: 18.0, 5: 24.0}.get(max(1, min(5, int(tier or 1))), 8.0)
    if media_kind in {"tv", "cover_feature", "global_profile"}:
        base += 4.0
    return base



def _recent_release_context_for_core(release: Optional[Dict[str, Any]], releases: Optional[List[Dict[str, Any]]], week: int) -> Dict[str, Any]:
    """Build the read-only context passed to Core Reality.

    Release recency alone is intentionally not enough to unlock press. The Core
    also sees real weekly streams, playlist impact, marketing, gigs or market
    demand before granting opportunities.
    """
    release = release or {}
    releases = releases or ([] if not release else [release])
    recent = []
    for rel in releases[:6]:
        if not isinstance(rel, dict):
            continue
        age = max(0, int(week) - _safe_int(rel.get("release_week"), int(week)))
        if age <= 10:
            recent.append(rel)
    weekly_streams = _safe_int(release.get("weekly_streams") or release.get("streams_this_week"))
    playlist_reach = _safe_int(release.get("playlist_impact_streams"))
    active_playlist_count = _safe_int(release.get("active_playlist_count"))
    active_playlists = []
    if playlist_reach > 0 or active_playlist_count > 0:
        active_playlists.append({
            "name": "active_playlist_placement",
            "effective_reach": max(playlist_reach * 2, active_playlist_count * 900),
        })
    # Release campaigns may create discovery, but cumulative spend must never
    # behave as a permanent press unlock. Press sees only this week's paid reach
    # plus the real traction already present in streams/playlists/charts.
    marketing_reach = _safe_float(
        release.get("marketing_paid_reach_week") or release.get("marketing_reach")
    )
    return {
        "current_week": int(week),
        "current_release": release or None,
        "recent_releases": recent,
        "has_recent_release": bool(recent),
        "weekly_streams": weekly_streams,
        "active_playlists": active_playlists,
        "marketing_spend": 0.0,
        "marketing_reach": marketing_reach,
        "press_active_count": 0,
    }


def _reality_profile_for_press(
    artist: Dict[str, Any],
    release: Optional[Dict[str, Any]],
    releases: Optional[List[Dict[str, Any]]],
    week: int,
) -> Dict[str, Any]:
    context = _recent_release_context_for_core(release, releases, week)
    return core_reality_engine.get_artist_reality_profile(artist or {}, context=context, release=release)


def _press_limits(profile: Dict[str, Any]) -> Dict[str, int]:
    stage = str(profile.get("stage") or "unknown")
    return press_agent.stage_limits(stage)


def _gate_key_for_catalog_item(item: Dict[str, Any]) -> str:
    if item.get("core_gate"):
        return str(item.get("core_gate"))
    tier = int(item.get("tier") or 1)
    kind = str(item.get("kind") or "").lower()
    item_id = str(item.get("id") or "").lower()
    if tier <= 1:
        return "can_get_obscure_blog"
    if tier == 2:
        return "can_get_niche_podcast"
    if "radio" in kind and tier <= 3:
        return "can_get_regional_radio"
    if tier == 3:
        return "can_get_regional_radio"
    if tier == 4 or "tv" in kind or "national" in item_id:
        return "can_get_national_media"
    return "can_get_premium_global_media"


def _core_allows_catalog_item(profile: Dict[str, Any], item: Dict[str, Any]) -> bool:
    gates = profile.get("eligibility_gates") or {}
    return bool(gates.get(_gate_key_for_catalog_item(item)))


def _adjust_press_impact_for_reality(item: Dict[str, Any], profile: Dict[str, Any]) -> Dict[str, Any]:
    """Return stage-capped impact for a media opportunity.

    Press should create small awareness spikes early, not permanent fame or hype
    100. Bigger numbers remain possible only once the Core says the artist has
    real public demand.
    """
    base = dict(item.get("impact") or {})
    stage_index = int(profile.get("stage_index") or 0)
    tier = int(item.get("tier") or 1)
    hype_cap = int((profile.get("hype_rules") or {}).get("stage_cap") or 15)
    current_hype = _safe_float((profile.get("hype_rules") or {}).get("current_clamped"))
    remaining_hype_room = max(0, hype_cap - current_hype)

    stage_hype_max = [1, 2, 4, 6, 8, 10, 12][min(stage_index, 6)]
    stage_stream_cap = [0.006, 0.018, 0.045, 0.075, 0.115, 0.16, 0.20][min(stage_index, 6)]
    stage_market_cap = [0.04, 0.12, 0.25, 0.45, 0.70, 0.95, 1.10][min(stage_index, 6)]

    hype_gain = min(_safe_int(base.get("hype")), stage_hype_max, int(remaining_hype_room))
    reputation_gain = min(_safe_int(base.get("reputation")), 1 if stage_index == 0 else 2 + stage_index)
    # Early tiny blogs should not grant structural fame. Fame starts once there
    # is at least Emerging/Rising demand or a tier-3+ outlet.
    fame_gain = _safe_int(base.get("fame"))
    if stage_index < 2 or tier <= 2:
        fame_gain = 0
    else:
        fame_gain = min(fame_gain, max(1, stage_index - 1))

    stream_pct = min(_safe_float(base.get("stream_pct")), stage_stream_cap)
    market_pop = min(_safe_float(base.get("market_pop")), stage_market_cap)
    return {
        "hype": int(max(0, hype_gain)),
        "reputation": int(max(0, reputation_gain)),
        "fame": int(max(0, fame_gain)),
        "stream_pct": round(max(0.0, stream_pct), 4),
        "market_pop": round(max(0.0, market_pop), 3),
        "core_stage": profile.get("stage") or "unknown",
        "core_hype_cap": hype_cap,
    }


async def _latest_release_context(db, artist_id: str) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]]]:
    releases = await db.releases.find(
        {"artist_id": artist_id, "status": "released"}, {"_id": 0}
    ).sort("release_week", -1).limit(50).to_list(50)
    if not releases:
        return None, []
    # Prefer a release with current streams/playlist signal, then recency.
    releases.sort(key=lambda r: (
        _safe_int(r.get("weekly_streams")),
        _safe_int(r.get("playlist_impact_streams")),
        _safe_int(r.get("release_week")),
    ), reverse=True)
    return releases[0], releases


def _career_momentum_score(artist: Dict[str, Any], release: Optional[Dict[str, Any]], week: int) -> float:
    listeners = _safe_int(artist.get("monthly_listeners") or artist.get("current_monthly_listeners"))
    fame = _safe_float(artist.get("fame"))
    hype = _safe_float(artist.get("hype"))
    streams = _safe_int((release or {}).get("weekly_streams")) if release else 0
    playlist = _safe_int((release or {}).get("playlist_impact_streams")) if release else 0
    age = max(0, int(week) - _safe_int((release or {}).get("release_week"), int(week))) if release else 99
    recency = max(0.0, 1.0 - age / 10.0)
    return (
        min(35.0, listeners / 15000.0)
        + min(30.0, streams / 3500.0)
        + min(14.0, playlist / 2500.0)
        + min(12.0, fame / 5.0)
        + min(9.0, hype / 8.0)
        + recency * 8.0
    )


def _opportunity_reason(artist: Dict[str, Any], release: Dict[str, Any], kind: str) -> str:
    if _safe_int(release.get("playlist_impact_streams")) > 0:
        return "playlist_momentum"
    if _safe_int(release.get("weekly_streams")) >= 25000:
        return "streaming_momentum"
    if _safe_float(artist.get("hype")) >= 20:
        return "public_buzz"
    return "recent_release"


def _eligible_catalog_items(
    artist: Dict[str, Any],
    release: Optional[Dict[str, Any]],
    week: int,
    *,
    releases: Optional[List[Dict[str, Any]]] = None,
    reality_profile: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Return media catalog items allowed by static reqs AND Core gates."""
    if not release:
        return []
    profile = reality_profile or _reality_profile_for_press(artist, release, releases, week)
    age = max(0, int(week) - _safe_int(release.get("release_week"), int(week)))
    weekly = _safe_int(release.get("weekly_streams"))
    fame = _safe_float(artist.get("fame"))
    out: List[Dict[str, Any]] = []
    for item in MEDIA_CATALOG:
        req = item.get("requirements") or {}
        if req.get("recent_release") and age > 10:
            continue
        if weekly < _safe_int(req.get("min_weekly_streams")):
            continue
        if fame < _safe_float(req.get("min_fame")):
            continue
        if not _core_allows_catalog_item(profile, item):
            continue
        out.append(item)
    return out

def _build_opportunity_doc(
    *,
    artist_id: str,
    artist: Dict[str, Any],
    state: Dict[str, Any],
    release: Dict[str, Any],
    catalog_item: Dict[str, Any],
    week: int,
    salt: str,
    reality_profile: Optional[Dict[str, Any]] = None,
    agent_decision: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    market = _top_market_from_release_or_artist(release, artist)
    release_title = release.get("title") or "your latest release"
    title = catalog_item.get("headline_template", "Press opportunity for {release_title}").format(
        release_title=release_title
    )
    reality_profile = reality_profile or _reality_profile_for_press(artist, release, [release], week)
    agent_decision = dict(agent_decision or {})
    payload = dict(agent_decision.get("payload") or {})
    impact = _adjust_press_impact_for_reality(catalog_item, reality_profile)
    relationship_score = _safe_float(payload.get("relationship_score"))
    fatigue = _safe_float(payload.get("fatigue"), _safe_float(artist.get("press_fatigue")))
    multiplier = press_agent.impact_multiplier(
        fatigue=fatigue,
        relationship_score=relationship_score,
        tier=int(catalog_item.get("tier") or 1),
        stage=str(reality_profile.get("stage") or "unknown"),
    )
    # Quality/reputation gives a small range. Still capped and never explosive.
    q = _safe_float(release.get("avg_quality") or release.get("quality"), 50)
    quality_mod = max(0.78, min(1.12, 0.84 + q / 210.0))
    stream_pct = round(
        min(
            _safe_float(impact.get("stream_pct")),
            max(0.0, _safe_float(impact.get("stream_pct")) * quality_mod * multiplier),
        ),
        4,
    )
    impact["stream_pct"] = stream_pct
    impact["hype"] = int(round(_safe_float(impact.get("hype")) * multiplier))
    impact["reputation"] = int(round(_safe_float(impact.get("reputation")) * multiplier))
    impact["fame"] = int(round(_safe_float(impact.get("fame")) * multiplier))
    impact["market_pop"] = round(_safe_float(impact.get("market_pop")) * multiplier, 3)
    energy_cost = int(catalog_item.get("energy_cost") or 0)
    expiry_window = max(2, int(payload.get("expiry_window_weeks") or 3))
    expires = int(week) + expiry_window
    tier = int(catalog_item.get("tier") or 1)
    reach_level = str(payload.get("reach_level") or ("Low" if tier <= 1 else "Niche"))
    risk_level = str(payload.get("risk_level") or "Low")
    return {
        "id": str(uuid.uuid4()),
        "artist_id": artist_id,
        "status": PRESS_STATUS_PENDING,
        "outlet_id": catalog_item["id"],
        "outlet_name": catalog_item["outlet"],
        "media_kind": catalog_item["kind"],
        "type_label": catalog_item["type_label"],
        "tier": tier,
        "tier_label": payload.get("tier_label") or press_agent.TIER_LABELS.get(tier),
        "reach_level": reach_level,
        "risk_level": risk_level,
        "market": market,
        "market_scope": catalog_item.get("market_scope") or "local",
        "title": title,
        "description": catalog_item.get("description") or "A media opportunity is available.",
        "reason": _opportunity_reason(artist, release, catalog_item.get("kind") or "press"),
        "eligibility_reasons": list(agent_decision.get("reasons") or []),
        "eligibility_score": agent_decision.get("score"),
        "eligibility_blockers": list(payload.get("blockers") or []),
        "related_release_id": release.get("id"),
        "related_release_title": release_title,
        "release_week": _safe_int(release.get("release_week"), int(week)),
        "weekly_streams_at_offer": _safe_int(release.get("weekly_streams")),
        "energy_cost": energy_cost,
        "duration_weeks": int(payload.get("schedule_delay_weeks") or catalog_item.get("duration_weeks") or 1),
        "outlet_cooldown_weeks": int(payload.get("outlet_cooldown_weeks") or catalog_item.get("outlet_cooldown_weeks") or 3),
        "format_cooldown_weeks": int(payload.get("format_cooldown_weeks") or catalog_item.get("format_cooldown_weeks") or 2),
        "reaction_scale": payload.get("reaction_scale") or press_agent.reaction_scale_for_tier(tier, str(reality_profile.get("stage") or "unknown")),
        "impact_multiplier": multiplier,
        "impact": {
            "hype": int(impact.get("hype") or 0),
            "reputation": int(impact.get("reputation") or 0),
            "fame": int(impact.get("fame") or 0),
            "stream_pct": stream_pct,
            "market_pop": round(_safe_float(impact.get("market_pop")), 3),
        },
        "possible_effects": [
            "temporary audience reach",
            "market-specific awareness",
            "reputation growth",
        ] + (["public Space reaction"] if tier >= 3 else []),
        "estimated_impact": _impact_label(tier, stream_pct),
        "requirements_summary": _requirements_summary(catalog_item),
        "invited_week": int(week),
        "created_week": int(week),
        "scheduled_week": None,
        "completed_week": None,
        "expires_week": expires,
        "cooldown_until": None,
        "created_at": now_iso(),
        "press_agent_version": PRESS_AGENT_VERSION,
        "calendar_model": press_agent.PRESS_CALENDAR_MODEL,
        "relationship_snapshot": {
            "score": relationship_score,
            "state": payload.get("relationship_state") or press_agent.relationship_state(relationship_score),
        },
        "fatigue_snapshot": {
            "value": round(fatigue, 2),
            "band": payload.get("fatigue_band") or press_agent.fatigue_band(fatigue),
        },
        "agent_decision": agent_decision,
        "metadata": {
            "source_system": "press_media_v2_7",
            "salt": salt,
            "artist_snapshot": {
                "fame": _safe_float(artist.get("fame")),
                "hype": _safe_float(artist.get("hype")),
                "listeners": _safe_int(artist.get("monthly_listeners") or artist.get("current_monthly_listeners")),
                "core_stage": reality_profile.get("stage"),
                "core_stage_score": reality_profile.get("stage_score"),
                "core_hype_cap": (reality_profile.get("hype_rules") or {}).get("stage_cap"),
                "core_gate": _gate_key_for_catalog_item(catalog_item),
            },
        },
    }



def _impact_label(tier: int, stream_pct: float) -> str:
    if tier >= 5:
        return "Major boost: reputation, hype and a strong controlled stream lift."
    if tier >= 4:
        return "Strong boost: public awareness, hype and market lift."
    if tier >= 3:
        return "Medium boost: regional awareness and modest stream lift."
    if stream_pct >= 0.04:
        return "Small but useful boost for an early rollout."
    return "Light awareness boost."


def _requirements_summary(item: Dict[str, Any]) -> List[str]:
    req = item.get("requirements") or {}
    out = []
    if req.get("recent_release"):
        out.append("Recent released music")
    if _safe_int(req.get("min_weekly_streams")) > 0:
        out.append(f"{_safe_int(req.get('min_weekly_streams')):,} weekly streams")
    if _safe_float(req.get("min_fame")) > 0:
        out.append(f"Fame {_safe_int(req.get('min_fame'))}+")
    return out or ["Available to early artists"]


async def _create_message_for_opportunity(db, opp: Dict[str, Any]) -> None:
    existing = await db.career_messages.find_one(
        {"artist_id": opp["artist_id"], "metadata.press_opportunity_id": opp["id"]},
        {"_id": 0, "id": 1},
    )
    if existing:
        return
    body = (
        f"{opp['outlet_name']} wants to run a {opp['type_label']} around "
        f"'{opp.get('related_release_title')}'. Market focus: {opp.get('market')}. "
        f"Reach: {opp.get('reach_level')}. Risk: {opp.get('risk_level')}. "
        f"Energy cost: {opp.get('energy_cost')}. Respond by Week {opp.get('expires_week')}. "
        f"Estimated impact: {opp.get('estimated_impact')}"
    )
    await career_messages.create_career_message(
        db,
        artist_id=opp["artist_id"],
        message_type=MT.PRESS_REQUEST,
        sender_type=MT.SENDER_INDUSTRY,
        sender_name=opp["outlet_name"],
        body=body[:700],
        created_week=int(opp.get("created_week") or 1),
        read=False,
        priority=MT.PRIORITY_HIGH if int(opp.get("tier") or 1) >= 4 else MT.PRIORITY_NORMAL,
        expires_week=int(opp.get("expires_week") or (opp.get("created_week", 1) + 3)),
        metadata={
            "allow_future_system_message": True,
            "source_system": "press_media_v2_7",
            "press_opportunity_id": opp["id"],
            "status": PRESS_STATUS_PENDING,
            "detail_mode": MT.DETAIL_PROPOSAL,
            "contract_summary": {
                "outlet": opp.get("outlet_name"),
                "type": opp.get("type_label"),
                "tier": opp.get("tier"),
                "market": opp.get("market"),
                "energy_cost": opp.get("energy_cost"),
                "estimated_impact": opp.get("estimated_impact"),
                "invited_week": opp.get("invited_week") or opp.get("created_week"),
                "expires_week": opp.get("expires_week"),
                "reach_level": opp.get("reach_level"),
                "risk_level": opp.get("risk_level"),
                "press_agent_version": PRESS_AGENT_VERSION,
            },
        },
        action_type="press_request",
        action_payload={"opportunity_id": opp["id"]},
    )


async def generate_weekly_opportunities(
    db,
    artist_id: str,
    *,
    week: int,
    artist: Optional[Dict[str, Any]] = None,
    state: Optional[Dict[str, Any]] = None,
    billbowl_summary: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generate bounded, causal and calendar-aware press invitations.

    The function is idempotent per artist/week/outlet/release. Core Reality
    gates the career stage; PressMediaAgent applies outlet cooldowns, format
    cooldowns, fatigue and relationship context.
    """
    artist = artist or await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    state = state or await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
    press_state = await _ensure_press_state(db, artist_id, artist, int(week))
    release, releases = await _latest_release_context(db, artist_id)
    if not release:
        return {"created": 0, "reason": "no_released_music", "press_agent_version": PRESS_AGENT_VERSION}

    reality_profile = _reality_profile_for_press(artist, release, releases, int(week))
    press_limits = _press_limits(reality_profile)
    max_pending = min(MAX_PENDING_OPPORTUNITIES, int(press_limits.get("pending") or 0))
    max_new_this_week = min(MAX_NEW_OPPORTUNITIES_PER_WEEK, int(press_limits.get("new_per_week") or 0))
    if max_pending <= 0 or max_new_this_week <= 0:
        return {
            "created": 0,
            "reason": "core_stage_blocks_press",
            "core_stage": reality_profile.get("stage"),
            "press_agent_version": PRESS_AGENT_VERSION,
        }

    active_statuses = [PRESS_STATUS_PENDING, PRESS_STATUS_ACCEPTED, PRESS_STATUS_SCHEDULED]
    pending_count = await db.press_opportunities.count_documents({
        "artist_id": artist_id,
        "status": {"$in": active_statuses},
    })
    if pending_count >= max_pending:
        return {
            "created": 0,
            "reason": "pending_cap",
            "core_stage": reality_profile.get("stage"),
            "max_pending": max_pending,
            "press_agent_version": PRESS_AGENT_VERSION,
        }

    # Idempotency must hold even when the weekly generator is called more than
    # once by QA, retries or a resumed advance-week. Count the whole week, not
    # only a specific outlet/release pair.
    created_this_week = await db.press_opportunities.count_documents({
        "artist_id": artist_id,
        "created_week": int(week),
    })
    if created_this_week >= max_new_this_week:
        return {
            "created": 0,
            "reason": "weekly_invitation_cap",
            "core_stage": reality_profile.get("stage"),
            "max_new_per_week": max_new_this_week,
            "press_agent_version": PRESS_AGENT_VERSION,
        }

    recent_rows = await _recent_press_rows(db, artist_id, int(week), lookback_weeks=20)
    cooldown = int(press_limits.get("cooldown_weeks") or 1)
    recent_offer_count = sum(
        1 for row in recent_rows
        if _safe_int(row.get("created_week") or row.get("invited_week")) >= max(1, int(week) - cooldown + 1)
    )
    if recent_offer_count > 0 and int(reality_profile.get("stage_index") or 0) <= 1:
        return {
            "created": 0,
            "reason": "press_cooldown",
            "core_stage": reality_profile.get("stage"),
            "cooldown_weeks": cooldown,
            "press_agent_version": PRESS_AGENT_VERSION,
        }

    momentum = _career_momentum_score(artist, release, int(week))
    has_chart_highlight = bool((billbowl_summary or {}).get("player_highlights"))
    if has_chart_highlight:
        momentum += 12
    if momentum < 5 and _safe_int(release.get("weekly_streams")) <= 0:
        return {"created": 0, "reason": "low_momentum", "press_agent_version": PRESS_AGENT_VERSION}

    eligible = _eligible_catalog_items(
        artist,
        release,
        int(week),
        releases=releases,
        reality_profile=reality_profile,
    )
    if not eligible:
        return {
            "created": 0,
            "reason": "no_eligible_media",
            "core_stage": reality_profile.get("stage"),
            "press_agent_version": PRESS_AGENT_VERSION,
        }

    # Momentum can narrow what is timely even when the Core stage permits more.
    momentum_tier = 1
    if momentum >= 18:
        momentum_tier = 2
    if momentum >= 32:
        momentum_tier = 3
    if momentum >= 55:
        momentum_tier = 4
    if momentum >= 85:
        momentum_tier = 5
    max_tier = min(int(press_limits.get("max_tier") or 1), momentum_tier)
    eligible = [item for item in eligible if int(item.get("tier") or 1) <= max_tier]

    evaluated: List[Tuple[float, float, Dict[str, Any], Dict[str, Any]]] = []
    suppressed: List[Dict[str, Any]] = []
    for item in eligible:
        relationship = _relationship_for_outlet(artist, str(item.get("id")))
        decision = press_agent.evaluate_opportunity(
            artist_id=artist_id,
            week=int(week),
            artist=artist,
            release=release,
            catalog_item=item,
            core_profile=reality_profile,
            recent_press=recent_rows,
            relationship=relationship,
            press_fatigue=float(press_state.get("press_fatigue") or 0.0),
            has_chart_highlight=has_chart_highlight,
        )
        if not decision.get("allowed"):
            suppressed.append({
                "outlet_id": item.get("id"),
                "blockers": (decision.get("payload") or {}).get("blockers") or [],
            })
            continue
        score = _safe_float(decision.get("score"))
        tie = _stable_float(artist_id, week, item.get("id"), release.get("id"))
        evaluated.append((score, tie, item, decision))

    evaluated.sort(key=lambda row: (row[0], row[1]), reverse=True)
    created = 0
    created_docs: List[Dict[str, Any]] = []
    remaining_slots = max(0, min(max_new_this_week - created_this_week, max_pending - pending_count))
    for score, _, item, decision in evaluated:
        if created >= remaining_slots:
            break
        salt = f"press:{artist_id}:{week}:{release.get('id')}:{item['id']}"
        existing = await db.press_opportunities.find_one(
            {
                "artist_id": artist_id,
                "outlet_id": item["id"],
                "related_release_id": release.get("id"),
                "created_week": int(week),
            },
            {"_id": 0, "id": 1},
        )
        if existing:
            continue

        # Deterministic scarcity gate. High score/chart signal raises chance,
        # but no stage receives guaranteed weekly press.
        gate = _stable_float(salt, low=0.0, high=1.0)
        stage_index = int(reality_profile.get("stage_index") or 0)
        threshold = [0.20, 0.28, 0.40, 0.54, 0.66, 0.76, 0.82][min(stage_index, 6)]
        threshold += min(0.12, score / 500.0)
        if int(item.get("tier") or 1) >= 4:
            threshold -= 0.06
        if has_chart_highlight:
            threshold += 0.10
        threshold = max(0.08, min(0.90, threshold))
        if gate > threshold:
            continue

        doc = _build_opportunity_doc(
            artist_id=artist_id,
            artist=artist,
            state=state,
            release=release,
            catalog_item=item,
            week=int(week),
            salt=salt,
            reality_profile=reality_profile,
            agent_decision=decision,
        )
        await db.press_opportunities.insert_one(doc.copy())
        await _create_message_for_opportunity(db, doc)
        created += 1
        created_docs.append(_strip(doc))

    return {
        "created": created,
        "opportunities": created_docs,
        "core_stage": reality_profile.get("stage"),
        "max_pending": max_pending,
        "press_fatigue": press_state.get("press_fatigue"),
        "suppressed_candidates": suppressed,
        "press_agent_version": PRESS_AGENT_VERSION,
    }



async def expire_old_opportunities(db, artist_id: str, *, week: int) -> int:
    res = await db.press_opportunities.update_many(
        {
            "artist_id": artist_id,
            "status": PRESS_STATUS_PENDING,
            "expires_week": {"$lt": int(week)},
        },
        {"$set": {"status": PRESS_STATUS_EXPIRED, "expired_week": int(week), "press_agent_version": PRESS_AGENT_VERSION, "updated_at": now_iso()}},
    )
    if res.modified_count:
        async for msg in db.career_messages.find(
            {
                "artist_id": artist_id,
                "message_type": MT.PRESS_REQUEST,
                "metadata.status": PRESS_STATUS_PENDING,
                "expires_week": {"$lt": int(week)},
            },
            {"_id": 0},
        ):
            md = dict(msg.get("metadata") or {})
            md["status"] = PRESS_STATUS_EXPIRED
            await db.career_messages.update_one({"id": msg["id"]}, {"$set": {"metadata": md}})
    return int(res.modified_count or 0)


async def list_press(db, artist_id: str, *, include_debug: bool = False) -> Dict[str, Any]:
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    week = int(state.get("week") or 1)
    press_state = await _ensure_press_state(db, artist_id, artist, week)
    await expire_old_opportunities(db, artist_id, week=week)
    docs = await db.press_opportunities.find({"artist_id": artist_id}, {"_id": 0}).sort(
        [("created_week", -1), ("created_at", -1)]
    ).limit(PRESS_HISTORY_LIMIT).to_list(PRESS_HISTORY_LIMIT)
    available = [d for d in docs if d.get("status") == PRESS_STATUS_PENDING]
    scheduled = [d for d in docs if d.get("status") in {PRESS_STATUS_ACCEPTED, PRESS_STATUS_SCHEDULED}]
    history_statuses = {
        PRESS_STATUS_COMPLETED,
        PRESS_STATUS_DECLINED,
        PRESS_STATUS_EXPIRED,
        PRESS_STATUS_CANCELLED,
    }
    history = [d for d in docs if d.get("status") in history_statuses]
    latest_release, latest_releases = await _latest_release_context(db, artist_id)
    reality_profile = (
        _reality_profile_for_press(artist, latest_release, latest_releases, week)
        if latest_release
        else core_reality_engine.get_artist_reality_profile(artist, context={"current_week": week})
    )
    relationship_rows = []
    for outlet_id, raw in dict(artist.get("press_outlet_relationships") or {}).items():
        row = _relationship_for_outlet(artist, outlet_id)
        relationship_rows.append({
            "outlet_id": outlet_id,
            "outlet_name": next((i.get("outlet") for i in MEDIA_CATALOG if i.get("id") == outlet_id), outlet_id),
            **row,
        })
    relationship_rows.sort(key=lambda row: (_safe_float(row.get("score")), _safe_int(row.get("last_interaction_week"))), reverse=True)
    next_scheduled = min(
        (_safe_int(d.get("scheduled_week")) for d in scheduled if d.get("scheduled_week")),
        default=None,
    )
    completed = [d for d in history if d.get("status") == PRESS_STATUS_COMPLETED]
    last_completed = max((_safe_int(d.get("completed_week")) for d in completed), default=None)
    audit = press_agent.audit_press_state(opportunities=docs, current_week=week)
    return {
        "artist_id": artist_id,
        "week": week,
        "press_agent_version": PRESS_AGENT_VERSION,
        "calendar_model": press_agent.PRESS_CALENDAR_MODEL,
        "summary": {
            "available_count": len(available),
            "scheduled_count": len(scheduled),
            "completed_count": len(completed),
            "declined_count": len([d for d in history if d.get("status") == PRESS_STATUS_DECLINED]),
            "expired_count": len([d for d in history if d.get("status") == PRESS_STATUS_EXPIRED]),
            "latest_release_title": (latest_release or {}).get("title"),
            "career_stage_hint": _press_stage_hint(artist, latest_release, week),
            "core_stage": reality_profile.get("stage"),
            "hype_cap": (reality_profile.get("hype_rules") or {}).get("stage_cap"),
            "press_interest_score": (reality_profile.get("commercial_value") or {}).get("press_interest_score"),
            "press_fatigue": press_state.get("press_fatigue"),
            "press_fatigue_band": press_agent.fatigue_band(press_state.get("press_fatigue") or 0),
            "next_scheduled_week": next_scheduled,
            "last_completed_week": last_completed,
            "relationship_count": len(relationship_rows),
        },
        "available": [_view(d, state) for d in available],
        "scheduled": [_view(d, state) for d in sorted(scheduled, key=lambda x: _safe_int(x.get("scheduled_week"), 9999))],
        "history": [_view(d, state) for d in history[:60]],
        "relationships": relationship_rows[:20],
        "calendar": {
            "pending": [_view(d, state) for d in available],
            "scheduled": [_view(d, state) for d in scheduled],
            "recent_completed": [_view(d, state) for d in completed[:12]],
        },
        "audit": audit,
        "debug": {
            "total_docs": len(docs),
            "models": {
                "agent": PRESS_AGENT_VERSION,
                "calendar": press_agent.PRESS_CALENDAR_MODEL,
                "relationship": press_agent.PRESS_RELATIONSHIP_MODEL,
                "fatigue": press_agent.PRESS_FATIGUE_MODEL,
            },
        } if include_debug else None,
    }



def _press_stage_hint(artist: Dict[str, Any], release: Optional[Dict[str, Any]], week: int) -> str:
    if not release:
        return "Release music and build local reach before press starts calling."
    profile = _reality_profile_for_press(artist, release, [release], week)
    stage = str(profile.get("stage") or "unknown")
    gates = profile.get("eligibility_gates") or {}
    if not gates.get("can_get_obscure_blog"):
        return "No meaningful press yet. Build reach through gigs, marketing or local traction first."
    if stage in {"unknown", "local"}:
        return "Early press is scarce: expect tiny blogs or niche requests only when there is real local signal."
    if stage == "emerging":
        return "Niche and regional press can help build the story, but hype stays capped by career stage."
    if stage == "rising":
        return "Regional and national outlets may start calling when streaming momentum supports it."
    return "Premium media is watching your momentum."

def _view(doc: Dict[str, Any], state: Dict[str, Any]) -> Dict[str, Any]:
    d = _strip(doc)
    energy = _safe_float(state.get("energy"))
    d["can_afford_energy"] = energy >= _safe_float(d.get("energy_cost"))
    d["energy_after"] = round(max(0.0, energy - _safe_float(d.get("energy_cost"))), 2)
    d["is_premium"] = int(d.get("tier") or 1) >= 4
    d["press_agent_version"] = d.get("press_agent_version") or "legacy-press-v1"
    d["invited_week"] = _safe_int(d.get("invited_week") or d.get("created_week"), 1)
    if d.get("status") == PRESS_STATUS_ACCEPTED:
        d["status_label"] = "scheduled"
    else:
        d["status_label"] = d.get("status")
    d["calendar"] = {
        "invited_week": d.get("invited_week"),
        "scheduled_week": d.get("scheduled_week"),
        "expires_week": d.get("expires_week"),
        "completed_week": d.get("completed_week"),
        "cooldown_until": d.get("cooldown_until"),
    }
    return d



async def accept_opportunity(db, artist_id: str, opportunity_id: str) -> Dict[str, Any]:
    opp = await db.press_opportunities.find_one({"artist_id": artist_id, "id": opportunity_id}, {"_id": 0})
    if not opp:
        raise ValueError("press_opportunity_not_found")
    if opp.get("status") != PRESS_STATUS_PENDING:
        raise ValueError(f"press_opportunity_not_pending:{opp.get('status')}")
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
    week = int(state.get("week") or opp.get("created_week") or 1)
    if week > int(opp.get("expires_week") or week):
        await db.press_opportunities.update_one(
            {"id": opportunity_id},
            {"$set": {"status": PRESS_STATUS_EXPIRED, "expired_week": week, "updated_at": now_iso()}},
        )
        raise ValueError("press_opportunity_expired")
    energy_cost = _safe_float(opp.get("energy_cost"))
    if _safe_float(state.get("energy")) < energy_cost:
        raise ValueError("not_enough_energy")

    await db.game_states.update_one({"artist_id": artist_id}, {"$inc": {"energy": -energy_cost}})
    accepted_week = week
    desired_week = week + max(1, int(opp.get("duration_weeks") or 1))
    # Avoid stacking several media appearances on the same week. A large career
    # may still have multiple opportunities, but the calendar spaces them.
    occupied = set()
    async for row in db.press_opportunities.find(
        {
            "artist_id": artist_id,
            "status": {"$in": [PRESS_STATUS_ACCEPTED, PRESS_STATUS_SCHEDULED]},
            "id": {"$ne": opportunity_id},
        },
        {"_id": 0, "scheduled_week": 1},
    ):
        if row.get("scheduled_week"):
            occupied.add(_safe_int(row.get("scheduled_week")))
    scheduled_week = desired_week
    for _ in range(12):
        if scheduled_week not in occupied:
            break
        scheduled_week += 1

    outlet_cooldown = max(2, _safe_int(opp.get("outlet_cooldown_weeks"), 4))
    cooldown_until = scheduled_week + outlet_cooldown
    update = {
        "status": PRESS_STATUS_SCHEDULED,
        "accepted_week": accepted_week,
        "scheduled_week": scheduled_week,
        "cooldown_until": cooldown_until,
        "press_agent_version": PRESS_AGENT_VERSION,
        "updated_at": now_iso(),
    }
    await db.press_opportunities.update_one({"id": opportunity_id}, {"$set": update})
    await _update_outlet_relationship(
        db,
        artist_id,
        outlet_id=str(opp.get("outlet_id") or "unknown_outlet"),
        week=week,
        score_delta=3.0,
        cooldown_until=cooldown_until,
        accepted_delta=1,
    )
    await _sync_message_status(db, artist_id, opportunity_id, PRESS_STATUS_SCHEDULED)
    refreshed = await db.press_opportunities.find_one({"id": opportunity_id}, {"_id": 0}) or {**opp, **update}
    return {"ok": True, "status": PRESS_STATUS_SCHEDULED, "opportunity": _strip(refreshed)}


async def decline_opportunity(db, artist_id: str, opportunity_id: str) -> Dict[str, Any]:
    opp = await db.press_opportunities.find_one({"artist_id": artist_id, "id": opportunity_id}, {"_id": 0})
    if not opp:
        raise ValueError("press_opportunity_not_found")
    if opp.get("status") not in {PRESS_STATUS_PENDING, PRESS_STATUS_ACCEPTED, PRESS_STATUS_SCHEDULED}:
        return {"ok": True, "status": opp.get("status"), "opportunity": _strip(opp)}
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
    week = int(state.get("week") or opp.get("created_week") or 1)
    was_scheduled = opp.get("status") in {PRESS_STATUS_ACCEPTED, PRESS_STATUS_SCHEDULED}
    new_status = PRESS_STATUS_CANCELLED if was_scheduled else PRESS_STATUS_DECLINED
    cooldown_until = week + (3 if was_scheduled else 2)
    await db.press_opportunities.update_one(
        {"id": opportunity_id},
        {"$set": {
            "status": new_status,
            "declined_week": week,
            "cancelled_week": week if was_scheduled else None,
            "cooldown_until": cooldown_until,
            "updated_at": now_iso(),
            "press_agent_version": PRESS_AGENT_VERSION,
        }},
    )
    await _update_outlet_relationship(
        db,
        artist_id,
        outlet_id=str(opp.get("outlet_id") or "unknown_outlet"),
        week=week,
        score_delta=-4.0 if was_scheduled else -1.5,
        cooldown_until=cooldown_until,
        declined_delta=1,
    )
    await _sync_message_status(db, artist_id, opportunity_id, new_status)
    refreshed = await db.press_opportunities.find_one({"id": opportunity_id}, {"_id": 0}) or opp
    return {"ok": True, "status": new_status, "opportunity": _strip(refreshed)}



async def _sync_message_status(db, artist_id: str, opportunity_id: str, status: str) -> None:
    async for msg in db.career_messages.find(
        {"artist_id": artist_id, "metadata.press_opportunity_id": opportunity_id}, {"_id": 0}
    ):
        md = dict(msg.get("metadata") or {})
        md["status"] = status
        await db.career_messages.update_one(
            {"id": msg["id"]},
            {"$set": {"read": True, "metadata": md}},
        )


async def process_accepted_opportunities(db, artist_id: str, *, week: int) -> Dict[str, Any]:
    """Complete scheduled press and apply real, capped career impact."""
    await expire_old_opportunities(db, artist_id, week=week)
    due = await db.press_opportunities.find(
        {
            "artist_id": artist_id,
            "status": {"$in": [PRESS_STATUS_ACCEPTED, PRESS_STATUS_SCHEDULED]},
            "scheduled_week": {"$lte": int(week)},
        },
        {"_id": 0},
    ).to_list(20)
    completed: List[Dict[str, Any]] = []
    for opp in due:
        try:
            completed.append(await _complete_one(db, artist_id, opp, week=int(week)))
        except Exception:
            # Do not break advance-week because one press doc is malformed.
            continue
    return {"completed": len(completed), "opportunities": completed}


async def _complete_one(db, artist_id: str, opp: Dict[str, Any], *, week: int) -> Dict[str, Any]:
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    press_state = await _ensure_press_state(db, artist_id, artist, week)
    release = await db.releases.find_one({"artist_id": artist_id, "id": opp.get("related_release_id")}, {"_id": 0}) or {}
    pre_profile = _reality_profile_for_press(artist, release, [release] if release else [], week)
    catalog_item = next((row for row in MEDIA_CATALOG if row.get("id") == opp.get("outlet_id")), None)
    base_item = catalog_item or {"impact": opp.get("impact") or {}, "tier": opp.get("tier") or 1}
    impact = _adjust_press_impact_for_reality(base_item, pre_profile)
    relationship = _relationship_for_outlet(artist, str(opp.get("outlet_id") or "unknown_outlet"))
    completion_multiplier = press_agent.impact_multiplier(
        fatigue=press_state.get("press_fatigue") or 0,
        relationship_score=relationship.get("score") or 0,
        tier=int(opp.get("tier") or 1),
        stage=str(pre_profile.get("stage") or "unknown"),
    )
    impact["stream_pct"] = round(_safe_float(impact.get("stream_pct")) * completion_multiplier, 4)
    impact["market_pop"] = round(_safe_float(impact.get("market_pop")) * completion_multiplier, 3)
    impact["hype"] = int(round(_safe_float(impact.get("hype")) * completion_multiplier))
    impact["reputation"] = int(round(_safe_float(impact.get("reputation")) * completion_multiplier))
    impact["fame"] = int(round(_safe_float(impact.get("fame")) * completion_multiplier))
    base_weekly = _safe_int(release.get("weekly_streams"), 0)
    if base_weekly <= 0:
        base_weekly = max(0, _safe_int(release.get("total_streams"), 0) // 20)
    stream_pct = min(_safe_float(impact.get("stream_pct")), 0.20)
    quality_mod = max(0.72, min(1.12, 0.86 + _safe_float(release.get("avg_quality") or release.get("quality"), 50) / 240.0))
    bonus_streams = int(base_weekly * stream_pct * quality_mod)
    stage_index = int(pre_profile.get("stage_index") or 0)
    tier = int(opp.get("tier") or 1)
    stage_stream_caps = [120, 900, 4500, 18000, 65000, 180000, 500000]
    # Tiny press can add a small push only if there is already something to push.
    if tier <= 2 and base_weekly > 0:
        bonus_streams = max(min(40 * (stage_index + 1), base_weekly), bonus_streams)
    bonus_streams = min(max(0, bonus_streams), stage_stream_caps[min(stage_index, 6)], max(100, int(base_weekly * 0.55)))
    fans_gain = int(bonus_streams * (0.0015 if stage_index <= 1 else 0.0025))
    listeners_gain = int(max(fans_gain * 2, bonus_streams * (0.055 if stage_index <= 1 else 0.10)))
    market = str(opp.get("market") or artist.get("home_market") or "USA")
    market_pop_gain = _safe_float(impact.get("market_pop"))

    artist_inc = {
        "hype": int(impact.get("hype") or 0),
        "reputation": int(impact.get("reputation") or 0),
        "fame": int(impact.get("fame") or 0),
        "fans": fans_gain,
        "total_streams": bonus_streams,
        "monthly_listeners": listeners_gain,
        "current_monthly_listeners": listeners_gain,
        f"regional_popularity.{market}": market_pop_gain,
        f"regional_weekly_streams.{market}": bonus_streams,
    }
    await db.artists.update_one({"id": artist_id}, {"$inc": artist_inc})
    # Clamp public scalar fields. Hype uses the Core stage cap, not generic 100.
    fresh_artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    post_profile = core_reality_engine.get_artist_reality_profile(fresh_artist, context={"current_week": week})
    hype_cap = _safe_float((post_profile.get("hype_rules") or {}).get("stage_cap"), 100)
    clamps: Dict[str, float] = {}
    hype_val = _safe_float(fresh_artist.get("hype"))
    if hype_val > hype_cap:
        clamps["hype"] = hype_cap
    if hype_val < 0:
        clamps["hype"] = 0
    for key in ("reputation", "fame"):
        val = _safe_float(fresh_artist.get(key))
        if val > 100:
            clamps[key] = 100
        if val < 0:
            clamps[key] = 0
    if clamps:
        await db.artists.update_one({"id": artist_id}, {"$set": clamps})

    if release:
        await db.releases.update_one(
            {"id": release.get("id")},
            {"$inc": {
                "weekly_streams": bonus_streams,
                "total_streams": bonus_streams,
                "global_streams": bonus_streams,
                f"market_weekly_streams.{market}": bonus_streams,
                f"market_total_streams.{market}": bonus_streams,
            }, "$set": {
                "last_press_impact_week": int(week),
                "last_press_impact_streams": bonus_streams,
                "last_press_outlet": opp.get("outlet_name"),
            }},
        )

    fatigue_before = float(press_state.get("press_fatigue") or 0.0)
    fatigue_gain = _press_fatigue_gain(tier, str(opp.get("media_kind") or ""))
    fatigue_after = round(min(100.0, fatigue_before + fatigue_gain), 2)
    await db.artists.update_one(
        {"id": artist_id},
        {
            "$set": {
                "press_fatigue": fatigue_after,
                "press_fatigue_last_processed_week": int(week),
                "press_agent_version": PRESS_AGENT_VERSION,
            },
            "$inc": {"press_history_count": 1},
        },
    )
    relationship_after = await _update_outlet_relationship(
        db,
        artist_id,
        outlet_id=str(opp.get("outlet_id") or "unknown_outlet"),
        week=week,
        score_delta=8.0,
        cooldown_until=_safe_int(opp.get("cooldown_until"), int(week) + max(3, _safe_int(opp.get("outlet_cooldown_weeks"), 4))),
        completed_delta=1,
    )

    result = {
        "completed_week": int(week),
        "bonus_streams": int(bonus_streams),
        "fans_gain": int(fans_gain),
        "listeners_gain": int(listeners_gain),
        "market": market,
        "market_pop_gain": round(market_pop_gain, 3),
        "hype_gain": int(impact.get("hype") or 0),
        "reputation_gain": int(impact.get("reputation") or 0),
        "fame_gain": int(impact.get("fame") or 0),
        "core_stage": pre_profile.get("stage"),
        "core_hype_cap": (pre_profile.get("hype_rules") or {}).get("stage_cap"),
        "reach_level": opp.get("reach_level"),
        "risk_level": opp.get("risk_level"),
        "reaction_scale": opp.get("reaction_scale"),
        "impact_multiplier": completion_multiplier,
        "press_fatigue_before": round(fatigue_before, 2),
        "press_fatigue_gain": round(fatigue_gain, 2),
        "press_fatigue_after": fatigue_after,
        "outlet_relationship": relationship_after,
        "press_agent_version": PRESS_AGENT_VERSION,
    }
    await db.press_opportunities.update_one(
        {"id": opp["id"]},
        {"$set": {
            "status": PRESS_STATUS_COMPLETED,
            "completed_week": int(week),
            "result": result,
            "press_agent_version": PRESS_AGENT_VERSION,
            "updated_at": now_iso(),
        }},
    )
    await _sync_message_status(db, artist_id, opp["id"], PRESS_STATUS_COMPLETED)
    await _log_press_event(db, artist_id, opp, week=week, result=result)
    # Completion follow-up message, separate from the invite.
    await career_messages.create_career_message(
        db,
        artist_id=artist_id,
        message_type=MT.SYSTEM_NOTICE,
        sender_type="system",
        sender_name="Press & Media",
        body=(
            f"{opp.get('outlet_name')} published the {opp.get('type_label')} for "
            f"'{opp.get('related_release_title')}'. Estimated impact: +{bonus_streams:,} streams, "
            f"+{result['hype_gain']} hype, +{result['reputation_gain']} reputation."
        ),
        created_week=int(week),
        read=False,
        priority=MT.PRIORITY_NORMAL,
        metadata={
            "source_system": "press_media_v2_7",
            "press_opportunity_id": opp["id"],
            "status": PRESS_STATUS_COMPLETED,
            "result": result,
        },
        action_type=MT.ACTION_OPEN_STREAMIFY,
        action_payload={"release_id": opp.get("related_release_id")},
    )
    return {**_strip(opp), "result": result, "status": PRESS_STATUS_COMPLETED}


async def _log_press_event(db, artist_id: str, opp: Dict[str, Any], *, week: int, result: Dict[str, Any]) -> None:
    event_key = f"press:{opp.get('id')}:{week}"
    existing = await db.event_logs.find_one({"artist_id": artist_id, "event_key": event_key}, {"_id": 0, "id": 1})
    if existing:
        return
    year = max(1, (int(week) - 1) // 52 + 1)
    await db.event_logs.insert_one({
        "id": str(uuid.uuid4()),
        "artist_id": artist_id,
        "event_key": event_key,
        "week": int(week),
        "year": year,
        "kind": "press_completed",
        "title": opp.get("related_release_title") or opp.get("title"),
        "description": f"{opp.get('outlet_name')} published a {opp.get('type_label')}.",
        "source_system": "press_media_v2_7",
        "related_release_id": opp.get("related_release_id"),
        "market": opp.get("market"),
        "hype_impact": result.get("hype_gain", 0),
        "press_outlet": opp.get("outlet_name"),
        "press_type": opp.get("type_label"),
        "outlet_tier": int(opp.get("tier") or 1),
        "press_tier": int(opp.get("tier") or 1),
        "reach_level": opp.get("reach_level"),
        "reaction_scale": opp.get("reaction_scale"),
        "press_agent_version": PRESS_AGENT_VERSION,
        "importance": min(100, 20 + int(opp.get("tier") or 1) * 15),
        "bonus_streams": result.get("bonus_streams", 0),
        "created_at": now_iso(),
    })
