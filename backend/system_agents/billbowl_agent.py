"""Billbowl Chart & Editorial Agent V2.

Sprint 2.6 centralizes the interpretation layer between the Core/world data and
Billbowl's persisted charts. The scoring engines still calculate raw points;
this agent adds bounded chart memory, causal movement explanations, eligibility
rules, chart-wide badges and editorial event selection.

The module is pure and database-free so QA can exercise it directly.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Tuple

import artist_reality_contract

BILLBOWL_AGENT_VERSION = "3.0D1.3-billbowl-canonical-artist-reality-v1"
CHART_MEMORY_MODEL = "2.6-bounded-support-aware-inertia-v1"
EDITORIAL_MODEL = "2.6-causal-editorial-events-v1"
RISING_WATCH_MODEL = "2.8A1-rising-watch-legacy-aware-v2"


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return max(0.0, float(default))
        number = float(value)
        if number != number:
            return max(0.0, float(default))
        return max(0.0, number)
    except Exception:
        return max(0.0, float(default))


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        if value is None or value == "":
            return max(0, int(default))
        return max(0, int(float(value)))
    except Exception:
        return max(0, int(default))


def normalize_tier(value: Any) -> str:
    return artist_reality_contract.normalize_base_tier(value)


def bounded_chart_memory(
    *,
    chart_id: str,
    base_points: float,
    previous: Optional[Dict[str, Any]],
    chart_size: int,
    release_age_weeks: int = 0,
) -> Dict[str, Any]:
    """Apply bounded memory that follows support instead of protecting rank.

    A strong previous position can stabilize a record, but only while its raw
    support is holding. Sharp point declines remove the boost and can add a
    small decay. New entries receive no artificial memory.
    """
    base = _safe_float(base_points)
    if not previous:
        return {
            "points": round(base, 4),
            "multiplier": 1.0,
            "support_ratio": None,
            "previous_points": None,
            "model": CHART_MEMORY_MODEL,
            "reasons": ["no_previous_chart_memory"],
        }

    prev_rank = _safe_int(previous.get("rank"))
    prev_points = _safe_float(previous.get("points"))
    support_ratio = (base / prev_points) if prev_points > 0 else 1.0
    multiplier = 1.0
    reasons: List[str] = []

    # Support-aware position memory. The boost is intentionally smaller than
    # the old hard-coded +8/+5 model and disappears when consumption drops.
    if support_ratio < 0.72:
        multiplier *= 0.965
        reasons.append("support_dropped_sharply")
    elif support_ratio < 0.88:
        multiplier *= 0.985
        reasons.append("support_softened")
    elif prev_rank and prev_rank <= 3:
        multiplier *= 1.045
        reasons.append("top_three_memory")
    elif prev_rank and prev_rank <= 10:
        multiplier *= 1.03
        reasons.append("top_ten_memory")
    elif prev_rank and prev_rank <= 25:
        multiplier *= 1.015
        reasons.append("upper_chart_memory")
    elif prev_rank and prev_rank > max(25, chart_size // 2) and support_ratio < 1.02:
        multiplier *= 0.985
        reasons.append("lower_chart_decay")

    # Old releases need real ongoing support. Catalog anchors are handled by
    # their own scoring bridge and should not receive aggressive age penalties.
    if chart_id == "hot100" and release_age_weeks >= 30 and support_ratio < 1.05:
        multiplier *= 0.985
        reasons.append("mature_song_decay")
    elif chart_id == "billbowl200" and release_age_weeks >= 52 and support_ratio < 1.03:
        multiplier *= 0.992
        reasons.append("mature_project_decay")

    multiplier = max(0.94, min(1.055, multiplier))
    return {
        "points": round(base * multiplier, 4),
        "multiplier": round(multiplier, 5),
        "support_ratio": round(support_ratio, 5),
        "previous_points": round(prev_points, 4),
        "model": CHART_MEMORY_MODEL,
        "reasons": reasons or ["support_neutral"],
    }


def movement_reasons(
    *,
    current: Dict[str, Any],
    previous: Optional[Dict[str, Any]],
    movement: str,
    delta: Optional[int],
) -> Dict[str, List[str]]:
    """Return player-facing causal reasons without exposing the raw formula."""
    positives: List[str] = []
    negatives: List[str] = []
    current_components = current.get("chart_components") or {}
    previous_components = (previous or {}).get("chart_components") or {}

    current_streams = _safe_int(current.get("global_weekly_streams") or current.get("weekly_streams"))
    previous_streams = _safe_int((previous or {}).get("global_weekly_streams") or (previous or {}).get("weekly_streams"))
    if previous_streams > 0:
        ratio = current_streams / previous_streams
        if ratio >= 1.18:
            positives.append("forte crescimento semanal de consumo")
        elif ratio >= 1.05:
            positives.append("consumo semanal em alta")
        elif ratio <= 0.72:
            negatives.append("queda forte no consumo semanal")
        elif ratio <= 0.9:
            negatives.append("consumo semanal perdeu força")
    elif current_streams > 0:
        positives.append("primeira semana com consumo elegível")

    active_markets = _safe_int(current.get("active_markets"))
    previous_markets = _safe_int((previous or {}).get("active_markets"))
    if active_markets >= previous_markets + 2:
        positives.append("expansão para novos mercados")
    elif previous_markets >= active_markets + 2:
        negatives.append("alcance regional encolheu")

    playlist_score = _safe_float(current_components.get("playlist_score"))
    previous_playlist = _safe_float(previous_components.get("playlist_score"))
    if playlist_score >= previous_playlist + 2:
        positives.append("impacto crescente de playlists")
    elif previous_playlist >= playlist_score + 2:
        negatives.append("perda de força em playlists")

    momentum_score = _safe_float(current_components.get("momentum_score"))
    previous_momentum = _safe_float(previous_components.get("momentum_score"))
    if momentum_score >= previous_momentum + 1:
        positives.append("momentum do público acelerou")
    elif previous_momentum >= momentum_score + 1:
        negatives.append("momentum do público desacelerou")

    points = _safe_float(current.get("points"))
    previous_points = _safe_float((previous or {}).get("points"))
    if previous_points > 0:
        points_ratio = points / previous_points
        if points_ratio >= 1.12 and not positives:
            positives.append("pontuação semanal ganhou força")
        elif points_ratio <= 0.82 and not negatives:
            negatives.append("pontuação semanal perdeu força")

    if movement in {"new", "re"} and not positives:
        positives.append("desempenho suficiente para entrar na edição")
    if isinstance(delta, int) and delta > 0 and not positives:
        positives.append("superou a concorrência direta da semana")
    if isinstance(delta, int) and delta < 0 and not negatives:
        negatives.append("novas entradas aumentaram a concorrência")
    if movement == "same" and not positives and not negatives:
        positives.append("desempenho estável sustentou a posição")

    return {"up": positives[:4], "down": negatives[:4]}


def assign_chart_wide_badges(entries: List[Dict[str, Any]], chart_id: str) -> List[Dict[str, Any]]:
    """Assign badges with chart-wide meaning.

    BIGGEST GAINER and HOT SHOT DEBUT are unique within each chart edition.
    Other statuses can coexist when their definitions are independently true.
    """
    if not entries:
        return entries

    for entry in entries:
        statuses: List[str] = []
        rank = _safe_int(entry.get("rank"), 999)
        previous_rank = entry.get("previous_rank")
        movement = entry.get("movement")
        delta = entry.get("delta")
        peak = _safe_int(entry.get("peak_position"), rank)
        weeks = _safe_int(entry.get("weeks_on_chart"), 1)
        if rank == 1:
            statuses.append("number_one")
        if rank <= 10:
            statuses.append("top_10")
        if movement == "new":
            statuses.append("new")
        if movement == "re":
            statuses.append("re_entry")
        if rank == peak and movement in {"up", "re"} and previous_rank is not None and _safe_int(previous_rank, 999) > rank:
            statuses.append("new_peak")
        if isinstance(delta, int) and delta <= -10:
            statuses.append("falling_fast")
        if weeks >= 10 and movement == "same":
            statuses.append("steady_hit")
        entry["statuses"] = statuses

    debuts = [e for e in entries if e.get("movement") == "new"]
    if debuts:
        hot_shot = min(debuts, key=lambda e: _safe_int(e.get("rank"), 999))
        hot_shot.setdefault("statuses", []).append("hot_shot_debut")

    gainers = [e for e in entries if isinstance(e.get("delta"), int) and int(e.get("delta")) >= 5]
    if gainers:
        biggest = max(gainers, key=lambda e: (int(e.get("delta") or 0), -_safe_int(e.get("rank"), 999)))
        biggest.setdefault("statuses", []).append("biggest_gainer")

    # One bounded breakout per song/artist chart. A debut or surge must still
    # be outside the already-established top tier to earn the discovery badge.
    if chart_id in {"hot100", "artist100"}:
        candidates = [
            e for e in entries
            if _safe_int(e.get("rank"), 999) <= 50
            and (
                (e.get("movement") == "new" and _safe_int(e.get("rank"), 999) <= 35)
                or int(e.get("delta") or 0) >= 8
            )
            and normalize_tier(e.get("base_tier") or e.get("career_tier") or e.get("roster_tier")) not in {"legend", "superstar", "big", "established"}
        ]
        if candidates:
            breakout = max(candidates, key=lambda e: (int(e.get("delta") or 0), -_safe_int(e.get("rank"), 999)))
            breakout.setdefault("statuses", []).append("breakout")

    for entry in entries:
        entry["statuses"] = list(dict.fromkeys(entry.get("statuses") or []))
        entry["billbowl_agent_version"] = BILLBOWL_AGENT_VERSION
    return entries


def rising_watch_eligibility(entry: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """Eligibility gate for discovery-focused Rising Watch."""
    reasons: List[str] = []
    if entry.get("chart_only") or entry.get("catalog_anchor"):
        return False, ["catalog_anchor_not_discovery"]

    raw_entry_tier = entry.get("base_tier") or entry.get("career_tier") or entry.get("roster_tier")
    tier = normalize_tier(raw_entry_tier)
    legacy_raw_tier = entry.get("roster_tier") or entry.get("career_tier")
    legacy_pre_contract_bbb_row = (
        not entry.get("is_player")
        and not entry.get("base_tier")
        and not entry.get("artist_reality_contract_version")
        and str(legacy_raw_tier or "").strip().upper() == "BBB+"
    )
    if legacy_pre_contract_bbb_row:
        # Persisted pre-3.0D1.3 chart rows used Billbowl's old BBB+ discovery
        # meaning. New rows always carry base_tier and never enter this branch.
        tier = "emerging"
    commercial_tier = str(
        entry.get("commercial_tier")
        or artist_reality_contract.calculate_commercial_power(entry).tier
    )
    fame = _safe_float(entry.get("fame"))
    listeners = _safe_int(entry.get("monthly_listeners"))
    rank = _safe_int(entry.get("rank"), 999)
    weeks = _safe_int(entry.get("weeks_on_chart"))
    legacy_score = max(
        _safe_float(entry.get("legacy_score")),
        _safe_float(entry.get("legacy_score_seed")),
        _safe_float(entry.get("legacy_floor")),
    )
    legacy_status = str(entry.get("legacy_status") or "").strip().lower()

    if not entry.get("is_player") and (
        legacy_score >= 78 or legacy_status in {"legend", "icon", "legacy", "veteran"}
    ):
        return False, ["historical_legacy_not_discovery"]
    if tier in {"legend", "superstar", "big", "established"}:
        return False, ["already_established_tier"]
    if listeners >= 25_000_000:
        return False, ["current_audience_already_beyond_discovery"]
    if commercial_tier in {"superstar", "headliner"} and weeks >= 3:
        return False, ["current_power_already_beyond_discovery"]
    if entry.get("chart_id") == "artist100" and rank <= 15 and weeks >= 6:
        return False, ["already_sustained_top_artist"]

    if entry.get("is_player"):
        if _safe_int(entry.get("weekly_streams")) <= 0:
            return False, ["player_has_no_public_signal"]
        reasons.append("player_real_signal")
    if entry.get("movement") in {"new", "re", "up"}:
        reasons.append("positive_chart_movement")
    if tier in {"emerging", "mid"} and (
        _safe_int(entry.get("weekly_streams")) > 0
        or _safe_int(entry.get("monthly_listeners")) > 0
        or _safe_float(entry.get("listener_momentum")) > 0
    ):
        reasons.append("current_discovery_signal")
    reasons.append(f"canonical_base_tier:{tier}")
    reasons.append(f"commercial_tier:{commercial_tier}")
    if legacy_pre_contract_bbb_row:
        reasons.append("legacy_pre_contract_chart_row")
    if int(entry.get("delta") or 0) >= 5:
        reasons.append("meaningful_climb")
    if "breakout" in (entry.get("statuses") or []):
        reasons.append("breakout_badge")
    return bool(reasons), reasons or ["insufficient_growth_signal"]


def select_editorial_events(charts: Dict[str, List[Dict[str, Any]]], *, limit: int = 8) -> List[Dict[str, Any]]:
    """Choose a small causal set of events for Magazine, Radar and Space hooks."""
    events: List[Dict[str, Any]] = []
    seen: set = set()
    seen_entities: set = set()

    def add(kind: str, row: Dict[str, Any], chart_id: str, importance: int, reason: str) -> None:
        key = (kind, chart_id, row.get("entity_type"), row.get("entity_id"), row.get("npc_id"))
        entity_key = (
            chart_id,
            row.get("entity_type"),
            row.get("entity_id") or row.get("release_id") or row.get("npc_id") or row.get("artist_name"),
        )
        if key in seen or entity_key in seen_entities:
            return
        seen.add(key)
        seen_entities.add(entity_key)
        events.append({
            "kind": kind,
            "chart_id": chart_id,
            "chart_name": row.get("chart_name"),
            "rank": row.get("rank"),
            "previous_rank": row.get("previous_rank"),
            "delta": row.get("delta"),
            "title": row.get("title"),
            "artist_name": row.get("artist_name"),
            "npc_id": row.get("npc_id"),
            "release_id": row.get("release_id"),
            "is_player": bool(row.get("is_player")),
            "importance": int(importance),
            "reason": reason,
            "billbowl_agent_version": BILLBOWL_AGENT_VERSION,
            "editorial_model": EDITORIAL_MODEL,
        })

    for chart_id in ("hot100", "billbowl200", "artist100"):
        rows = charts.get(chart_id) or []
        if not rows:
            continue
        top = rows[0]
        if top.get("movement") in {"new", "up", "re"} or _safe_int(top.get("previous_rank"), 999) != 1:
            add("chart_number_one", top, chart_id, 100, "new_or_returning_number_one")
        for row in rows:
            statuses = set(row.get("statuses") or [])
            if "hot_shot_debut" in statuses:
                add("hot_shot_debut", row, chart_id, 88, "highest_ranked_debut")
            if "biggest_gainer" in statuses:
                add("biggest_gainer", row, chart_id, 82, "largest_position_gain")
            if "new_peak" in statuses and _safe_int(row.get("rank"), 999) <= 25:
                add("chart_new_peak", row, chart_id, 76, "new_career_peak")
            if "breakout" in statuses:
                add("breakout", row, chart_id, 72, "discovery_breakthrough")
            if "falling_fast" in statuses and _safe_int(row.get("previous_rank"), 999) <= 20:
                add("falling_fast", row, chart_id, 60, "major_top_twenty_drop")

    rising = charts.get("rising_watch") or []
    if rising:
        add("rising_watch", rising[0], "rising_watch", 68, "top_discovery_story")

    events.sort(key=lambda e: (-int(e.get("importance") or 0), _safe_int(e.get("rank"), 999)))
    return events[: max(1, int(limit or 8))]


def audit_snapshot(charts: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    duplicate_keys: Dict[str, List[str]] = {}
    badge_counts: Dict[str, Dict[str, int]] = {}
    for chart_id, rows in charts.items():
        seen: set = set()
        dupes: List[str] = []
        counts: Dict[str, int] = {}
        for row in rows or []:
            key = f"{row.get('entity_type')}|{row.get('entity_id')}"
            if key in seen:
                dupes.append(key)
            seen.add(key)
            for status in row.get("statuses") or []:
                counts[status] = counts.get(status, 0) + 1
        if dupes:
            duplicate_keys[chart_id] = dupes
        badge_counts[chart_id] = counts
    return {
        "ok": not duplicate_keys,
        "agent_version": BILLBOWL_AGENT_VERSION,
        "chart_memory_model": CHART_MEMORY_MODEL,
        "rising_watch_model": RISING_WATCH_MODEL,
        "duplicate_entity_keys": duplicate_keys,
        "badge_counts": badge_counts,
        "chart_sizes": {k: len(v or []) for k, v in charts.items()},
    }
