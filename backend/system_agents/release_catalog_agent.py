"""Release / Catalog / Cover Agent V1.

Sprint 2.5 centralizes release-surface truth without moving persistence or
chart authority into an agent. The agent is pure and QA-readable:

- classifies a release as planned, current, recent, catalog or historical;
- decides which artwork owner is valid for a project/track;
- exposes surface eligibility for Streamify, Space and Billbowl;
- never mutates saves and never calls an LLM.

Core Reality Engine remains the authority for gameplay reality. This agent
only interprets persisted release/catalog facts for presentation systems.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, Mapping, Optional

from system_agents.agent_contract import (
    AgentAuthority,
    AgentInputContext,
    build_agent_decision,
    validate_agent_decision,
)

RELEASE_CATALOG_AGENT_VERSION = "2.5-release-catalog-cover-agent-v1"

PROJECT_TYPES = {"album", "ep"}
RELEASE_TYPES = {"single", "ep", "album"}
TRACK_SINGLE_FLAGS = (
    "track_is_single",
    "is_single",
    "is_promoted_single",
    "promoted_as_single",
    "extracted_single",
    "single_release_id",
    "single_id",
)


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        if value is None:
            return default
        return int(float(value))
    except Exception:
        return default


def _norm(value: Any) -> str:
    return str(value or "").strip().lower()


def normalize_release_type(value: Any) -> str:
    release_type = _norm(value)
    if release_type in RELEASE_TYPES:
        return release_type
    if release_type in {"song", "track"}:
        return "single"
    return "single"


def track_is_extracted_single(track: Optional[Mapping[str, Any]]) -> bool:
    if not isinstance(track, Mapping):
        return False
    for key in TRACK_SINGLE_FLAGS:
        value = track.get(key)
        if isinstance(value, bool) and value:
            return True
        if isinstance(value, str) and value.strip():
            return True
        if value not in (None, "", False, 0):
            return True
    return False


def classify_release(
    release: Mapping[str, Any],
    *,
    current_week: Optional[int] = None,
) -> Dict[str, Any]:
    """Classify persisted release truth for public surfaces."""
    release = dict(release or {})
    release_type = normalize_release_type(release.get("release_type"))
    status = _norm(release.get("status") or "released")
    release_week = _safe_int(release.get("release_week"), 0)
    week = _safe_int(current_week, release_week)
    age_weeks = max(0, week - release_week) if week and release_week else max(0, _safe_int(release.get("release_age_weeks"), 0))
    catalog_role = _norm(release.get("catalog_role") or "current")
    timeline_status = _norm(release.get("timeline_status") or "")
    is_chart_only = bool(release.get("chart_only") or release.get("catalog_anchor"))
    is_historical = catalog_role in {"historical", "aggregate_anchor"} or bool(release.get("is_historical_catalog_release"))
    is_planned = status in {"planned", "scheduled", "draft"} or bool(release.get("is_draft"))
    is_released = status in {"released", "active", ""} and not is_planned
    is_project = release_type in PROJECT_TYPES

    if is_chart_only:
        surface_state = "catalog_anchor"
    elif is_planned:
        surface_state = "planned"
    elif is_historical:
        surface_state = "historical"
    elif age_weeks <= 4 or timeline_status == "current":
        surface_state = "current"
    elif age_weeks <= (20 if is_project else 14) or timeline_status == "active_cycle":
        surface_state = "recent"
    else:
        surface_state = "catalog"

    new_release_window = 20 if is_project else 14
    new_release_eligible = bool(
        is_released
        and not is_historical
        and not is_chart_only
        and age_weeks <= new_release_window
    )
    streamify_catalog_eligible = bool(is_released and not is_chart_only)
    billbowl200_eligible = bool(is_project and is_released)

    return {
        "release_catalog_agent_version": RELEASE_CATALOG_AGENT_VERSION,
        "release_type": release_type,
        "is_project": is_project,
        "is_released": is_released,
        "is_planned": is_planned,
        "is_historical": is_historical,
        "is_chart_only": is_chart_only,
        "release_week": release_week,
        "age_weeks": age_weeks,
        "catalog_role": catalog_role or "current",
        "timeline_status": timeline_status or surface_state,
        "surface_state": surface_state,
        "new_release_eligible": new_release_eligible,
        "streamify_catalog_eligible": streamify_catalog_eligible,
        "billbowl200_eligible": billbowl200_eligible,
    }


def evaluate_cover_identity(
    *,
    release: Mapping[str, Any],
    track: Optional[Mapping[str, Any]] = None,
    current_week: Optional[int] = None,
) -> Dict[str, Any]:
    """Return the canonical cover owner/rule for a release or track."""
    release = dict(release or {})
    track = dict(track or {}) if isinstance(track, Mapping) else None
    classification = classify_release(release, current_week=current_week)
    release_type = classification["release_type"]

    if release_type in PROJECT_TYPES and track is not None and track_is_extracted_single(track):
        owner = "track_single"
        rule = "track_single_cover"
        reasons = ["Extracted/promoted project single may own explicit single artwork"]
    elif release_type in PROJECT_TYPES and track is not None:
        owner = "release"
        rule = "parent_project_cover"
        reasons = ["Ordinary album/EP track inherits the parent project artwork"]
    elif release_type == "single":
        owner = "release"
        rule = "single_release_cover"
        reasons = ["Standalone single artwork belongs to the release"]
    else:
        owner = "release"
        rule = "release_cover"
        reasons = ["Project artwork belongs to the release"]

    release_id = str(release.get("id") or release.get("release_id") or "")
    track_id = str((track or {}).get("song_id") or (track or {}).get("id") or "")
    identity_key = f"{owner}:{track_id if owner == 'track_single' else release_id}"
    context = AgentInputContext(
        agent_name="release_catalog_cover_agent",
        artist_id=str(release.get("artist_id") or ""),
        release_id=release_id,
        week=current_week,
        core_snapshot={},
        system_context={
            "release_type": release_type,
            "surface_state": classification.get("surface_state"),
            "cover_owner": owner,
            "cover_rule": rule,
        },
    )
    decision = build_agent_decision(
        context=context,
        decision_type="cover_identity",
        decision=rule,
        allowed=True,
        reasons=reasons,
        payload={
            "cover_owner": owner,
            "cover_rule": rule,
            "cover_identity_key": identity_key,
            "release_type": release_type,
            "surface_state": classification.get("surface_state"),
        },
        authority=AgentAuthority.SYSTEM_LOCAL,
    )
    return {
        "release_catalog_agent_version": RELEASE_CATALOG_AGENT_VERSION,
        "release_catalog_agent_decision": decision.as_dict(),
        "release_catalog_agent_warnings": validate_agent_decision(decision),
        "cover_owner": owner,
        "cover_rule": rule,
        "cover_identity_key": identity_key,
        "classification": classification,
    }


def audit_release_collection(
    releases: Iterable[Mapping[str, Any]],
    *,
    current_week: Optional[int] = None,
) -> Dict[str, Any]:
    rows = [dict(r or {}) for r in releases or []]
    by_state: Dict[str, int] = {}
    missing_release_ids = 0
    invalid_types = 0
    ordinary_track_own_cover = 0
    for release in rows:
        if not release.get("id"):
            missing_release_ids += 1
        if _norm(release.get("release_type")) not in RELEASE_TYPES:
            invalid_types += 1
        classification = classify_release(release, current_week=current_week)
        state = str(classification.get("surface_state") or "unknown")
        by_state[state] = by_state.get(state, 0) + 1
        if classification.get("is_project"):
            for track in release.get("tracks") or []:
                if not isinstance(track, Mapping) or track_is_extracted_single(track):
                    continue
                if any(track.get(k) for k in ("single_cover_b64", "single_cover_asset_id", "single_cover_image_url")):
                    ordinary_track_own_cover += 1

    return {
        "version": RELEASE_CATALOG_AGENT_VERSION,
        "release_count": len(rows),
        "by_surface_state": by_state,
        "missing_release_ids": missing_release_ids,
        "invalid_release_types": invalid_types,
        "ordinary_track_single_cover_violations": ordinary_track_own_cover,
        "ok": not (missing_release_ids or invalid_types or ordinary_track_own_cover),
    }
