"""Festival application, competition and negotiation intelligence — Sprint 3.0D4.

Pure and deterministic rules used by the Events/Festival Agent.  This module
never writes to Mongo and never replaces Core Reality facts.

It turns a player application into a ranked competition against actual NPC
candidates, exposes the cutoff and available slots, evaluates manual contract
counters and maintains a small, auditable festival relationship model.
"""
from __future__ import annotations

import hashlib
import math
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

import festival_legacy_runtime

D4_INTELLIGENCE_VERSION = "3.0D4-player-booking-negotiation-intelligence-v1"
APPLICATION_COMPETITION_MODEL = "3.0D4-ranked-candidate-slot-competition-v1"
NEGOTIATION_MODEL = "3.0D4-manual-counter-offer-v1"
FESTIVAL_RELATIONSHIP_MODEL = "3.0D4-festival-promoter-relationship-v1"

BILLING_ORDER = {
    "Opening Slot": 0,
    "Rising Stage": 1,
    "Featured Set": 2,
    "Main Stage": 3,
    "Headliner": 4,
}
BILLING_BY_INDEX = {value: key for key, value in BILLING_ORDER.items()}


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


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, float(value)))


def _stable_unit(*parts: Any, salt: str = "festival-d4") -> float:
    raw = "|".join(str(part) for part in parts) + f"|{salt}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:14]
    return int(digest, 16) / float(0xFFFFFFFFFFFFFF)


def relationship_state(score: Any) -> str:
    value = _safe_float(score)
    if value <= -25:
        return "strained"
    if value < 5:
        return "unknown"
    if value < 25:
        return "noticed"
    if value < 50:
        return "interested"
    if value < 75:
        return "trusted"
    return "preferred"


def relationship_snapshot(
    artist: Mapping[str, Any],
    festival_id: str,
    *,
    week: int,
) -> Dict[str, Any]:
    relationships = artist.get("festival_relationships") or {}
    row = dict(relationships.get(str(festival_id)) or {}) if isinstance(relationships, Mapping) else {}
    reputation_map = artist.get("festival_reputation_by_brand") or {}
    reputation_seed = _safe_float(reputation_map.get(str(festival_id)), 0.0) if isinstance(reputation_map, Mapping) else 0.0
    score = _clamp(_safe_float(row.get("score"), reputation_seed), -40.0, 100.0)
    return {
        "version": FESTIVAL_RELATIONSHIP_MODEL,
        "memory_version": row.get("memory_version") or festival_legacy_runtime.FESTIVAL_LEGACY_VERSION,
        "performance_memory_model": row.get("performance_memory_model") or festival_legacy_runtime.FESTIVAL_RELATIONSHIP_MEMORY_MODEL,
        "festival_id": str(festival_id),
        "score": round(score, 2),
        "state": relationship_state(score),
        "applications": _safe_int(row.get("applications")),
        "accepted_count": _safe_int(row.get("accepted_count")),
        "completed_count": _safe_int(row.get("completed_count")),
        "declined_count": _safe_int(row.get("declined_count")),
        "late_withdrawals": _safe_int(row.get("late_withdrawals")),
        "no_shows": _safe_int(row.get("no_shows")),
        "last_interaction_week": _safe_int(row.get("last_interaction_week")),
        "last_performance_grade": row.get("last_performance_grade"),
        "performance_history": list(row.get("performance_history") or []),
        "performance_history_count": _safe_int(row.get("performance_history_count") or row.get("completed_count")),
        "grade_counts": dict(row.get("grade_counts") or {}),
        "average_performance_score": round(_safe_float(row.get("average_performance_score")), 2),
        "best_performance": dict(row.get("best_performance") or {}),
        "worst_performance": dict(row.get("worst_performance") or {}),
        "highest_attendance_performance": dict(row.get("highest_attendance_performance") or {}),
        "last_performance": dict(row.get("last_performance") or {}),
        "last_billing": row.get("last_billing"),
        "last_billing_rank": _safe_int(row.get("last_billing_rank")),
        "best_billing_rank": _safe_int(row.get("best_billing_rank")),
        "billing_trajectory": dict(row.get("billing_trajectory") or {}),
        "legacy_points": round(_safe_float(row.get("legacy_points")), 2),
        "prestige_tier": row.get("prestige_tier") or festival_legacy_runtime.relationship_prestige_tier(row.get("legacy_points"), score),
        "iconic_performances": _safe_int(row.get("iconic_performances")),
        "strong_performances": _safe_int(row.get("strong_performances")),
        "poor_performances": _safe_int(row.get("poor_performances")),
        "memory_digest": row.get("memory_digest"),
        "snapshot_week": int(week),
    }


def relationship_delta(
    action: str,
    *,
    grade: Optional[str] = None,
    weeks_until_event: Optional[int] = None,
) -> float:
    action = str(action or "").lower()
    if action == "application":
        return 0.5
    if action == "application_accepted":
        return 3.0
    if action == "application_rejected":
        return 0.0
    if action == "invite_declined":
        return -1.0
    if action == "counter_accepted":
        return 1.0
    if action == "institution_counter":
        return 0.0
    if action == "counter_rejected":
        return -0.5
    if action == "completed":
        return {
            "iconic": 14.0,
            "strong": 9.0,
            "solid": 5.0,
            "mixed": 1.0,
            "poor": -6.0,
        }.get(str(grade or "").lower(), 3.0)
    if action == "withdrawal":
        remaining = _safe_int(weeks_until_event, 0)
        if remaining <= 0:
            return -24.0
        if remaining <= 2:
            return -14.0
        return -5.0
    if action == "no_show":
        return -30.0
    return 0.0


def application_slots(event: Mapping[str, Any], billing: str) -> Dict[str, int]:
    tier = max(1, min(5, _safe_int(event.get("tier"), 1)))
    explicit = event.get("application_slots") or {}
    if isinstance(explicit, Mapping) and billing in explicit:
        total = max(1, _safe_int(explicit.get(billing), 1))
    else:
        # Premium festivals have fewer curatorial openings. Lower-tier events
        # can accept more applicants without making selection automatic.
        base = {1: 4, 2: 3, 3: 2, 4: 2, 5: 1}.get(tier, 1)
        billing_index = BILLING_ORDER.get(str(billing), 0)
        total = max(1, base - max(0, billing_index - 1))
    reserved = max(0, _safe_int(event.get("application_slots_reserved"), 0))
    return {"total": total, "reserved": min(total, reserved), "available": max(0, total - reserved)}


def npc_candidate_score(
    npc: Mapping[str, Any],
    event: Mapping[str, Any],
    *,
    week: int,
    target_billing: str,
) -> Optional[Dict[str, Any]]:
    """Return a realistic rival row or ``None`` when the NPC would not apply."""
    if npc.get("background_artist") or npc.get("is_background") or npc.get("public_profile") is False:
        return None
    npc_id = str(npc.get("id") or npc.get("npc_id") or "")
    if not npc_id:
        return None
    tier = max(1, min(5, _safe_int(event.get("tier"), 1)))
    market = str(event.get("market") or "USA")
    regional = npc.get("regional_popularity") or npc.get("market_reach_initial") or {}
    market_strength = _safe_float(regional.get(market), 0.0) if isinstance(regional, Mapping) else 0.0
    listeners = max(0.0, _safe_float(npc.get("current_monthly_listeners") or npc.get("monthly_listeners")))
    audience = _clamp(math.log10(listeners + 1.0) * 12.0)
    heat = _clamp(_safe_float(npc.get("current_heat") or npc.get("hype") or npc.get("popularity")))
    legacy = _clamp(_safe_float(npc.get("legacy_score_seed") or npc.get("legacy")))
    momentum = _clamp(_safe_float(npc.get("listener_momentum") or npc.get("release_momentum")))
    popularity = _clamp(_safe_float(npc.get("popularity")))
    home_market = str(npc.get("home_market") or "")
    market_bonus = 8.0 if home_market == market else 0.0

    genres = {
        str(npc.get("main_genre") or npc.get("primary_genre") or "").lower(),
        *[str(value).lower() for value in (npc.get("secondary_genres") or [])],
    }
    festival_genres = {str(value).lower() for value in ((event.get("festival") or {}).get("genres") or event.get("genres") or [])}
    genre_fit = 1.0 if not festival_genres else (1.0 if genres & festival_genres else 0.55)

    desired = max(0, min(4, tier - 1))
    candidate_level = 0
    if audience >= 85 or legacy >= 90:
        candidate_level = 4
    elif audience >= 68 or heat >= 78:
        candidate_level = 3
    elif audience >= 48 or heat >= 55:
        candidate_level = 2
    elif audience >= 25 or heat >= 32:
        candidate_level = 1
    mismatch = abs(candidate_level - desired)
    # Artists far above a tiny showcase or far below a legendary festival do
    # not enter the applicant pool merely because they exist in the roster.
    if mismatch >= 3:
        return None

    interest = _stable_unit(npc_id, event.get("id"), week, salt="candidate-interest")
    interest_threshold = 0.42 + tier * 0.04
    if home_market == market:
        interest_threshold += 0.12
    if interest > min(0.92, interest_threshold):
        return None

    availability = _stable_unit(npc_id, event.get("event_week"), salt="candidate-availability")
    if availability > 0.90:
        return None

    score = _clamp(
        audience * 0.30
        + heat * 0.22
        + market_strength * 0.16
        + momentum * 0.12
        + popularity * 0.08
        + legacy * 0.06
        + market_bonus
    )
    score *= genre_fit
    score -= mismatch * 5.0
    score += (_stable_unit(npc_id, event.get("id"), salt="candidate-curation") - 0.5) * 6.0
    score = _clamp(score)
    return {
        "candidate_id": npc_id,
        "candidate_name": npc.get("display_name") or npc.get("name") or npc.get("dev_name") or "Artist",
        "candidate_type": "npc",
        "score": round(score, 2),
        "market_strength": round(market_strength, 2),
        "current_heat": round(heat, 2),
        "audience_score": round(audience, 2),
        "genre_fit": round(genre_fit, 2),
        "available": True,
        "target_billing": target_billing,
    }


def build_competition_snapshot(
    *,
    artist_id: str,
    player_score: float,
    event: Mapping[str, Any],
    billing: str,
    week: int,
    npc_candidates: Sequence[Mapping[str, Any]],
    relationship: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    relationship = dict(relationship or {})
    relation_score = _safe_float(relationship.get("score"))
    relation_bonus = max(-8.0, min(10.0, relation_score / 8.0))
    history_bonus = min(5.0, _safe_int(relationship.get("completed_count")) * 1.5)
    penalty = min(18.0, _safe_int(relationship.get("late_withdrawals")) * 7.0 + _safe_int(relationship.get("no_shows")) * 14.0)
    adjusted_player_score = _clamp(_safe_float(player_score) + relation_bonus + history_bonus - penalty)

    candidates: List[Dict[str, Any]] = []
    seen = set()
    for raw in npc_candidates or []:
        row = dict(raw)
        candidate_id = str(row.get("candidate_id") or row.get("id") or "")
        if not candidate_id or candidate_id in seen:
            continue
        seen.add(candidate_id)
        if "score" not in row:
            scored = npc_candidate_score(row, event, week=week, target_billing=billing)
            if not scored:
                continue
            row = scored
        candidates.append(row)

    player_row = {
        "candidate_id": str(artist_id),
        "candidate_name": "Player",
        "candidate_type": "player",
        "score": round(adjusted_player_score, 2),
        "base_score": round(_safe_float(player_score), 2),
        "relationship_bonus": round(relation_bonus + history_bonus - penalty, 2),
        "available": True,
        "target_billing": billing,
    }
    ranked = [*candidates, player_row]
    ranked.sort(key=lambda row: (-_safe_float(row.get("score")), str(row.get("candidate_id"))))
    for index, row in enumerate(ranked, start=1):
        row["rank"] = index

    slots = application_slots(event, billing)
    available = max(0, slots["available"])
    player_rank = next((row["rank"] for row in ranked if row.get("candidate_type") == "player"), len(ranked))
    cutoff_index = max(0, min(len(ranked) - 1, available - 1)) if ranked and available else None
    cutoff_score = _safe_float(ranked[cutoff_index].get("score")) if cutoff_index is not None else 101.0
    selected = bool(available > 0 and player_rank <= available)
    gap = adjusted_player_score - cutoff_score

    reasons = [
        f"Você ficou em #{player_rank} entre {len(ranked)} candidatos avaliados",
        f"A equipe tinha {available} vaga(s) aberta(s) para {billing}",
    ]
    if relation_bonus + history_bonus > 0:
        reasons.append("Seu histórico com o festival melhorou a força da candidatura")
    if penalty > 0:
        reasons.append("Desistências ou no-shows anteriores reduziram sua prioridade")
    if selected:
        reasons.append("Seu score ficou dentro do corte real da curadoria")
    else:
        reasons.append(f"O corte ficou {abs(gap):.1f} ponto(s) acima da sua candidatura")

    public_rivals = [
        {
            "rank": row.get("rank"),
            "candidate_type": row.get("candidate_type"),
            "candidate_name": row.get("candidate_name") if row.get("candidate_type") == "player" else "Outro artista",
            "score": row.get("score"),
        }
        for row in ranked[: min(8, len(ranked))]
    ]
    return {
        "version": D4_INTELLIGENCE_VERSION,
        "model": APPLICATION_COMPETITION_MODEL,
        "snapshot_locked": True,
        "snapshot_week": int(week),
        "event_id": event.get("id"),
        "billing": billing,
        "candidate_count": len(ranked),
        "available_slots": available,
        "total_application_slots": slots["total"],
        "player_rank": int(player_rank),
        "player_score": round(adjusted_player_score, 2),
        "base_player_score": round(_safe_float(player_score), 2),
        "cutoff_score": round(cutoff_score, 2),
        "score_gap": round(gap, 2),
        "selected": selected,
        "relationship": relationship,
        "reasons": reasons,
        "ranked_preview": public_rivals,
        "candidate_digest": hashlib.sha256(
            "|".join(f"{row.get('candidate_id')}:{row.get('score')}" for row in ranked).encode("utf-8")
        ).hexdigest()[:20],
    }


def allowed_counter_bounds(event: Mapping[str, Any]) -> Dict[str, Any]:
    guarantee = max(0, _safe_int(event.get("guarantee")))
    billing = str(event.get("billing") or "Opening Slot")
    billing_index = BILLING_ORDER.get(billing, 0)
    duration = max(20, _safe_int(event.get("set_duration_minutes"), 45 + billing_index * 10))
    tier = max(1, min(5, _safe_int(event.get("tier"), 1)))
    return {
        "guarantee": {
            "current": guarantee,
            "minimum": max(0, int(guarantee * 0.90)),
            "maximum": max(guarantee + 250, int(guarantee * (1.15 + tier * 0.03))),
        },
        "billing": {
            "current": billing,
            "minimum_index": max(0, billing_index - 1),
            "maximum_index": min(4, billing_index + (1 if tier >= 3 else 0)),
            "options": [BILLING_BY_INDEX[index] for index in range(max(0, billing_index - 1), min(4, billing_index + 1) + 1)],
        },
        "duration_minutes": {
            "current": duration,
            "minimum": max(20, duration - 15),
            "maximum": duration + (15 if tier >= 2 else 5),
        },
        "production_support": {"current": bool(event.get("production_support")), "allowed": tier >= 2},
        "travel_support": {"current": bool(event.get("travel_support")), "allowed": tier >= 2},
        "priority": {"current": str(event.get("priority") or "standard"), "options": ["standard", "featured_promotion"] if tier >= 3 else ["standard"]},
    }


def evaluate_counter_offer(
    artist: Mapping[str, Any],
    event: Mapping[str, Any],
    proposal: Mapping[str, Any],
    *,
    week: int,
    relationship: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    relationship = dict(relationship or {})
    bounds = allowed_counter_bounds(event)
    current_guarantee = _safe_int(bounds["guarantee"]["current"])
    requested_guarantee = _safe_int(proposal.get("guarantee"), current_guarantee)
    requested_billing = str(proposal.get("billing") or bounds["billing"]["current"])
    requested_duration = _safe_int(proposal.get("duration_minutes"), bounds["duration_minutes"]["current"])
    requested_production = bool(proposal.get("production_support", bounds["production_support"]["current"]))
    requested_travel = bool(proposal.get("travel_support", bounds["travel_support"]["current"]))
    requested_priority = str(proposal.get("priority") or bounds["priority"]["current"])

    blockers: List[str] = []
    if requested_guarantee > _safe_int(bounds["guarantee"]["maximum"]):
        blockers.append("guarantee_above_promoter_budget")
    requested_billing_index = BILLING_ORDER.get(requested_billing, -1)
    if requested_billing_index < _safe_int(bounds["billing"]["minimum_index"]) or requested_billing_index > _safe_int(bounds["billing"]["maximum_index"]):
        blockers.append("billing_outside_available_range")
    if requested_duration < _safe_int(bounds["duration_minutes"]["minimum"]) or requested_duration > _safe_int(bounds["duration_minutes"]["maximum"]):
        blockers.append("duration_outside_schedule_window")
    if requested_production and not bounds["production_support"]["allowed"]:
        blockers.append("production_support_unavailable")
    if requested_travel and not bounds["travel_support"]["allowed"]:
        blockers.append("travel_support_unavailable")
    if requested_priority not in bounds["priority"]["options"]:
        blockers.append("priority_unavailable")

    artist_strength = _clamp(
        _safe_float((event.get("eligibility") or {}).get("score"))
        or _safe_float(artist.get("core_reality_stage_score"))
        or _safe_float(artist.get("fame"))
    )
    relation = _safe_float(relationship.get("score"))
    leverage = _clamp(artist_strength * 0.72 + max(-20.0, relation) * 0.18 + _safe_float(artist.get("reputation"), 50.0) * 0.10)

    guarantee_raise_pct = 0.0 if current_guarantee <= 0 else max(0.0, (requested_guarantee - current_guarantee) / current_guarantee * 100.0)
    billing_raise = max(0, requested_billing_index - BILLING_ORDER.get(str(bounds["billing"]["current"]), 0))
    concession_cost = guarantee_raise_pct * 0.55 + billing_raise * 13.0
    concession_cost += 6.0 if requested_production and not bounds["production_support"]["current"] else 0.0
    concession_cost += 5.0 if requested_travel and not bounds["travel_support"]["current"] else 0.0
    concession_cost += 5.0 if requested_priority == "featured_promotion" and bounds["priority"]["current"] != "featured_promotion" else 0.0
    concession_cost += max(0, requested_duration - _safe_int(bounds["duration_minutes"]["current"])) * 0.45

    decision_score = leverage - concession_cost
    accepted = not blockers and decision_score >= 34.0
    countered = not blockers and not accepted and decision_score >= 22.0
    if countered:
        compromise_guarantee = min(requested_guarantee, int(current_guarantee + max(0, requested_guarantee - current_guarantee) * 0.50))
        compromise_billing = requested_billing if billing_raise == 0 else str(bounds["billing"]["current"])
        institution_offer = {
            "guarantee": compromise_guarantee,
            "billing": compromise_billing,
            "duration_minutes": min(requested_duration, _safe_int(bounds["duration_minutes"]["current"]) + 5),
            "production_support": requested_production and leverage >= 55,
            "travel_support": requested_travel and leverage >= 50,
            "priority": requested_priority if leverage >= 65 else str(bounds["priority"]["current"]),
        }
    else:
        institution_offer = None

    reasons = [f"Leverage artístico avaliado em {leverage:.1f}", f"Custo da contraproposta avaliado em {concession_cost:.1f}"]
    if relationship_state(relation) in {"trusted", "preferred"}:
        reasons.append("Seu histórico com o festival aumentou a flexibilidade da equipe")
    if blockers:
        reasons.append("A proposta ultrapassou limites reais do orçamento ou da programação")
    elif accepted:
        reasons.append("A equipe aceitou integralmente os novos termos")
    elif countered:
        reasons.append("A equipe recusou parte do pedido e enviou uma oferta intermediária")
    else:
        reasons.append("A equipe manteve a proposta original")

    status = "accepted" if accepted else "institution_counter" if countered else "rejected"
    return {
        "version": D4_INTELLIGENCE_VERSION,
        "model": NEGOTIATION_MODEL,
        "status": status,
        "accepted": accepted,
        "institution_counter": countered,
        "decision_score": round(decision_score, 2),
        "artist_leverage": round(leverage, 2),
        "concession_cost": round(concession_cost, 2),
        "proposal": {
            "guarantee": requested_guarantee,
            "billing": requested_billing,
            "duration_minutes": requested_duration,
            "production_support": requested_production,
            "travel_support": requested_travel,
            "priority": requested_priority,
        },
        "institution_offer": institution_offer,
        "original_offer": {
            "guarantee": current_guarantee,
            "billing": bounds["billing"]["current"],
            "duration_minutes": bounds["duration_minutes"]["current"],
            "production_support": bounds["production_support"]["current"],
            "travel_support": bounds["travel_support"]["current"],
            "priority": bounds["priority"]["current"],
        },
        "bounds": bounds,
        "blockers": blockers,
        "reasons": reasons,
        "evaluated_week": int(week),
    }
