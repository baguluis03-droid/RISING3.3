"""Festival performance runtime and annual lifecycle — Sprint 3.0D3.

This module is pure and deterministic. It converts the canonical Festival
Truth Contract (line-up + persisted schedule) and live Core/player signals into
one auditable performance result. Mongo mutations remain in ``events_system``.

Authority:
- Core/player state owns skills, audience, reputation, hype and markets.
- Festival Truth Contract owns billing, stage, time and edition identity.
- This runtime interprets those truths; it never invents UI-only reality.
"""
from __future__ import annotations

import hashlib
import math
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

import festival_truth_contract

FESTIVAL_PERFORMANCE_RUNTIME_VERSION = "3.0D3-festival-performance-runtime-v2+3.0D5.1-contract-settlement"
FESTIVAL_PERFORMANCE_OUTCOME_MODEL = "3.0D5.1-stage-time-billing-contract-truth-outcome-v2"
FESTIVAL_PREPARATION_MODEL = "3.0D3-preparation-repertoire-runtime-v1+3.0F1.3-contract-binding"
FESTIVAL_EDITION_LIFECYCLE_VERSION = "3.0D3-annual-edition-lifecycle-v1"

BILLING_PROFILES: Dict[str, Dict[str, Any]] = {
    "Opening Slot": {
        "id": "emerging", "slot": "discovery", "label": "ARTISTA EMERGENTE",
        "stage_share": 0.23, "time_bias": 0.78, "reward_multiplier": 0.62,
        "set_minutes": 40, "prestige": 0.55,
    },
    "Rising Stage": {
        "id": "secondary", "slot": "featured", "label": "ATRAÇÃO SECUNDÁRIA",
        "stage_share": 0.40, "time_bias": 0.90, "reward_multiplier": 0.86,
        "set_minutes": 55, "prestige": 0.78,
    },
    "Featured Set": {
        "id": "main", "slot": "subheadliner", "label": "ATRAÇÃO PRINCIPAL",
        "stage_share": 0.61, "time_bias": 0.97, "reward_multiplier": 1.08,
        "set_minutes": 70, "prestige": 1.00,
    },
    "Main Stage": {
        "id": "main", "slot": "subheadliner", "label": "ATRAÇÃO PRINCIPAL",
        "stage_share": 0.70, "time_bias": 1.00, "reward_multiplier": 1.18,
        "set_minutes": 75, "prestige": 1.10,
    },
    "Headliner": {
        "id": "headliner", "slot": "headliner", "label": "HEADLINER",
        "stage_share": 0.88, "time_bias": 1.04, "reward_multiplier": 1.48,
        "set_minutes": 90, "prestige": 1.42,
    },
}

STAGE_ORDER_FACTORS = (1.0, 0.72, 0.54, 0.38, 0.27, 0.20)


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value if value is not None else default)
    except Exception:
        return default


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value if value is not None else default))
    except Exception:
        return default


def _clamp(value: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, float(value)))


def _stable_unit(*parts: Any, salt: str = "festival-performance") -> float:
    raw = "|".join(str(part) for part in parts) + f"|{salt}"
    return int(hashlib.sha256(raw.encode("utf-8")).hexdigest()[:14], 16) / float(0xFFFFFFFFFFFFFF)


def _log_score(value: Any, *, scale: float = 12.0) -> float:
    return _clamp(math.log10(max(0.0, _safe_float(value)) + 1.0) * scale)


def billing_profile(billing: Any) -> Dict[str, Any]:
    canonical = str(billing or "Opening Slot")
    return {"billing": canonical, **BILLING_PROFILES.get(canonical, BILLING_PROFILES["Opening Slot"])}


def _quality_100(value: Any, default: float = 50.0) -> float:
    score = _safe_float(value, default)
    if 0.0 <= score <= 10.0:
        score *= 10.0
    return _clamp(score)


def _release_track_count(release: Mapping[str, Any]) -> int:
    tracks = release.get("tracks") or release.get("tracklist") or []
    if isinstance(tracks, Sequence) and not isinstance(tracks, (str, bytes)) and tracks:
        return len(tracks)
    release_type = str(release.get("release_type") or release.get("type") or "single").lower()
    return {"single": 1, "ep": 6, "album": 12}.get(release_type, 1)


def build_repertoire_snapshot(releases: Optional[Sequence[Mapping[str, Any]]]) -> Dict[str, Any]:
    rows = [dict(row) for row in (releases or []) if str(row.get("status") or "released") == "released"]
    if not rows:
        return {
            "version": FESTIVAL_PREPARATION_MODEL,
            "release_count": 0,
            "available_tracks": 0,
            "setlist_tracks": 0,
            "average_quality": 0.0,
            "weekly_streams": 0,
            "catalog_streams": 0,
            "hit_count": 0,
            "strength": 12.0,
            "reasons": ["Sem repertório lançado suficiente; o set depende de material inicial"],
        }

    qualities: List[float] = []
    weekly_streams = 0
    catalog_streams = 0
    tracks = 0
    hit_count = 0
    for row in rows:
        qualities.append(_quality_100(row.get("avg_quality") or row.get("quality") or row.get("overall_quality"), 50.0))
        weekly = max(0, _safe_int(row.get("weekly_streams") or row.get("streams_this_week"), 0))
        total = max(0, _safe_int(row.get("total_streams"), 0))
        weekly_streams += weekly
        catalog_streams += total
        tracks += _release_track_count(row)
        if weekly >= 50_000 or total >= 5_000_000:
            hit_count += 1

    avg_quality = sum(qualities) / max(1, len(qualities))
    setlist_tracks = min(22, max(1, tracks))
    breadth = _clamp(setlist_tracks * 5.2)
    weekly_signal = _log_score(weekly_streams, scale=11.5)
    catalog_signal = _log_score(catalog_streams, scale=8.5)
    hit_signal = _clamp(hit_count * 12.0)
    strength = _clamp(avg_quality * 0.38 + breadth * 0.22 + weekly_signal * 0.18 + catalog_signal * 0.14 + hit_signal * 0.08)
    reasons = [
        f"{setlist_tracks} faixa(s) disponíveis para o set",
        f"Qualidade média de repertório {avg_quality:.1f}/100",
    ]
    if hit_count:
        reasons.append(f"{hit_count} faixa(s) com prova real de hit ou catálogo")
    return {
        "version": FESTIVAL_PREPARATION_MODEL,
        "release_count": len(rows),
        "available_tracks": tracks,
        "setlist_tracks": setlist_tracks,
        "average_quality": round(avg_quality, 2),
        "weekly_streams": weekly_streams,
        "catalog_streams": catalog_streams,
        "hit_count": hit_count,
        "strength": round(strength, 2),
        "reasons": reasons,
    }


def build_preparation_plan(
    artist: Mapping[str, Any],
    event: Mapping[str, Any],
    *,
    current_week: int,
    releases: Optional[Sequence[Mapping[str, Any]]] = None,
) -> Dict[str, Any]:
    """Create an auditable preparation plan at booking time.

    Explicit future rehearsal actions can overwrite ``rehearsal_sessions``,
    ``production_readiness`` and ``setlist_locked`` without changing this
    contract. Until such UI exists, lead time and real skills provide the
    conservative automatic baseline.
    """
    existing = dict(event.get("preparation") or {})
    event_week = _safe_int(event.get("event_week"), current_week)
    lead_weeks = max(0, event_week - _safe_int(current_week, 1))
    skills = dict(artist.get("skills") or {})
    performance = _clamp(_safe_float(skills.get("performance")))
    vocals = _clamp(_safe_float(skills.get("vocals")))
    charisma = _clamp(_safe_float(skills.get("charisma")))
    business = _clamp(_safe_float(skills.get("business")))
    repertoire = build_repertoire_snapshot(releases)
    terms = dict(event.get("accepted_contract_terms") or event.get("negotiated_offer") or event.get("contract_terms_snapshot") or {})
    required_rehearsals = max(0, _safe_int(terms.get("rehearsal_sessions"), 2))

    rehearsal_sessions = max(0, _safe_int(existing.get("rehearsal_sessions"), min(8, max(required_rehearsals, min(8, max(1, lead_weeks))))))
    production_readiness = _clamp(_safe_float(
        existing.get("production_readiness"),
        30.0 + min(8, lead_weeks) * 4.0 + performance * 0.16 + business * 0.08,
    ))
    setlist_locked = bool(existing.get("setlist_locked", lead_weeks >= 2 and repertoire.get("setlist_tracks", 0) >= 1))
    preparation_score = _clamp(
        rehearsal_sessions * 6.0
        + production_readiness * 0.34
        + performance * 0.16
        + vocals * 0.08
        + charisma * 0.06
        + _safe_float(repertoire.get("strength")) * 0.18
        + (6.0 if setlist_locked else 0.0)
    )
    return {
        "version": FESTIVAL_PREPARATION_MODEL,
        "created_week": _safe_int(existing.get("created_week"), current_week),
        "event_week": event_week,
        "lead_weeks": lead_weeks,
        "rehearsal_sessions": rehearsal_sessions,
        "production_readiness": round(production_readiness, 2),
        "setlist_locked": setlist_locked,
        "repertoire": repertoire,
        "score": round(preparation_score, 2),
        "automatic_baseline": not bool(existing),
        "required_rehearsal_sessions": required_rehearsals,
        "soundcheck_required": bool(terms.get("soundcheck_required", True)),
        "mandatory_interviews": _safe_int(terms.get("mandatory_interviews"), 0),
        "image_rights_scope": terms.get("image_rights_scope") or "edition_only",
        "binding_obligations": list(event.get("binding_contract_obligations") or []),
        "contract_driven": bool(terms),
        "manager_system_active": False,
    }


def player_schedule_entry(event: Mapping[str, Any], artist_id: Any = None) -> Dict[str, Any]:
    schedule = dict(event.get("schedule") or (event.get("festival") or {}).get("schedule") or {})
    artist_id = artist_id or event.get("artist_id")
    candidates: Iterable[Mapping[str, Any]] = schedule.get("entries") or []
    for row in candidates:
        if row.get("is_player") or str(row.get("artist_type") or "") == "player":
            return dict(row)
        if artist_id and str(row.get("artist_id") or "") == str(artist_id):
            return dict(row)
    return {}


def time_demand_factor(start_minutes: Any) -> float:
    minute = _safe_int(start_minutes, 18 * 60)
    if minute < 15 * 60:
        return 0.68
    if minute < 17 * 60:
        return 0.78
    if minute < 19 * 60:
        return 0.88
    if minute < 21 * 60:
        return 0.97
    if minute < 23 * 60 + 30:
        return 1.04
    return 0.92


def build_stage_context(event: Mapping[str, Any], *, artist_id: Any = None) -> Dict[str, Any]:
    billing = billing_profile(event.get("billing"))
    schedule = dict(event.get("schedule") or (event.get("festival") or {}).get("schedule") or {})
    entry = player_schedule_entry(event, artist_id=artist_id)
    stages = list(schedule.get("stages") or [])
    stage_id = str(entry.get("stage_id") or "main-stage")
    stage_index = next((idx for idx, stage in enumerate(stages) if str(stage.get("id")) == stage_id), 0)
    stage_factor = STAGE_ORDER_FACTORS[min(stage_index, len(STAGE_ORDER_FACTORS) - 1)]
    daily_capacity = max(40, _safe_int(event.get("capacity"), 200))
    slot_share = _safe_float(billing.get("stage_share"), 0.23)
    stage_capacity = max(40, min(daily_capacity, int(round(daily_capacity * slot_share * stage_factor))))
    start_minutes = _safe_int(entry.get("start_minutes"), 18 * 60)
    time_factor = time_demand_factor(start_minutes) * _safe_float(billing.get("time_bias"), 1.0)
    duration = _safe_int(entry.get("duration_minutes"), _safe_int(billing.get("set_minutes"), 50))
    return {
        "version": FESTIVAL_PERFORMANCE_RUNTIME_VERSION,
        "schedule_entry": entry,
        "stage_id": stage_id,
        "stage_name": entry.get("stage_name") or "PALCO PRINCIPAL",
        "stage_index": stage_index,
        "daily_festival_capacity": daily_capacity,
        "stage_capacity": stage_capacity,
        "start_minutes": start_minutes,
        "start_time": entry.get("start_time") or event.get("start_time") or f"{start_minutes // 60:02d}:{start_minutes % 60:02d}",
        "time_demand_factor": round(time_factor, 4),
        "duration_minutes": duration,
        "billing": billing,
    }


def _market_popularity(artist: Mapping[str, Any], market: str) -> float:
    return _clamp(_safe_float((artist.get("regional_popularity") or {}).get(market), 0.0))


def _audience_strength(artist: Mapping[str, Any]) -> float:
    listeners = _log_score(artist.get("current_monthly_listeners") or artist.get("monthly_listeners"), scale=10.5)
    fans = _log_score(artist.get("fans"), scale=8.0)
    weekly = _log_score(artist.get("weekly_streams") or artist.get("streams_this_week"), scale=9.0)
    return _clamp(listeners * 0.50 + fans * 0.28 + weekly * 0.22)


def calculate_festival_performance(
    artist: Mapping[str, Any],
    event: Mapping[str, Any],
    *,
    week: int,
    releases: Optional[Sequence[Mapping[str, Any]]] = None,
    preparation: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Calculate stage-aware audience, show quality and proportional effects."""
    billing = billing_profile(event.get("billing"))
    stage = build_stage_context(event, artist_id=artist.get("id") or event.get("artist_id"))
    prep = dict(preparation or event.get("preparation") or build_preparation_plan(
        artist, event, current_week=max(1, _safe_int(event.get("accepted_week") or event.get("applied_week"), week)), releases=releases,
    ))
    if not prep.get("repertoire"):
        prep["repertoire"] = build_repertoire_snapshot(releases)
    repertoire = dict(prep.get("repertoire") or {})

    skills = dict(artist.get("skills") or {})
    performance = _clamp(_safe_float(skills.get("performance")))
    vocals = _clamp(_safe_float(skills.get("vocals")))
    charisma = _clamp(_safe_float(skills.get("charisma")))
    live_skill = _clamp(performance * 0.50 + vocals * 0.28 + charisma * 0.22)
    energy_available = _clamp(_safe_float(artist.get("current_energy"), 100.0))
    energy_required = max(5, _safe_int(event.get("energy_cost"), 18))
    energy_readiness = _clamp((energy_available / max(1.0, energy_required)) * 72.0 + energy_available * 0.28)
    fatigue_penalty = max(0.0, energy_required - energy_available) * 1.10
    market = str(event.get("market") or artist.get("home_market") or "USA")
    market_pop = _market_popularity(artist, market)
    audience = _audience_strength(artist)
    hype = _clamp(_safe_float(artist.get("hype")))
    reputation = _clamp(_safe_float(artist.get("reputation"), 50.0))
    prep_score = _clamp(_safe_float(prep.get("score"), 30.0))
    repertoire_score = _clamp(_safe_float(repertoire.get("strength"), 12.0))
    variance = (_stable_unit(artist.get("id"), event.get("id"), week, salt="show-quality") - 0.5) * 8.0

    quality_score = _clamp(
        live_skill * 0.31
        + repertoire_score * 0.20
        + prep_score * 0.19
        + energy_readiness * 0.12
        + reputation * 0.07
        + hype * 0.05
        + market_pop * 0.04
        + audience * 0.02
        + variance
        - fatigue_penalty
    )

    demand_score = _clamp(
        audience * 0.34
        + market_pop * 0.20
        + hype * 0.13
        + reputation * 0.10
        + repertoire_score * 0.11
        + quality_score * 0.12
    )
    occupancy_floor = {"emerging": 0.10, "secondary": 0.14, "main": 0.18, "headliner": 0.24}.get(str(billing.get("id")), 0.10)
    time_factor = _safe_float(stage.get("time_demand_factor"), 1.0)
    occupancy = _clamp(
        occupancy_floor + (demand_score / 100.0) * 0.74 * time_factor,
        occupancy_floor,
        0.99,
    )
    stage_capacity = max(40, _safe_int(stage.get("stage_capacity"), 200))
    attendance = max(20, min(stage_capacity, int(round(stage_capacity * occupancy))))

    if quality_score >= 82:
        grade, kind = "breakout", "festival_performance_breakout"
    elif quality_score >= 64:
        grade, kind = "strong", "festival_performance_strong"
    elif quality_score >= 44:
        grade, kind = "solid", "festival_performance_solid"
    else:
        grade, kind = "rough", "festival_performance_rough"

    # The signed guarantee is contractual money and must never be scaled by billing.
    # Billing only scales variable career impact and merchandising upside.
    impact_multiplier = _safe_float(billing.get("reward_multiplier"), 0.62)
    prestige = _safe_float(billing.get("prestige"), 0.55)
    quality_multiplier = 0.68 + quality_score / 125.0
    contract_guarantee = max(0, _safe_int(
        (event.get("accepted_contract_terms") or event.get("contract_terms_snapshot") or {}).get("guarantee"),
        _safe_int(event.get("guarantee"), 0),
    ))
    guarantee_paid = contract_guarantee
    merch_bonus = int(round(attendance * (0.48 + prestige * 0.48) * quality_multiplier * max(0.55, impact_multiplier)))
    total_payout = guarantee_paid + merch_bonus
    fans_gained = int(round(attendance * (0.018 + quality_score / 1050.0) * impact_multiplier))
    temporary_listener_gain = int(round(attendance * (0.52 + prestige * 0.72) * quality_multiplier))
    stream_boost = int(round(attendance * (0.42 + repertoire_score / 68.0) * impact_multiplier * quality_multiplier))
    hype_gain = round(max(0.0, (quality_score - 36.0) / 11.5 + prestige * 2.2), 2)
    reputation_gain = round(max(-1.5, (quality_score - 48.0) / 20.0 + prestige * 0.9), 2)
    market_gain = round(max(0.02, (attendance / max(100.0, stage_capacity)) * (0.28 + prestige * 0.70)), 3)
    prestige_points = round(max(0.0, quality_score * prestige * (attendance / max(100.0, stage_capacity))), 2)
    if grade == "rough":
        hype_gain = round(hype_gain * 0.25, 2)
        reputation_gain = min(0.0, reputation_gain)
        stream_boost = int(stream_boost * 0.45)

    reasons = [
        f"Público limitado pelo {stage.get('stage_name')} ({stage_capacity:,} lugares úteis)",
        f"Horário {stage.get('start_time') or stage.get('start_minutes')} aplicou fator de demanda {time_factor:.2f}",
        f"Billing {billing.get('label')} aplicou multiplicador {impact_multiplier:.2f} apenas aos impactos variáveis",
        f"Cachê contratual de {contract_guarantee:,} foi preservado integralmente",
        f"Qualidade do show combina skills, repertório, energia e preparação ({quality_score:.1f}/100)",
    ]
    return {
        "festival_performance_runtime_version": FESTIVAL_PERFORMANCE_RUNTIME_VERSION,
        "outcome_model": FESTIVAL_PERFORMANCE_OUTCOME_MODEL,
        "week": int(week),
        "kind": kind,
        "grade": grade,
        "score": round(quality_score, 2),
        "quality_score": round(quality_score, 2),
        "demand_score": round(demand_score, 2),
        "billing": str(billing.get("billing")),
        "billing_contract": billing,
        "stage_context": stage,
        "preparation": prep,
        "repertoire": repertoire,
        "attendance": attendance,
        "capacity": stage_capacity,
        "festival_daily_capacity": _safe_int(stage.get("daily_festival_capacity"), stage_capacity),
        "occupancy_rate": round(attendance / max(1, stage_capacity), 4),
        "guarantee": guarantee_paid,
        "base_guarantee": contract_guarantee,
        "contract_guarantee": contract_guarantee,
        "guarantee_paid": guarantee_paid,
        "contract_guarantee_paid_in_full": guarantee_paid == contract_guarantee,
        "billing_impact_multiplier": round(impact_multiplier, 4),
        "merch_bonus": merch_bonus,
        "variable_bonus": merch_bonus,
        "total_payout": total_payout,
        "fans_gained": fans_gained,
        "temporary_listener_gain": temporary_listener_gain,
        "stream_boost": stream_boost,
        "hype_gain": hype_gain,
        "reputation_gain": reputation_gain,
        "market_popularity_gain": market_gain,
        "festival_prestige_points": prestige_points,
        "energy_cost": energy_required,
        "energy_available": round(energy_available, 2),
        "energy_readiness": round(energy_readiness, 2),
        "fatigue_penalty": round(fatigue_penalty, 2),
        "signals": {
            "live_skill": round(live_skill, 2),
            "performance": round(performance, 2),
            "vocals": round(vocals, 2),
            "charisma": round(charisma, 2),
            "audience_strength": round(audience, 2),
            "market_popularity": round(market_pop, 2),
            "hype": round(hype, 2),
            "reputation": round(reputation, 2),
            "preparation": round(prep_score, 2),
            "repertoire": round(repertoire_score, 2),
        },
        "reasons": reasons,
        "idempotency_key": f"festival-performance:{event.get('id')}:{event.get('event_week')}",
    }


def _lineup_rows(lineup: Mapping[str, Any]) -> Iterable[Dict[str, Any]]:
    for slot in ("headliner", "subheadliner", "featured", "discovery"):
        for row in list(lineup.get(slot) or []):
            yield {**dict(row), "slot": row.get("slot") or slot}


def build_edition_closure(edition: Mapping[str, Any], *, closed_week: int) -> Dict[str, Any]:
    """Freeze final edition history even when the player did not perform."""
    lineup = dict(edition.get("lineup") or {})
    schedule = dict(edition.get("schedule") or {})
    brand = dict(edition.get("brand") or {})
    audience_truth = festival_truth_contract.audience_contract(brand, schedule=schedule)
    capacity = max(100, _safe_int(audience_truth.get("daily_capacity"), 10_000))
    duration_days = max(1, _safe_int(audience_truth.get("total_event_days"), 1))
    rows = list(_lineup_rows(lineup))
    highlights: List[Dict[str, Any]] = []
    for row in rows:
        snapshot = dict(row.get("booking_snapshot") or {})
        booking_score = _safe_float(row.get("booking_score") or snapshot.get("commercial_score"), 45.0)
        slot = str(row.get("slot") or "featured")
        slot_bonus = {"headliner": 22.0, "subheadliner": 14.0, "featured": 7.0, "discovery": 1.0}.get(slot, 0.0)
        score = _clamp(booking_score * 0.72 + slot_bonus + (_stable_unit(edition.get("id"), row.get("npc_id") or row.get("artist_name"), salt="edition-highlight") - 0.5) * 10.0)
        highlights.append({
            "artist_id": row.get("artist_id") or row.get("npc_id"),
            "npc_id": row.get("npc_id"),
            "artist_name": row.get("artist_name") or row.get("name"),
            "slot": slot,
            "score": round(score, 2),
            "is_player": bool(row.get("is_player")),
        })
    highlights.sort(key=lambda row: (-_safe_float(row.get("score")), str(row.get("artist_name") or "")))
    attendance_factor = 0.92 + _stable_unit(edition.get("id"), closed_week, salt="edition-attendance") * 0.12
    projected_attendance = _safe_int(audience_truth.get("projected_attendance"), capacity * duration_days)
    edition_capacity = _safe_int(audience_truth.get("edition_capacity"), capacity * duration_days)
    total_attendance = max(0, min(edition_capacity, int(round(projected_attendance * attendance_factor))))
    realized_audience_truth = {**audience_truth, "realized_attendance": total_attendance, "source": "immutable_edition_closure"}
    player_result = dict(edition.get("player_result") or {})
    return {
        "version": FESTIVAL_EDITION_LIFECYCLE_VERSION,
        "edition_id": edition.get("id"),
        "brand_id": brand.get("id"),
        "festival_name": brand.get("name"),
        "year": edition.get("year"),
        "event_week": edition.get("event_week"),
        "closed_week": int(closed_week),
        "status": "completed",
        "final_lineup": lineup,
        "final_schedule": schedule,
        "artist_count": len(rows),
        "headliners": [row.get("artist_name") or row.get("name") for row in lineup.get("headliner") or []],
        "total_attendance": total_attendance,
        "realized_attendance": total_attendance,
        "projected_attendance": projected_attendance,
        "average_daily_attendance": int(round(total_attendance / duration_days)),
        "festival_capacity_per_day": capacity,
        "edition_capacity": edition_capacity,
        "duration_days": duration_days,
        "audience_truth": realized_audience_truth,
        "highlights": highlights[:8],
        "player_result": player_result,
        "immutable_history": True,
    }


def lifecycle_state(edition: Mapping[str, Any], *, current_week: int) -> str:
    event_week = _safe_int(edition.get("event_week"), 0)
    status = str(edition.get("status") or "announced")
    if status in {"completed", "archived"} or edition.get("edition_result"):
        return "archived"
    if current_week < event_week:
        return "announced"
    if current_week == event_week:
        return "live"
    return "ready_to_archive"
