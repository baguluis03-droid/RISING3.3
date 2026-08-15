"""Festival legacy, relationship memory and multi-year variety — Sprint 3.0D5.

Pure deterministic helpers.  This module never writes to Mongo and never
replaces Core Reality facts.  It enriches the existing D2/D3/D4 festival
contracts with durable per-brand memory, billing progression, lineup variety
and cultural edition records.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

FESTIVAL_LEGACY_VERSION = "3.0D5.1-festival-legacy-truth-economy-v2"
FESTIVAL_RELATIONSHIP_MEMORY_MODEL = "3.0D5-per-brand-performance-memory-v1"
FESTIVAL_LINEUP_VARIETY_MODEL = "3.0D5-multi-year-lineup-variety-v1"
FESTIVAL_CULTURAL_MEMORY_MODEL = "3.0D5-edition-cultural-memory-v1"
FESTIVAL_BILLING_PROGRESSION_MODEL = "3.0D5-causal-billing-progression-v1"

SLOT_ORDER = {
    "discovery": 0,
    "featured": 1,
    "subheadliner": 2,
    "headliner": 3,
    "vanguard": 4,
}
BILLING_TO_SLOT = {
    "Opening Slot": "discovery",
    "Rising Stage": "featured",
    "Featured Set": "subheadliner",
    "Main Stage": "subheadliner",
    "Headliner": "headliner",
    "discovery": "discovery",
    "featured": "featured",
    "subheadliner": "subheadliner",
    "headliner": "headliner",
    "vanguard": "vanguard",
    "Monumentum Vanguard": "vanguard",
    "MONUMENTUM VANGUARD PERFORMANCE": "vanguard",
}
SLOT_TO_BILLING = {
    "discovery": "Opening Slot",
    "featured": "Rising Stage",
    "subheadliner": "Main Stage",
    "headliner": "Headliner",
    "vanguard": "MONUMENTUM VANGUARD PERFORMANCE",
}
GRADE_SCORE = {
    "iconic": 100.0,
    "breakout": 92.0,
    "strong": 84.0,
    "solid": 72.0,
    "mixed": 54.0,
    "poor": 30.0,
    "rough": 30.0,
    "no_show": 0.0,
    "cancelled": 15.0,
}


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value if value is not None else default))
    except Exception:
        return default


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value if value is not None else default)
    except Exception:
        return default


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, float(value)))


def _digest(payload: Mapping[str, Any], *, prefix: str) -> str:
    raw = json.dumps(dict(payload), sort_keys=True, ensure_ascii=False, default=str)
    return f"{prefix}:{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:24]}"


def _game_year(week: Any) -> int:
    return 2026 + max(0, (_safe_int(week, 1) - 1) // 52)


def normalize_slot(value: Any) -> str:
    return BILLING_TO_SLOT.get(str(value or ""), "discovery")


def billing_rank(value: Any) -> int:
    return SLOT_ORDER.get(normalize_slot(value), 0)


def billing_label(slot: Any) -> str:
    return SLOT_TO_BILLING.get(normalize_slot(slot), "Opening Slot")


def _grade_score(value: Any, quality_score: Any = None) -> float:
    if quality_score is not None:
        return _clamp(_safe_float(quality_score))
    return GRADE_SCORE.get(str(value or "solid").lower(), 65.0)


def relationship_prestige_tier(points: Any, score: Any) -> str:
    value = max(_safe_float(points), _safe_float(score) * 1.5)
    if value >= 260:
        return "festival_icon"
    if value >= 150:
        return "festival_favorite"
    if value >= 75:
        return "established_history"
    if value >= 25:
        return "recognized"
    return "newcomer"


def performance_memory_entry(
    event: Mapping[str, Any],
    outcome: Optional[Mapping[str, Any]],
    *,
    week: int,
    action: str = "completed",
) -> Dict[str, Any]:
    outcome = dict(outcome or {})
    festival = dict(event.get("festival") or {})
    slot = normalize_slot(outcome.get("billing") or event.get("billing"))
    grade = str(outcome.get("grade") or action or "solid").lower()
    event_week = _safe_int(event.get("event_week"), week)
    attendance = max(0, _safe_int(outcome.get("attendance")))
    capacity = max(0, _safe_int(outcome.get("capacity")))
    occupancy = _safe_float(outcome.get("occupancy_rate"), attendance / capacity if capacity else 0.0)
    payload = {
        "event_id": event.get("id"),
        "edition_id": event.get("festival_edition_id"),
        "festival_id": festival.get("brand_id") or event.get("festival_brand_id") or event.get("template_id"),
        "year": _safe_int(festival.get("edition_year"), _game_year(event_week)),
        "event_week": event_week,
        "recorded_week": int(week),
        "action": str(action or "completed"),
        "billing": billing_label(slot),
        "slot": slot,
        "billing_rank": SLOT_ORDER[slot],
        "grade": grade,
        "performance_score": round(_grade_score(grade, outcome.get("quality_score")), 2),
        "attendance": attendance,
        "capacity": capacity,
        "occupancy_rate": round(_clamp(occupancy, 0.0, 1.0), 4),
        "festival_prestige_points": round(_safe_float(outcome.get("festival_prestige_points")), 3),
        "fans_gained": _safe_int(outcome.get("fans_gained")),
        "stream_boost": _safe_int(outcome.get("stream_boost")),
        "market_popularity_gain": round(_safe_float(outcome.get("market_popularity_gain")), 4),
        "stage_name": (outcome.get("stage_context") or {}).get("stage_name"),
        "runtime_version": outcome.get("festival_performance_runtime_version"),
        "immutable": True,
    }
    # Identity excludes ``recorded_week`` and mutable outcome values so a late
    # retry/repair of the same booking cannot append a second memory row.
    payload["memory_id"] = _digest({
        "event_id": payload.get("event_id"),
        "edition_id": payload.get("edition_id"),
        "festival_id": payload.get("festival_id"),
        "action": payload.get("action"),
    }, prefix="festival-memory")
    return payload


def merge_relationship_memory(
    current: Optional[Mapping[str, Any]],
    *,
    event: Mapping[str, Any],
    outcome: Optional[Mapping[str, Any]],
    week: int,
    action: str,
    max_history: int = 16,
) -> Dict[str, Any]:
    """Return an idempotently enriched per-brand relationship document."""
    row = dict(current or {})
    history = [dict(item) for item in (row.get("performance_history") or []) if isinstance(item, Mapping)]
    memory = performance_memory_entry(event, outcome, week=week, action=action)
    existing_ids = {str(item.get("memory_id")) for item in history}
    if memory["memory_id"] not in existing_ids:
        history.append(memory)
    history.sort(key=lambda item: (_safe_int(item.get("event_week")), str(item.get("memory_id"))))
    history = history[-max(1, int(max_history)):]

    completed = [item for item in history if item.get("action") == "completed"]
    grade_counts: Dict[str, int] = {}
    for item in completed:
        grade = str(item.get("grade") or "solid")
        grade_counts[grade] = grade_counts.get(grade, 0) + 1

    best = max(completed, key=lambda item: (_safe_float(item.get("performance_score")), _safe_int(item.get("attendance"))), default={})
    worst = min(completed, key=lambda item: (_safe_float(item.get("performance_score")), -_safe_int(item.get("attendance"))), default={})
    highest_attendance = max(completed, key=lambda item: _safe_int(item.get("attendance")), default={})
    latest = completed[-1] if completed else (history[-1] if history else {})
    previous = completed[-2] if len(completed) >= 2 else {}
    average_score = (
        sum(_safe_float(item.get("performance_score")) for item in completed) / len(completed)
        if completed else 0.0
    )
    legacy_points = sum(
        max(0.0, _safe_float(item.get("festival_prestige_points")))
        + max(0.0, _safe_float(item.get("performance_score")) - 55.0) * 0.28
        + _safe_int(item.get("billing_rank")) * 4.0
        for item in completed
    )
    legacy_points -= sum(18.0 if item.get("action") == "no_show" else 6.0 for item in history if item.get("action") in {"no_show", "withdrawal", "cancelled"})
    legacy_points = max(-50.0, legacy_points)

    last_rank = _safe_int(latest.get("billing_rank"), 0)
    previous_rank = _safe_int(previous.get("billing_rank"), last_rank)
    if last_rank > previous_rank:
        trend = "rising"
    elif last_rank < previous_rank:
        trend = "falling"
    else:
        trend = "stable"

    score = _safe_float(row.get("score"))
    row.update({
        "memory_version": FESTIVAL_LEGACY_VERSION,
        "performance_memory_model": FESTIVAL_RELATIONSHIP_MEMORY_MODEL,
        "performance_history": history,
        "performance_history_count": len(completed),
        "grade_counts": grade_counts,
        "average_performance_score": round(average_score, 2),
        "best_performance": dict(best),
        "worst_performance": dict(worst),
        "highest_attendance_performance": dict(highest_attendance),
        "last_performance": dict(latest),
        "last_billing": latest.get("billing"),
        "last_billing_rank": last_rank,
        "best_billing_rank": max([_safe_int(item.get("billing_rank")) for item in completed] or [0]),
        "billing_trajectory": {
            "previous_rank": previous_rank,
            "current_rank": last_rank,
            "trend": trend,
            "model": FESTIVAL_BILLING_PROGRESSION_MODEL,
        },
        "legacy_points": round(legacy_points, 2),
        "prestige_tier": relationship_prestige_tier(legacy_points, score),
        "iconic_performances": sum(1 for item in completed if str(item.get("grade")) in {"iconic", "breakout"}),
        "strong_performances": sum(1 for item in completed if str(item.get("grade")) in {"iconic", "breakout", "strong"}),
        "poor_performances": sum(1 for item in completed if str(item.get("grade")) in {"poor", "rough", "mixed"}),
        "memory_updated_week": int(week),
    })
    row["memory_digest"] = _digest({
        "festival_id": row.get("festival_id"),
        "history": [item.get("memory_id") for item in history],
        "score": row.get("score"),
        "legacy_points": row.get("legacy_points"),
    }, prefix="festival-relationship")
    return row


def billing_progression(
    *,
    relationship: Optional[Mapping[str, Any]],
    base_billing: Any,
    eligibility_score: Any,
    event_tier: Any,
) -> Dict[str, Any]:
    """Recommend a billing without letting history override current reality."""
    relationship = dict(relationship or {})
    base_slot = normalize_slot(base_billing)
    base_rank = SLOT_ORDER[base_slot]
    score = _safe_float(eligibility_score)
    tier = max(1, min(5, _safe_int(event_tier, 1)))
    average = _safe_float(relationship.get("average_performance_score"))
    completed = _safe_int(relationship.get("performance_history_count") or relationship.get("completed_count"))
    relation_score = _safe_float(relationship.get("score"))
    no_shows = _safe_int(relationship.get("no_shows"))
    poor = _safe_int(relationship.get("poor_performances"))
    iconic = _safe_int(relationship.get("iconic_performances"))
    last_rank = _safe_int(relationship.get("last_billing_rank"), base_rank)
    reasons: List[str] = []
    target_rank = base_rank
    exceptional_debut_headliner = bool(
        completed == 0
        and base_rank >= 3
        and tier >= 5
        and score >= 95
        and relation_score > -20
        and no_shows == 0
    )

    if completed > 0 and average >= 82 and relation_score >= 20 and score >= 65:
        target_rank = min(3, max(base_rank, last_rank + 1))
        reasons.append("Histórico forte permite disputar um degrau acima no billing")
    elif completed > 0 and average < 52:
        target_rank = max(0, min(base_rank, last_rank - 1))
        reasons.append("Resultados recentes fracos reduzem o billing provável")

    if no_shows > 0:
        target_rank = max(0, target_rank - min(2, no_shows))
        reasons.append("No-show anterior limita a confiança para slots de maior pressão")
    elif poor >= 2:
        target_rank = max(0, target_rank - 1)
        reasons.append("Repetição de shows abaixo da expectativa pesa contra progressão")

    # Progression is earned, not teleported: one normal step per edition.
    if completed > 0 and target_rank > last_rank + 1 and not (iconic > 0 and score >= 95):
        target_rank = last_rank + 1
    # Headliner remains premium, but an exceptional current Core reality can
    # justify a first-time headline booking. Festival history is influence, not
    # an absolute veto over a global superstar's live demand.
    headliner_gate = bool(
        tier >= 5
        and score >= 88
        and (last_rank >= 2 or iconic > 0 or exceptional_debut_headliner)
    )
    if target_rank >= 3 and not headliner_gate:
        target_rank = 2
        reasons.append("Headliner exige festival global, score atual alto e confiança compatível")
    elif target_rank >= 3 and exceptional_debut_headliner:
        reasons.append("Realidade excepcional do Core autoriza estreia como headliner sem exigir histórico prévio")
    if tier <= 2:
        target_rank = min(target_rank, 1)
    elif tier == 3:
        target_rank = min(target_rank, 2)

    slot = next((name for name, rank in SLOT_ORDER.items() if rank == target_rank), "discovery")
    if not reasons:
        reasons.append("Billing preserva o peso principal do Core e do momento atual")
    return {
        "version": FESTIVAL_LEGACY_VERSION,
        "model": FESTIVAL_BILLING_PROGRESSION_MODEL,
        "base_billing": billing_label(base_slot),
        "base_rank": base_rank,
        "recommended_billing": billing_label(slot),
        "recommended_slot": slot,
        "recommended_rank": target_rank,
        "changed": target_rank != base_rank,
        "reasons": reasons,
        "signals": {
            "eligibility_score": round(score, 2),
            "event_tier": tier,
            "relationship_score": round(relation_score, 2),
            "completed_performances": completed,
            "average_performance_score": round(average, 2),
            "last_billing_rank": last_rank,
            "iconic_performances": iconic,
            "poor_performances": poor,
            "no_shows": no_shows,
            "exceptional_debut_headliner": exceptional_debut_headliner,
        },
    }


def _iter_lineup(lineup: Mapping[str, Any]) -> Iterable[Tuple[str, Dict[str, Any]]]:
    for slot in ("vanguard", "headliner", "subheadliner", "featured", "discovery"):
        for raw in list(lineup.get(slot) or []):
            yield slot, dict(raw)


def _edition_result(row: Mapping[str, Any]) -> Mapping[str, Any]:
    return row.get("edition_result") or row


def build_lineup_memory(
    previous_editions: Optional[Sequence[Mapping[str, Any]]],
    *,
    current_year: int,
) -> Dict[str, Any]:
    """Summarize the last five editions for deterministic lineup rotation."""
    rows = sorted(
        [dict(row) for row in (previous_editions or [])],
        key=lambda item: _safe_int(item.get("year")),
    )[-5:]
    artists: Dict[str, Dict[str, Any]] = {}
    edition_summaries: List[Dict[str, Any]] = []
    for edition in rows:
        result = dict(_edition_result(edition) or {})
        lineup = result.get("final_lineup") or edition.get("lineup") or {}
        year = _safe_int(edition.get("year") or result.get("year"))
        edition_artist_ids: List[str] = []
        for slot, entry in _iter_lineup(lineup if isinstance(lineup, Mapping) else {}):
            artist_id = str(entry.get("npc_id") or entry.get("artist_id") or entry.get("artist_name") or entry.get("name") or "")
            if not artist_id or entry.get("is_player"):
                continue
            edition_artist_ids.append(artist_id)
            memory = artists.setdefault(artist_id, {
                "artist_id": artist_id,
                "artist_name": entry.get("artist_name") or entry.get("name"),
                "appearances": 0,
                "years": [],
                "slots": [],
                "headliner_years": [],
                "best_slot_rank": 0,
                "latest_slot": slot,
                "latest_year": year,
            })
            memory["appearances"] += 1
            memory["years"].append(year)
            memory["slots"].append(slot)
            memory["latest_slot"] = slot
            memory["latest_year"] = year
            memory["best_slot_rank"] = max(_safe_int(memory.get("best_slot_rank")), SLOT_ORDER.get(slot, 0))
            if slot == "headliner":
                memory["headliner_years"].append(year)
        edition_summaries.append({
            "year": year,
            "artist_ids": sorted(set(edition_artist_ids)),
            "headliner_ids": sorted({
                str(entry.get("npc_id") or entry.get("artist_id") or entry.get("artist_name") or entry.get("name") or "")
                for entry in list((lineup or {}).get("headliner") or [])
                if not entry.get("is_player")
            }),
            "vanguard_ids": sorted({
                str(entry.get("npc_id") or entry.get("artist_id") or entry.get("artist_name") or entry.get("name") or "")
                for entry in list((lineup or {}).get("vanguard") or [])
                if not entry.get("is_player")
            }),
        })

    for memory in artists.values():
        years = sorted(set(_safe_int(year) for year in memory.get("years") or []))
        headliner_years = sorted(set(_safe_int(year) for year in memory.get("headliner_years") or []))
        consecutive = 0
        cursor = current_year - 1
        while cursor in years:
            consecutive += 1
            cursor -= 1
        consecutive_headliner = 0
        cursor = current_year - 1
        while cursor in headliner_years:
            consecutive_headliner += 1
            cursor -= 1
        memory["years"] = years
        memory["headliner_years"] = headliner_years
        memory["consecutive_appearances"] = consecutive
        memory["consecutive_headliners"] = consecutive_headliner
        memory["years_since_last"] = max(0, current_year - _safe_int(memory.get("latest_year"), current_year))
        memory["festival_icon"] = bool(memory["appearances"] >= 3 and memory["best_slot_rank"] >= 2)

    return {
        "version": FESTIVAL_LEGACY_VERSION,
        "model": FESTIVAL_LINEUP_VARIETY_MODEL,
        "current_year": int(current_year),
        "lookback_editions": len(rows),
        "artists": artists,
        "editions": edition_summaries,
    }


def lineup_memory_adjustment(
    artist_id: Any,
    *,
    slot: str,
    memory: Optional[Mapping[str, Any]],
    current_year: int,
) -> Dict[str, Any]:
    memory = dict(memory or {})
    artist = dict((memory.get("artists") or {}).get(str(artist_id)) or {})
    if not artist:
        return {
            "version": FESTIVAL_LEGACY_VERSION,
            "model": FESTIVAL_LINEUP_VARIETY_MODEL,
            "score_delta": 0.0,
            "blocked": False,
            "reasons": ["Sem repetição recente neste festival"],
            "artist_memory": {},
        }
    appearances = _safe_int(artist.get("appearances"))
    consecutive = _safe_int(artist.get("consecutive_appearances"))
    headliner_streak = _safe_int(artist.get("consecutive_headliners"))
    years_since = _safe_int(artist.get("years_since_last"))
    latest_slot = str(artist.get("latest_slot") or "")
    festival_icon = bool(artist.get("festival_icon"))
    delta = 0.0
    reasons: List[str] = []

    if years_since == 1:
        delta -= 8.0
        reasons.append("Participou da edição imediatamente anterior")
    if consecutive >= 2:
        delta -= min(16.0, consecutive * 4.5)
        reasons.append(f"Sequência de {consecutive} edições reduz repetição automática")
    if appearances >= 3:
        delta -= min(12.0, (appearances - 2) * 3.0)
        reasons.append("Alta recorrência entra no controle de variedade")
    if slot == "headliner" and headliner_streak:
        delta -= min(28.0, 10.0 + headliner_streak * 7.0)
        reasons.append("Headliner consecutivo recebe rotação mais rígida")
    if latest_slot == slot and years_since == 1:
        delta -= 4.0
        reasons.append("Mesmo slot em anos consecutivos perde prioridade")
    if years_since >= 3:
        delta += min(8.0, 3.0 + years_since)
        reasons.append("Retorno após intervalo ganha valor de comeback")
    if festival_icon:
        delta += 5.0
        reasons.append("Histórico icônico permite recorrência limitada sem copiar o lineup")

    # Even a festival icon cannot headline forever without rotation: a fourth
    # consecutive headline year is fallback-only. Icons may recur more often,
    # but must still leave space for a fresh top line after three straight years.
    blocked = bool(
        (slot == "headliner" and headliner_streak >= 3)
        or (consecutive >= 5)
    )
    if blocked:
        reasons.append("Rotação obrigatória: sequência excedeu o limite normal")
    return {
        "version": FESTIVAL_LEGACY_VERSION,
        "model": FESTIVAL_LINEUP_VARIETY_MODEL,
        "score_delta": round(max(-40.0, min(10.0, delta)), 2),
        "blocked": blocked,
        "reasons": reasons or ["Histórico recente preserva variedade sem veto"],
        "artist_memory": artist,
    }


def lineup_variety_snapshot(
    current_lineup: Mapping[str, Any],
    previous_lineup: Optional[Mapping[str, Any]],
) -> Dict[str, Any]:
    def ids(lineup: Mapping[str, Any], slot: Optional[str] = None) -> set[str]:
        slots = [slot] if slot else ["headliner", "subheadliner", "featured", "discovery"]
        return {
            str(entry.get("npc_id") or entry.get("artist_id") or entry.get("artist_name") or entry.get("name") or "")
            for bucket in slots
            for entry in list((lineup or {}).get(bucket) or [])
            if not entry.get("is_player")
        } - {""}

    current_ids = ids(current_lineup)
    previous_ids = ids(previous_lineup or {})
    current_heads = ids(current_lineup, "headliner")
    previous_heads = ids(previous_lineup or {}, "headliner")
    overlap = len(current_ids & previous_ids)
    headliner_overlap = len(current_heads & previous_heads)
    ratio = overlap / max(1, len(current_ids))
    headliner_ratio = headliner_overlap / max(1, len(current_heads))
    return {
        "version": FESTIVAL_LEGACY_VERSION,
        "model": FESTIVAL_LINEUP_VARIETY_MODEL,
        "current_artist_count": len(current_ids),
        "previous_artist_count": len(previous_ids),
        "repeated_artist_count": overlap,
        "overlap_ratio": round(ratio, 4),
        "headliner_overlap_count": headliner_overlap,
        "headliner_overlap_ratio": round(headliner_ratio, 4),
        "variety_score": round(_clamp(100.0 - ratio * 70.0 - headliner_ratio * 30.0), 2),
        "healthy": bool(ratio <= 0.55 and headliner_ratio <= 0.67),
    }


def _highlight_candidates(result: Mapping[str, Any]) -> List[Dict[str, Any]]:
    candidates = [dict(row) for row in (result.get("highlights") or []) if isinstance(row, Mapping)]
    player = dict(result.get("player_result") or {})
    outcome = dict(player.get("outcome") or {})
    if outcome:
        candidates.append({
            "artist_id": player.get("artist_id"),
            "artist_name": player.get("artist_name") or "Você",
            "slot": normalize_slot(player.get("billing") or outcome.get("billing")),
            "score": _grade_score(outcome.get("grade"), outcome.get("quality_score")),
            "attendance": _safe_int(outcome.get("attendance")),
            "grade": outcome.get("grade"),
            "is_player": True,
        })
    return candidates


def finalize_edition_memory(
    edition: Mapping[str, Any],
    base_result: Mapping[str, Any],
    *,
    previous_history: Optional[Sequence[Mapping[str, Any]]],
    closed_week: int,
) -> Dict[str, Any]:
    """Add immutable cultural records and variety facts to a D3 closure."""
    result = dict(base_result or {})
    previous = sorted(
        [dict(row) for row in (previous_history or [])],
        key=lambda row: _safe_int(row.get("year") or (row.get("edition_result") or {}).get("year")),
    )
    previous_latest = previous[-1] if previous else {}
    previous_latest_result = dict(previous_latest.get("edition_result") or previous_latest or {})
    lineup = result.get("final_lineup") or edition.get("lineup") or {}
    previous_lineup = previous_latest_result.get("final_lineup") or previous_latest.get("lineup") or {}
    variety = lineup_variety_snapshot(lineup, previous_lineup)
    candidates = _highlight_candidates(result)
    best = max(candidates, key=lambda row: (_safe_float(row.get("score")), _safe_int(row.get("attendance"))), default={})
    discovery = [row for row in candidates if normalize_slot(row.get("slot")) in {"discovery", "featured"}]
    surprise = max(discovery, key=lambda row: _safe_float(row.get("score")), default={})
    principals = [row for row in candidates if normalize_slot(row.get("slot")) in {"headliner", "subheadliner"}]
    disappointment = min(principals, key=lambda row: _safe_float(row.get("score")), default={})

    previous_results = [dict(row.get("edition_result") or row) for row in previous]
    prior_attendance = max([_safe_int(row.get("total_attendance")) for row in previous_results] or [0])
    prior_best_score = max([
        _safe_float((row.get("cultural_memory") or {}).get("best_performance_score"))
        for row in previous_results
    ] or [0.0])
    total_attendance = _safe_int(result.get("total_attendance"))
    best_score = _safe_float(best.get("score"))
    record_breaks: List[Dict[str, Any]] = []
    if total_attendance > prior_attendance and previous_results:
        record_breaks.append({
            "type": "festival_attendance_record",
            "value": total_attendance,
            "previous_value": prior_attendance,
            "label": "Maior público total da história recente do save",
        })
    if best_score > prior_best_score and previous_results and best:
        record_breaks.append({
            "type": "festival_performance_record",
            "value": round(best_score, 2),
            "previous_value": round(prior_best_score, 2),
            "artist_name": best.get("artist_name"),
            "label": "Melhor performance registrada neste festival",
        })

    moments: List[Dict[str, Any]] = []
    if best:
        moments.append({
            "type": "best_performance",
            "artist_id": best.get("artist_id") or best.get("npc_id"),
            "artist_name": best.get("artist_name"),
            "slot": normalize_slot(best.get("slot")),
            "score": round(best_score, 2),
            "is_player": bool(best.get("is_player")),
        })
    if surprise and _safe_float(surprise.get("score")) >= 72:
        moments.append({
            "type": "breakthrough_surprise",
            "artist_id": surprise.get("artist_id") or surprise.get("npc_id"),
            "artist_name": surprise.get("artist_name"),
            "slot": normalize_slot(surprise.get("slot")),
            "score": round(_safe_float(surprise.get("score")), 2),
            "is_player": bool(surprise.get("is_player")),
        })
    if disappointment and _safe_float(disappointment.get("score")) < 55:
        moments.append({
            "type": "major_disappointment",
            "artist_id": disappointment.get("artist_id") or disappointment.get("npc_id"),
            "artist_name": disappointment.get("artist_name"),
            "slot": normalize_slot(disappointment.get("slot")),
            "score": round(_safe_float(disappointment.get("score")), 2),
            "is_player": bool(disappointment.get("is_player")),
        })

    cultural = {
        "version": FESTIVAL_LEGACY_VERSION,
        "model": FESTIVAL_CULTURAL_MEMORY_MODEL,
        "festival_id": (edition.get("brand") or {}).get("id") or result.get("brand_id"),
        "edition_id": edition.get("id") or result.get("edition_id"),
        "year": edition.get("year") or result.get("year"),
        "closed_week": int(closed_week),
        "best_performance": dict(best),
        "best_performance_score": round(best_score, 2),
        "surprise": dict(surprise),
        "disappointment": dict(disappointment),
        "moments": moments,
        "record_breaks": record_breaks,
        "lineup_variety": variety,
        "editorial_facts": {
            "attendance_total": total_attendance,
            "average_daily_attendance": _safe_int(result.get("average_daily_attendance")),
            "headliners": list(result.get("headliners") or []),
            "artist_count": _safe_int(result.get("artist_count")),
            "best_performance_artist": best.get("artist_name"),
            "best_performance_score": round(best_score, 2),
            "record_break_count": len(record_breaks),
            "lineup_variety_score": variety.get("variety_score"),
        },
        "immutable": True,
    }
    cultural["memory_digest"] = _digest(cultural, prefix="festival-cultural")
    result.update({
        "legacy_version": FESTIVAL_LEGACY_VERSION,
        "cultural_memory": cultural,
        "lineup_variety": variety,
        "record_breaks": record_breaks,
        "legacy_memory_digest": cultural["memory_digest"],
    })
    return result


def legacy_read_model(
    relationship: Optional[Mapping[str, Any]],
    edition_history: Optional[Sequence[Mapping[str, Any]]],
) -> Dict[str, Any]:
    relationship = dict(relationship or {})
    editions = sorted(
        [dict(row) for row in (edition_history or [])],
        key=lambda row: (
            _safe_int(row.get("event_week") or (row.get("edition_result") or {}).get("event_week")),
            _safe_int(row.get("year") or (row.get("edition_result") or {}).get("year")),
        ),
        reverse=True,
    )
    records = [
        record
        for edition in editions
        for record in ((edition.get("edition_result") or {}).get("record_breaks") or edition.get("record_breaks") or [])
    ]
    latest_cultural = dict(((editions[0].get("edition_result") or {}).get("cultural_memory") or {}) if editions else {})
    return {
        "version": FESTIVAL_LEGACY_VERSION,
        "relationship_memory_model": FESTIVAL_RELATIONSHIP_MEMORY_MODEL,
        "lineup_variety_model": FESTIVAL_LINEUP_VARIETY_MODEL,
        "cultural_memory_model": FESTIVAL_CULTURAL_MEMORY_MODEL,
        "billing_progression_model": FESTIVAL_BILLING_PROGRESSION_MODEL,
        "relationship": relationship,
        "prestige_tier": relationship.get("prestige_tier") or relationship_prestige_tier(relationship.get("legacy_points"), relationship.get("score")),
        "performance_history_count": _safe_int(relationship.get("performance_history_count") or relationship.get("completed_count")),
        "best_performance": dict(relationship.get("best_performance") or {}),
        "highest_attendance_performance": dict(relationship.get("highest_attendance_performance") or {}),
        "billing_trajectory": dict(relationship.get("billing_trajectory") or {}),
        "record_breaks": records[:20],
        "latest_cultural_memory": latest_cultural,
        "manager_system_active": False,
    }
