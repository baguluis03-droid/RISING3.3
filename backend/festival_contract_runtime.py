"""Festival participation contract read model — Sprint 3.0D4.1.

Pure helpers for the player-facing contract lifecycle.  The Events/Festival
Agent still owns decisions; this module only normalizes the accepted terms,
financial commitments, history and cancellation policy into one auditable
contract that remains visible before and after booking confirmation.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Optional

import festival_contract_intelligence
import economy_catalog

FESTIVAL_CONTRACT_VERSION = "3.0D5.5F5C-binding-guarantee-truth-contract-v5"
FESTIVAL_CONTRACT_LIFECYCLE_MODEL = "3.0F1-offer-negotiate-prepare-perform-settle-v1"
FESTIVAL_CONTRACT_POLICY_MODEL = "3.0F1-binding-clause-consequence-policy-v1"

PENDING_REVIEW_STATUSES = {"invited", "offer_pending", "offer_received"}
SIGNED_STATUSES = {"scheduled", "completed"}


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


def _bool(value: Any) -> bool:
    return bool(value)


def contract_type(event: Mapping[str, Any]) -> str:
    return "negotiable" if _safe_int(event.get("tier"), 1) >= 2 else "fixed"


def contract_terms(event: Mapping[str, Any]) -> Dict[str, Any]:
    negotiated = dict(event.get("negotiated_offer") or {})
    pending = dict(event.get("pending_institution_offer") or {})
    active = negotiated or pending
    billing = active.get("billing") or event.get("billing") or "Opening Slot"
    duration = _safe_int(
        active.get("duration_minutes"),
        _safe_int(event.get("set_duration_minutes"), 45),
    )
    base = {
        "guarantee": _safe_int(active.get("guarantee"), _safe_int(event.get("guarantee"))),
        "billing": billing,
        "duration_minutes": max(15, duration),
        "production_support": _bool(active.get("production_support") if "production_support" in active else event.get("production_support")),
        "travel_support": _bool(active.get("travel_support") if "travel_support" in active else event.get("travel_support")),
        "priority": active.get("priority") or event.get("priority") or "standard",
        "venue_name": event.get("venue_name"), "market": event.get("market"),
        "event_week": _safe_int(event.get("event_week")), "capacity": _safe_int(event.get("capacity")),
        "energy_cost": _safe_int(event.get("energy_cost")), "application_fee": _safe_int(event.get("application_fee")),
        "production_cost": _safe_int(event.get("production_cost")),
        "stage_name": event.get("stage_name") or ((event.get("schedule_entry") or {}).get("stage_name")),
        "start_time": event.get("start_time") or ((event.get("schedule_entry") or {}).get("start_time")),
    }
    return festival_contract_intelligence.normalize_terms(event, {**base, **active})



def intelligent_offer_guarantee(event: Mapping[str, Any], artist: Optional[Mapping[str, Any]] = None) -> int:
    """Return a festival-specific offer from canonical F5C economic parameters.

    Festival prestige/billing/artist leverage remain domain logic. Economic
    scales live in the central catalog. Special global events are explicitly
    outside this model; Monument remains the exceptional festival ceiling.
    """
    artist = dict(artist or {})
    base = max(0, _safe_int(event.get("guarantee")))
    billing = str(event.get("billing") or "Opening Slot")
    tier = max(1, min(5, _safe_int(event.get("tier"), 1)))
    brand = str((event.get("festival") or {}).get("brand_id") or event.get("festival_brand_id") or event.get("name") or "").lower()
    cfg = economy_catalog.domain_pricing("festival")
    billing_multiplier = _safe_float((cfg.get("billing_multipliers") or {}).get(billing), 1.0)
    prestige = _safe_float((cfg.get("tier_prestige_multipliers") or {}).get(str(tier)), 1.0)
    legacy = _safe_float(artist.get("legacy_score_seed") or artist.get("legacy"))
    heat = _safe_float(artist.get("current_heat") or artist.get("hype"))
    leverage = 0.88 + min(0.34, max(0.0, legacy * 0.0018 + heat * 0.0016))
    value = int(round(base * billing_multiplier * prestige * leverage / 500.0) * 500)

    premium_floor = 0
    if tier >= 5:
        premium_floor = _safe_int((cfg.get("tier5_floors") or {}).get(billing), 0)
    brand_floors = cfg.get("brand_headline_floors") or {}
    brand_cfg = brand_floors.get(brand) or {}
    premium_floor = max(premium_floor, _safe_int(brand_cfg.get(billing), 0))

    market_value = max(base, premium_floor, value)
    initial_offer = int(round(market_value * 0.82 / 500.0) * 500)
    return max(base, premium_floor, initial_offer)

def append_history(
    history: Optional[Iterable[Mapping[str, Any]]],
    *,
    action: str,
    week: int,
    status: str,
    actor: str,
    note: Optional[str] = None,
    terms: Optional[Mapping[str, Any]] = None,
) -> List[Dict[str, Any]]:
    rows = [dict(row) for row in (history or [])]
    row: Dict[str, Any] = {
        "action": str(action),
        "week": int(week),
        "status": str(status),
        "actor": str(actor),
    }
    if note:
        row["note"] = str(note)
    if terms:
        row["terms"] = dict(terms)
    signature = (row["action"], row["week"], row["status"], row["actor"])
    if not rows or (
        rows[-1].get("action"), rows[-1].get("week"), rows[-1].get("status"), rows[-1].get("actor")
    ) != signature:
        rows.append(row)
    return rows[-20:]


def offer_update(
    event: Mapping[str, Any],
    *,
    source: str,
    week: int,
    application_result: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    terms = contract_terms(event)
    current_guarantee = _safe_int(terms.get("guarantee"), _safe_int(event.get("guarantee")))
    market_value = max(current_guarantee, _safe_int(event.get("market_fee_value"), round(current_guarantee / 0.82) if current_guarantee else 0))
    event_week = _safe_int(event.get("event_week"), int(week) + 1)
    review_window = 2 if _safe_int(event.get("tier"), 1) <= 2 else 3
    expires = max(int(week), min(max(int(week), event_week - 1), int(week) + review_window))
    note = "Oferta emitida após aprovação da candidatura" if source == "application_approval" else "Convite contratual emitido pela equipe de booking"
    history = append_history(
        event.get("contract_history"),
        action="offer_issued",
        week=int(week),
        status="pending_review",
        actor="festival_booking",
        note=note,
        terms=terms,
    )
    update: Dict[str, Any] = {
        "participation_contract_version": FESTIVAL_CONTRACT_VERSION,
        "contract_lifecycle_model": FESTIVAL_CONTRACT_LIFECYCLE_MODEL,
        "contract_policy_model": FESTIVAL_CONTRACT_POLICY_MODEL,
        "contract_type": contract_type(event),
        "contract_status": "pending_review",
        "contract_source": source,
        "offer_issued_week": int(week),
        "offer_expires_week": expires,
        "contract_terms_snapshot": terms,
        "original_offer_guarantee": current_guarantee,
        "market_fee_value": market_value,
        "fee_market": festival_contract_intelligence.fee_market({**dict(event), "market_fee_value": market_value, "original_offer_guarantee": current_guarantee}, {}),
        "contract_history": history,
    }
    if application_result is not None:
        update["application_result"] = dict(application_result)
    return update


def application_submitted_update(event: Mapping[str, Any], *, week: int) -> Dict[str, Any]:
    history = append_history(
        event.get("contract_history"),
        action="application_submitted",
        week=int(week),
        status="awaiting_decision",
        actor="player",
        note="Candidatura enviada e reserva de produção registrada",
        terms=contract_terms(event),
    )
    return {
        "participation_contract_version": FESTIVAL_CONTRACT_VERSION,
        "contract_lifecycle_model": FESTIVAL_CONTRACT_LIFECYCLE_MODEL,
        "contract_policy_model": FESTIVAL_CONTRACT_POLICY_MODEL,
        "contract_type": contract_type(event),
        "contract_status": "awaiting_decision",
        "contract_source": "self_application",
        "contract_terms_snapshot": contract_terms(event),
        "contract_history": history,
    }


def confirmation_financials(event: Mapping[str, Any]) -> Dict[str, int]:
    terms = contract_terms(event)
    production_cost = 0 if terms.get("production_support") else _safe_int(event.get("production_cost"))
    reserved = _safe_int(event.get("reserved_production_cost")) if str(event.get("contract_source") or event.get("acquisition_channel")) in {"self_application", "application_approval"} else 0
    due_now = max(0, production_cost - reserved)
    refund_now = max(0, reserved - production_cost)
    return {
        "reserved_production": reserved,
        "player_production_commitment": production_cost,
        "due_now": due_now,
        "refund_now": refund_now,
    }


def confirmed_update(event: Mapping[str, Any], *, week: int) -> Dict[str, Any]:
    terms = contract_terms(event)
    history = append_history(
        event.get("contract_history"),
        action="contract_signed",
        week=int(week),
        status="confirmed",
        actor="player",
        note="Termos revisados e participação confirmada",
        terms=terms,
    )
    return {
        "participation_contract_version": FESTIVAL_CONTRACT_VERSION,
        "contract_status": "confirmed",
        "contract_signed_week": int(week),
        "contract_terms_snapshot": terms,
        "contract_history": history,
    }


def completion_update(event: Mapping[str, Any], *, week: int) -> Dict[str, Any]:
    history = append_history(
        event.get("contract_history"),
        action="performance_completed",
        week=int(week),
        status="completed",
        actor="events_runtime",
        note="Apresentação executada e obrigações contratuais concluídas",
        terms=contract_terms(event),
    )
    return {
        "participation_contract_version": FESTIVAL_CONTRACT_VERSION,
        "contract_status": "completed",
        "contract_history": history,
    }


def closed_update(event: Mapping[str, Any], *, week: int, status: str, actor: str, note: str) -> Dict[str, Any]:
    history = append_history(
        event.get("contract_history"),
        action=status,
        week=int(week),
        status=status,
        actor=actor,
        note=note,
        terms=contract_terms(event),
    )
    return {
        "participation_contract_version": FESTIVAL_CONTRACT_VERSION,
        "contract_status": status,
        "contract_history": history,
    }


def cancellation_policy(event: Mapping[str, Any], *, current_week: int) -> Dict[str, Any]:
    event_week = _safe_int(event.get("event_week"), current_week)
    remaining = event_week - int(current_week)
    production = _safe_int(event.get("production_cost"))
    if str(event.get("status")) == "applied":
        refund = _safe_int(event.get("reserved_production_cost"), production)
        consequence = "A reserva de produção volta; a taxa de candidatura permanece não reembolsável."
    elif remaining > 2:
        refund = int(production * 0.50)
        consequence = "Cancelamento antecipado devolve 50% do custo de produção e reduz levemente a relação."
    elif remaining > 0:
        refund = 0
        consequence = "Cancelamento tardio não gera reembolso e reduz fortemente a relação com o festival."
    else:
        refund = 0
        consequence = "Ausência na semana do evento é registrada como no-show e afeta convites futuros."
    return {
        "model": FESTIVAL_CONTRACT_POLICY_MODEL,
        "weeks_until_event": remaining,
        "estimated_refund": refund,
        "consequence": consequence,
        "no_show_if_cancelled_now": remaining <= 0 and str(event.get("status")) == "scheduled",
    }


def build_contract_view(
    event: Mapping[str, Any],
    *,
    current_week: int,
    schedule_entry: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    status = str(event.get("status") or "open")
    terms = contract_terms({**dict(event), "schedule_entry": dict(schedule_entry or {})})
    ctype = str(event.get("contract_type") or contract_type(event))
    pending = status in PENDING_REVIEW_STATUSES
    signed = status in SIGNED_STATUSES or str(event.get("contract_status")) in {"confirmed", "completed"}
    historical_contract = bool(
        event.get("participation_contract_version")
        and status in {"cancelled", "no_show", "declined", "expired"}
        and str(event.get("contract_status") or "") not in {"awaiting_decision", "not_available", ""}
    )
    available = bool(pending or signed or historical_contract)
    finance = confirmation_financials(event)
    guarantee = _safe_int(terms.get("guarantee"))
    net_after_production = guarantee - _safe_int(finance.get("player_production_commitment"))
    intelligence = dict(event.get("contract_intelligence") or festival_contract_intelligence.analyze(event, {}, terms)) if available else {}
    return {
        "version": FESTIVAL_CONTRACT_VERSION,
        "lifecycle_model": FESTIVAL_CONTRACT_LIFECYCLE_MODEL,
        "policy_model": FESTIVAL_CONTRACT_POLICY_MODEL,
        "available": available,
        "type": ctype,
        "type_label": "NEGOCIÁVEL" if ctype == "negotiable" else "TERMOS FIXOS",
        "status": event.get("contract_status") or (
            "pending_review" if pending else "confirmed" if signed else "awaiting_decision" if status == "applied" else "not_available"
        ),
        "status_label": {
            "pending_review": "Aguardando sua revisão",
            "awaiting_decision": "Aguardando resposta da curadoria",
            "confirmed": "Contrato confirmado",
            "completed": "Contrato concluído",
            "cancelled": "Contrato cancelado",
            "declined": "Oferta recusada",
            "no_show": "No-show registrado",
        }.get(str(event.get("contract_status") or ""), "Contrato da participação"),
        "source": event.get("contract_source") or event.get("acquisition_channel"),
        "review_required": pending,
        "signed": signed,
        "offer_issued_week": event.get("offer_issued_week"),
        "offer_expires_week": event.get("offer_expires_week") or event.get("application_deadline_week"),
        "terms": terms if available else {},
        "financials": ({
            **finance,
            "gross_guarantee": guarantee,
            "estimated_net_after_production": net_after_production,
            "application_fee_paid": _safe_int(event.get("application_fee")) if str(event.get("acquisition_channel")) == "self_application" else 0,
        } if available else {}),
        "cancellation": cancellation_policy(event, current_week=int(current_week)) if available else {},
        "cancellation_policy": ({
            **cancellation_policy(event, current_week=int(current_week)),
            "event_week_cancellation_is_no_show": True,
            "late_withdrawal_relationship_penalty": True,
        } if available else {}),
        "history": list(event.get("contract_history") or []),
        "accepted_week": event.get("accepted_week") or event.get("contract_signed_week"),
        "signed_week": event.get("contract_signed_week") or event.get("accepted_week"),
        "can_accept": available and pending,
        "can_negotiate": available and pending and ctype == "negotiable" and _safe_int(event.get("negotiation_round")) < 3,
        "negotiation": {
            "round": _safe_int(event.get("negotiation_round"), 0),
            "max_rounds": 3,
            "rounds_remaining": max(0, 3 - _safe_int(event.get("negotiation_round"), 0)),
            "status": event.get("negotiation_status") or "not_started",
            "history": list(event.get("negotiation_history") or [])[-8:],
        },
        "negotiation_access": {
            "manager_present": bool(event.get("manager_present") or event.get("career_manager_id")),
            "career_management_course_completed": bool(
                event.get("career_management_course_completed")
                or event.get("management_course_completed")
                or _safe_int(event.get("career_management_knowledge"), 0) >= 1
            ),
            "advanced_clause_access": bool(
                event.get("manager_present")
                or event.get("career_manager_id")
                or event.get("career_management_course_completed")
                or event.get("management_course_completed")
                or _safe_int(event.get("career_management_knowledge"), 0) >= 1
            ),
            "basic_terms": [
                "guarantee", "deposit_percent", "settlement_days", "duration_minutes",
                "billing", "rehearsal_sessions", "soundcheck_required",
                "production_support", "travel_support", "hotel_rooms", "flight_class",
            ],
            "advanced_terms": [
                "merchandise_share_percent", "image_rights_scope", "image_rights_months",
                "livestream_allowed", "replay_days", "documentary_use",
                "paid_advertising_use", "sponsor_association", "mandatory_interviews",
                "meet_and_greet", "brand_activation", "regional_exclusivity_weeks_before",
                "regional_exclusivity_weeks_after", "artist_cancellation_penalty_percent",
                "festival_cancellation_payment_percent",
            ],
            "model": "3.0F1.4-guided-negotiation-access-v2",
        },
        "document": {
            "title": "CONTRATO DE PARTICIPAÇÃO ARTÍSTICA",
            "proposal_number": f"{str(event.get('festival_brand_id') or event.get('festival_id') or event.get('id') or 'FEST').upper()[:8]}-{_safe_int(event.get('edition_year') or event.get('event_week')):04d}",
            "artist_signature_status": "signed" if signed else "awaiting_signature",
            "festival_signature_status": "signed",
            "archive_after_event": True,
            "compact_executive_summary": True,
        },
        "can_decline": available and pending,
        "can_cancel": available and status == "scheduled",
        "locked_after_confirmation": signed,
        "contract_intelligence": intelligence,
        "binding_obligations": list(event.get("binding_contract_obligations") or intelligence.get("binding_obligations") or []),
        "preparation": dict(event.get("preparation") or {}),
        "manager_advisory": dict(event.get("manager_advisory") or festival_contract_intelligence.manager_preview(intelligence)),
        "organic_invite_lead_weeks": event.get("organic_invite_lead_weeks"),
        "manager_system_active": False,
    }
