"""Press / Media Agent V1 for Sprint 2.7.

The Core Reality Engine remains authoritative for artist stage, hype, reach and
commercial demand. This agent interprets that truth for media opportunities:
outlet tier, timing, cooldown, fatigue, relationship and public reaction scale.
It is deterministic, QA-readable and persistence-free.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, Mapping, Optional

from . import npc_agent
from .agent_contract import (
    AgentAuthority,
    AgentInputContext,
    build_agent_decision,
    validate_agent_decision,
)

PRESS_AGENT_VERSION = "2.7-press-media-agent-v1+3.0D1.3-canonical-player-stage"
PRESS_CALENDAR_MODEL = "2.7-press-calendar-cooldown-v1"
PRESS_RELATIONSHIP_MODEL = "2.7-outlet-relationship-v1"
PRESS_FATIGUE_MODEL = "2.7-press-fatigue-v1"

STAGE_INDEX = {
    "unknown": 0,
    "local": 1,
    "emerging": 2,
    "rising": 3,
    "breakthrough": 4,
    "mainstream": 5,
    "superstar": 6,
    "legend": 7,
}

TIER_LABELS = {
    1: "Local / Underground",
    2: "Niche / Regional",
    3: "Regional / National",
    4: "National / Major",
    5: "Global / Premium",
}

# Stage-aware invitation budgets. Silence is preferable to fake media spam.
STAGE_LIMITS: Dict[str, Dict[str, int]] = {
    "unknown": {"pending": 1, "new_per_week": 1, "cooldown_weeks": 5, "max_tier": 1, "appearance_cap_8w": 2},
    "local": {"pending": 1, "new_per_week": 1, "cooldown_weeks": 4, "max_tier": 2, "appearance_cap_8w": 3},
    "emerging": {"pending": 2, "new_per_week": 1, "cooldown_weeks": 3, "max_tier": 3, "appearance_cap_8w": 5},
    "rising": {"pending": 2, "new_per_week": 2, "cooldown_weeks": 2, "max_tier": 4, "appearance_cap_8w": 7},
    "breakthrough": {"pending": 3, "new_per_week": 2, "cooldown_weeks": 1, "max_tier": 5, "appearance_cap_8w": 9},
    "mainstream": {"pending": 3, "new_per_week": 2, "cooldown_weeks": 1, "max_tier": 5, "appearance_cap_8w": 12},
    "superstar": {"pending": 3, "new_per_week": 2, "cooldown_weeks": 1, "max_tier": 5, "appearance_cap_8w": 16},
    "legend": {"pending": 3, "new_per_week": 2, "cooldown_weeks": 1, "max_tier": 5, "appearance_cap_8w": 16},
}


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value or 0)
    except Exception:
        return default


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value or 0))
    except Exception:
        return default


def stage_limits(stage: str) -> Dict[str, int]:
    return dict(STAGE_LIMITS.get(str(stage or "unknown").lower(), STAGE_LIMITS["unknown"]))


def relationship_state(score: float) -> str:
    score = _safe_float(score)
    if score <= -20:
        return "strained"
    if score < 8:
        return "unknown"
    if score < 25:
        return "aware"
    if score < 45:
        return "interested"
    if score < 70:
        return "supportive"
    return "trusted"


def reaction_scale_for_tier(tier: int, stage: str) -> str:
    stage_idx = STAGE_INDEX.get(str(stage or "unknown").lower(), 0)
    tier = max(1, min(5, _safe_int(tier, 1)))
    if tier <= 1:
        return "micro"
    if tier == 2:
        return "local" if stage_idx <= 1 else "niche"
    if tier == 3:
        return "niche" if stage_idx <= 2 else "regional"
    if tier == 4:
        return "national"
    return "global"


def fatigue_band(fatigue: float) -> str:
    value = max(0.0, min(100.0, _safe_float(fatigue)))
    if value < 20:
        return "fresh"
    if value < 45:
        return "active"
    if value < 70:
        return "tired"
    return "overexposed"


def impact_multiplier(*, fatigue: float, relationship_score: float, tier: int, stage: str) -> float:
    """Bounded multiplier for completed appearances.

    Relationship can modestly improve execution. Fatigue creates diminishing
    returns but never turns a completed appearance into negative stats.
    """
    fatigue = max(0.0, min(100.0, _safe_float(fatigue)))
    relationship_score = max(-40.0, min(100.0, _safe_float(relationship_score)))
    stage_idx = STAGE_INDEX.get(str(stage or "unknown").lower(), 0)
    tier = max(1, min(5, _safe_int(tier, 1)))
    fatigue_penalty = min(0.45, fatigue / 180.0)
    relationship_bonus = max(-0.08, min(0.14, relationship_score / 500.0))
    readiness_bonus = min(0.06, stage_idx * 0.01 + tier * 0.004)
    return round(max(0.48, min(1.16, 1.0 - fatigue_penalty + relationship_bonus + readiness_bonus)), 4)


def evaluate_opportunity(
    *,
    artist_id: str,
    week: int,
    artist: Mapping[str, Any],
    release: Mapping[str, Any],
    catalog_item: Mapping[str, Any],
    core_profile: Mapping[str, Any],
    recent_press: Iterable[Mapping[str, Any]] = (),
    relationship: Optional[Mapping[str, Any]] = None,
    press_fatigue: float = 0.0,
    has_chart_highlight: bool = False,
) -> Dict[str, Any]:
    """Return an explainable media eligibility/scheduling decision."""
    stage = str(core_profile.get("stage") or "unknown").lower()
    stage_idx = _safe_int(core_profile.get("stage_index"), STAGE_INDEX.get(stage, 0))
    limits = stage_limits(stage)
    tier = max(1, min(5, _safe_int(catalog_item.get("tier"), 1)))
    outlet_id = str(catalog_item.get("id") or "unknown_outlet")
    media_kind = str(catalog_item.get("kind") or "interview")
    relationship = dict(relationship or {})
    relationship_score = _safe_float(relationship.get("score"))
    relationship_status = relationship_state(relationship_score)
    cooldown_until = _safe_int(relationship.get("cooldown_until"))
    fatigue = max(0.0, min(100.0, _safe_float(press_fatigue)))

    weekly_streams = _safe_int(release.get("weekly_streams") or release.get("streams_this_week"))
    playlist_streams = _safe_int(release.get("playlist_impact_streams"))
    listeners = _safe_int(artist.get("current_monthly_listeners") or artist.get("monthly_listeners"))
    fame = _safe_float(artist.get("fame"))
    hype = _safe_float(artist.get("hype"))
    release_age = max(0, int(week) - _safe_int(release.get("release_week"), week))

    recent_press = [dict(row) for row in recent_press if isinstance(row, Mapping)]
    recent_8w = [row for row in recent_press if _safe_int(row.get("created_week")) >= max(1, int(week) - 7)]
    same_outlet_recent = [row for row in recent_8w if str(row.get("outlet_id")) == outlet_id]
    same_format_recent = [row for row in recent_8w if str(row.get("media_kind")) == media_kind]
    completed_recent = [row for row in recent_8w if str(row.get("status")) == "completed"]

    score = 10.0
    score += min(30.0, weekly_streams / 3500.0)
    score += min(12.0, playlist_streams / 2400.0)
    score += min(16.0, listeners / 12000.0)
    score += min(10.0, fame / 6.0)
    score += min(8.0, hype / 10.0)
    score += min(8.0, max(0, 10 - release_age) * 0.8)
    score += 8.0 if has_chart_highlight else 0.0
    score += max(-4.0, min(7.0, relationship_score / 12.0))
    score -= min(18.0, fatigue / 4.0)
    npc_media_modifier = npc_agent.media_score_modifier(artist)
    score += float(npc_media_modifier.get("score_delta") or 0.0)
    score = round(max(0.0, min(100.0, score)), 2)

    blockers = []
    reasons = []
    gates = dict(core_profile.get("eligibility_gates") or {})
    gate_key = str(catalog_item.get("core_gate") or "")
    if tier > limits["max_tier"]:
        blockers.append("outlet_tier_above_core_stage")
    if gate_key and not bool(gates.get(gate_key)):
        blockers.append("core_reality_gate_closed")
    if cooldown_until >= int(week):
        blockers.append("outlet_cooldown_active")
    if len(completed_recent) >= limits["appearance_cap_8w"]:
        blockers.append("rolling_press_appearance_cap")
    if fatigue >= 72 and tier <= 3:
        blockers.append("press_fatigue_too_high")
    if same_outlet_recent:
        blockers.append("same_outlet_recently_used")
    format_cooldown = max(1, _safe_int(catalog_item.get("format_cooldown_weeks"), 2))
    if any(_safe_int(row.get("created_week")) >= int(week) - format_cooldown + 1 for row in same_format_recent):
        blockers.append("format_cooldown_active")

    if weekly_streams > 0:
        reasons.append("release_has_real_weekly_consumption")
    if playlist_streams > 0:
        reasons.append("playlist_traction_supports_media_interest")
    if has_chart_highlight:
        reasons.append("billbowl_movement_created_a_real_story")
    if relationship_status in {"interested", "supportive", "trusted"}:
        reasons.append("existing_outlet_relationship")
    if release_age <= 4:
        reasons.append("active_release_campaign")
    reasons.extend(npc_media_modifier.get("reasons") or [])
    if not reasons:
        reasons.append("early_local_signal_only")

    allowed = not blockers
    schedule_delay = max(1, _safe_int(catalog_item.get("duration_weeks"), 1))
    expiry_window = 2 if tier >= 4 else 3
    outlet_cooldown = max(
        _safe_int(catalog_item.get("outlet_cooldown_weeks"), 3),
        limits["cooldown_weeks"],
    )
    risk = "Low" if tier <= 2 else "Medium" if tier <= 4 else "High"
    reach = "Low" if tier == 1 else "Niche" if tier == 2 else "Regional" if tier == 3 else "National" if tier == 4 else "Global"

    context = AgentInputContext(
        agent_name="PressMediaAgent",
        artist_id=artist_id,
        release_id=str(release.get("id") or "") or None,
        week=int(week),
        core_snapshot=core_profile,
        system_context={
            "outlet_id": outlet_id,
            "tier": tier,
            "fatigue": fatigue,
            "relationship_score": relationship_score,
            "recent_press_count": len(recent_8w),
        },
    )
    decision = build_agent_decision(
        context=context,
        decision_type="press_opportunity_eligibility",
        decision="offer_media_opportunity" if allowed else "suppress_media_opportunity",
        allowed=allowed,
        score=score,
        reasons=reasons + blockers,
        payload={
            "tier": tier,
            "tier_label": TIER_LABELS[tier],
            "reach_level": reach,
            "risk_level": risk,
            "reaction_scale": reaction_scale_for_tier(tier, stage),
            "schedule_delay_weeks": schedule_delay,
            "expiry_window_weeks": expiry_window,
            "outlet_cooldown_weeks": outlet_cooldown,
            "format_cooldown_weeks": format_cooldown,
            "relationship_state": relationship_status,
            "relationship_score": round(relationship_score, 2),
            "fatigue": round(fatigue, 2),
            "fatigue_band": fatigue_band(fatigue),
            "blockers": blockers,
            "models": {
                "agent": PRESS_AGENT_VERSION,
                "calendar": PRESS_CALENDAR_MODEL,
                "relationship": PRESS_RELATIONSHIP_MODEL,
                "fatigue": PRESS_FATIGUE_MODEL,
                "npc_media": npc_media_modifier.get("npc_media_model"),
            },
        },
        authority=AgentAuthority.CORE_DERIVED,
    )
    data = decision.as_dict()
    data["warnings"] = validate_agent_decision(decision)
    data["press_agent_version"] = PRESS_AGENT_VERSION
    return data


def audit_press_state(
    *,
    opportunities: Iterable[Mapping[str, Any]],
    current_week: int,
) -> Dict[str, Any]:
    rows = [dict(row) for row in opportunities if isinstance(row, Mapping)]
    duplicate_keys: Dict[str, int] = {}
    invalid_statuses = []
    missing_calendar = []
    orphan_release_ids = []
    scheduled_week_counts: Dict[int, int] = {}
    allowed_statuses = {"pending", "accepted", "scheduled", "completed", "declined", "expired", "cancelled"}
    for row in rows:
        key = "|".join([
            str(row.get("artist_id") or ""),
            str(row.get("outlet_id") or ""),
            str(row.get("related_release_id") or ""),
            str(row.get("created_week") or row.get("invited_week") or ""),
        ])
        duplicate_keys[key] = duplicate_keys.get(key, 0) + 1
        if str(row.get("status") or "") not in allowed_statuses:
            invalid_statuses.append(str(row.get("id") or key))
        if row.get("status") in {"pending", "accepted", "scheduled"} and not row.get("expires_week"):
            missing_calendar.append(str(row.get("id") or key))
        if row.get("related_release_id") is None:
            orphan_release_ids.append(str(row.get("id") or key))
        if row.get("status") in {"accepted", "scheduled"} and row.get("scheduled_week"):
            scheduled_week = _safe_int(row.get("scheduled_week"))
            scheduled_week_counts[scheduled_week] = scheduled_week_counts.get(scheduled_week, 0) + 1
    duplicate_keys = {k: v for k, v in duplicate_keys.items() if v > 1}
    schedule_conflicts = {week: count for week, count in scheduled_week_counts.items() if count > 1}
    return {
        "ok": not duplicate_keys and not invalid_statuses and not missing_calendar and not schedule_conflicts,
        "press_agent_version": PRESS_AGENT_VERSION,
        "current_week": int(current_week),
        "opportunity_count": len(rows),
        "duplicate_offer_keys": duplicate_keys,
        "invalid_status_ids": invalid_statuses,
        "missing_calendar_ids": missing_calendar,
        "schedule_conflicts": schedule_conflicts,
        "orphan_release_ids": orphan_release_ids,
    }
