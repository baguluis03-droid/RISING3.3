"""Events / Festival Agent V1.

Sprint 3.0 foundation for live career opportunities.

Authority rules:
- Core Reality Engine defines the artist's real stage, demand and reach.
- Events Agent interprets that truth into eligibility, invitation/application
  chance, billing, attendance, fee, risk and outcome.
- The agent is deterministic, read-only and QA-readable.
- A future Manager Agent may source or negotiate opportunities through the
  explicit ``manager_ready`` contract, but manager bonuses are disabled until
  that system exists.
"""
from __future__ import annotations

import hashlib
import math
from typing import Any, Dict, Mapping, Optional

import festival_performance_runtime
import festival_application_intelligence as festival_d4
import festival_legacy_runtime

from system_agents.agent_contract import (
    AgentAuthority,
    AgentInputContext,
    build_agent_decision,
    validate_agent_decision,
)

# Previous EVENTS_AGENT_VERSION = "3.0D3-events-festival-agent-v2"
EVENTS_AGENT_VERSION = "3.0D4-events-festival-agent-v4+3.0D5.1-truth-economy"
EVENTS_ELIGIBILITY_MODEL = "3.0D4-core-demand-market-relationship-fit-v2"
EVENTS_OUTCOME_MODEL = "3.0-live-performance-outcome-v1"
MANAGER_BRIDGE_VERSION = "3.0-manager-ready-events-contract-v1"

STAGE_INDEX = {
    "unknown": 0,
    "local": 1,
    "emerging": 2,
    "rising": 3,
    "breakthrough": 4,
    "mainstream": 5,
    "superstar": 6,
    "legend": 6,
}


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


def _stable_unit(*parts: Any, salt: str = "events") -> float:
    raw = "|".join(str(p) for p in parts) + f"|{salt}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:14]
    return int(digest, 16) / float(0xFFFFFFFFFFFFFF)


def _stage(entity: Mapping[str, Any], core_snapshot: Optional[Mapping[str, Any]] = None) -> str:
    core_snapshot = core_snapshot or {}
    return str(
        core_snapshot.get("stage")
        or core_snapshot.get("core_reality_stage")
        or entity.get("core_reality_stage")
        or entity.get("career_stage")
        or "unknown"
    ).lower()


def _market_popularity(entity: Mapping[str, Any], market: str) -> float:
    regional = entity.get("regional_popularity") or {}
    try:
        return _clamp(regional.get(market, 0.0))
    except Exception:
        return 0.0


def _audience_score(entity: Mapping[str, Any]) -> float:
    listeners = max(0.0, _safe_float(entity.get("current_monthly_listeners") or entity.get("monthly_listeners")))
    fans = max(0.0, _safe_float(entity.get("fans")))
    weekly = max(0.0, _safe_float(entity.get("weekly_streams") or entity.get("streams_this_week")))
    # Log scaling keeps gigantic audiences from dominating every other signal.
    return _clamp(
        math.log10(listeners + 1.0) * 9.0
        + math.log10(fans + 1.0) * 5.0
        + math.log10(weekly + 1.0) * 3.0,
        0.0,
        100.0,
    )


def _skill_score(entity: Mapping[str, Any]) -> float:
    skills = entity.get("skills") or {}
    performance = _safe_float(skills.get("performance"))
    charisma = _safe_float(skills.get("charisma"))
    business = _safe_float(skills.get("business"))
    vocals = _safe_float(skills.get("vocals"))
    return _clamp(performance * 0.42 + charisma * 0.28 + vocals * 0.18 + business * 0.12)


def evaluate_opportunity(
    artist: Mapping[str, Any],
    event: Mapping[str, Any],
    *,
    week: int,
    core_snapshot: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Evaluate self-application and organic invitation eligibility."""
    core_snapshot = dict(core_snapshot or {})
    stage = _stage(artist, core_snapshot)
    stage_idx = STAGE_INDEX.get(stage, 0)
    event_tier = max(1, min(5, _safe_int(event.get("tier"), 1)))
    min_stage_idx = max(0, _safe_int(event.get("min_stage_index"), event_tier - 1))
    market = str(event.get("market") or artist.get("home_market") or "USA")
    market_pop = _market_popularity(artist, market)
    home_market = str(artist.get("home_market") or "USA")
    home_bonus = 8.0 if market == home_market else 0.0
    audience = _audience_score(artist)
    skills = _skill_score(artist)
    hype = _clamp(_safe_float(artist.get("hype")))
    reputation = _clamp(_safe_float(artist.get("reputation"), 50.0))
    fame = _clamp(_safe_float(artist.get("fame")))
    festival_id = str(
        ((event.get("festival") or {}).get("brand_id"))
        or ((event.get("festival") or {}).get("id"))
        or event.get("festival_brand_id")
        or event.get("template_id")
        or event.get("id")
        or "festival"
    )
    relationship = dict(event.get("relationship_snapshot") or festival_d4.relationship_snapshot(artist, festival_id, week=week))
    relationship_score = _safe_float(relationship.get("score"))
    relationship_bonus = max(-8.0, min(10.0, relationship_score / 8.0))
    completed_count = _safe_int(relationship.get("completed_count"))
    recurrence_bonus = min(5.0, completed_count * 1.5)
    conduct_penalty = min(18.0, _safe_int(relationship.get("late_withdrawals")) * 7.0 + _safe_int(relationship.get("no_shows")) * 14.0)

    stage_component = min(34.0, stage_idx * 6.0)
    score = _clamp(
        stage_component
        + audience * 0.24
        + skills * 0.16
        + market_pop * 0.16
        + hype * 0.08
        + reputation * 0.08
        + fame * 0.08
        + home_bonus
        + relationship_bonus
        + recurrence_bonus
        - conduct_penalty
    )

    application_threshold = _safe_float(event.get("application_threshold"), 10 + event_tier * 14)
    invite_threshold = _safe_float(event.get("invite_threshold"), application_threshold + 18)
    accepts_applications = bool(event.get("accepts_applications", True))
    invite_only = bool(event.get("invite_only", False))
    stage_allowed = stage_idx >= min_stage_idx

    is_monumentum = str(event.get("special_event_type") or ((event.get("festival") or {}).get("special_event_type")) or "") == "monumentum"
    legacy = _clamp(_safe_float(artist.get("legacy_score") or artist.get("legacy_score_base") or artist.get("legacy"), 0.0))
    cultural = _clamp(_safe_float(artist.get("cultural_impact") or artist.get("impact_score") or fame, fame))
    live_reputation = _clamp(skills * 0.70 + reputation * 0.30)
    monumentum_score = _clamp(
        fame * 0.18
        + reputation * 0.16
        + audience * 0.16
        + live_reputation * 0.18
        + hype * 0.10
        + legacy * 0.12
        + cultural * 0.06
        + max(-10.0, min(10.0, relationship_score / 7.5)) * 0.04
        + min(4.0, completed_count * 0.8)
    )

    if is_monumentum:
        # Monumentum is never self-applied. Invitations remain possible for an
        # exceptional non-maxed career, but the threshold is intentionally high.
        accepts_applications = False
        invite_only = True
        application_threshold = 100.0
        invite_threshold = _safe_float(event.get("invite_threshold"), 86.0)
        score = monumentum_score

    can_apply = accepts_applications and not invite_only and stage_allowed and score >= application_threshold
    invited = stage_allowed and score >= invite_threshold
    # Rare deterministic invite above a near-threshold career signal. This is
    # bounded and cannot invite a clearly ineligible artist.
    near_invite = stage_allowed and score >= invite_threshold - 5.0
    if near_invite and not invited:
        invited = _stable_unit(artist.get("id"), event.get("id"), week, salt="organic_invite") < 0.12

    application_chance = _clamp(
        22.0 + (score - application_threshold) * 1.35 - max(0, event_tier - stage_idx) * 7.0,
        3.0,
        92.0,
    )
    if market == home_market:
        application_chance = min(95.0, application_chance + 6.0)

    reasons = []
    blockers = []
    if stage_allowed:
        reasons.append(f"Seu stage no Core ({stage}) atende a faixa de carreira deste evento")
    else:
        blockers.append(f"Exige stage de carreira {min_stage_idx}; seu stage atual é {stage}")
    if market_pop >= 10:
        reasons.append(f"A demanda existente em {market} sustenta esse booking")
    elif market == home_market:
        reasons.append(f"Seu mercado natal dá vantagem local de booking")
    else:
        blockers.append(f"Construa mais audiência em {market}")
    if skills >= 35:
        reasons.append("Performance e carisma sustentam um show convincente")
    elif event_tier >= 3:
        blockers.append("Seu perfil de palco ainda é fraco para um festival competitivo")
    if audience >= 35:
        reasons.append("Sua audiência atual já cria demanda mensurável de ingressos")
    elif event_tier >= 3:
        blockers.append("A demanda de público está abaixo do nível normal deste festival")
    if relationship_score >= 25:
        reasons.append("Seu histórico com esta organização aumenta a prioridade do booking")
    elif relationship_score <= -15:
        blockers.append("A relação com a equipe de booking está fragilizada por decisões anteriores")
    if completed_count > 0:
        reasons.append(f"{completed_count} apresentação(ões) anterior(es) sustentam reincidência de booking")
    if invite_only and not invited:
        blockers.append("Este booking é invite-only sem outreach de manager")
    elif accepts_applications and not can_apply and score < application_threshold:
        blockers.append(f"Score de candidatura {score:.1f} está abaixo de {application_threshold:.1f}")

    base_billing = "Opening Slot"
    if is_monumentum and score >= 96:
        base_billing = "Headliner"
    elif is_monumentum and score >= 90:
        base_billing = "Main Stage"
    elif is_monumentum and score >= 84:
        base_billing = "Featured Set"
    elif is_monumentum and score >= 78:
        base_billing = "Rising Stage"
    elif event_tier >= 5 and score >= 92:
        base_billing = "Headliner"
    elif event_tier >= 4 and score >= 80:
        base_billing = "Main Stage"
    elif event_tier >= 3 and score >= 62:
        base_billing = "Featured Set"
    elif event_tier >= 2 and score >= 42:
        base_billing = "Rising Stage"
    billing_progression = festival_legacy_runtime.billing_progression(
        relationship=relationship,
        base_billing=base_billing,
        eligibility_score=score,
        event_tier=event_tier,
    )
    billing = str(billing_progression.get("recommended_billing") or base_billing)
    if billing_progression.get("changed"):
        reasons.extend(list(billing_progression.get("reasons") or []))

    context = AgentInputContext(
        agent_name="events_agent",
        artist_id=str(artist.get("id") or artist.get("artist_id") or ""),
        week=int(week),
        core_snapshot={
            "stage": stage,
            "core_reality_stage": stage,
            "core_version": core_snapshot.get("core_version") or artist.get("core_model_version") or "core_reality_engine",
            "stage_score": core_snapshot.get("stage_score") or artist.get("core_reality_stage_score"),
        },
        system_context={
            "event_id": event.get("id"),
            "event_tier": event_tier,
            "market": market,
            "application_threshold": application_threshold,
            "invite_threshold": invite_threshold,
            "accepts_applications": accepts_applications,
            "invite_only": invite_only,
            "festival_id": festival_id,
            "relationship_score": round(relationship_score, 2),
            "relationship_state": relationship.get("state"),
        },
    )
    decision = build_agent_decision(
        context=context,
        decision_type="event_booking_eligibility",
        decision="organic_invite" if invited else "self_application" if can_apply else "locked",
        allowed=bool(invited or can_apply),
        score=round(score, 2),
        reasons=reasons or ["A oportunidade é filtrada por demanda real do Core e fit de mercado"],
        payload={
            "can_apply": can_apply,
            "invited": invited,
            "application_chance": round(application_chance, 1),
            "billing": billing,
            "blockers": blockers,
            "market_popularity": round(market_pop, 2),
            "audience_score": round(audience, 2),
            "live_skill_score": round(skills, 2),
            "relationship": relationship,
            "relationship_bonus": round(relationship_bonus + recurrence_bonus - conduct_penalty, 2),
            "billing_progression": billing_progression,
            "festival_legacy_version": festival_legacy_runtime.FESTIVAL_LEGACY_VERSION,
            "monumentum_score": round(monumentum_score, 2) if is_monumentum else None,
            "is_monumentum": is_monumentum,
        },
        authority=AgentAuthority.CORE_REQUIRED,
    )
    warnings = validate_agent_decision(decision)
    return {
        "events_agent_version": EVENTS_AGENT_VERSION,
        "eligibility_model": EVENTS_ELIGIBILITY_MODEL,
        "score": round(score, 2),
        "monumentum_score": round(monumentum_score, 2) if is_monumentum else None,
        "is_monumentum": is_monumentum,
        "can_apply": bool(can_apply),
        "invited": bool(invited),
        "application_chance": round(application_chance, 1),
        "billing": billing,
        "base_billing": base_billing,
        "billing_progression": billing_progression,
        "festival_legacy_version": festival_legacy_runtime.FESTIVAL_LEGACY_VERSION,
        "relationship": relationship,
        "relationship_bonus": round(relationship_bonus + recurrence_bonus - conduct_penalty, 2),
        "reasons": reasons,
        "blockers": blockers,
        "signals": {
            "stage": stage,
            "stage_index": stage_idx,
            "event_tier": event_tier,
            "market": market,
            "market_popularity": round(market_pop, 2),
            "audience_score": round(audience, 2),
            "live_skill_score": round(skills, 2),
            "hype": round(hype, 2),
            "reputation": round(reputation, 2),
            "fame": round(fame, 2),
            "relationship_score": round(relationship_score, 2),
            "relationship_state": relationship.get("state"),
            "completed_festival_bookings": completed_count,
            "festival_prestige_tier": relationship.get("prestige_tier"),
            "average_festival_performance": round(_safe_float(relationship.get("average_performance_score")), 2),
            "billing_progression_model": festival_legacy_runtime.FESTIVAL_BILLING_PROGRESSION_MODEL,
        },
        "manager_ready": {
            "contract_version": MANAGER_BRIDGE_VERSION,
            "manager_can_source": event_tier >= 2,
            "manager_can_negotiate": event_tier >= 3,
            "manager_pitch_enabled": False,
            "future_pitch_bonus_cap": min(20, 4 + event_tier * 3),
            "negotiable_fields": ["guarantee", "billing", "travel_support", "production_support"],
        },
        "decision": decision.as_dict(),
        "warnings": warnings,
    }


def resolve_application(
    artist: Mapping[str, Any],
    event: Mapping[str, Any],
    *,
    week: int,
) -> Dict[str, Any]:
    """Resolve an application from a persisted D4 competition snapshot.

    Legacy saves without a snapshot keep the deterministic bounded roll so old
    pending applications remain resolvable instead of being regenerated.
    """
    competition = dict(event.get("application_competition") or {})
    if competition.get("model") == festival_d4.APPLICATION_COMPETITION_MODEL:
        accepted = bool(competition.get("selected"))
        return {
            "accepted": accepted,
            "reason": "ranked_inside_available_slots" if accepted else "ranked_below_curatorial_cutoff",
            "competition": competition,
            "player_rank": competition.get("player_rank"),
            "candidate_count": competition.get("candidate_count"),
            "available_slots": competition.get("available_slots"),
            "cutoff_score": competition.get("cutoff_score"),
            "score_gap": competition.get("score_gap"),
            "reasons": list(competition.get("reasons") or []),
            "events_agent_version": EVENTS_AGENT_VERSION,
            "application_intelligence_version": festival_d4.D4_INTELLIGENCE_VERSION,
        }
    eligibility = event.get("eligibility") or evaluate_opportunity(artist, event, week=week)
    chance = _clamp(_safe_float(eligibility.get("application_chance"), 5.0), 1.0, 95.0)
    roll = _stable_unit(artist.get("id"), event.get("id"), event.get("applied_week"), salt="application_result") * 100.0
    accepted = roll <= chance
    return {
        "accepted": bool(accepted),
        "chance": round(chance, 1),
        "roll": round(roll, 2),
        "reason": "legacy_booking_team_selected_application" if accepted else "legacy_competitive_lineup_rejected_application",
        "legacy_resolution": True,
        "events_agent_version": EVENTS_AGENT_VERSION,
    }


def evaluate_counter_offer(
    artist: Mapping[str, Any],
    event: Mapping[str, Any],
    proposal: Mapping[str, Any],
    *,
    week: int,
) -> Dict[str, Any]:
    festival_id = str(
        ((event.get("festival") or {}).get("brand_id"))
        or event.get("festival_brand_id")
        or event.get("template_id")
        or event.get("id")
        or "festival"
    )
    relationship = dict(event.get("relationship_snapshot") or festival_d4.relationship_snapshot(artist, festival_id, week=week))
    result = festival_d4.evaluate_counter_offer(artist, event, proposal, week=week, relationship=relationship)
    context = AgentInputContext(
        agent_name="events_agent",
        artist_id=str(artist.get("id") or artist.get("artist_id") or ""),
        week=int(week),
        core_snapshot={
            "stage": _stage(artist),
            "core_reality_stage": _stage(artist),
            "core_version": artist.get("core_model_version") or "core_reality_engine",
        },
        system_context={
            "event_id": event.get("id"),
            "festival_id": festival_id,
            "relationship_score": relationship.get("score"),
            "negotiation_model": festival_d4.NEGOTIATION_MODEL,
        },
    )
    decision = build_agent_decision(
        context=context,
        decision_type="festival_contract_counter_offer",
        decision=str(result.get("status") or "rejected"),
        allowed=bool(result.get("accepted") or result.get("institution_counter")),
        score=_safe_float(result.get("decision_score")),
        reasons=list(result.get("reasons") or []),
        payload=result,
        authority=AgentAuthority.CORE_REQUIRED,
    )
    result["events_agent_version"] = EVENTS_AGENT_VERSION
    result["decision"] = decision.as_dict()
    result["warnings"] = validate_agent_decision(decision)
    return result


def calculate_performance_outcome(
    artist: Mapping[str, Any],
    event: Mapping[str, Any],
    *,
    week: int,
) -> Dict[str, Any]:
    """Calculate deterministic attendance, payout and career impact.

    Official festivals use the stage/time/billing/repertoire runtime introduced
    in Sprint 3.0D3. Smaller generic live events retain the V1 model for save
    compatibility.
    """
    if event.get("festival") or event.get("annual_festival") or event.get("festival_edition_id"):
        result = festival_performance_runtime.calculate_festival_performance(
            artist, event, week=week,
            releases=event.get("performance_releases") or [],
            preparation=event.get("preparation") or None,
        )
        context = AgentInputContext(
            agent_name="events_agent",
            artist_id=str(artist.get("id") or event.get("artist_id") or ""),
            week=int(week),
            core_snapshot={
                "stage": _stage(artist),
                "core_reality_stage": _stage(artist),
                "core_version": artist.get("core_model_version") or "core_reality_engine",
            },
            system_context={
                "event_id": event.get("id"),
                "festival_edition_id": event.get("festival_edition_id"),
                "billing": result.get("billing"),
                "stage": (result.get("stage_context") or {}).get("stage_name"),
                "start_time": (result.get("stage_context") or {}).get("start_time"),
            },
        )
        decision = build_agent_decision(
            context=context,
            decision_type="festival_performance_outcome",
            decision=str(result.get("kind") or "festival_performance_solid"),
            allowed=True,
            score=_safe_float(result.get("quality_score")),
            reasons=list(result.get("reasons") or []),
            payload={
                key: result.get(key)
                for key in (
                    "grade", "attendance", "capacity", "occupancy_rate",
                    "total_payout", "fans_gained", "temporary_listener_gain",
                    "stream_boost", "hype_gain", "reputation_gain",
                    "market_popularity_gain", "festival_prestige_points",
                    "energy_cost",
                )
            },
            authority=AgentAuthority.CORE_DERIVED,
        )
        return {
            **result,
            "events_agent_version": EVENTS_AGENT_VERSION,
            "decision": decision.as_dict(),
            "warnings": validate_agent_decision(decision),
        }

    tier = max(1, min(5, _safe_int(event.get("tier"), 1)))
    market = str(event.get("market") or artist.get("home_market") or "USA")
    capacity = max(40, _safe_int(event.get("capacity"), 200))
    skills = _skill_score(artist)
    audience = _audience_score(artist)
    market_pop = _market_popularity(artist, market)
    hype = _clamp(_safe_float(artist.get("hype")))
    reputation = _clamp(_safe_float(artist.get("reputation"), 50.0))
    billing = str(event.get("billing") or (event.get("eligibility") or {}).get("billing") or "Opening Slot")
    billing_bonus = {
        "Opening Slot": 0.0,
        "Rising Stage": 5.0,
        "Featured Set": 9.0,
        "Main Stage": 14.0,
        "Headliner": 20.0,
    }.get(billing, 0.0)
    energy_required = max(5, _safe_int(event.get("energy_cost"), 12 + tier * 3))
    energy_available = _clamp(_safe_float(artist.get("current_energy"), 100.0), 0.0, 100.0)
    fatigue_penalty = max(0.0, energy_required - energy_available) * 1.35
    variance = (_stable_unit(artist.get("id"), event.get("id"), week, salt="live_outcome") - 0.5) * 14.0
    score = _clamp(
        skills * 0.42
        + audience * 0.22
        + market_pop * 0.16
        + hype * 0.08
        + reputation * 0.06
        + billing_bonus
        + variance
        - fatigue_penalty
    )
    # A tiny local artist can still play a respectable room, but cannot fill a
    # giant festival purely because of RNG.
    occupancy_floor = {1: 0.28, 2: 0.20, 3: 0.10, 4: 0.05, 5: 0.025}[tier]
    occupancy = _clamp(occupancy_floor + score / 125.0, occupancy_floor, 1.0)
    attendance = max(20, min(capacity, int(round(capacity * occupancy))))
    guarantee = max(0, _safe_int(event.get("guarantee"), 0))
    merch_bonus = int(attendance * (0.55 + tier * 0.18) * (0.75 + score / 200.0))
    total_payout = guarantee + merch_bonus
    fans_gained = int(attendance * (0.035 + score / 850.0))
    temporary_listener_gain = int(attendance * (0.75 + tier * 0.30) * (0.65 + score / 120.0))
    hype_gain = round(max(0.0, (score - 32.0) / 10.0 + tier * 0.8), 2)
    reputation_gain = round(max(-1.0, (score - 45.0) / 22.0 + tier * 0.35), 2)
    market_gain = round(max(0.05, attendance / max(800.0, capacity) * (0.35 + tier * 0.25)), 3)
    energy_cost = energy_required

    if score >= 78:
        grade, outcome_kind = "breakout", "event_performance_breakout"
    elif score >= 58:
        grade, outcome_kind = "strong", "event_performance_strong"
    elif score >= 38:
        grade, outcome_kind = "solid", "event_performance_solid"
    else:
        grade, outcome_kind = "rough", "event_performance_rough"
        hype_gain = max(0.0, hype_gain * 0.35)
        reputation_gain = min(reputation_gain, 0.0)

    context = AgentInputContext(
        agent_name="events_agent",
        artist_id=str(artist.get("id") or ""),
        week=int(week),
        core_snapshot={
            "stage": _stage(artist),
            "core_reality_stage": _stage(artist),
            "core_version": artist.get("core_model_version") or "core_reality_engine",
        },
        system_context={
            "event_id": event.get("id"),
            "tier": tier,
            "market": market,
            "capacity": capacity,
            "billing": billing,
        },
    )
    reasons = [
        "Público combina audiência real, demanda do mercado e billing",
        "Performance e carisma determinam a conversão da oportunidade ao vivo",
        "O tamanho do festival aumenta o upside, mas também eleva o desafio de ocupação",
    ]
    decision = build_agent_decision(
        context=context,
        decision_type="live_event_outcome",
        decision=outcome_kind,
        allowed=True,
        score=round(score, 2),
        reasons=reasons,
        payload={
            "grade": grade,
            "attendance": attendance,
            "capacity": capacity,
            "occupancy_rate": round(attendance / capacity, 4),
            "total_payout": total_payout,
            "fans_gained": fans_gained,
            "temporary_listener_gain": temporary_listener_gain,
            "hype_gain": hype_gain,
            "reputation_gain": reputation_gain,
            "market_popularity_gain": market_gain,
            "energy_cost": energy_cost,
            "energy_available": round(energy_available, 2),
            "fatigue_penalty": round(fatigue_penalty, 2),
        },
        authority=AgentAuthority.CORE_DERIVED,
    )
    return {
        "events_agent_version": EVENTS_AGENT_VERSION,
        "outcome_model": EVENTS_OUTCOME_MODEL,
        "score": round(score, 2),
        "grade": grade,
        "kind": outcome_kind,
        "attendance": attendance,
        "capacity": capacity,
        "occupancy_rate": round(attendance / capacity, 4),
        "guarantee": guarantee,
        "merch_bonus": merch_bonus,
        "total_payout": total_payout,
        "fans_gained": fans_gained,
        "temporary_listener_gain": temporary_listener_gain,
        "hype_gain": hype_gain,
        "reputation_gain": reputation_gain,
        "market_popularity_gain": market_gain,
        "energy_cost": energy_cost,
        "energy_available": round(energy_available, 2),
        "fatigue_penalty": round(fatigue_penalty, 2),
        "billing": billing,
        "decision": decision.as_dict(),
        "warnings": validate_agent_decision(decision),
    }


def build_reward_preview(
    artist: Mapping[str, Any],
    event: Mapping[str, Any],
    *,
    week: int,
) -> Dict[str, Any]:
    """Return the exact supported reward fields for every canonical billing tier.

    This is a projection using the same outcome function that is used at show
    completion.  Artist reality may change before the event, so the payload is
    explicit about being dynamic rather than promising unsupported bonuses.
    """
    from festival_truth_contract import (
        BILLING_TIERS,
        FESTIVAL_REWARD_PREVIEW_VERSION,
        billing_contract,
    )

    tier_billing = [
        ("headliner", "HEADLINER", "Headliner", "#F2B632", "trophy-outline"),
        ("main", "ATRAÇÃO PRINCIPAL", "Main Stage", "#D94CFF", "star-outline"),
        ("secondary", "ATRAÇÃO SECUNDÁRIA", "Rising Stage", "#36B9FF", "mic-outline"),
        ("emerging", "ARTISTA EMERGENTE", "Opening Slot", "#85E83E", "musical-note-outline"),
    ]
    projection_week = max(_safe_int(week, 1), _safe_int(event.get("event_week"), week))
    tiers = []
    for tier_id, label, billing, color, icon in tier_billing:
        outcome = calculate_performance_outcome(artist, {**dict(event), "billing": billing}, week=projection_week)
        tiers.append({
            "id": tier_id,
            "label": label,
            "billing": billing,
            "color": color,
            "icon": icon,
            "description": {
                "headliner": "Maior projeção de público e impacto para o slot principal.",
                "main": "Grande exposição para uma atração principal do festival.",
                "secondary": "Crescimento relevante em um horário secundário competitivo.",
                "emerging": "Descoberta e expansão inicial para um artista em ascensão.",
            }[tier_id],
            "projection": {
                "total_payout": outcome.get("total_payout"),
                "guarantee": outcome.get("guarantee"),
                "contract_guarantee": outcome.get("contract_guarantee") or outcome.get("guarantee"),
                "contract_guarantee_paid_in_full": outcome.get("contract_guarantee_paid_in_full", True),
                "merch_bonus": outcome.get("merch_bonus"),
                "attendance": outcome.get("attendance"),
                "fans_gained": outcome.get("fans_gained"),
                "temporary_listener_gain": outcome.get("temporary_listener_gain"),
                "hype_gain": outcome.get("hype_gain"),
                "reputation_gain": outcome.get("reputation_gain"),
                "market_popularity_gain": outcome.get("market_popularity_gain"),
                "energy_cost": outcome.get("energy_cost"),
                "grade_projection": outcome.get("grade"),
            },
        })
    current = billing_contract(event.get("billing"))
    current_tier = next((row for row in tiers if row["id"] == current["id"]), tiers[-1])
    return {
        "version": FESTIVAL_REWARD_PREVIEW_VERSION,
        "outcome_model": EVENTS_OUTCOME_MODEL,
        "projection_basis_week": projection_week,
        "dynamic_until_performance": True,
        "supported_effects_only": True,
        "current_billing": current,
        "current_tier": current_tier,
        "tiers": tiers,
        "applied_outcome": dict(event.get("outcome") or {}),
        "note": "O cachê assinado é pago integralmente. Apenas merchandising e impactos de carreira variam com público, energia, mercado, preparação e qualidade do show.",
    }
