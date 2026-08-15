"""Space Agent V1.5 — Core-aware public reaction decisions.

Sprint 2.4 turns Space from a template wall into a deterministic interpreter
of real world signals.  The agent does not write posts or mutate MongoDB.  It
only decides whether an event deserves public reaction, how large that reaction
should be, which account families are credible, and how long the conversation
may remain fresh.

Authority rules:
- Core Reality Engine / persisted gameplay signals remain the truth.
- Space Agent interprets those signals for one public-social decision.
- Background Artist Pool rows are not public Space personalities.
- Optional future LLM copy may polish wording after this decision, never alter
  scale, causality or eligibility.
"""
from __future__ import annotations

import hashlib
from typing import Any, Dict, Mapping, Optional, Sequence

import core_reality_engine

from system_agents.agent_contract import (
    AgentAuthority,
    AgentInputContext,
    build_agent_decision,
    validate_agent_decision,
)

# Historical regression marker: SPACE_AGENT_VERSION = "2.6A-space-agent-v1.6"
SPACE_AGENT_VERSION = "3.0D1.3-space-agent-canonical-artist-reality-v1"

REACTION_SCALES: Sequence[str] = (
    "micro",
    "local",
    "niche",
    "emerging",
    "national",
    "global",
    "cultural",
)

SCALE_POST_COUNTS: Dict[str, int] = {
    "micro": 1,
    "local": 1,
    "niche": 2,
    "emerging": 2,
    "national": 3,
    "global": 3,
    "cultural": 4,
}

SCALE_IMPORTANCE: Dict[str, int] = {
    "micro": 1,
    "local": 2,
    "niche": 3,
    "emerging": 4,
    "national": 5,
    "global": 6,
    "cultural": 7,
}

SCALE_TTL_WEEKS: Dict[str, int] = {
    "micro": 1,
    "local": 1,
    "niche": 2,
    "emerging": 2,
    "national": 3,
    "global": 4,
    "cultural": 5,
}

# Legacy author types are kept because the frontend already understands them.
# account_type is normalized later by space_social_logic.
SCALE_AUTHOR_POOLS: Dict[str, tuple[str, ...]] = {
    "micro": ("fan",),
    "local": ("fan", "critic", "pop_culture"),
    "niche": ("fan", "critic", "pop_culture", "chart_account"),
    "emerging": ("fan", "critic", "chart_account", "pop_culture", "fanbase"),
    "national": ("fan", "fanbase", "chart_account", "critic", "pop_culture", "insider"),
    "global": ("fanbase", "chart_account", "critic", "pop_culture", "insider", "fan"),
    "cultural": ("fanbase", "chart_account", "critic", "pop_culture", "insider", "fan"),
}

CHART_KINDS = {"chart_debut", "chart_number_one", "chart_climb", "chart_new_peak"}
RELEASE_KINDS = {
    "player_release_single",
    "player_release_ep",
    "player_release_album",
    "npc_release_single",
    "npc_release_ep",
    "npc_release_album",
}
PLAYLIST_KINDS = {"playlist_placement", "playlist_exit", "playlist_breakthrough"}
MARKET_KINDS = {"local_buzz", "regional_hit", "market_breakthrough", "global_breakout"}
LISTENER_KINDS = {"listener_milestone", "listener_growth", "listener_decline"}
MOMENTUM_KINDS = {"momentum_growth", "momentum_decline", "viral"}
FEAT_KINDS = {"feat_deal_confirmed", "feat_invite_accepted", "feat_release_published", "feat_recorded"}


PLAYER_REACTION_BUDGETS: Dict[str, int] = {
    "unknown": 8,
    "bedroom": 8,
    "local": 10,
    "niche": 14,
    "emerging": 20,
    "regional": 20,
    "national": 28,
    "star": 36,
    "global": 36,
    "superstar": 48,
    "legend": 48,
    "icon": 48,
}


def player_reaction_budget(stage: Any) -> int:
    """Rolling eight-week public-reaction budget for the player.

    This does not cap the world's overall activity. It only prevents a local,
    unknown player from receiving celebrity-level coverage for weak signals.
    Truly national/global/cultural events may still receive one bounded post
    when the normal budget is exhausted.
    """
    return int(PLAYER_REACTION_BUDGETS.get(_norm(stage), 10))


def player_event_selection_cap(stage: Any) -> int:
    """Maximum player events interpreted during one weekly Space pass."""
    idx = _stage_index(stage)
    if idx <= 1:
        return 2
    if idx == 2:
        return 3
    if idx == 3:
        return 4
    return 6


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        if value is None:
            return default
        return int(float(value))
    except Exception:
        return default


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(value)
    except Exception:
        return default


def _norm(value: Any) -> str:
    return str(value or "").strip().lower()


def _stage_index(stage: Any) -> int:
    s = _norm(stage)
    table = {
        "unknown": 0,
        "bedroom": 0,
        "local": 1,
        "niche": 2,
        "emerging": 3,
        "regional": 3,
        "national": 4,
        "star": 5,
        "global": 5,
        "superstar": 6,
        "legend": 7,
        "icon": 7,
    }
    return table.get(s, 1)


def _scale_from_index(index: int) -> str:
    return REACTION_SCALES[max(0, min(len(REACTION_SCALES) - 1, int(index)))]


def event_fingerprint(
    *,
    artist_id: str,
    event: Mapping[str, Any],
    target_artist_id: Optional[str] = None,
) -> str:
    """Stable fingerprint used for idempotency and social-memory cooldowns."""

    kind = _norm(event.get("kind")) or "event"
    week = _safe_int(event.get("week"), 1)
    identity = (
        event.get("related_release_id")
        or event.get("related_song_id")
        or event.get("npc_id")
        or event.get("related_article_id")
        or event.get("event_key")
        or event.get("title")
        or "world"
    )
    movement = ":".join(
        str(event.get(k) or "")
        for k in ("chart_id", "rank", "delta", "market", "playlist_id", "milestone")
    )
    raw = f"{artist_id}|{target_artist_id or artist_id}|{kind}|{week}|{identity}|{movement}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def reaction_family_for_author(author_type: str, kind: str) -> str:
    """Map an account archetype + event to a reusable reaction family."""

    if kind in CHART_KINDS or author_type == "chart_account":
        return "chart_watch"
    if kind in PLAYLIST_KINDS:
        return "playlist_impact"
    if kind in MARKET_KINDS:
        return "regional_buzz"
    if kind in LISTENER_KINDS:
        return "audience_milestone"
    if kind in MOMENTUM_KINDS:
        return "momentum_watch"
    if kind in FEAT_KINDS:
        return "collaboration_reaction"
    if author_type == "critic":
        return "critical_reaction"
    if author_type in {"fan", "fanbase"}:
        return "fan_excitement"
    if author_type == "npc_artist":
        return "announcement"
    if author_type in {"pop_culture", "insider", "system"}:
        return "media_buzz"
    if kind in RELEASE_KINDS:
        return "first_listen"
    return "world_reaction"


def _base_scale_index(
    *,
    kind: str,
    event: Mapping[str, Any],
    artist: Mapping[str, Any],
    npc: Mapping[str, Any],
    player_event: bool,
) -> int:
    """Return 0..6 before safety clamps.

    The function intentionally rewards *causal signals* rather than labels.
    A player release at zero reach is a local moment, while chart/playlist/
    market evidence may move it upward.
    """

    stage = artist.get("core_reality_stage") or artist.get("career_stage") or "local"
    stage_idx = _stage_index(stage)
    weekly = _safe_int(event.get("weekly_streams") or event.get("streams"))
    listeners = _safe_int(
        event.get("monthly_listeners")
        or artist.get("current_monthly_listeners")
        or artist.get("monthly_listeners")
    )
    fans = _safe_int(artist.get("fans"))
    hype = _safe_float(artist.get("hype"))
    rank = _safe_int(event.get("rank"), 999)
    delta = abs(_safe_int(event.get("delta")))
    playlist_reach = _safe_int(event.get("playlist_reach"))
    npc_reality = core_reality_engine.get_npc_artist_reality_profile(npc) if npc else {}
    base_tier = _norm(npc_reality.get("base_tier") or npc.get("career_tier"))
    commercial_tier = _norm((npc_reality.get("commercial_power") or {}).get("tier") or base_tier)
    tier = "superstar" if commercial_tier == "headliner" else commercial_tier

    if kind.startswith("event_performance_"):
        attendance = _safe_int(event.get("attendance"))
        capacity = max(1, _safe_int(event.get("capacity"), 1))
        fill = attendance / capacity
        event_tier = _safe_int(event.get("event_tier"), 1)
        base = 1 if event_tier <= 2 else 2 if event_tier == 3 else 3
        if kind == "event_performance_breakout" or fill >= 0.9:
            base += 2
        elif kind == "event_performance_strong" or fill >= 0.72:
            base += 1
        return min(5, max(1, base))
    if kind == "billbowl_cover_published":
        return 5 if stage_idx < 5 else 6
    if kind == "chart_number_one":
        return 5 if stage_idx < 5 else 6
    if kind in {"chart_debut", "chart_new_peak", "chart_climb"}:
        if rank <= 10:
            return 5
        if rank <= 40:
            return 4
        if rank <= 100:
            return 3
        return 2 if delta >= 15 else 1
    if kind == "global_breakout":
        return 5
    if kind == "regional_hit":
        return 3
    if kind == "market_breakthrough":
        return 2
    if kind == "local_buzz":
        return 1
    if kind in PLAYLIST_KINDS:
        if playlist_reach >= 20_000_000:
            return 5
        if playlist_reach >= 5_000_000:
            return 4
        if playlist_reach >= 1_000_000:
            return 3
        return 2
    if kind == "listener_milestone":
        milestone = _safe_int(event.get("milestone") or event.get("monthly_listeners"))
        if milestone >= 10_000_000:
            return 5
        if milestone >= 1_000_000:
            return 4
        if milestone >= 100_000:
            return 3
        if milestone >= 10_000:
            return 2
        return 1
    if kind in {"listener_growth", "momentum_growth"}:
        return 3 if listeners >= 100_000 or weekly >= 50_000 else 2
    if kind in {"listener_decline", "momentum_decline"}:
        return 2 if stage_idx >= 3 else 1
    if kind in FEAT_KINDS:
        npc_tier_bonus = 2 if tier in {"legend", "superstar"} else 1 if tier in {"established", "big"} else 0
        return min(5, max(2, stage_idx + npc_tier_bonus))
    if kind == "press_completed":
        outlet_tier = _norm(event.get("outlet_tier") or event.get("press_tier"))
        return {
            "local": 1,
            "niche": 2,
            "regional": 3,
            "national": 4,
            "global": 5,
            "premium": 5,
        }.get(outlet_tier, min(4, max(1, stage_idx)))
    if kind in {"player_hit", "viral"}:
        if weekly >= 1_000_000 or listeners >= 2_000_000:
            return 5
        if weekly >= 100_000 or listeners >= 250_000:
            return 4
        if weekly >= 10_000 or listeners >= 25_000:
            return 3
        return max(2, min(3, stage_idx))
    if kind in RELEASE_KINDS:
        if player_event:
            # A release deserves acknowledgement, but not automatic stardom.
            signal_idx = 0
            if weekly >= 100_000 or listeners >= 250_000 or fans >= 100_000:
                signal_idx = 4
            elif weekly >= 10_000 or listeners >= 25_000 or fans >= 10_000:
                signal_idx = 3
            elif weekly >= 1_000 or listeners >= 2_500 or hype >= 15:
                signal_idx = 2
            else:
                signal_idx = 1
            return min(max(signal_idx, min(stage_idx, 3)), 5)
        tier_idx = {
            "legend": 5,
            "superstar": 5,
            "established": 4,
            "big": 4,
            "mid": 2,
            "emerging": 1,
        }.get(tier, 2)
        if kind == "npc_release_album":
            tier_idx += 1
        return min(5, tier_idx)
    if kind in {"comeback", "legacy_milestone"}:
        return 5 if base_tier in {"legend", "superstar"} else 4
    if kind in {"overexposure", "flop", "player_flop"}:
        return min(4, max(1, stage_idx))
    return min(3, max(0, stage_idx))


def evaluate_world_reaction(
    *,
    artist_id: str,
    event: Mapping[str, Any],
    artist: Mapping[str, Any],
    npc: Optional[Mapping[str, Any]] = None,
    current_week: int,
    relevance_score: int = 0,
    player_event: bool,
    target_artist_id: Optional[str] = None,
    player_fanbase_allowed: bool = False,
) -> Dict[str, Any]:
    """Return the authoritative Space reaction plan for one real event."""

    npc = dict(npc or {})
    kind = _norm(event.get("kind"))
    reasons: list[str] = []
    warnings: list[str] = []

    is_background = bool(
        event.get("background_artist_id")
        or event.get("is_background_artist")
        or npc.get("is_background_artist")
        or npc.get("background_only")
        or _norm(event.get("source_system")) in {"background_artist_pool", "streamify_background_pool"}
    )
    if is_background:
        reasons.append("Background artists provide Streamify depth but do not own public Space profiles")

    event_week = _safe_int(event.get("week"), current_week)
    age_weeks = max(0, int(current_week) - event_week)
    base_index = _base_scale_index(
        kind=kind,
        event=event,
        artist=artist,
        npc=npc,
        player_event=player_event,
    )

    # Relevance score is a secondary signal. It cannot turn a zero-signal local
    # event into global buzz; it may move the plan by at most one scale.
    if relevance_score >= 92:
        base_index += 1
        reasons.append("High verified event relevance supports a broader reaction")
    elif relevance_score <= 25 and not player_event:
        base_index -= 1
        reasons.append("Low world relevance limits NPC/public attention")

    scale = _scale_from_index(base_index)
    ttl = SCALE_TTL_WEEKS[scale]
    allowed = not is_background and age_weeks <= ttl
    if age_weeks > ttl:
        reasons.append("Event is outside the social freshness window")

    if player_event and scale in {"micro", "local"}:
        reasons.append("Early player moment receives acknowledgement without false fame")
    if kind in CHART_KINDS:
        reasons.append("Chart-account reactions must use persisted Billbowl movement")
    if kind in PLAYLIST_KINDS:
        reasons.append("Playlist conversation is proportional to verified Streamify reach")
    if kind in MARKET_KINDS:
        reasons.append("Regional reaction follows measured market movement")
    if kind in RELEASE_KINDS:
        reasons.append("A release alone creates conversation, not automatic success")

    author_pool = list(SCALE_AUTHOR_POOLS[scale])
    if kind in CHART_KINDS:
        author_pool = ["chart_account", "fan", "critic", "pop_culture", "fanbase"]
    elif kind in PLAYLIST_KINDS:
        author_pool = ["fan", "chart_account", "critic", "pop_culture", "fanbase"]
    elif kind in MARKET_KINDS:
        author_pool = ["fan", "pop_culture", "chart_account", "critic"]
    elif kind in RELEASE_KINDS and not player_event and npc:
        author_pool = ["npc_artist", *author_pool]

    # Keep account types credible.
    if kind not in CHART_KINDS and not event.get("rank"):
        # Chart accounts may still discuss a large playlist/listener milestone,
        # but not a no-signal micro release.
        if scale in {"micro", "local"} and "chart_account" in author_pool:
            author_pool.remove("chart_account")
    if player_event and not player_fanbase_allowed:
        author_pool = [a for a in author_pool if a != "fanbase"]
    if not author_pool:
        author_pool = ["fan"]

    post_count = SCALE_POST_COUNTS[scale]
    if kind in RELEASE_KINDS and player_event and scale in {"micro", "local"}:
        post_count = 1
    post_count = min(post_count, len(dict.fromkeys(author_pool)))

    if post_count > 2 and scale in {"micro", "local"}:
        warnings.append("low_scale_overreaction")
    if "fanbase" in author_pool and player_event and not player_fanbase_allowed:
        warnings.append("player_fanbase_gate_bypassed")
    if kind in CHART_KINDS and not (event.get("rank") or kind == "chart_number_one"):
        warnings.append("chart_reaction_missing_rank_signal")

    fingerprint = event_fingerprint(
        artist_id=artist_id,
        event=event,
        target_artist_id=target_artist_id,
    )
    core = {
        "stage": artist.get("core_reality_stage") or artist.get("career_stage") or "local",
        "core_reality_stage": artist.get("core_reality_stage") or artist.get("career_stage") or "local",
        "core_version": artist.get("core_model_version") or "core_reality_engine",
        "hype_cap": artist.get("core_hype_cap"),
        "stage_score": artist.get("core_reality_stage_score"),
    }
    context = AgentInputContext(
        agent_name="space_agent",
        artist_id=str(artist_id),
        release_id=str(event.get("related_release_id") or "") or None,
        week=int(current_week),
        core_snapshot=core,
        system_context={
            "event_kind": kind,
            "event_week": event_week,
            "event_age_weeks": age_weeks,
            "source_system": event.get("source_system"),
            "relevance_score": relevance_score,
            "reaction_scale": scale,
            "target_artist_id": target_artist_id,
            "player_event": player_event,
        },
    )
    decision = build_agent_decision(
        context=context,
        decision_type="world_reaction_plan",
        decision="generate_public_reaction" if allowed else "suppress_public_reaction",
        allowed=allowed,
        score=round(min(100.0, max(0.0, float(relevance_score))), 2),
        reasons=reasons or ["Space reaction is bounded by verified world signals"],
        payload={
            "reaction_scale": scale,
            "post_count": post_count if allowed else 0,
            "importance_score": SCALE_IMPORTANCE[scale],
            "ttl_weeks": ttl,
            "event_age_weeks": age_weeks,
            "author_pool": author_pool,
            "event_fingerprint": fingerprint,
            "source_system": event.get("source_system"),
        },
        authority=AgentAuthority.CORE_DERIVED,
    )
    warnings = list(dict.fromkeys([*warnings, *validate_agent_decision(decision)]))
    return {
        "space_agent_version": SPACE_AGENT_VERSION,
        "space_agent_decision": decision.as_dict(),
        "space_agent_warnings": warnings,
        "reaction_scale": scale,
        "post_count": post_count if allowed else 0,
        "importance_score": SCALE_IMPORTANCE[scale],
        "ttl_weeks": ttl,
        "author_pool": author_pool,
        "event_fingerprint": fingerprint,
        "allowed": allowed,
        "source_signals": {
            "event_kind": kind,
            "event_week": event_week,
            "event_age_weeks": age_weeks,
            "source_system": event.get("source_system"),
            "rank": event.get("rank"),
            "delta": event.get("delta"),
            "market": event.get("market"),
            "playlist_id": event.get("playlist_id"),
            "playlist_reach": event.get("playlist_reach"),
            "monthly_listeners": event.get("monthly_listeners")
            or artist.get("current_monthly_listeners")
            or artist.get("monthly_listeners"),
            "weekly_streams": event.get("weekly_streams") or event.get("streams"),
        },
    }
