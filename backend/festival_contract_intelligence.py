"""Deterministic festival contract intelligence — Sprint 3.0F1.

Turns written clauses into auditable gameplay obligations.  No online LLM is
used: all risk, value and preparation signals are deterministic and bounded.
"""
from __future__ import annotations

from typing import Any, Dict, Mapping

AGENT_VERSION = "3.0F1.5-canonical-negotiation-runtime-v1"
POLICY_VERSION = "3.0F1.5-single-source-contract-truth-v1"
ORGANIC_INVITE_LEAD_WEEKS = 6

BILLING_ORDER = ["Opening Slot", "Rising Stage", "Featured Set", "Main Stage", "Co-Headliner", "Headliner"]
BILLING_ALIASES = {
    "opening": "Opening Slot", "opening slot": "Opening Slot", "opener": "Opening Slot",
    "rising": "Rising Stage", "rising stage": "Rising Stage", "discovery stage": "Rising Stage",
    "featured": "Featured Set", "featured set": "Featured Set",
    "main support": "Main Stage", "main stage": "Main Stage", "support": "Main Stage",
    "co headliner": "Co-Headliner", "co-headliner": "Co-Headliner", "coheadline": "Co-Headliner",
    "headliner": "Headliner", "headliner principal": "Headliner", "closing headliner": "Headliner",
    "pyramid stage headliner": "Headliner", "palco mundo headliner": "Headliner",
}

def normalize_billing(value: Any) -> str:
    raw = str(value or "Opening Slot").strip()
    key = " ".join(raw.lower().replace("_", " ").replace("-", " ").split())
    if key in BILLING_ALIASES:
        return BILLING_ALIASES[key]
    if "headliner" in key:
        return "Co-Headliner" if key.startswith("co ") else "Headliner"
    if "support" in key or "main stage" in key:
        return "Main Stage"
    if "featured" in key:
        return "Featured Set"
    if "rising" in key or "discovery" in key:
        return "Rising Stage"
    return "Opening Slot"

def billing_rank(value: Any) -> int:
    return BILLING_ORDER.index(normalize_billing(value))


DEFAULTS: Dict[str, Any] = {
    "deposit_percent": 50,
    "settlement_weeks": 1,
    "settlement_days": 7,
    "attendance_bonus": 0,
    "merchandise_share_percent": 70,
    "performance_minutes": 45,
    "soundcheck_required": True,
    "rehearsal_sessions": 2,
    "arrival_hours_before": 24,
    "hotel_rooms": 4,
    "hotel_payer": "festival",
    "travel_payer": "festival",
    "flight_class": "economy",
    "ground_transport": True,
    "security_support": True,
    "visa_support": True,
    "hospitality_level": "standard",
    "image_rights_scope": "edition_only",
    "image_rights_months": 12,
    "livestream_allowed": True,
    "replay_days": 30,
    "documentary_use": "approval_required",
    "paid_advertising_use": False,
    "sponsor_association": "approval_required",
    "mandatory_interviews": 1,
    "meet_and_greet": False,
    "brand_activation": False,
    "regional_exclusivity_weeks_before": 4,
    "regional_exclusivity_weeks_after": 4,
    "competing_brand_restriction": False,
    "artist_cancellation_penalty_percent": 100,
    "festival_cancellation_payment_percent": 100,
    "late_payment_penalty_percent": 5,
}


def _i(value: Any, default: int = 0) -> int:
    try:
        return int(float(value if value is not None else default))
    except Exception:
        return default


def _b(value: Any, default: bool = False) -> bool:
    return default if value is None else bool(value)


def normalize_terms(event: Mapping[str, Any], proposal: Mapping[str, Any] | None = None) -> Dict[str, Any]:
    source = {**DEFAULTS, **dict(event.get("contract_terms_snapshot") or {}), **dict(event.get("negotiated_offer") or {}), **dict(proposal or {})}
    source["guarantee"] = max(0, _i(source.get("guarantee"), _i(event.get("guarantee"))))
    source["billing_label"] = source.get("billing_label") or source.get("billing") or event.get("billing") or "Opening Slot"
    source["billing"] = normalize_billing(source.get("billing") or event.get("billing"))
    source["performance_minutes"] = max(15, min(150, _i(source.get("performance_minutes"), _i(source.get("duration_minutes"), _i(event.get("set_duration_minutes"), 45)))))
    source["duration_minutes"] = source["performance_minutes"]
    source["rehearsal_sessions"] = max(0, min(8, _i(source.get("rehearsal_sessions"), 2)))
    source["mandatory_interviews"] = max(0, min(6, _i(source.get("mandatory_interviews"), 1)))
    source["image_rights_months"] = max(0, min(120, _i(source.get("image_rights_months"), 12)))
    source["replay_days"] = max(0, min(3650, _i(source.get("replay_days"), 30)))
    source["settlement_weeks"] = max(0, min(8, _i(source.get("settlement_weeks"), max(0, round(_i(source.get("settlement_days"), 7) / 7)))))
    source["settlement_days"] = source["settlement_weeks"] * 7
    source["regional_exclusivity_weeks_before"] = max(0, min(26, _i(source.get("regional_exclusivity_weeks_before"), 4)))
    source["regional_exclusivity_weeks_after"] = max(0, min(26, _i(source.get("regional_exclusivity_weeks_after"), 4)))
    for key in ("deposit_percent", "merchandise_share_percent", "artist_cancellation_penalty_percent", "festival_cancellation_payment_percent", "late_payment_penalty_percent"):
        source[key] = max(0, min(100, _i(source.get(key), DEFAULTS.get(key, 0))))
    travel_plan = str(source.get("travel_plan") or "festival_standard")
    valid_plans = {"festival_economy", "festival_standard", "festival_premium", "artist_economy", "artist_standard", "artist_premium"}
    source["travel_plan"] = travel_plan if travel_plan in valid_plans else "festival_standard"
    source["travel_payer"] = "artist" if source["travel_plan"].startswith("artist_") else "festival"
    source["travel_standard"] = source["travel_plan"].split("_", 1)[1]
    flight_by_standard = {"economy": "economy", "standard": "business", "premium": "first"}
    source["flight_class"] = flight_by_standard[source["travel_standard"]]
    for key in ("soundcheck_required", "ground_transport", "security_support", "visa_support", "livestream_allowed", "paid_advertising_use", "meet_and_greet", "brand_activation", "competing_brand_restriction"):
        source[key] = _b(source.get(key), DEFAULTS[key])
    return source


def analyze(event: Mapping[str, Any], artist: Mapping[str, Any], terms: Mapping[str, Any]) -> Dict[str, Any]:
    """Return four separate truths instead of one ambiguous risk number.

    acceptance_pressure measures how hard the package is for the promoter to
    accept. Player risks measure what the artist gives up or must execute.
    """
    t = normalize_terms(event, terms)
    original = normalize_terms(event, event.get("original_contract_offer") or event.get("contract_terms_snapshot") or {})
    sections = {key: {"score": 0, "reasons": []} for key in ("money", "show", "logistics", "rights")}
    player = {"financial": 0, "career_image": 0, "operational": 0}
    reach = 0; control = 100; cost = 0; fatigue = 0
    market = fee_market(event, artist)
    ask = _i(t.get("guarantee"))

    # Promoter acceptance pressure: asking for more/earlier payment or a larger
    # artist share makes acceptance harder. Giving the festival more time lowers it.
    if ask > market["comfortable_ceiling"]:
        over = (ask - market["comfortable_ceiling"]) / max(1, market["comfortable_ceiling"])
        sections["money"]["score"] += min(55, 10 + round(over * 90))
        sections["money"]["reasons"].append("O cachê solicitado supera a faixa confortável do festival.")
    deposit = _i(t.get("deposit_percent"), 50)
    original_deposit = _i(original.get("deposit_percent"), deposit)
    sections["money"]["score"] += max(0, round((deposit - original_deposit) * 0.75))
    if deposit >= 60: sections["money"]["reasons"].append("Adiantamento alto aumenta a exposição de caixa do festival.")
    settlement = _i(t.get("settlement_weeks"), 1)
    original_settlement = _i(original.get("settlement_weeks"), settlement)
    sections["money"]["score"] += max(0, (original_settlement - settlement) * 9)
    if settlement > original_settlement:
        player["financial"] += min(30, (settlement - original_settlement) * 8)
    if settlement == 0: sections["money"]["reasons"].append("Pagamento imediato do saldo é uma exigência forte.")
    merch = _i(t.get("merchandise_share_percent"), 70)
    original_merch = _i(original.get("merchandise_share_percent"), merch)
    sections["money"]["score"] += max(0, round((merch - original_merch) * 0.75))
    if merch >= 80: sections["money"]["reasons"].append("Participação alta no merchandising reduz a margem do festival.")

    # Show terms: deviations from the offered slot/duration create acceptance or delivery pressure.
    original_billing = normalize_billing(original.get("billing") or event.get("billing"))
    requested_billing = normalize_billing(t.get("billing"))
    if billing_rank(requested_billing) < billing_rank(original_billing):
        sections["show"]["score"] += 100
        sections["show"]["reasons"].append("Downgrade voluntário de billing não é permitido nesta negociação.")
    elif billing_rank(requested_billing) > billing_rank(original_billing):
        sections["show"]["score"] += (billing_rank(requested_billing) - billing_rank(original_billing)) * 14
        sections["show"]["reasons"].append("Pedir billing superior aumenta a pressão sobre a grade do festival.")

    offered_minutes = max(30, _i(original.get("performance_minutes"), 45))
    duration_delta = abs(_i(t.get("performance_minutes"), offered_minutes) - offered_minutes)
    sections["show"]["score"] += min(24, round(duration_delta / 15) * 5)
    if duration_delta: sections["show"]["reasons"].append("Alterar bastante a duração mexe na grade e na produção.")
    if t["rehearsal_sessions"] < 2 and t["performance_minutes"] >= 60:
        player["operational"] += 22
        sections["show"]["reasons"].append("Poucos ensaios para um set longo elevam o risco de performance.")
    if not t["soundcheck_required"]:
        player["operational"] += 24
        sections["show"]["reasons"].append("Sem passagem de som, o risco técnico fica com o artista.")

    # Logistics: promoter pressure only rises when the festival is asked to pay
    # for a more expensive package. Artist-funded choices lower acceptance pressure
    # but reduce the player's net income.
    travel_plan = str(t.get("travel_plan") or "festival_standard")
    travel_payer = str(t.get("travel_payer") or ("festival" if t.get("travel_support") else "artist"))
    hotel_payer = str(t.get("hotel_payer") or "festival")
    if travel_payer == "festival":
        if travel_plan in {"festival_premium", "first_class"} or str(t.get("flight_class")) in {"business", "first"}:
            sections["logistics"]["score"] += 16
            sections["logistics"]["reasons"].append("Pedir viagem premium paga pelo festival aumenta o custo do promotor.")
    else:
        travel_rate = {"artist_economy": 0.012, "artist_standard": 0.018, "artist_premium": 0.025}.get(travel_plan, 0.018)
        travel_cost = max(2500, int(ask * travel_rate))
        cost += travel_cost; player["financial"] += min(30, round(travel_cost / max(1, ask) * 500))
    if hotel_payer == "festival":
        extra_rooms = max(0, _i(t.get("hotel_rooms"), 4) - 4)
        sections["logistics"]["score"] += extra_rooms * 2
    else:
        hotel_cost = max(0, _i(t.get("hotel_rooms"), 4) * 1200)
        cost += hotel_cost; player["financial"] += min(20, _i(t.get("hotel_rooms"), 4))
    if not t.get("production_support"):
        prod = max(0, _i(event.get("production_cost"))); cost += prod; player["financial"] += 18
    sections["logistics"]["reasons"].append(f"Custo estimado pago pelo artista: ${cost:,.0f}.")

    # Rights: broader rights HELP acceptance but increase player image/career risk.
    scope = str(t.get("image_rights_scope") or "edition_only")
    if scope in {"perpetual", "global_perpetual"}:
        player["career_image"] += 38; control -= 40; reach += 16
    elif scope in {"global", "broad", "12_months"}:
        player["career_image"] += 18; control -= 18; reach += 14
    else:
        sections["rights"]["score"] += 10
    if t["paid_advertising_use"]:
        player["career_image"] += 16; control -= 15; reach += 8
    else:
        sections["rights"]["score"] += 8
    if t["livestream_allowed"]: reach += 18
    else: sections["rights"]["score"] += 10
    replay = _i(t.get("replay_days"), 30)
    if replay <= 7: sections["rights"]["score"] += 8
    elif replay >= 180: player["career_image"] += 10; control -= 8; reach += 7
    exclusivity = t["regional_exclusivity_weeks_before"] + t["regional_exclusivity_weeks_after"]
    if exclusivity <= 2: sections["rights"]["score"] += 10
    elif exclusivity > 10: player["career_image"] += 20
    fatigue += t["mandatory_interviews"] * 4 + (6 if t["meet_and_greet"] else 0) + (5 if t["brand_activation"] else 0)
    player["operational"] += min(28, fatigue)

    for section in sections.values():
        section["score"] = min(100, int(section["score"])); section["label"] = risk_label(section["score"])
        if not section["reasons"]: section["reasons"] = ["Sem pressão relevante para o festival nesta etapa."]
    for k in player: player[k] = min(100, int(player[k]))
    acceptance_pressure = min(100, round(sum(v["score"] for v in sections.values()) * 0.72))
    total_player_risk = min(100, max(max(player.values()), round(player["financial"] * .34 + player["career_image"] * .36 + player["operational"] * .30)))
    net = max(0, ask - cost)
    acceptance = acceptance_estimate(event, artist, t, sections)
    return {
        "agent_version": AGENT_VERSION, "policy_version": POLICY_VERSION,
        "risk_score": max(acceptance_pressure, total_player_risk), "risk_label": risk_label(max(acceptance_pressure, total_player_risk)),
        "acceptance_pressure_score": acceptance_pressure, "acceptance_pressure_label": risk_label(acceptance_pressure),
        "player_risk_score": total_player_risk, "player_risk_label": risk_label(total_player_risk),
        "player_risk_breakdown": {k: {"score": v, "label": risk_label(v)} for k,v in player.items()},
        "risk_breakdown": sections,
        "reasons": [r for v in sections.values() for r in v["reasons"]][:10],
        "acceptance_chance": acceptance, "fee_market": market,
        "estimated_net": net, "estimated_player_cost": cost,
        "career_reach_score": min(100, reach), "image_control_score": max(0, control),
        "fatigue_load": min(100, fatigue), "binding_obligations": build_obligations(event, t),
    }

def risk_label(score: int) -> str:
    return "baixo" if score < 25 else "moderado" if score < 50 else "alto" if score < 75 else "crítico"


def fee_market(event: Mapping[str, Any], artist: Mapping[str, Any]) -> Dict[str, int]:
    # market_value is the fair internal value; festivals open below it and may exceed it exceptionally.
    current = max(0, _i(event.get("market_fee_value"), _i(event.get("guarantee"))))
    original = _i(event.get("original_offer_guarantee"), 0)
    if original and current <= original: current = max(current, round(original / 0.82))
    heat = max(0, min(100, _i(artist.get("current_heat"), _i(artist.get("hype")))))
    legacy = max(0, min(100, _i(artist.get("legacy"), _i(artist.get("legacy_score_seed")))))
    exceptional = 1.08 + (heat / 100) * 0.08 + (legacy / 100) * 0.05
    return {
        "initial_offer": max(0, original or round(current * 0.82 / 500) * 500),
        "comfortable_ceiling": max(0, round(current * 0.95 / 500) * 500),
        "market_value": current,
        "normal_ceiling": current,
        "exceptional_ceiling": max(current, round(current * exceptional / 500) * 500),
    }


def acceptance_estimate(event: Mapping[str, Any], artist: Mapping[str, Any], terms: Mapping[str, Any], sections: Mapping[str, Any]) -> int:
    market = fee_market(event, artist); ask = _i(terms.get("guarantee"))
    if ask <= market["initial_offer"]: base = 94
    elif ask <= market["comfortable_ceiling"]: base = 82
    elif ask <= market["normal_ceiling"]: base = 68
    elif ask <= market["exceptional_ceiling"]: base = 38
    else: base = 8
    concession = 0
    if _i(terms.get("regional_exclusivity_weeks_before")) + _i(terms.get("regional_exclusivity_weeks_after")) >= 8: concession += 5
    if terms.get("livestream_allowed"): concession += 4
    if terms.get("paid_advertising_use"): concession += 3
    penalty = round(sum(_i(v.get("score")) for v in sections.values()) * 0.12)
    return max(5, min(96, base + concession - penalty))

def build_obligations(event: Mapping[str, Any], terms: Mapping[str, Any]) -> list[Dict[str, Any]]:
    t = normalize_terms(event, terms)
    event_week = _i(event.get("event_week"))
    rows = [
        {"id": "setlist", "label": "Definir setlist", "due_week": max(1, event_week - 4), "required": True},
        {"id": "rehearsals", "label": f"Concluir {t['rehearsal_sessions']} ensaios", "due_week": max(1, event_week - 2), "required": t["rehearsal_sessions"] > 0},
        {"id": "travel", "label": "Escolher plano semanal de viagem e equipe", "due_week": max(1, event_week - 1), "required": True, "decision_model": "weekly_choice"},
        {"id": "soundcheck", "label": "Realizar passagem de som", "due_week": event_week, "required": t["soundcheck_required"]},
    ]
    if t["mandatory_interviews"]:
        rows.append({"id": "media", "label": f"Cumprir {t['mandatory_interviews']} entrevista(s)", "due_week": event_week, "required": True})
    if t["meet_and_greet"]:
        rows.append({"id": "meet_greet", "label": "Participar de meet & greet", "due_week": event_week, "required": True})
    if t["brand_activation"]:
        rows.append({"id": "brand_activation", "label": "Participar da ativação de marca", "due_week": event_week, "required": True})
    return rows


def manager_preview(analysis: Mapping[str, Any]) -> Dict[str, Any]:
    risk = _i(analysis.get("risk_score"))
    return {
        "available_in_future": True,
        "manager_system_active": False,
        "headline": "Revisão profissional recomendada" if risk >= 50 else "Termos administráveis sem manager",
        "warning_count": len(list(analysis.get("reasons") or [])) if risk >= 25 else 0,
    }
