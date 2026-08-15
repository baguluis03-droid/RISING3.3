"""NPC catalog timeline and release-cadence policy.

Sprint 2.4D keeps the pre-game world feeling established without spending the
future content budget on hundreds of fully materialized historical projects.
NPC careers carry lightweight legacy/catalog metadata, while the opening world
only materializes the releases that are still part of a current cycle.

The existing gameplay rule remains authoritative: an NPC may never release
more than three albums in one playable year. The player is intentionally not
subject to this NPC policy.
"""
from __future__ import annotations

import hashlib
import random
from typing import Any, Dict, Iterable, List, Mapping, Sequence

CATALOG_TIMELINE_VERSION = "2.4D-npc-catalog-timeline-v2"
NPC_MAX_ALBUMS_PER_YEAR = 3
NPC_MAJOR_PROJECT_COOLDOWN_WEEKS = 8
NPC_MAJOR_PROJECT_ACTIVE_WINDOW_WEEKS = 26
OPENING_WORLD_WEEK = 1

_MAJOR_TYPES = {"album", "ep"}
_TIER_HISTORY_BASE = {
    "legend": (6, 11, 9, 22),
    "superstar": (4, 8, 6, 16),
    "established": (3, 7, 4, 12),
    "big": (2, 6, 3, 10),
    "mid": (1, 4, 1, 7),
    "emerging": (0, 2, 0, 4),
}


def _seed_int(*parts: Any) -> int:
    text = "|".join(str(p) for p in parts)
    return int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:16], 16)


def _rng(*parts: Any) -> random.Random:
    return random.Random(_seed_int(*parts))


def is_major_project(release_type: Any) -> bool:
    return str(release_type or "").strip().lower() in _MAJOR_TYPES


def playable_year_for_week(absolute_week: Any) -> int:
    """Return 0 for pre-game weeks and 1..N for playable years."""
    try:
        week = int(absolute_week)
    except Exception:
        week = 0
    if week <= 0:
        return 0
    return (week - 1) // 52 + 1


def build_legacy_history(npc: Mapping[str, Any], *, reference_year: int = 2026) -> Dict[str, Any]:
    """Build a compact career-history summary without creating old releases."""
    tier = str(npc.get("base_tier") or npc.get("career_tier") or npc.get("tier") or "mid").lower()
    debut_year = int(npc.get("debut_year") or max(2000, reference_year - 4))
    years_active = max(0, min(40, reference_year - debut_year))
    rng = _rng("legacy-history", npc.get("id"), npc.get("slug"), tier, debut_year)
    alb_low, alb_high, hit_low, hit_high = _TIER_HISTORY_BASE.get(tier, _TIER_HISTORY_BASE["mid"])

    # New artists should not magically own veteran-sized catalogs simply
    # because their tier data is noisy.
    career_factor = min(1.0, max(0.0, years_active / 12.0))
    if tier == "emerging":
        career_factor = min(career_factor, 0.55)
    historical_albums = int(round(rng.randint(alb_low, alb_high) * (0.45 + 0.55 * career_factor)))
    historical_albums = max(0, historical_albums)
    historical_eps = max(0, int(round(rng.uniform(0, max(1, historical_albums * 0.45)))))
    historical_hits = max(0, int(round(rng.randint(hit_low, hit_high) * (0.35 + 0.65 * career_factor))))

    legacy_score = float(npc.get("legacy_score") or 0)
    rating = float(npc.get("rating") or 65)
    fanbase = float(npc.get("fanbase") or npc.get("followers") or 0)
    strength = min(
        100.0,
        18.0
        + historical_albums * 4.2
        + historical_hits * 2.1
        + min(24.0, legacy_score / 35.0)
        + min(18.0, rating / 6.0)
        + min(16.0, (fanbase ** 0.5) / 900.0),
    )
    last_major_age = 10 + rng.randint(0, 110)
    if tier in {"emerging", "mid"}:
        last_major_age = rng.randint(6, 64)

    return {
        "version": CATALOG_TIMELINE_VERSION,
        "years_active": years_active,
        "career_start_year": debut_year,
        "historical_album_count": historical_albums,
        "historical_ep_count": historical_eps,
        "historical_hit_count": historical_hits,
        "catalog_strength": round(strength, 2),
        "last_major_era_age_weeks": int(last_major_age),
        "historical_catalog_materialized": False,
        "history_mode": "aggregate_only",
        "content_budget_preserved": True,
    }


def opening_release_specs(npc: Mapping[str, Any], *, current_week: int = OPENING_WORLD_WEEK) -> List[Dict[str, Any]]:
    """Return one realistic active cycle, plus at most one supporting single.

    No historical album is materialized here. A major-project cycle contains
    one album/EP and optionally one single tied to the same era. A single-led
    cycle may contain one additional single for highly active acts.
    """
    tier = str(npc.get("base_tier") or npc.get("career_tier") or npc.get("tier") or "mid").lower()
    rng = _rng("opening-cycle", npc.get("id"), npc.get("slug"), tier)
    roll = rng.random()
    project_thresholds = {
        "legend": (0.30, 0.40),
        "superstar": (0.28, 0.42),
        "established": (0.25, 0.41),
        "big": (0.22, 0.39),
        "mid": (0.16, 0.34),
        "emerging": (0.08, 0.26),
    }
    album_cut, ep_cut = project_thresholds.get(tier, project_thresholds["mid"])
    if roll < album_cut:
        primary_type = "album"
    elif roll < ep_cut:
        primary_type = "ep"
    else:
        primary_type = "single"

    max_age = 18 if primary_type in _MAJOR_TYPES else 12
    age = rng.randint(0, max_age)
    primary_week = int(current_week) - age
    era_id = hashlib.sha256(
        f"opening-era|{npc.get('id')}|{primary_type}|{primary_week}".encode("utf-8")
    ).hexdigest()[:20]
    specs: List[Dict[str, Any]] = [{
        "release_type": primary_type,
        "release_week": primary_week,
        "release_age_weeks": age,
        "era_id": era_id,
        "era_role": "lead_project" if primary_type in _MAJOR_TYPES else "lead_single",
        "timeline_status": "current" if age <= 4 else "active_cycle",
        "release_origin": "pre_game_opening_cycle",
        "catalog_role": "current",
        "is_current_release": True,
        "opening_cycle_order": 1,
    }]

    support_chance = 0.48 if primary_type in _MAJOR_TYPES else (
        0.24 if tier in {"legend", "superstar", "established", "big"} else 0.10
    )
    if rng.random() < support_chance:
        if primary_type in _MAJOR_TYPES:
            # Mostly a pre-release single, occasionally a post-release single.
            if rng.random() < 0.72:
                support_age = min(24, age + rng.randint(2, 8))
                role = "pre_release_single"
            else:
                support_age = max(0, age - rng.randint(1, 4))
                role = "post_release_single"
        else:
            support_age = min(18, age + rng.randint(3, 9))
            role = "supporting_single"
        specs.append({
            "release_type": "single",
            "release_week": int(current_week) - support_age,
            "release_age_weeks": support_age,
            "era_id": era_id,
            "era_role": role,
            "timeline_status": "current" if support_age <= 4 else "active_cycle",
            "release_origin": "pre_game_opening_cycle",
            "catalog_role": "current",
            "is_current_release": True,
            "opening_cycle_order": 2,
        })
    return specs


def sanitize_annual_plan(plan: Mapping[str, Any]) -> Dict[str, Any]:
    """Defensively preserve the existing three-album NPC annual cap."""
    out = dict(plan)
    weeks = {str(k): list(v or []) for k, v in dict(out.get("weeks") or {}).items()}
    album_seen = 0
    cleaned: Dict[str, List[str]] = {}
    for week_key in sorted(weeks, key=lambda value: int(value)):
        release_types: List[str] = []
        for raw_type in weeks[week_key]:
            rtype = str(raw_type or "").lower()
            if rtype == "album":
                if album_seen >= NPC_MAX_ALBUMS_PER_YEAR:
                    continue
                album_seen += 1
            release_types.append(rtype)
        if release_types:
            cleaned[week_key] = release_types
    out["weeks"] = cleaned
    out["album_target"] = min(NPC_MAX_ALBUMS_PER_YEAR, album_seen)
    out["npc_album_cap"] = NPC_MAX_ALBUMS_PER_YEAR
    out["catalog_timeline_version"] = CATALOG_TIMELINE_VERSION
    return out


def audit_opening_timeline(
    npcs: Sequence[Mapping[str, Any]],
    releases: Sequence[Mapping[str, Any]],
) -> Dict[str, Any]:
    npc_ids = {str(n.get("id")) for n in npcs if n.get("id")}
    history_ready = sum(1 for n in npcs if (n.get("career_history") or {}).get("history_mode") == "aggregate_only")
    historical_materialized = [
        r for r in releases
        if str(r.get("catalog_role") or "").lower() == "historical"
        or bool(r.get("is_historical_catalog_release"))
    ]

    major_by_npc: Dict[str, List[Mapping[str, Any]]] = {}
    albums_by_npc_year: Dict[tuple[str, int], int] = {}
    for release in releases:
        npc_id = str(release.get("npc_id") or "")
        if npc_id not in npc_ids:
            continue
        rtype = str(release.get("release_type") or "").lower()
        if is_major_project(rtype) and bool(release.get("is_current_release", True)):
            major_by_npc.setdefault(npc_id, []).append(release)
        if rtype == "album":
            year = int(release.get("release_year") if release.get("release_year") is not None else playable_year_for_week(release.get("release_week")))
            albums_by_npc_year[(npc_id, year)] = albums_by_npc_year.get((npc_id, year), 0) + 1

    concurrent_major_violations = {
        npc_id: len(rows) for npc_id, rows in major_by_npc.items() if len(rows) > 1
    }
    album_cap_violations = {
        f"{npc_id}:{year}": count
        for (npc_id, year), count in albums_by_npc_year.items()
        if year > 0 and count > NPC_MAX_ALBUMS_PER_YEAR
    }
    release_weeks = [int(r.get("release_week") or 0) for r in releases]
    return {
        "version": CATALOG_TIMELINE_VERSION,
        "npc_count": len(npcs),
        "release_count": len(releases),
        "career_history_ready": history_ready,
        "historical_materialized_count": len(historical_materialized),
        "current_major_project_violations": concurrent_major_violations,
        "album_cap_violations": album_cap_violations,
        "max_albums_in_playable_year": max(albums_by_npc_year.values(), default=0),
        "release_week_min": min(release_weeks, default=0),
        "release_week_max": max(release_weeks, default=0),
        "distinct_release_weeks": len(set(release_weeks)),
        "content_budget_preserved": len(historical_materialized) == 0,
    }
