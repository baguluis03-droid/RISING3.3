"""Events / Festival gameplay service — Sprint 3.0.

Owns live opportunity generation, applications, invitations, scheduling,
completion, calendar/history read models and cross-system consequences.

The module is framework-free and receives Mongo/callback dependencies from
routers/game-loop. It never calls an online LLM.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional

import core_reality_engine
import economy_service
import career_messages
import market_engine
import message_types as MT
import notifications_service
import festival_identity
import festival_booking_engine
import festival_performance_runtime
import festival_application_intelligence as festival_d4
import festival_contract_runtime
import festival_contract_intelligence
import festival_truth_contract
import festival_legacy_runtime
import space_module
from system_agents import events_agent

# Previous EVENTS_SYSTEM_VERSION = "3.0D3-festival-performance-annual-lifecycle-v1"
# Previous negotiation closure: EVENTS_SYSTEM_VERSION = "3.0F1.5.1-application-stepper-console-closure-v1"
EVENTS_SYSTEM_VERSION = "3.0D5.2B15-monumentum-canon-event-foundation-v1"
OFFICIAL_FESTIVAL_MIN_LISTENERS = 50_000
REGIONAL_FESTIVAL_MIN_AUDIENCE = 5_000
EVENTS_TRUTH_CONTRACT_VERSION = festival_truth_contract.FESTIVAL_TRUTH_VERSION
FRONTEND_CONTRACT_PREVIEW_VERSION = "3.0D5.2C-frontend-contract-preview-v1"
EVENTS_CATALOG_PATH = Path(__file__).parent / "data" / "events_catalog_v1.json"
OPEN_STATUSES = {"open", "invited", "offer_pending", "locked", "applied"}
ACTIVE_STATUSES = {"applied", "offer_pending", "scheduled"}
TERMINAL_STATUSES = {"completed", "declined", "rejected", "expired", "cancelled", "no_show"}

FESTIVAL_EFFECT_MARKER_FIELD = "_festival_effect_keys"
FESTIVAL_EXECUTION_SAGA_VERSION = "3.0D5.2A-festival-performance-saga-v1"

RETIRED_FICTITIOUS_TEMPLATE_IDS = {
    "regional-discovery-festival",
    "national-main-stage-festival",
    "global-headliner-festival",
    # Old seasonal template replaced by the canonical quadrennial brand.
    "monument-music-festival",
}
RETIRED_FICTITIOUS_NAMES = {
    "Breakthrough Fields", "Crownline Festival", "Electric Nation",
    "Worldlight Festival", "Apex Global Live", "Eclipse Festival", "Atlas Music Weekend",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _strip(doc: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in dict(doc or {}).items() if k != "_id"}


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


def _stable_int(*parts: Any, modulo: int, salt: str = "event") -> int:
    raw = "|".join(str(p) for p in parts) + f"|{salt}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    return int(digest, 16) % max(1, modulo)


def _load_catalog() -> Dict[str, Any]:
    with EVENTS_CATALOG_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


EVENTS_CATALOG = _load_catalog()
EVENT_TEMPLATES = list(EVENTS_CATALOG.get("templates") or [])


def _core_profile(artist: Dict[str, Any], week: int) -> Dict[str, Any]:
    try:
        return core_reality_engine.get_artist_reality_profile(artist, context={"current_week": int(week)})
    except Exception:
        return {
            "stage": artist.get("core_reality_stage") or "unknown",
            "stage_score": artist.get("core_reality_stage_score") or 0,
            "core_version": core_reality_engine.CORE_REALITY_VERSION,
        }


def _festival_relationship_id(event: Dict[str, Any]) -> str:
    festival = event.get("festival") or {}
    return str(
        festival.get("brand_id")
        or festival.get("id")
        or event.get("festival_brand_id")
        or event.get("template_id")
        or event.get("id")
        or "festival"
    )


def _relationship_snapshot(artist: Dict[str, Any], event: Dict[str, Any], *, week: int) -> Dict[str, Any]:
    return festival_d4.relationship_snapshot(artist, _festival_relationship_id(event), week=int(week))


async def _update_festival_relationship(
    db,
    artist_id: str,
    event: Dict[str, Any],
    *,
    week: int,
    action: str,
    grade: Optional[str] = None,
    weeks_until_event: Optional[int] = None,
    outcome: Optional[Dict[str, Any]] = None,
    idempotency_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Update one festival relationship, optionally guarded by an effect key.

    D5.2A stores the key on the artist document in the same atomic update as
    the relationship row. A retry after a process crash therefore reads and
    returns the already-applied relationship instead of incrementing counters
    a second time.
    """
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    festival_id = _festival_relationship_id(event)
    current = festival_d4.relationship_snapshot(artist, festival_id, week=int(week))
    if idempotency_key and idempotency_key in set(artist.get(FESTIVAL_EFFECT_MARKER_FIELD) or []):
        return dict(current or {})

    delta = festival_d4.relationship_delta(
        action, grade=grade, weeks_until_event=weeks_until_event,
    )
    score = max(-40.0, min(100.0, _safe_float(current.get("score")) + delta))
    counters = {
        "applications": _safe_int(current.get("applications")),
        "accepted_count": _safe_int(current.get("accepted_count")),
        "completed_count": _safe_int(current.get("completed_count")),
        "declined_count": _safe_int(current.get("declined_count")),
        "late_withdrawals": _safe_int(current.get("late_withdrawals")),
        "no_shows": _safe_int(current.get("no_shows")),
    }
    if action == "application":
        counters["applications"] += 1
    elif action == "application_accepted":
        counters["accepted_count"] += 1
    elif action == "completed":
        counters["completed_count"] += 1
    elif action == "invite_declined":
        counters["declined_count"] += 1
    elif action == "withdrawal":
        counters["late_withdrawals"] += 1
    elif action == "no_show":
        counters["no_shows"] += 1
    row = {
        **dict(current or {}),
        "version": festival_d4.FESTIVAL_RELATIONSHIP_MODEL,
        "memory_version": festival_legacy_runtime.FESTIVAL_LEGACY_VERSION,
        "festival_id": festival_id,
        "score": round(score, 2),
        "state": festival_d4.relationship_state(score),
        **counters,
        "last_interaction_week": int(week),
        "last_action": action,
        "last_performance_grade": grade or current.get("last_performance_grade"),
        "updated_at": _now_iso(),
    }
    if action in {"completed", "withdrawal", "no_show"}:
        row = festival_legacy_runtime.merge_relationship_memory(
            row,
            event=event,
            outcome=outcome,
            week=int(week),
            action=action,
        )
        row["updated_at"] = _now_iso()

    query: Dict[str, Any] = {"id": artist_id}
    update: Dict[str, Any] = {"$set": {f"festival_relationships.{festival_id}": row}}
    if idempotency_key:
        query[FESTIVAL_EFFECT_MARKER_FIELD] = {"$ne": idempotency_key}
        update["$addToSet"] = {FESTIVAL_EFFECT_MARKER_FIELD: idempotency_key}
    result = await db.artists.update_one(query, update)
    if idempotency_key and int(getattr(result, "modified_count", 0) or 0) == 0:
        fresh = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or artist
        return dict(festival_d4.relationship_snapshot(fresh, festival_id, week=int(week)) or {})
    return row


async def _application_competition(
    db,
    artist_id: str,
    artist: Dict[str, Any],
    event: Dict[str, Any],
    eligibility: Dict[str, Any],
    *,
    week: int,
) -> Dict[str, Any]:
    projection = {
        "_id": 0, "id": 1, "display_name": 1, "name": 1, "dev_name": 1,
        "main_genre": 1, "primary_genre": 1, "secondary_genres": 1,
        "home_market": 1, "regional_popularity": 1, "market_reach_initial": 1,
        "current_monthly_listeners": 1, "monthly_listeners": 1, "current_heat": 1,
        "hype": 1, "popularity": 1, "legacy_score_seed": 1,
        "listener_momentum": 1, "release_momentum": 1, "background_artist": 1,
        "is_background": 1, "public_profile": 1,
    }
    npc_rows = await db.npc_artists.find({"artist_id": artist_id}, projection).to_list(230)
    existing_ids = {
        str(row.get("npc_id") or row.get("artist_id") or "")
        for rows in ((event.get("lineup") or (event.get("festival") or {}).get("lineup") or {}).values())
        for row in (rows or [])
        if not row.get("is_player")
    }
    billing = str(eligibility.get("billing") or event.get("billing") or "Opening Slot")
    slot = {
        "Headliner": "headliner",
        "Main Stage": "subheadliner",
        "Featured Set": "subheadliner",
        "Rising Stage": "featured",
        "Opening Slot": "discovery",
    }.get(billing, "discovery")
    event_week = _safe_int(event.get("event_week"), int(week) + 1)
    year = festival_identity.game_year_for_week(event_week)
    year_editions = await db.festival_editions.find(
        {"artist_id": artist_id, "year": year},
        {"_id": 0, "id": 1, "event_week": 1, "brand.id": 1, "lineup": 1},
    ).to_list(50)
    booking_state = festival_booking_engine.new_booking_state(year)
    for edition in year_editions:
        for booked_slot, entries in ((edition.get("lineup") or {}).items() if isinstance(edition.get("lineup"), dict) else []):
            for row in entries or []:
                npc_id = str(row.get("npc_id") or "")
                if not npc_id or row.get("is_player"):
                    continue
                festival_booking_engine.register_booking(
                    booking_state,
                    npc_id=npc_id,
                    festival_id=str(((edition.get("brand") or {}).get("id")) or "festival"),
                    edition_id=edition.get("id"),
                    event_week=_safe_int(edition.get("event_week"), 0),
                    slot=str(booked_slot),
                )
    scored = []
    for npc in npc_rows:
        npc_id = str(npc.get("id") or "")
        if npc_id in existing_ids:
            continue
        availability = festival_booking_engine.booking_constraints(
            booking_state, npc_id=npc_id, event_week=event_week, slot=slot,
        )
        if not availability.get("allowed"):
            continue
        candidate = festival_d4.npc_candidate_score(
            npc, event, week=int(week), target_billing=billing,
        )
        if candidate:
            candidate["score"] = round(max(0.0, _safe_float(candidate.get("score")) - _safe_float(availability.get("score_penalty"))), 2)
            candidate["calendar_constraints"] = availability
            candidate["availability_source"] = festival_booking_engine.FESTIVAL_BOOKING_INTEGRATION_VERSION
            scored.append(candidate)
    relationship = dict(event.get("relationship_snapshot") or _relationship_snapshot(artist, event, week=int(week)))
    return festival_d4.build_competition_snapshot(
        artist_id=artist_id,
        player_score=_safe_float(eligibility.get("score")),
        event=event,
        billing=billing,
        week=int(week),
        npc_candidates=scored,
        relationship=relationship,
    )


def _market_for_template(artist: Dict[str, Any], template: Dict[str, Any], *, season: int) -> str:
    home = str(artist.get("home_market") or "USA")
    tier = _safe_int(template.get("tier"), 1)
    if tier <= 2:
        return home
    markets = list(market_engine.OFFICIAL_MARKETS)
    if tier == 3:
        # Regional festivals still favor the home market half the time.
        pool = [home, home, *markets]
    else:
        pool = markets
    return pool[_stable_int(artist.get("id"), template.get("id"), season, modulo=len(pool), salt="market")]


def _template_instance(artist: Dict[str, Any], template: Dict[str, Any], *, week: int, season: int) -> Dict[str, Any]:
    names = list(template.get("name_pool") or ["Live Event"])
    venues = list(template.get("venue_pool") or ["Festival Grounds"])
    name = names[_stable_int(artist.get("id"), template.get("id"), season, modulo=len(names), salt="name")]
    venue = venues[_stable_int(artist.get("id"), template.get("id"), season, modulo=len(venues), salt="venue")]
    offsets = list(template.get("weeks_ahead") or [3])
    offset = _safe_int(offsets[_stable_int(artist.get("id"), template.get("id"), season, modulo=len(offsets), salt="offset")], 3)
    event_week = max(int(week) + 1, int(week) + offset)
    market = _market_for_template(artist, template, season=season)
    event_id = f"evt-{artist.get('id')}-{season}-{template.get('id')}"
    return {
        "id": event_id,
        "artist_id": str(artist.get("id") or ""),
        "template_id": template.get("id"),
        "catalog_version": EVENTS_CATALOG.get("version"),
        "events_system_version": EVENTS_SYSTEM_VERSION,
        "event_type": template.get("event_type") or "event",
        "tier": _safe_int(template.get("tier"), 1),
        "name": name,
        "venue_name": venue,
        "market": market,
        "event_week": event_week,
        "application_deadline_week": max(int(week), event_week - max(1, _safe_int(template.get("application_window_weeks"), 2))),
        "capacity": _safe_int(template.get("capacity"), 200),
        "audience_total": max(
            REGIONAL_FESTIVAL_MIN_AUDIENCE if str(template.get("event_type") or "") == "festival" else 0,
            _safe_int(template.get("audience_total"), _safe_int(template.get("capacity"), 200)),
        ),
        "festival_class": (
            str(template.get("festival_scale") or "regional")
            if str(template.get("event_type") or "") == "festival"
            else "showcase"
        ),
        "festival_catalog_visible": bool(template.get("festival_catalog_visible", str(template.get("event_type") or "") == "festival")),
        "official_festival": bool(template.get("official_festival", False)),
        "festival_scale": template.get("festival_scale"),
        "career_role": template.get("career_role"),
        "reach_scope": template.get("reach_scope"),
        "prestige_label": template.get("prestige_label"),
        "discovery_featured": bool(template.get("discovery_featured", False)),
        "stage_count": max(1, min(4, _safe_int(template.get("tier"), 1))),
        "overview_metrics": {
            "edition_reach": (
                f"{max(1, round(_safe_int(template.get('capacity'), 200) * (1.2 + _safe_int(template.get('tier'), 1) * 0.35) / 1000))}K+"
                if _safe_int(template.get("capacity"), 200) >= 1000
                else str(_safe_int(template.get("capacity"), 200))
            ),
            "stage_count": str(max(1, min(4, _safe_int(template.get("tier"), 1)))),
            "international_reach": str(template.get("reach_scope") or ("LOCAL" if _safe_int(template.get("tier"), 1) <= 2 else "REGIONAL" if _safe_int(template.get("tier"), 1) == 3 else "NACIONAL" if _safe_int(template.get("tier"), 1) == 4 else "GLOBAL")),
            "reach_label": "ALCANCE DA EDIÇÃO",
            "truth_model": "3.0D4.2-festival-reality-truth-v1",
        },
        "guarantee": _safe_int(template.get("guarantee"), 0),
        "application_fee": _safe_int(template.get("application_fee"), 0),
        "production_cost": _safe_int(template.get("production_cost"), 0),
        "energy_cost": _safe_int(template.get("energy_cost"), 15),
        "min_stage_index": _safe_int(template.get("min_stage_index"), 0),
        "application_threshold": _safe_float(template.get("application_threshold"), 10.0),
        "invite_threshold": _safe_float(template.get("invite_threshold"), 30.0),
        "accepts_applications": bool(template.get("accepts_applications", True)),
        "invite_only": bool(template.get("invite_only", False)),
        "visual": dict(template.get("visual") or {}),
        "season": season,
        "created_week": int(week),
        "created_at": _now_iso(),
        "manager_ready": {
            "contract_version": events_agent.MANAGER_BRIDGE_VERSION,
            "source_channels": ["self_application", "organic_invite", "manager_pitch_future"],
            "manager_pitch_enabled": False,
            "negotiable_fields": ["guarantee", "billing", "duration_minutes", "production_support", "travel_support", "deposit_percent", "merchandise_share_percent", "rehearsal_sessions", "soundcheck_required", "hotel_rooms", "flight_class", "image_rights_scope", "livestream_allowed", "replay_days", "paid_advertising_use", "mandatory_interviews", "meet_and_greet", "brand_activation", "regional_exclusivity_weeks_before", "regional_exclusivity_weeks_after", "artist_cancellation_penalty_percent"],
        },
    }


def _public_event(row: Dict[str, Any], state: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    out = _strip(row)
    state = state or {}
    festival_payload = dict(out.get("festival") or {})
    is_festival_event = bool(
        out.get("event_type") == "festival"
        or out.get("annual_festival")
        or festival_payload
    )
    # Only real/annual festival brands use the 50K-listener official gate.
    # The five fictional ladder festivals remain festivals, but are intentionally
    # accessible earlier through their own Core score and stage thresholds.
    is_official_festival = bool(
        out.get("official_festival")
        or out.get("annual_festival")
        or festival_payload
    )
    schedule = dict(out.get("schedule") or festival_payload.get("schedule") or {})
    audience_truth: Dict[str, Any] = {}
    if is_festival_event:
        brand_like = {
            **out,
            "capacity": out.get("daily_capacity") or out.get("capacity"),
            "audience_truth": out.get("audience_truth") or festival_payload.get("audience_truth") or {},
            "institutional_info": out.get("institutional_info") or {},
        }
        audience_truth = festival_truth_contract.audience_contract(
            brand_like, schedule=schedule, edition_result=out.get("outcome") or {}
        )
        out["audience_truth"] = audience_truth
        out["daily_capacity"] = audience_truth["daily_capacity"]
        out["edition_capacity"] = audience_truth["edition_capacity"]
        out["projected_attendance"] = audience_truth["projected_attendance"]
        out["media_reach"] = audience_truth["media_reach"]
        out["overview_metrics"] = {
            **dict(out.get("overview_metrics") or {}),
            "projected_attendance": audience_truth["projected_attendance"],
            "daily_capacity": audience_truth["daily_capacity"],
            "edition_capacity": audience_truth["edition_capacity"],
            "media_reach": audience_truth["media_reach"],
            "international_reach": audience_truth["international_reach"],
            "stage_count": _safe_int(out.get("stage_count"), len(schedule.get("stages") or []) or 1),
            "reach_label": audience_truth["labels"]["projected_attendance"],
            "truth_model": audience_truth["version"],
            "edition_reach": audience_truth["projected_attendance"],
        }
    money = _safe_float(state.get("money"))
    energy = _safe_float(state.get("energy"))
    reserve = _safe_int(out.get("application_fee")) + _safe_int(out.get("production_cost"))
    out["can_afford_application"] = money >= reserve
    out["can_afford_invite"] = money >= _safe_int(out.get("production_cost"))
    out["can_perform_energy"] = energy >= _safe_int(out.get("energy_cost"))
    out["required_application_reserve"] = reserve
    out["weeks_until_event"] = max(0, _safe_int(out.get("event_week")) - _safe_int(state.get("week"), 1))
    listeners = _safe_int(state.get("monthly_listeners"), _safe_int(state.get("current_monthly_listeners"), 0))
    out["festival_eligibility"] = {
        "eligible": (not is_official_festival) or listeners >= OFFICIAL_FESTIVAL_MIN_LISTENERS,
        "minimum_monthly_listeners": OFFICIAL_FESTIVAL_MIN_LISTENERS if is_official_festival else 0,
        "current_monthly_listeners": listeners,
        "reason": None if ((not is_official_festival) or listeners >= OFFICIAL_FESTIVAL_MIN_LISTENERS) else "Festivais oficiais exigem 50K ouvintes mensais.",
    }
    out["status_label"] = {
        "open": "Inscrições abertas",
        "invited": "Convite recebido",
                "locked": "Bloqueado",
        "applied": "Candidatura em análise",
        "offer_pending": "Contrato aguardando revisão",
        "scheduled": "Confirmado",
        "completed": "Concluído",
        "declined": "Recusado",
        "rejected": "Não selecionado",
        "expired": "Encerrado",
        "cancelled": "Cancelado",
        "no_show": "No-show",
    }.get(str(out.get("status")), str(out.get("status") or "Desconhecido").title())
    out["billing_label"] = {
        "Headliner": "Headliner",
        "Main Stage": "Palco principal",
        "Featured Set": "Set de destaque",
        "Rising Stage": "Palco rising",
        "Opening Slot": "Abertura",
    }.get(str(out.get("billing") or ""), str(out.get("billing") or "Abertura"))
    out["billing_contract"] = festival_truth_contract.billing_contract(out.get("billing"))
    out["festival_truth_version"] = festival_truth_contract.FESTIVAL_TRUTH_VERSION
    tier = _safe_int(out.get("tier"), 1)
    prestige = str(out.get("prestige_label") or {1: "Regional", 2: "Nacional", 3: "Global", 4: "Icônico", 5: "Lendário"}.get(tier, "Regional"))
    badge = "REVISE A PROPOSTA" if out.get("status") in {"invited", "offer_pending"} else ("INSCRIÇÕES ABERTAS" if out.get("accepts_applications") else "EXCLUSIVO")
    discovery_featured = bool(out.get("discovery_featured", tier >= 5 and is_official_festival))
    if discovery_featured and out.get("status") not in {"invited", "offer_pending"}:
        badge = "EM DESTAQUE"
    out["discovery"] = {
        "experience_version": "3.0C-festival-premium-experience-v1",
        "featured": discovery_featured,
        "badge": badge,
        "prestige_label": prestige,
        "audience_reference": audience_truth["projected_attendance"] if is_festival_event else max(
            _safe_int(out.get("capacity"), 0),
            _safe_int(out.get("capacity"), 0) * (3 if tier >= 5 else 2),
        ),
        "audience_label": audience_truth["labels"]["projected_attendance"] if is_festival_event else "PÚBLICO",
        "media_reach_reference": audience_truth.get("media_reach") if is_festival_event else None,
        "detail_route": True,
    }
    bounds = festival_d4.allowed_counter_bounds(out)
    contract_status = str(out.get("status") or "open")
    current_terms = {
        "guarantee": _safe_int(out.get("guarantee"), 0),
        "billing": out.get("billing") or "Opening Slot",
        "duration_minutes": _safe_int(out.get("set_duration_minutes"), 45),
        "production_cost": _safe_int(out.get("production_cost"), 0),
        "application_fee": _safe_int(out.get("application_fee"), 0),
        "production_support": bool(out.get("production_support")),
        "travel_support": bool(out.get("travel_support")),
        "priority": out.get("priority") or "standard",
        "event_week": _safe_int(out.get("event_week"), 0),
        "market": out.get("market"),
        "venue_name": out.get("venue_name"),
        "stage_name": ((out.get("schedule_entry") or {}).get("stage_name") or (out.get("stage_context") or {}).get("stage_name")),
        "performance_time": ((out.get("schedule_entry") or {}).get("performance_time") or (out.get("stage_context") or {}).get("performance_time")),
    }
    out["negotiation_contract"] = {
        "version": festival_d4.D4_INTELLIGENCE_VERSION,
        "model": festival_d4.NEGOTIATION_MODEL,
        "enabled": bool(contract_status in {"invited", "offer_pending"} and tier >= 2),
        "simple_contract": bool(contract_status in {"invited", "offer_pending"} and tier < 2),
        "manual_only": True,
        "manager_system_active": False,
        "round": _safe_int(out.get("negotiation_round"), 0),
        "max_rounds": 3,
        "status": out.get("negotiation_status") or "not_started",
        "bounds": bounds,
        "pending_institution_offer": out.get("pending_institution_offer"),
        "history": list(out.get("negotiation_history") or [])[-8:],
    }
    out["booking_contract"] = {
        "version": "3.0D4.1-player-event-contract-v1",
        "status": ("confirmed" if contract_status == "scheduled" else "pending_review" if contract_status in {"invited", "offer_pending"} else contract_status),
        "source": out.get("acquisition_channel") or ("direct_invite" if contract_status == "invited" else "event_opportunity"),
        "review_required": bool(contract_status in {"invited", "offer_pending"}),
        "can_accept": bool(contract_status in {"invited", "offer_pending"}),
        "can_negotiate": bool(contract_status in {"invited", "offer_pending"} and tier >= 2),
        "can_withdraw": bool(contract_status in {"applied", "offer_pending", "scheduled"}),
        "terms": dict(out.get("accepted_contract_terms") or out.get("contract_offer") or current_terms),
        "original_offer": dict(out.get("original_contract_offer") or out.get("contract_offer") or current_terms),
        "history": list(out.get("contract_history") or [])[-12:],
        "accepted_week": out.get("accepted_week"),
        "offer_created_week": out.get("offer_created_week"),
        "application_result": out.get("application_result"),
        "cancellation_policy": {
            "full_reserve_refund_before_confirmation": True,
            "scheduled_refund_more_than_2_weeks": 0.5,
            "late_withdrawal_relationship_penalty": True,
            "event_week_cancellation_is_no_show": True,
        },
    }
    out["participation_contract"] = festival_contract_runtime.build_contract_view(
        out, current_week=_safe_int(state.get("week"), 1),
    )
    out["application_intelligence_version"] = festival_d4.D4_INTELLIGENCE_VERSION
    return out


async def _player_schedule_conflicts(
    db,
    artist_id: str,
    event: Dict[str, Any],
    *,
    include_applied: bool = False,
) -> List[Dict[str, Any]]:
    """Return real same-week booking conflicts for the player's calendar.

    Applications do not reserve a calendar slot, but accepted/scheduled events
    do. During application resolution ``include_applied`` can be enabled to
    make deterministic ordering visible without allowing double booking.
    """
    statuses = ["scheduled"] + (["applied"] if include_applied else [])
    rows = await db.career_events.find(
        {
            "artist_id": artist_id,
            "id": {"$ne": event.get("id")},
            "event_week": _safe_int(event.get("event_week"), 0),
            "status": {"$in": statuses},
        },
        {"_id": 0, "id": 1, "name": 1, "event_week": 1, "status": 1, "billing": 1},
    ).to_list(20)
    return [dict(row) for row in rows]


def _calendar_conflict_view(conflicts: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {
        "version": festival_booking_engine.FESTIVAL_BOOKING_INTEGRATION_VERSION,
        "has_conflict": bool(conflicts),
        "conflicts": conflicts,
        "rule": "one_confirmed_live_booking_per_week",
    }


async def _player_releases_for_live_runtime(db, artist_id: str) -> List[Dict[str, Any]]:
    return await db.releases.find(
        {"artist_id": artist_id, "status": "released"},
        {"_id": 0},
    ).sort("release_week", -1).to_list(100)


async def _booking_preparation(
    db,
    artist_id: str,
    artist: Dict[str, Any],
    event: Dict[str, Any],
    *,
    week: int,
) -> Dict[str, Any]:
    if not (event.get("festival") or event.get("annual_festival") or event.get("festival_edition_id")):
        return {}
    releases = await _player_releases_for_live_runtime(db, artist_id)
    preparation = festival_performance_runtime.build_preparation_plan(
        artist, event, current_week=int(week), releases=releases,
    )
    return {
        "preparation": preparation,
        "festival_performance_runtime_version": festival_performance_runtime.FESTIVAL_PERFORMANCE_RUNTIME_VERSION,
        "festival_preparation_model": festival_performance_runtime.FESTIVAL_PREPARATION_MODEL,
    }


def _build_festival_stream_boost_plan(
    releases: List[Dict[str, Any]],
    *,
    event: Dict[str, Any],
    outcome: Dict[str, Any],
) -> Dict[str, Any]:
    """Freeze the release allocation before any stream mutation occurs."""
    total_boost = max(0, _safe_int(outcome.get("stream_boost"), 0))
    if total_boost <= 0:
        return {"total": 0, "allocations": [], "model": "3.0D5.2A-frozen-stream-plan-v1"}
    if not releases:
        return {
            "total": 0,
            "allocations": [],
            "reason": "no_released_catalog",
            "model": "3.0D5.2A-frozen-stream-plan-v1",
        }
    weights = [0.46, 0.24, 0.14, 0.10, 0.06][:len(releases)]
    norm = sum(weights) or 1.0
    allocations: List[Dict[str, Any]] = []
    allocated = 0
    market = str(event.get("market") or "USA")
    for index, release in enumerate(releases):
        amount = total_boost - allocated if index == len(releases) - 1 else int(round(total_boost * (weights[index] / norm)))
        amount = max(0, amount)
        allocated += amount
        if amount <= 0:
            continue
        allocations.append({
            "release_id": release.get("id"),
            "title": release.get("title"),
            "streams": amount,
            "market": market,
        })
    return {
        "total": sum(row["streams"] for row in allocations),
        "allocations": allocations,
        "model": "3.0D5.2A-frozen-stream-plan-v1",
    }


async def _apply_festival_stream_boost(
    db,
    artist_id: str,
    *,
    event: Dict[str, Any],
    outcome: Dict[str, Any],
    week: int,
    execution_key: str,
    plan: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Apply a frozen catalog boost once per release and performance.

    The release document receives the idempotency marker atomically with the
    stream increments. If the process crashes after the increment but before
    the execution saga checkpoint, a retry matches zero documents and cannot
    add the streams again.
    """
    if plan is None:
        releases = await db.releases.find(
            {"artist_id": artist_id, "status": "released"},
            {"_id": 0, "id": 1, "title": 1, "release_week": 1, "weekly_streams": 1, "total_streams": 1},
        ).sort([("weekly_streams", -1), ("release_week", -1)]).to_list(5)
        plan = _build_festival_stream_boost_plan(releases, event=event, outcome=outcome)

    allocations: List[Dict[str, Any]] = []
    for row in list((plan or {}).get("allocations") or []):
        release_id = row.get("release_id")
        amount = max(0, _safe_int(row.get("streams"), 0))
        market = str(row.get("market") or event.get("market") or "USA")
        if not release_id or amount <= 0:
            continue
        effect_key = f"{execution_key}:release-stream:{release_id}"
        result = await db.releases.update_one(
            {
                "artist_id": artist_id,
                "id": release_id,
                FESTIVAL_EFFECT_MARKER_FIELD: {"$ne": effect_key},
            },
            {
                "$inc": {
                    "weekly_streams": amount,
                    "total_streams": amount,
                    "global_streams": amount,
                    f"market_weekly_streams.{market}": amount,
                    f"market_total_streams.{market}": amount,
                },
                "$set": {
                    "last_festival_boost_week": int(week),
                    "last_festival_boost_event_id": event.get("id"),
                    "festival_performance_runtime_version": festival_performance_runtime.FESTIVAL_PERFORMANCE_RUNTIME_VERSION,
                },
                "$addToSet": {FESTIVAL_EFFECT_MARKER_FIELD: effect_key},
            },
        )
        allocations.append({
            **dict(row),
            "market": market,
            "applied_now": int(getattr(result, "modified_count", 0) or 0) > 0,
            "effect_key": effect_key,
        })
    return {
        "total": sum(_safe_int(row.get("streams"), 0) for row in allocations),
        "allocations": allocations,
        "model": str((plan or {}).get("model") or "3.0D5.2A-frozen-stream-plan-v1"),
        "idempotent": True,
    }


async def _write_billbowl_festival_article(
    db,
    artist_id: str,
    *,
    artist: Dict[str, Any],
    event: Dict[str, Any],
    outcome: Dict[str, Any],
    week: int,
) -> None:
    if not event.get("festival"):
        return
    grade = str(outcome.get("grade") or "solid")
    attendance = _safe_int(outcome.get("attendance"), 0)
    stage = (outcome.get("stage_context") or {}).get("stage_name") or "palco oficial"
    billing = str(outcome.get("billing") or event.get("billing") or "Opening Slot")
    player_name = str(artist.get("stage_name") or "O artista")
    festival_name = str(event.get("name") or (event.get("festival") or {}).get("display_name") or "festival")
    article_id = f"bb-festival-performance:{artist_id}:{event.get('id')}"
    paragraphs = [
        f"{player_name} encerrou sua apresentação no {festival_name} diante de {attendance:,} pessoas no {stage}.",
        f"O resultado {grade} refletiu a combinação de repertório, preparação, energia, skills de palco e o peso do billing {billing}.",
        "O impacto não foi convertido em pontos artificiais de chart: os streams adicionais entram no catálogo real e passam pelos modelos normais do Streamify e do Billbowl.",
        "A apresentação também passa a integrar a memória permanente da edição e poderá influenciar reputação com festivais e convites futuros.",
    ]
    article = {
        "id": article_id,
        "artist_id": artist_id,
        "week": int(week),
        "category": "festival_performance",
        "title": f"{player_name} deixa sua marca no {festival_name}",
        "subtitle": f"Um set {grade} transforma booking em consequência real de carreira.",
        "dek": f"{player_name} leva seu repertório ao {stage} e converte a oportunidade em público, streams e prestígio.",
        "byline": "Billbowl Live Desk",
        "body": " ".join(paragraphs),
        "paragraphs": paragraphs,
        "stats_context": [
            {"label": "PÚBLICO", "value": f"{attendance:,}"},
            {"label": "BILLING", "value": billing},
            {"label": "RESULTADO", "value": grade.upper()},
            {"label": "STREAM BOOST", "value": f"{_safe_int(outcome.get('stream_boost'), 0):,}"},
        ],
        "why_it_matters": "Festivais agora produzem consequências persistentes e proporcionais ao palco, horário, billing e qualidade real do show.",
        "what_to_watch_next": "A próxima edição mostrará se o desempenho gerou recorrência de booking e uma relação mais forte com o festival.",
        "pull_quote": "O booking abriu a porta; o palco decidiu o tamanho da consequência.",
        "related_artist_name": player_name,
        "cover_b64": artist.get("cover_photo_b64") or artist.get("profile_image_b64"),
        "cover_color": ((event.get("visual") or {}).get("primary") or "#7B3CFF"),
        "festival_edition_id": event.get("festival_edition_id"),
        "festival_performance": outcome,
        "editorial_truth": "derived_from_persisted_festival_performance",
        "editorial_model": festival_performance_runtime.FESTIVAL_PERFORMANCE_OUTCOME_MODEL,
        "festival_performance_runtime_version": festival_performance_runtime.FESTIVAL_PERFORMANCE_RUNTIME_VERSION,
        "permanent": True,
        "created_at": _now_iso(),
    }
    await db.billbowl_articles.update_one(
        {"artist_id": artist_id, "id": article_id},
        {"$set": article},
        upsert=True,
    )


async def _write_festival_legacy_world_reactions(
    db,
    artist_id: str,
    *,
    edition: Dict[str, Any],
    result: Dict[str, Any],
    week: int,
) -> List[str]:
    """Persist one causal edition memory for Space, Billbowl and future Press.

    All ids are deterministic, so retries and repeated overview reads cannot
    duplicate reactions.  Text is derived only from the frozen D5 cultural
    memory and never recalculates the edition.
    """
    cultural = dict(result.get("cultural_memory") or {})
    if not cultural:
        return []
    edition_id = str(edition.get("id") or result.get("edition_id") or "festival-edition")
    brand = dict(edition.get("brand") or {})
    profile = dict(edition.get("profile") or {})
    festival_name = str(brand.get("name") or result.get("festival_name") or "Festival")
    year = _safe_int(edition.get("year") or result.get("year"), festival_identity.game_year_for_week(int(week)))
    facts = dict(cultural.get("editorial_facts") or {})
    best = dict(cultural.get("best_performance") or {})
    best_name = str(best.get("artist_name") or "o destaque da edição")
    best_score = _safe_float(cultural.get("best_performance_score"))
    attendance = _safe_int(facts.get("attendance_total") or result.get("total_attendance"))
    record_breaks = list(cultural.get("record_breaks") or [])
    reaction_ids: List[str] = []

    event_key = f"festival_legacy:{edition_id}"
    event_id = f"legacy-event:{edition_id}"
    await db.event_logs.update_one(
        {"artist_id": artist_id, "event_key": event_key},
        {"$setOnInsert": {
            "id": event_id,
            "artist_id": artist_id,
            "event_key": event_key,
            "week": int(week),
            "year": year,
            "kind": "festival_legacy_milestone",
            "title": f"{festival_name} {year}: memória oficial da edição",
            "description": (
                f"{festival_name} {year} recebeu {attendance:,} pessoas. "
                f"{best_name} liderou os destaques com score {best_score:.1f}."
            ),
            "festival_id": brand.get("id"),
            "festival_edition_id": edition_id,
            "attendance": attendance,
            "cultural_memory": cultural,
            "record_breaks": record_breaks,
            "source_system": "festival_legacy_runtime",
            "festival_legacy_version": festival_legacy_runtime.FESTIVAL_LEGACY_VERSION,
            "is_player_event": bool(best.get("is_player")),
            "player_facing": True,
            "created_at": _now_iso(),
        }},
        upsert=True,
    )
    reaction_ids.append(event_id)

    profile_id = str(profile.get("id") or "")
    if profile_id:
        source_event_id = f"{edition_id}:legacy-recap"
        existing_post = await db.space_posts.find_one(
            {"artist_id": artist_id, "author_id": profile_id, "source_event_id": source_event_id},
            {"_id": 0, "id": 1},
        )
        if not existing_post:
            record_text = (
                f" A edição ainda quebrou {len(record_breaks)} recorde(s) histórico(s)."
                if record_breaks else ""
            )
            post = await space_module._insert_post(
                db,
                artist_id=artist_id,
                author_type="media",
                account_type="festival_official",
                author_id=profile_id,
                author_name=festival_name,
                author_handle=str(profile.get("handle") or "@festival"),
                body=(
                    f"Memória oficial de {festival_name} {year}: {attendance:,} pessoas, "
                    f"{best_name} como principal destaque e variedade de lineup em "
                    f"{_safe_float((cultural.get('lineup_variety') or {}).get('variety_score')):.0f}/100."
                    f"{record_text}"
                ),
                created_week=int(week),
                source="festival_legacy",
                source_event_id=source_event_id,
                importance_score=10 if record_breaks else 8,
                author_verified=True,
                author_avatar="/api/assets/space-avatars/festival.png",
                hashtags=["Festival", "Memória", "Lineup"],
                reaction_family="festival_media",
                reaction_scale="cultural" if record_breaks else "major",
                event_fingerprint=f"festival-legacy:{edition_id}",
                source_system="festival_legacy_runtime",
                source_signals={
                    "festival_edition_id": edition_id,
                    "cultural_memory_digest": cultural.get("memory_digest"),
                    "record_break_count": len(record_breaks),
                },
            )
            if isinstance(post, dict) and post.get("id"):
                reaction_ids.append(str(post.get("id")))
        elif existing_post.get("id"):
            reaction_ids.append(str(existing_post.get("id")))

    should_publish = bool(record_breaks) or bool(best.get("is_player") and best_score >= 84)
    if should_publish:
        article_id = f"bb-festival-legacy:{artist_id}:{edition_id}"
        paragraphs = [
            f"A edição {year} do {festival_name} foi encerrada com público total de {attendance:,} pessoas.",
            f"A memória canônica da edição aponta {best_name} como principal destaque, com score {best_score:.1f}.",
            (
                f"O fechamento registrou {len(record_breaks)} novo(s) recorde(s), todos derivados do histórico persistido."
                if record_breaks else
                "O destaque editorial foi liberado porque a performance do jogador superou o gate de relevância do festival."
            ),
            "O histórico passa a influenciar billing, recorrência de convites e rotação de lineups sem substituir o Core Reality Engine.",
        ]
        await db.billbowl_articles.update_one(
            {"artist_id": artist_id, "id": article_id},
            {"$set": {
                "id": article_id,
                "artist_id": artist_id,
                "week": int(week),
                "category": "festival_legacy",
                "title": f"{festival_name} {year} entra para a memória do circuito",
                "subtitle": f"{best_name} lidera os destaques de uma edição fechada com verdade histórica.",
                "dek": f"Público, recordes e variedade de lineup passam a orientar as próximas edições.",
                "byline": "Billbowl Festival Archives",
                "body": " ".join(paragraphs),
                "paragraphs": paragraphs,
                "stats_context": [
                    {"label": "PÚBLICO", "value": f"{attendance:,}"},
                    {"label": "DESTAQUE", "value": best_name},
                    {"label": "SCORE", "value": f"{best_score:.1f}"},
                    {"label": "RECORDES", "value": str(len(record_breaks))},
                ],
                "why_it_matters": "A edição agora permanece como memória causal do mundo e muda oportunidades futuras.",
                "what_to_watch_next": "A próxima edição deverá equilibrar recorrência, comeback e renovação do lineup.",
                "festival_edition_id": edition_id,
                "festival_legacy_memory": cultural,
                "editorial_truth": "derived_from_immutable_festival_edition_memory",
                "editorial_model": festival_legacy_runtime.FESTIVAL_CULTURAL_MEMORY_MODEL,
                "festival_legacy_version": festival_legacy_runtime.FESTIVAL_LEGACY_VERSION,
                "permanent": True,
                "created_at": _now_iso(),
            }},
            upsert=True,
        )
        reaction_ids.append(article_id)
    return list(dict.fromkeys(reaction_ids))


async def advance_festival_annual_lifecycle(db, artist_id: str, *, week: int) -> Dict[str, Any]:
    """Close elapsed editions and freeze D5 legacy/cultural memory.

    Existing D3 histories are upgraded additively: lineup, attendance and
    player results are never regenerated.  Only deterministic D5 memory fields
    are appended when missing.
    """
    rows = await db.festival_editions.find(
        {"artist_id": artist_id}, {"_id": 0},
    ).sort("event_week", 1).to_list(300)
    history_rows = await db.festival_edition_history.find(
        {"artist_id": artist_id}, {"_id": 0},
    ).sort("event_week", 1).to_list(500)
    history_by_brand: Dict[str, List[Dict[str, Any]]] = {}
    for history_row in history_rows:
        history_by_brand.setdefault(str(history_row.get("brand_id") or "festival"), []).append(dict(history_row))

    live = archived = unchanged = legacy_upgraded = reaction_count = 0
    for edition in rows:
        state = festival_performance_runtime.lifecycle_state(edition, current_week=int(week))
        if state == "announced":
            if edition.get("lifecycle_state") != "announced" or edition.get("is_active") is not True:
                await db.festival_editions.update_one(
                    {"artist_id": artist_id, "id": edition.get("id")},
                    {"$set": {
                        "lifecycle_state": "announced",
                        "is_active": True,
                        "lifecycle_version": festival_performance_runtime.FESTIVAL_EDITION_LIFECYCLE_VERSION,
                        "festival_legacy_version": festival_legacy_runtime.FESTIVAL_LEGACY_VERSION,
                        "updated_at": _now_iso(),
                    }},
                )
            else:
                unchanged += 1
            continue
        if state == "live":
            live += 1
            if str(edition.get("status")) not in {"completed", "archived"}:
                await db.festival_editions.update_one(
                    {"artist_id": artist_id, "id": edition.get("id")},
                    {"$set": {
                        "status": "live",
                        "lifecycle_state": "live",
                        "is_active": True,
                        "lifecycle_version": festival_performance_runtime.FESTIVAL_EDITION_LIFECYCLE_VERSION,
                        "festival_legacy_version": festival_legacy_runtime.FESTIVAL_LEGACY_VERSION,
                        "updated_at": _now_iso(),
                    }},
                )
            continue
        if state in {"ready_to_archive", "archived"}:
            brand_id = str((edition.get("brand") or {}).get("id") or "festival")
            existing_history = next(
                (
                    dict(row) for row in history_by_brand.get(brand_id, [])
                    if str(row.get("id")) == str(edition.get("id"))
                ),
                {},
            )
            # An already-frozen history row is the authority during migration.
            # D5 enriches it; it never regenerates its lineup, audience or result.
            base_result = dict(
                existing_history.get("edition_result")
                or edition.get("edition_result")
                or festival_performance_runtime.build_edition_closure(edition, closed_week=int(week))
            )
            previous_history = [
                row for row in history_by_brand.get(brand_id, [])
                if str(row.get("id")) != str(edition.get("id"))
                and _safe_int(row.get("year"), 0) < _safe_int(edition.get("year"), 0)
            ]
            already_d5 = str(base_result.get("legacy_version")) == festival_legacy_runtime.FESTIVAL_LEGACY_VERSION
            result = (
                base_result
                if already_d5
                else festival_legacy_runtime.finalize_edition_memory(
                    edition,
                    base_result,
                    previous_history=previous_history,
                    closed_week=_safe_int(edition.get("closed_week"), int(week)),
                )
            )
            if not already_d5:
                legacy_upgraded += 1
            # Do not flood Space/Billbowl when an old save is upgraded. Public
            # reactions are emitted only for the edition closing in the current
            # weekly window; older D3 histories receive silent additive memory.
            is_current_closure = _safe_int(edition.get("event_week"), 0) >= int(week) - 1
            reactions = list(result.get("world_reaction_ids") or [])
            if is_current_closure:
                reactions = await _write_festival_legacy_world_reactions(
                    db, artist_id, edition=dict(edition), result=result, week=int(week),
                )
                reaction_count += len(reactions)
            result["world_reaction_ids"] = list(dict.fromkeys(list(result.get("world_reaction_ids") or []) + reactions))
            result["legacy_version"] = festival_legacy_runtime.FESTIVAL_LEGACY_VERSION
            update = {
                "status": "completed",
                "lifecycle_state": "archived",
                "is_active": False,
                "completed_week": _safe_int(edition.get("completed_week"), int(week)),
                "closed_week": _safe_int(edition.get("closed_week"), int(week)),
                "edition_result": result,
                "lifecycle_version": festival_performance_runtime.FESTIVAL_EDITION_LIFECYCLE_VERSION,
                "festival_legacy_version": festival_legacy_runtime.FESTIVAL_LEGACY_VERSION,
                "cultural_memory_digest": (result.get("cultural_memory") or {}).get("memory_digest"),
                "updated_at": _now_iso(),
            }
            await db.festival_editions.update_one(
                {"artist_id": artist_id, "id": edition.get("id")}, {"$set": update},
            )
            history = {
                **existing_history,
                "artist_id": artist_id,
                "id": edition.get("id"),
                "brand_id": brand_id,
                "year": existing_history.get("year", edition.get("year")),
                "event_week": existing_history.get("event_week", edition.get("event_week")),
                "status": "completed",
                "edition_result": result,
                "poster": existing_history.get("poster") or edition.get("poster") or {},
                "lineup": existing_history.get("lineup") or edition.get("lineup") or {},
                "schedule": existing_history.get("schedule") or edition.get("schedule") or {},
                "player_result": existing_history.get("player_result") or edition.get("player_result") or {},
                "lifecycle_version": festival_performance_runtime.FESTIVAL_EDITION_LIFECYCLE_VERSION,
                "festival_legacy_version": festival_legacy_runtime.FESTIVAL_LEGACY_VERSION,
                "cultural_memory": result.get("cultural_memory") or {},
                "lineup_variety": result.get("lineup_variety") or {},
                "record_breaks": result.get("record_breaks") or [],
                "world_reaction_ids": result.get("world_reaction_ids") or [],
                "immutable_history": True,
                "updated_at": _now_iso(),
            }
            # $set allows additive migration of old D3 histories while the
            # underlying immutable lineup/outcome values remain unchanged.
            await db.festival_edition_history.update_one(
                {"artist_id": artist_id, "id": edition.get("id")},
                {"$set": history},
                upsert=True,
            )
            history_by_brand.setdefault(brand_id, [])
            replaced = False
            for index, row in enumerate(history_by_brand[brand_id]):
                if str(row.get("id")) == str(edition.get("id")):
                    history_by_brand[brand_id][index] = history
                    replaced = True
                    break
            if not replaced:
                history_by_brand[brand_id].append(history)
            archived += 1
    stale = await db.career_events.update_many(
        {
            "artist_id": artist_id,
            "annual_festival": True,
            "event_week": {"$lt": int(week)},
            "status": {"$in": ["open", "invited", "offer_pending", "locked", "applied"]},
        },
        {"$set": {
            "status": "expired",
            "expired_week": int(week),
            "lifecycle_reason": "festival_edition_closed",
            "festival_legacy_version": festival_legacy_runtime.FESTIVAL_LEGACY_VERSION,
            "updated_at": _now_iso(),
        }},
    )
    return {
        "version": festival_performance_runtime.FESTIVAL_EDITION_LIFECYCLE_VERSION,
        "festival_legacy_version": festival_legacy_runtime.FESTIVAL_LEGACY_VERSION,
        "relationship_memory_model": festival_legacy_runtime.FESTIVAL_RELATIONSHIP_MEMORY_MODEL,
        "lineup_variety_model": festival_legacy_runtime.FESTIVAL_LINEUP_VARIETY_MODEL,
        "cultural_memory_model": festival_legacy_runtime.FESTIVAL_CULTURAL_MEMORY_MODEL,
        "checked": len(rows),
        "live": live,
        "archived": archived,
        "legacy_upgraded": legacy_upgraded,
        "world_reaction_count": reaction_count,
        "unchanged": unchanged,
        "stale_events_expired": _safe_int(getattr(stale, "modified_count", 0), 0),
    }


async def _festival_space_post(db, artist_id: str, event: Dict[str, Any], *, week: int, phase: str, artist: Optional[Dict[str, Any]] = None, outcome: Optional[Dict[str, Any]] = None) -> None:
    festival = dict(event.get("festival") or {})
    if not festival:
        return
    profile_id = str(festival.get("profile_id") or event.get("festival_profile_id") or "")
    if not profile_id:
        return
    existing = await db.space_posts.find_one({"artist_id": artist_id, "author_id": profile_id, "source_event_id": f"{event.get('id')}:{phase}"}, {"_id": 0, "id": 1})
    if existing:
        return
    poster = festival.get("poster") or event.get("poster") or {}
    headliners = ", ".join((poster.get("headliners") or [])[:3]) or "lineup principal"
    player_name = (artist or {}).get("stage_name") or "o artista"
    if phase == "lineup_reveal":
        body = f"Lineup revelado para {event.get('name')} {festival.get('edition_year')}. Headliners: {headliners}. O festival acontece na Semana {event.get('event_week')}."
        importance = 5
    elif phase == "countdown_4_weeks":
        body = f"Faltam quatro semanas para {event.get('name')}. A edição {festival.get('edition_year')} entra na reta final com {headliners} no topo do lineup."
        importance = 7
    elif phase == "festival_week":
        body = f"É semana de {event.get('name')}. Portões, palcos e bastidores estão prontos para receber o lineup da edição {festival.get('edition_year')}."
        importance = 9
    elif phase == "player_confirmed":
        body = f"CONFIRMADO: {player_name} entra no lineup do {event.get('name')} como {event.get('billing_label') or _public_event(event).get('billing_label')}."
        importance = 9
    else:
        attendance = int((outcome or {}).get("attendance") or 0)
        grade = str((outcome or {}).get("grade") or "solid")
        body = f"Recap do {event.get('name')}: {player_name} se apresentou para {attendance:,} pessoas e fechou a edição com resultado {grade}."
        importance = 8
    await space_module._insert_post(
        db,
        artist_id=artist_id,
        author_type="media",
        account_type="festival_official",
        author_id=profile_id,
        author_name=str(festival.get("display_name") or event.get("name")),
        author_handle=str(festival.get("handle") or "@festival"),
        body=body,
        created_week=int(week),
        source="festival_world",
        source_event_id=f"{event.get('id')}:{phase}",
        importance_score=importance,
        author_verified=True,
        author_avatar="/api/assets/space-avatars/festival.png",
        hashtags=["Lineup", "Festival", "Headliners"],
        reaction_family="festival_media",
        reaction_scale="major" if int(event.get("tier") or 0) >= 4 else "regional",
        event_fingerprint=f"festival:{event.get('id')}:{phase}",
        source_system="festival_identity",
        source_signals={"festival_id": event.get("id"), "phase": phase, "poster": poster},
    )


async def _ensure_festival_profile_and_media(db, artist_id: str, event: Dict[str, Any], *, week: int) -> None:
    festival = dict(event.get("festival") or {})
    profile_id = str(festival.get("profile_id") or event.get("festival_profile_id") or "")
    if not festival or not profile_id:
        return
    visual = dict(festival.get("visual") or event.get("visual") or {})
    profile = {
        "artist_id": artist_id,
        "id": profile_id,
        "owner_type": "festival",
        "profile_type": "festival_official",
        "account_type": "festival_official",
        "display_name": festival.get("display_name") or event.get("name"),
        "handle": festival.get("handle"),
        "bio": f"Perfil oficial de {festival.get('display_name') or event.get('name')} no Space. Lineup, headliners, bastidores e recap anual.",
        "verified": True,
        "followers": max(100000, _safe_int(event.get("capacity"), 10000) * 16),
        "country": festival.get("market") or event.get("market"),
        "city": festival.get("city"),
        "primary_color": visual.get("primary") or "#7B3CFF",
        "secondary_color": visual.get("secondary") or "#FF3DA5",
        "accent_color": visual.get("accent") or "#FFFFFF",
        "visual_world": {
            "mood": visual.get("mood") or "festival",
            "primary": visual.get("primary") or "#7B3CFF",
            "secondary": visual.get("secondary") or "#FF3DA5",
            "accent": visual.get("accent") or "#FFFFFF",
            "motion_policy": "lightweight_opacity_translate_only",
        },
        "festival": festival,
        "updated_at": _now_iso(),
    }
    await db.festival_profiles.update_one({"artist_id": artist_id, "id": profile_id}, {"$set": profile}, upsert=True)
    # Profiles exist from world boot, but announcements must follow calendar
    # cadence instead of flooding week 1 with every annual festival.
    weeks_until = int(event.get("event_week") or week) - int(week)
    if 6 <= weeks_until <= 10:
        await _festival_space_post(db, artist_id, event, week=week, phase="lineup_reveal")


async def _confirm_player_in_festival(db, artist_id: str, event: Dict[str, Any], artist: Dict[str, Any], *, week: int) -> Dict[str, Any]:
    festival = festival_identity.add_player_to_lineup(event, artist)
    if not festival:
        return {}
    update = {"festival": festival, "lineup": festival.get("lineup"), "schedule": festival.get("schedule"), "poster": festival.get("poster"), "festival_profile_id": festival.get("profile_id")}
    await db.career_events.update_one({"artist_id": artist_id, "id": event.get("id")}, {"$set": update})
    if event.get("festival_edition_id"):
        await festival_identity.sync_player_booking(db, artist_id=artist_id, event={**event, **update})
    merged = {**event, **update, "billing_label": _public_event({**event, **update}).get("billing_label")}
    await _festival_space_post(db, artist_id, merged, week=week, phase="player_confirmed", artist=artist)
    return update


async def _retire_legacy_fictitious_opportunities(db, artist_id: str) -> int:
    """Remove only uncommitted rows from the retired generic festival pools.

    Applied, offered, scheduled and historical rows are preserved so existing
    saves never lose a contract, performance or career record.
    """
    collection = getattr(db, "career_events", None)
    if collection is None or not hasattr(collection, "delete_many"):
        return 0
    result = await collection.delete_many({
        "artist_id": artist_id,
        "$or": [
            {"template_id": {"$in": sorted(RETIRED_FICTITIOUS_TEMPLATE_IDS)}},
            {"name": {"$in": sorted(RETIRED_FICTITIOUS_NAMES)}},
        ],
        "status": {"$in": ["open", "locked", "expired"]},
    })
    return int(getattr(result, "deleted_count", 0) or 0)


async def ensure_weekly_opportunities(
    db,
    artist_id: str,
    *,
    week: int,
    artist: Optional[Dict[str, Any]] = None,
    state: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Create one deterministic seasonal board every four playable weeks."""
    artist = artist or await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    state = state or await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {"week": week}
    if not artist:
        return {"created": 0, "invites": 0, "season": 0}
    season = max(0, (int(week) - 1) // 4)
    retired = await _retire_legacy_fictitious_opportunities(db, artist_id)
    core = _core_profile(artist, week)
    created = 0
    invites = 0
    # Organic invitations mature exactly six weeks before the festival. Self-applications are exempt.
    due_rows = await db.career_events.find({
        "artist_id": artist_id,
        "organic_invite_eligible": True,
        "status": "locked",
        "event_week": int(week) + festival_contract_intelligence.ORGANIC_INVITE_LEAD_WEEKS,
    }, {"_id": 0}).to_list(50)
    for due in due_rows:
        invite_update = {
            "status": "invited",
            "acquisition_channel": "organic_invite",
            "organic_invite_sent_week": int(week),
            "organic_invite_lead_weeks": festival_contract_intelligence.ORGANIC_INVITE_LEAD_WEEKS,
            **festival_contract_runtime.offer_update(due, source="organic_invite", week=int(week)),
        }
        await db.career_events.update_one({"artist_id": artist_id, "id": due.get("id")}, {"$set": invite_update})
        invites += 1
        await career_messages.create_career_message(
            db, artist_id=artist_id, message_type=MT.FESTIVAL_INVITE,
            sender_name=f"Booking · {due.get('name')}", sender_type=MT.SENDER_INDUSTRY,
            body=f"O {due.get('name')} enviou uma proposta oficial para a Semana {due.get('event_week')}. Você tem seis semanas para negociar, assinar e preparar o show.",
            created_week=int(week), read=False, priority=MT.PRIORITY_HIGH,
            expires_week=_safe_int(invite_update.get("offer_expires_week"), int(week)+3),
            action_type="event_invitation", action_payload={"event_id": due.get("id")},
            metadata={"source_system": "festival_contract_intelligence", "event_id": due.get("id"), "lead_weeks": 6},
        )
    for template in EVENT_TEMPLATES:
        instance = _template_instance(artist, template, week=week, season=season)
        existing = await db.career_events.find_one({"artist_id": artist_id, "id": instance["id"]}, {"_id": 0})
        if existing:
            continue
        instance["relationship_snapshot"] = _relationship_snapshot(artist, instance, week=int(week))
        eligibility = events_agent.evaluate_opportunity(artist, instance, week=week, core_snapshot=core)
        instance["eligibility"] = eligibility
        instance["billing"] = eligibility.get("billing") or "Opening Slot"
        instance["guarantee"] = festival_contract_runtime.intelligent_offer_guarantee(instance, artist)
        instance["fee_intelligence_model"] = "3.0E1-festival-fee-intelligence-v1"
        if eligibility.get("invited"):
            instance["organic_invite_eligible"] = True
            if _safe_int(instance.get("event_week")) - int(week) <= festival_contract_intelligence.ORGANIC_INVITE_LEAD_WEEKS:
                instance["status"] = "invited"
                instance["acquisition_channel"] = "organic_invite"
                instance["organic_invite_sent_week"] = int(week)
                instance["organic_invite_lead_weeks"] = festival_contract_intelligence.ORGANIC_INVITE_LEAD_WEEKS
                instance.update(festival_contract_runtime.offer_update(instance, source="organic_invite", week=int(week)))
                invites += 1
            else:
                instance["status"] = "locked"
                instance["acquisition_channel"] = "future_organic_invite"
        elif instance.get("invite_only"):
            instance["status"] = "locked"
            instance["acquisition_channel"] = "invite_only"
        else:
            instance["status"] = "open"
            instance["acquisition_channel"] = "self_application"
        await db.career_events.insert_one(instance.copy())
        created += 1
        if instance["status"] == "invited":
            msg_type = MT.FESTIVAL_INVITE if instance.get("event_type") == "festival" else MT.EVENT_INVITE
            await career_messages.create_career_message(
                db,
                artist_id=artist_id,
                message_type=msg_type,
                sender_name=f"Booking · {instance['name']}",
                sender_type=MT.SENDER_INDUSTRY,
                body=(
                    f"Gostaríamos de convidar {artist.get('stage_name') or 'você'} para se apresentar no {instance['name']} "
                    f"em {instance['market']} na Semana {instance['event_week']}. A proposta inclui "
                    f"cachê de ${instance['guarantee']:,} e billing {instance.get('billing_label') or _public_event(instance).get('billing_label')}."
                ),
                created_week=int(week),
                read=False,
                priority=MT.PRIORITY_HIGH if instance.get("tier", 1) >= 3 else MT.PRIORITY_NORMAL,
                expires_week=int(instance["application_deadline_week"]),
                action_type="event_invitation",
                action_payload={"event_id": instance["id"]},
                metadata={
                    "source_system": "events_agent",
                    "events_agent_version": events_agent.EVENTS_AGENT_VERSION,
                    "event_id": instance["id"],
                    "event_name": instance["name"],
                    "event_type": instance["event_type"],
                    "status": "pending",
                    "market": instance["market"],
                    "event_week": instance["event_week"],
                    "billing": instance["billing"],
                    "guarantee": instance["guarantee"],
                    "production_cost": instance["production_cost"],
                    "contract": {
                        "event": instance["name"],
                        "venue": instance["venue_name"],
                        "market": instance["market"],
                        "date": f"Semana {instance['event_week']}",
                        "guarantee": instance["guarantee"],
                        "billing": instance["billing"],
                        "capacity": instance["capacity"],
                        "production_cost": instance["production_cost"],
                    },
                },
            )
    festival_bundle = await festival_identity.ensure_year_editions(db, artist_id, week=week)
    festival_editions = list(festival_bundle.get("editions") or [])
    for edition in festival_editions:
        if _safe_int(edition.get("event_week"), 0) < int(week):
            continue
        instance = festival_identity.edition_to_event(edition, artist_id, current_week=week)
        existing = await db.career_events.find_one({"artist_id": artist_id, "id": instance["id"]}, {"_id": 0})
        if existing:
            if str(instance.get("special_event_type") or "") == "monumentum" and str(existing.get("status") or "") in {"locked", "open"}:
                instance["relationship_snapshot"] = _relationship_snapshot(artist, instance, week=int(week))
                refreshed = events_agent.evaluate_opportunity(artist, instance, week=week, core_snapshot=core)
                refresh_update: Dict[str, Any] = {
                    "eligibility": refreshed,
                    "billing": refreshed.get("billing") or "Opening Slot",
                    "monumentum": instance.get("monumentum") or {},
                    "festival": instance.get("festival") or existing.get("festival") or {},
                    "lineup": instance.get("lineup") or existing.get("lineup") or {},
                    "schedule": instance.get("schedule") or existing.get("schedule") or {},
                    "poster": instance.get("poster") or existing.get("poster") or {},
                    "updated_at": _now_iso(),
                }
                refresh_update["guarantee"] = festival_contract_runtime.intelligent_offer_guarantee({**existing, **instance, **refresh_update}, artist)
                if refreshed.get("invited"):
                    refresh_update["organic_invite_eligible"] = True
                    weeks_until = _safe_int(instance.get("event_week")) - int(week)
                    if weeks_until <= festival_contract_intelligence.ORGANIC_INVITE_LEAD_WEEKS:
                        refresh_update.update({
                            "status": "invited",
                            "acquisition_channel": "organic_invite",
                            "organic_invite_sent_week": int(week),
                            "organic_invite_lead_weeks": festival_contract_intelligence.ORGANIC_INVITE_LEAD_WEEKS,
                            **festival_contract_runtime.offer_update({**existing, **instance, **refresh_update}, source="organic_invite", week=int(week)),
                        })
                        invites += 1
                        await career_messages.create_career_message(
                            db, artist_id=artist_id, message_type=MT.FESTIVAL_INVITE,
                            sender_name="Booking · Monumentum Music Festival", sender_type=MT.SENDER_INDUSTRY,
                            body=(
                                f"O Monumentum Music Festival reconheceu seu ciclo atual e enviou um convite para "
                                f"{instance.get('festival_city') or instance.get('market')} na Semana {instance.get('event_week')}. "
                                f"Billing proposto: {refresh_update.get('billing')}."
                            ),
                            created_week=int(week), read=False, priority=MT.PRIORITY_HIGH,
                            expires_week=_safe_int(refresh_update.get("offer_expires_week"), int(week) + 3),
                            action_type="event_invitation", action_payload={"event_id": instance.get("id")},
                            metadata={
                                "source_system": "monumentum_score", "event_id": instance.get("id"),
                                "monumentum_score": refreshed.get("monumentum_score"),
                                "edition_year": (instance.get("festival") or {}).get("edition_year"),
                            },
                        )
                await db.career_events.update_one({"artist_id": artist_id, "id": instance["id"]}, {"$set": refresh_update})
            continue
        instance["relationship_snapshot"] = _relationship_snapshot(artist, instance, week=int(week))
        eligibility = events_agent.evaluate_opportunity(artist, instance, week=week, core_snapshot=core)
        instance["eligibility"] = eligibility
        instance["billing"] = eligibility.get("billing") or "Opening Slot"
        instance["guarantee"] = festival_contract_runtime.intelligent_offer_guarantee(instance, artist)
        instance["fee_intelligence_model"] = "3.0E1-festival-fee-intelligence-v1"
        if eligibility.get("invited"):
            instance["organic_invite_eligible"] = True
            if _safe_int(instance.get("event_week")) - int(week) <= festival_contract_intelligence.ORGANIC_INVITE_LEAD_WEEKS:
                instance["status"] = "invited"
                instance["acquisition_channel"] = "organic_invite"
                instance["organic_invite_sent_week"] = int(week)
                instance["organic_invite_lead_weeks"] = festival_contract_intelligence.ORGANIC_INVITE_LEAD_WEEKS
                instance.update(festival_contract_runtime.offer_update(instance, source="organic_invite", week=int(week)))
                invites += 1
            else:
                instance["status"] = "locked"
                instance["acquisition_channel"] = "future_organic_invite"
        elif instance.get("invite_only"):
            instance["status"] = "locked"
            instance["acquisition_channel"] = "invite_only"
        else:
            instance["status"] = "open"
            instance["acquisition_channel"] = "self_application"
        instance["manager_ready"] = {
            "contract_version": events_agent.MANAGER_BRIDGE_VERSION,
            "source_channels": ["self_application", "organic_invite", "manager_pitch_future"],
            "manager_pitch_enabled": False,
            "negotiable_fields": ["guarantee", "billing", "duration_minutes", "production_support", "travel_support", "deposit_percent", "merchandise_share_percent", "rehearsal_sessions", "soundcheck_required", "hotel_rooms", "flight_class", "image_rights_scope", "livestream_allowed", "replay_days", "paid_advertising_use", "mandatory_interviews", "meet_and_greet", "brand_activation", "regional_exclusivity_weeks_before", "regional_exclusivity_weeks_after", "artist_cancellation_penalty_percent"],
        }
        await db.career_events.insert_one(instance.copy())
        await _ensure_festival_profile_and_media(db, artist_id, instance, week=int(week))
        created += 1
        if instance["status"] == "invited":
            await career_messages.create_career_message(
                db,
                artist_id=artist_id,
                message_type=MT.FESTIVAL_INVITE,
                sender_name=f"Booking · {instance['name']}",
                sender_type=MT.SENDER_INDUSTRY,
                body=(
                    f"O {instance['name']} quer convidar {artist.get('stage_name') or 'você'} para a edição "
                    f"{(instance.get('festival') or {}).get('edition_year')} em {instance.get('festival_city') or instance.get('market')}. "
                    f"A proposta inclui cachê de ${instance['guarantee']:,} e billing {instance.get('billing_label') or _public_event(instance).get('billing_label')}."
                ),
                created_week=int(week),
                read=False,
                priority=MT.PRIORITY_HIGH,
                expires_week=int(instance["application_deadline_week"]),
                action_type="event_invitation",
                action_payload={"event_id": instance["id"]},
                metadata={
                    "source_system": "festival_identity",
                    "events_agent_version": events_agent.EVENTS_AGENT_VERSION,
                    "event_id": instance["id"],
                    "event_name": instance["name"],
                    "event_type": "festival",
                    "status": "pending",
                    "market": instance["market"],
                    "event_week": instance["event_week"],
                    "billing": instance["billing"],
                    "guarantee": instance["guarantee"],
                    "festival_edition_id": instance.get("festival_edition_id"),
                    "festival_profile_id": instance.get("festival_profile_id"),
                },
            )
    return {
        "created": created,
        "retired_legacy_opportunities": retired,
        "invites": invites,
        "season": season,
        "festival_editions": len(festival_editions),
        "booking_integration_version": festival_bundle.get("booking_integration_version"),
        "booking_audit": festival_bundle.get("booking_audit") or {},
        "events_agent_version": events_agent.EVENTS_AGENT_VERSION,
        "festival_identity_version": festival_identity.FESTIVAL_IDENTITY_VERSION,
    }


async def expire_old_opportunities(db, artist_id: str, *, week: int) -> int:
    result = await db.career_events.update_many(
        {
            "artist_id": artist_id,
            "status": {"$in": ["open", "invited", "locked"]},
            "application_deadline_week": {"$lt": int(week)},
        },
        {"$set": {"status": "expired", "contract_status": "expired", "expired_week": int(week), "updated_at": _now_iso()}},
    )
    offers = await db.career_events.update_many(
        {
            "artist_id": artist_id,
            "status": "offer_pending",
            "offer_expires_week": {"$lt": int(week)},
        },
        {"$set": {"status": "expired", "contract_status": "expired", "expired_week": int(week), "updated_at": _now_iso()}},
    )
    return int(getattr(result, "modified_count", 0) or 0) + int(getattr(offers, "modified_count", 0) or 0)


async def _write_finance_fallback(
    db,
    artist_id: str,
    *,
    week: int,
    direction: str,
    amount: int,
    reason: str,
    category: str,
    event_id: str,
    metadata: Optional[Dict[str, Any]] = None,
    idempotency_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Write one canonical finance row, retry-safe when a key is supplied."""
    if amount <= 0 or not hasattr(db, "finance_transactions"):
        return {}
    if idempotency_key:
        existing = await db.finance_transactions.find_one(
            {"artist_id": artist_id, "idempotency_key": idempotency_key}, {"_id": 0}
        )
        if existing:
            return dict(existing)
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0, "money": 1}) or {}
    tx_id = (
        str(uuid.uuid5(uuid.NAMESPACE_URL, f"rising-star-finance:{artist_id}:{idempotency_key}"))
        if idempotency_key else str(uuid.uuid4())
    )
    row = {
        "id": tx_id,
        "artist_id": artist_id,
        "type": direction,
        "direction": direction,
        "category": category,
        "amount": abs(round(float(amount), 2)),
        "reason": reason,
        "week": int(week),
        "balance_after": round(_safe_float(state.get("money")), 2),
        "idempotency_key": idempotency_key,
        "metadata": {
            "event_id": event_id,
            "source_system": "events_agent",
            **(metadata or {}),
        },
        "created_at": _now_iso(),
    }
    if idempotency_key:
        try:
            await db.finance_transactions.update_one(
                {"artist_id": artist_id, "idempotency_key": idempotency_key},
                {"$setOnInsert": row},
                upsert=True,
            )
        except Exception:
            concurrent = await db.finance_transactions.find_one(
                {"artist_id": artist_id, "idempotency_key": idempotency_key}, {"_id": 0}
            )
            if concurrent:
                return dict(concurrent)
            raise
        return await db.finance_transactions.find_one(
            {"artist_id": artist_id, "idempotency_key": idempotency_key}, {"_id": 0}
        ) or row
    await db.finance_transactions.insert_one(row)
    return row


async def _spend(
    db,
    artist_id: str,
    *,
    week: int,
    amount: int,
    reason: str,
    category: str,
    event_id: str,
    add_finance: Optional[Callable[..., Awaitable[Any]]] = None,
) -> None:
    if amount <= 0:
        return
    economy_service.bind_db(db)
    await economy_service.apply_transaction(
        artist_id,
        int(week),
        "expense",
        amount,
        reason,
        category=category,
        idempotency_key=f"event-expense:{event_id}:{category}:{week}",
        domain="events",
        action=category,
        metadata={"event_id": event_id, "source_system": "events_agent"},
    )


async def _refund(
    db,
    artist_id: str,
    *,
    week: int,
    amount: int,
    reason: str,
    event_id: str,
    add_finance: Optional[Callable[..., Awaitable[Any]]] = None,
) -> None:
    if amount <= 0:
        return
    economy_service.bind_db(db)
    await economy_service.apply_transaction(
        artist_id,
        int(week),
        "income",
        amount,
        reason,
        category="event_refund",
        idempotency_key=f"event-refund:{event_id}:{week}:{amount}",
        domain="events",
        action="refund",
        metadata={"event_id": event_id, "source_system": "events_agent"},
    )


async def apply_to_event(
    db,
    artist_id: str,
    event_id: str,
    *,
    add_finance: Optional[Callable[..., Awaitable[Any]]] = None,
) -> Dict[str, Any]:
    event = await db.career_events.find_one({"artist_id": artist_id, "id": event_id}, {"_id": 0})
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
    if not event:
        raise ValueError("Oportunidade de evento não encontrada")
    if event.get("status") != "open":
        raise ValueError("Este evento não está aceitando nova candidatura")
    week = _safe_int(state.get("week"), 1)
    if week > _safe_int(event.get("application_deadline_week"), week):
        raise ValueError("O prazo de candidatura já passou")
    relationship = dict(event.get("relationship_snapshot") or _relationship_snapshot(artist, event, week=week))
    event_for_eval = {**event, "relationship_snapshot": relationship}
    eligibility = events_agent.evaluate_opportunity(artist, event_for_eval, week=week, core_snapshot=_core_profile(artist, week))
    if not eligibility.get("can_apply"):
        raise ValueError((eligibility.get("blockers") or ["Você ainda não está elegível para este evento"])[0])
    competition = await _application_competition(
        db, artist_id, artist, event_for_eval, eligibility, week=week,
    )
    if _safe_int(competition.get("available_slots"), 0) <= 0:
        raise ValueError("As vagas de candidatura desta edição já foram preenchidas")
    conflicts = await _player_schedule_conflicts(db, artist_id, event)
    if conflicts:
        raise ValueError(f"Você já tem {conflicts[0].get('name') or 'outro show'} confirmado na Semana {event.get('event_week')}")
    reserve = _safe_int(event.get("application_fee")) + _safe_int(event.get("production_cost"))
    if _safe_float(state.get("money")) < reserve:
        raise ValueError(f"Você precisa de ${reserve:,} para cobrir candidatura e reserva de produção")
    await _spend(
        db, artist_id, week=week, amount=reserve,
        reason=f"Candidatura + reserva de produção — {event.get('name')}",
        category="event_application", event_id=event_id, add_finance=add_finance,
    )
    contract_update = festival_contract_runtime.application_submitted_update(event, week=week)
    update = {
        "status": "applied",
        "acquisition_channel": "self_application",
        "applied_week": week,
        "application_decision_week": week + 1,
        "application_status": "pending",
        "reserved_production_cost": _safe_int(event.get("production_cost")),
        **contract_update,
        "eligibility": eligibility,
        "relationship_snapshot": relationship,
        "application_competition": competition,
        "application_intelligence_version": festival_d4.D4_INTELLIGENCE_VERSION,
        "application_explanation": list(competition.get("reasons") or []),
        "calendar_contract": _calendar_conflict_view([]),
        "booking_integration_version": festival_booking_engine.FESTIVAL_BOOKING_INTEGRATION_VERSION,
        "updated_at": _now_iso(),
    }
    await db.career_events.update_one({"artist_id": artist_id, "id": event_id}, {"$set": update})
    relationship_after = await _update_festival_relationship(
        db, artist_id, {**event, **update}, week=week, action="application",
    )
    update["relationship_snapshot"] = relationship_after
    await db.career_events.update_one({"artist_id": artist_id, "id": event_id}, {"$set": {"relationship_snapshot": relationship_after}})
    return {"ok": True, "event": _public_event({**event, **update}, {**state, "money": _safe_float(state.get("money")) - reserve}), "competition": competition}


async def accept_invite(
    db,
    artist_id: str,
    event_id: str,
    *,
    add_finance: Optional[Callable[..., Awaitable[Any]]] = None,
) -> Dict[str, Any]:
    event = await db.career_events.find_one({"artist_id": artist_id, "id": event_id}, {"_id": 0})
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
    if not event:
        raise ValueError("Convite de evento não encontrado")
    if event.get("status") not in {"invited", "offer_pending"}:
        if event.get("status") == "scheduled":
            return {"ok": True, "event": _public_event(event, state), "already_scheduled": True}
        raise ValueError("Este convite não está mais disponível")
    week = _safe_int(state.get("week"), 1)
    conflicts = await _player_schedule_conflicts(db, artist_id, event)
    if conflicts:
        raise ValueError(f"Conflito de agenda: {conflicts[0].get('name') or 'outro show'} já está confirmado na Semana {event.get('event_week')}")
    offer_expires = _safe_int(event.get("offer_expires_week"), _safe_int(event.get("application_deadline_week"), week))
    if week > offer_expires:
        raise ValueError("O prazo para revisar esta proposta terminou")
    financials = festival_contract_runtime.confirmation_financials(event)
    cost = _safe_int(financials.get("due_now"))
    refund_on_accept = _safe_int(financials.get("refund_now"))
    if _safe_float(state.get("money")) < cost:
        raise ValueError(f"Você precisa de ${cost:,} para confirmar produção e deslocamento")
    await _spend(
        db, artist_id, week=week, amount=cost,
        reason=f"Confirmação de produção — {event.get('name')}",
        category="event_production", event_id=event_id, add_finance=add_finance,
    )
    if refund_on_accept > 0:
        await _refund(
            db, artist_id, week=week, amount=refund_on_accept,
            reason=f"Apoio de produção confirmado — {event.get('name')}",
            event_id=event_id, add_finance=add_finance,
        )
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    accepted_terms = festival_contract_intelligence.normalize_terms(event, festival_contract_runtime.contract_terms(event))
    contract_intelligence = festival_contract_intelligence.analyze(event, artist, accepted_terms)
    contract_update = festival_contract_runtime.confirmed_update({**event, "negotiated_offer": accepted_terms}, week=week)
    update = {
        "status": "scheduled",
        "accepted_contract_terms": accepted_terms,
        "binding_contract_obligations": contract_intelligence.get("binding_obligations"),
        "contract_intelligence": contract_intelligence,
        "contract_intelligence_version": festival_contract_intelligence.AGENT_VERSION,
        "manager_advisory": festival_contract_intelligence.manager_preview(contract_intelligence),
        **contract_update,
        "accepted_week": week,
        "calendar_contract": _calendar_conflict_view([]),
        "booking_integration_version": festival_booking_engine.FESTIVAL_BOOKING_INTEGRATION_VERSION,
        "updated_at": _now_iso(),
    }
    update.update(await _booking_preparation(db, artist_id, artist, {**event, **update}, week=week))
    if event.get("festival"):
        update.update(await _confirm_player_in_festival(db, artist_id, {**event, **update}, artist, week=week))
    await db.career_events.update_one({"artist_id": artist_id, "id": event_id}, {"$set": update})
    relationship_after = await _update_festival_relationship(
        db, artist_id, {**event, **update}, week=week, action="application_accepted",
    )
    update["relationship_snapshot"] = relationship_after
    await db.career_events.update_one({"artist_id": artist_id, "id": event_id}, {"$set": {"relationship_snapshot": relationship_after}})
    await notifications_service.create_notification(
        db,
        artist_id=artist_id,
        event_key=f"event_confirmed:{event_id}",
        created_week=week,
        title=f"{event.get('name')} confirmado",
        body=f"Sua apresentação está marcada para a Semana {event.get('event_week')} em {event.get('market')}.",
        category="events",
        source_app="career",
        priority="high",
        metadata={"event_id": event_id, "event_week": event.get("event_week"), "source_system": "events_agent"},
    )
    return {"ok": True, "event": _public_event({**event, **update}, {**state, "money": _safe_float(state.get("money")) - cost + refund_on_accept})}


async def decline_event(
    db, artist_id: str, event_id: str, *,
    add_finance: Optional[Callable[..., Awaitable[Any]]] = None,
) -> Dict[str, Any]:
    event = await db.career_events.find_one({"artist_id": artist_id, "id": event_id}, {"_id": 0})
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
    if not event:
        raise ValueError("Oportunidade de evento não encontrada")
    if event.get("status") not in {"invited", "offer_pending", "open", "locked"}:
        raise ValueError("Este evento não pode mais ser recusado")
    week = _safe_int(state.get("week"), 1)
    refund = 0
    if event.get("status") == "offer_pending" and str(event.get("contract_source") or event.get("acquisition_channel")) in {"application_approval", "self_application"}:
        refund = _safe_int(event.get("reserved_production_cost"), _safe_int(event.get("production_cost")))
        if refund > 0:
            await _refund(
                db, artist_id, week=week, amount=refund,
                reason=f"Reserva de produção devolvida — {event.get('name')}",
                event_id=event_id, add_finance=add_finance,
            )
    contract_update = festival_contract_runtime.closed_update(
        event, week=week, status="declined", actor="player",
        note="Oferta recusada pelo jogador antes da confirmação",
    )
    update = {"status": "declined", "declined_week": week, "offer_decline_refund": refund, **contract_update, "updated_at": _now_iso()}
    await db.career_events.update_one({"artist_id": artist_id, "id": event_id}, {"$set": update})
    relationship_after = await _update_festival_relationship(
        db, artist_id, {**event, **update}, week=week, action="invite_declined",
    )
    update["relationship_snapshot"] = relationship_after
    await db.career_events.update_one({"artist_id": artist_id, "id": event_id}, {"$set": {"relationship_snapshot": relationship_after}})
    return {"ok": True, "event": _public_event({**event, **update}, {**state, "money": _safe_float(state.get("money")) + refund})}


async def preview_event_offer(db, artist_id: str, event_id: str, proposal: Dict[str, Any]) -> Dict[str, Any]:
    event = await db.career_events.find_one({"artist_id": artist_id, "id": event_id}, {"_id": 0})
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    if not event:
        raise ValueError("Oportunidade de evento não encontrada")
    original = dict(event.get("original_contract_offer") or event.get("contract_offer") or event.get("contract_terms_snapshot") or {})
    event_for_agent = {**event, "original_contract_offer": original}
    normalized = festival_contract_intelligence.normalize_terms(event_for_agent, proposal)
    if festival_contract_intelligence.billing_rank(normalized.get("billing")) < festival_contract_intelligence.billing_rank(original.get("billing") or event.get("billing")):
        raise ValueError("Você não pode reduzir voluntariamente o billing oferecido pelo festival")
    analysis = festival_contract_intelligence.analyze(event_for_agent, artist, normalized)
    return {
        "ok": True,
        "version": FRONTEND_CONTRACT_PREVIEW_VERSION,
        "read_only": True,
        "terms": normalized,
        "analysis": analysis,
        "original_contract_offer": original,
    }


async def counter_event_offer(
    db,
    artist_id: str,
    event_id: str,
    proposal: Dict[str, Any],
) -> Dict[str, Any]:
    event = await db.career_events.find_one({"artist_id": artist_id, "id": event_id}, {"_id": 0})
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
    if not event:
        raise ValueError("Convite de evento não encontrado")
    if event.get("status") not in {"invited", "offer_pending"}:
        raise ValueError("A negociação manual só está disponível para ofertas contratuais pendentes")
    week = _safe_int(state.get("week"), 1)
    if week > _safe_int(event.get("offer_expires_week"), _safe_int(event.get("application_deadline_week"), week)):
        raise ValueError("O prazo para responder à proposta terminou")
    round_no = _safe_int(event.get("negotiation_round"), 0) + 1
    if round_no > 3:
        raise ValueError("A equipe encerrou novas rodadas de negociação")
    relationship = dict(event.get("relationship_snapshot") or _relationship_snapshot(artist, event, week=week))
    event_for_agent = {**event, "relationship_snapshot": relationship}
    proposal = festival_contract_intelligence.normalize_terms(event_for_agent, proposal)
    original_terms = festival_contract_intelligence.normalize_terms(event_for_agent, event.get("original_contract_offer") or event.get("contract_terms_snapshot") or {})
    billing_order = festival_contract_intelligence.BILLING_ORDER
    original_billing = str(original_terms.get("billing") or event.get("billing") or "Opening Slot")
    requested_billing = str(proposal.get("billing") or original_billing)
    if requested_billing in billing_order and original_billing in billing_order and billing_order.index(requested_billing) < billing_order.index(original_billing):
        raise ValueError("A contraproposta do artista não pode rebaixar o próprio billing sem uma concessão institucional equivalente")
    if _safe_int(proposal.get("guarantee")) < _safe_int(original_terms.get("guarantee"), _safe_int(event.get("guarantee"))):
        raise ValueError("O jogador não reduz o próprio cachê diretamente; concessões financeiras só aparecem em contrapropostas do festival")
    contract_analysis = festival_contract_intelligence.analyze(event_for_agent, artist, proposal)
    result = events_agent.evaluate_counter_offer(artist, event_for_agent, proposal, week=week)
    result["contract_analysis"] = contract_analysis
    history = list(event.get("negotiation_history") or [])
    history.append({
        "round": round_no,
        "week": week,
        "status": result.get("status"),
        "proposal": result.get("proposal"),
        "institution_offer": result.get("institution_offer"),
        "decision_score": result.get("decision_score"),
        "reasons": list(result.get("reasons") or []),
        "events_agent_version": events_agent.EVENTS_AGENT_VERSION,
    })
    update: Dict[str, Any] = {
        "negotiation_round": round_no,
        "negotiation_status": result.get("status"),
        "negotiation_result": result,
        "negotiation_history": history[-8:],
        "application_intelligence_version": festival_d4.D4_INTELLIGENCE_VERSION,
        "updated_at": _now_iso(),
    }
    if result.get("accepted"):
        terms = festival_contract_intelligence.normalize_terms(event, {**proposal, **dict(result.get("proposal") or {})})
        update.update({
            "guarantee": _safe_int(terms.get("guarantee"), _safe_int(event.get("guarantee"))),
            "billing": terms.get("billing") or event.get("billing"),
            "set_duration_minutes": _safe_int(terms.get("duration_minutes"), _safe_int(event.get("set_duration_minutes"), 45)),
            "production_support": bool(terms.get("production_support")),
            "travel_support": bool(terms.get("travel_support")),
            "priority": terms.get("priority") or event.get("priority") or "standard",
            "negotiated_offer": terms,
            "pending_institution_offer": None,
            "contract_intelligence": festival_contract_intelligence.analyze(event, artist, terms),
            "contract_intelligence_version": festival_contract_intelligence.AGENT_VERSION,
        })
        relation_action = "counter_accepted"
    elif result.get("institution_counter"):
        institution_terms = festival_contract_intelligence.normalize_terms(event, {**proposal, **dict(result.get("institution_offer") or {})})
        update["pending_institution_offer"] = institution_terms
        update["contract_intelligence"] = festival_contract_intelligence.analyze(event, artist, institution_terms)
        update["contract_intelligence_version"] = festival_contract_intelligence.AGENT_VERSION
        relation_action = "institution_counter"
    else:
        update["pending_institution_offer"] = None
        relation_action = "counter_rejected"
    await db.career_events.update_one({"artist_id": artist_id, "id": event_id}, {"$set": update})
    relationship_after = await _update_festival_relationship(
        db, artist_id, {**event, **update}, week=week, action=relation_action,
    )
    update["relationship_snapshot"] = relationship_after
    await db.career_events.update_one({"artist_id": artist_id, "id": event_id}, {"$set": {"relationship_snapshot": relationship_after}})
    response_label = {
        "accepted": "A equipe aceitou sua contraproposta.",
        "institution_counter": "A equipe enviou uma proposta intermediária.",
        "rejected": "A equipe manteve os termos originais.",
    }.get(str(result.get("status")), "A negociação foi atualizada.")
    await career_messages.create_career_message(
        db,
        artist_id=artist_id,
        message_type=MT.FESTIVAL_INVITE if event.get("festival") else MT.EVENT_INVITE,
        sender_name=f"Booking · {event.get('name')}",
        sender_type=MT.SENDER_INDUSTRY,
        body=response_label + " " + " ".join(list(result.get("reasons") or [])[:2]),
        created_week=week,
        read=False,
        priority=MT.PRIORITY_HIGH if result.get("accepted") else MT.PRIORITY_NORMAL,
        expires_week=_safe_int(event.get("application_deadline_week"), week),
        action_type="event_invitation",
        action_payload={"event_id": event_id},
        metadata={
            "source_system": "events_agent",
            "events_agent_version": events_agent.EVENTS_AGENT_VERSION,
            "event_id": event_id,
            "negotiation_status": result.get("status"),
            "negotiation_round": round_no,
            "manager_system_active": False,
        },
    )
    return {"ok": True, "result": result, "event": _public_event({**event, **update}, state)}


async def accept_institution_counter(db, artist_id: str, event_id: str) -> Dict[str, Any]:
    event = await db.career_events.find_one({"artist_id": artist_id, "id": event_id}, {"_id": 0})
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
    if not event or event.get("status") not in {"invited", "offer_pending"}:
        raise ValueError("Convite de evento não encontrado")
    offer = dict(event.get("pending_institution_offer") or {})
    if not offer:
        raise ValueError("Não existe contraproposta institucional pendente")
    update = {
        "guarantee": _safe_int(offer.get("guarantee"), _safe_int(event.get("guarantee"))),
        "billing": offer.get("billing") or event.get("billing"),
        "set_duration_minutes": _safe_int(offer.get("duration_minutes"), _safe_int(event.get("set_duration_minutes"), 45)),
        "production_support": bool(offer.get("production_support")),
        "travel_support": bool(offer.get("travel_support")),
        "priority": offer.get("priority") or event.get("priority") or "standard",
        "negotiation_status": "accepted_institution_counter",
        "negotiated_offer": offer,
        "pending_institution_offer": None,
        "updated_at": _now_iso(),
    }
    await db.career_events.update_one({"artist_id": artist_id, "id": event_id}, {"$set": update})
    week = _safe_int(state.get("week"), 1)
    relationship_after = await _update_festival_relationship(
        db, artist_id, {**event, **update}, week=week, action="counter_accepted",
    )
    update["relationship_snapshot"] = relationship_after
    await db.career_events.update_one(
        {"artist_id": artist_id, "id": event_id},
        {"$set": {"relationship_snapshot": relationship_after}},
    )
    return {"ok": True, "event": _public_event({**event, **update}, state)}


async def withdraw_event(
    db,
    artist_id: str,
    event_id: str,
    *,
    add_finance: Optional[Callable[..., Awaitable[Any]]] = None,
) -> Dict[str, Any]:
    event = await db.career_events.find_one({"artist_id": artist_id, "id": event_id}, {"_id": 0})
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
    if not event:
        raise ValueError("Evento não encontrado")
    if event.get("status") not in {"applied", "offer_pending", "scheduled"}:
        raise ValueError("Este evento não pode ser cancelado neste momento")
    week = _safe_int(state.get("week"), 1)
    weeks_until = _safe_int(event.get("event_week"), week) - week
    previous_status = str(event.get("status"))
    no_show = previous_status == "scheduled" and weeks_until <= 0
    new_status = "no_show" if no_show else "cancelled"
    refund = 0
    if previous_status in {"applied", "offer_pending"}:
        refund = _safe_int(event.get("reserved_production_cost"), _safe_int(event.get("production_cost")))
    elif weeks_until > 2:
        refund = int(_safe_int(event.get("production_cost")) * 0.50)
    if refund > 0:
        await _refund(
            db, artist_id, week=week, amount=refund,
            reason=f"Reembolso parcial de cancelamento — {event.get('name')}",
            event_id=event_id, add_finance=add_finance,
        )
    festival_update: Dict[str, Any] = {}
    if previous_status == "scheduled" and event.get("festival"):
        festival = festival_identity.remove_player_from_lineup(event)
        if festival:
            festival_update = {
                "festival": festival, "lineup": festival.get("lineup"),
                "schedule": festival.get("schedule"), "poster": festival.get("poster"),
            }
            await festival_identity.sync_player_withdrawal(db, artist_id=artist_id, event={**event, **festival_update})
    relationship_after = await _update_festival_relationship(
        db, artist_id, event, week=week, action="no_show" if no_show else "withdrawal",
        weeks_until_event=weeks_until,
    )
    contract_update = festival_contract_runtime.closed_update(
        event, week=week, status=new_status, actor="player",
        note=("Ausência registrada na semana do evento" if no_show else "Participação cancelada pelo jogador"),
    )
    update = {
        "status": new_status,
        "withdrawn_week": week,
        **contract_update,
        "withdrawal_previous_status": previous_status,
        "withdrawal_late": weeks_until <= 2,
        "withdrawal_refund": refund,
        "relationship_snapshot": relationship_after,
        **festival_update,
        "updated_at": _now_iso(),
    }
    await db.career_events.update_one({"artist_id": artist_id, "id": event_id}, {"$set": update})
    await notifications_service.create_notification(
        db, artist_id=artist_id, event_key=f"event_withdrawal:{event_id}:{week}",
        created_week=week, title=f"Participação cancelada: {event.get('name')}",
        body=(
            "A ausência na semana do evento foi registrada como no-show e afetou fortemente sua relação com o festival."
            if no_show else
            f"O cancelamento foi registrado. Reembolso: ${refund:,}. A relação com a equipe de booking foi atualizada."
        ),
        category="events", source_app="career", priority="high" if weeks_until <= 2 else "normal",
        metadata={"event_id": event_id, "no_show": no_show, "relationship": relationship_after},
    )
    return {"ok": True, "event": _public_event({**event, **update}, {**state, "money": _safe_float(state.get("money")) + refund})}


async def process_applications(
    db,
    artist_id: str,
    *,
    week: int,
    add_finance: Optional[Callable[..., Awaitable[Any]]] = None,
) -> Dict[str, Any]:
    rows = await db.career_events.find(
        {"artist_id": artist_id, "status": "applied", "application_decision_week": {"$lte": int(week)}},
        {"_id": 0},
    ).to_list(30)
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    accepted = 0
    rejected = 0
    # Stable order ensures two applications for the same week cannot both win.
    rows.sort(key=lambda row: (_safe_int(row.get("event_week"), 0), -_safe_int(row.get("tier"), 0), str(row.get("id") or "")))
    for event in rows:
        result = events_agent.resolve_application(artist, event, week=week)
        if result.get("accepted"):
            offer_update = festival_contract_runtime.offer_update(
                event, source="application_approval", week=int(week), application_result=result,
            )
            offer_terms = festival_contract_runtime.contract_terms(event)
            update = {
                "status": "offer_pending",
                "application_status": "approved",
                "contract_offer": offer_terms,
                "original_contract_offer": offer_terms,
                "offer_created_week": int(week),
                "application_result": result,
                "calendar_contract": _calendar_conflict_view([]),
                "booking_integration_version": festival_booking_engine.FESTIVAL_BOOKING_INTEGRATION_VERSION,
                **offer_update,
                "updated_at": _now_iso(),
            }
            accepted += 1
            title = f"Oferta recebida: {event.get('name')}"
            rank = result.get("player_rank")
            total = result.get("candidate_count")
            body = (
                f"Você ficou em #{rank} entre {total} candidatos e recebeu uma oferta para a Semana {event.get('event_week')} "
                f"com billing {event.get('billing') or 'Opening Slot'}. Revise o contrato antes de confirmar."
                if rank and total else
                f"Você recebeu uma oferta para a Semana {event.get('event_week')} com billing {event.get('billing') or 'Opening Slot'}. Revise o contrato antes de confirmar."
            )
            priority = "high"
        else:
            refund = _safe_int(event.get("reserved_production_cost"), _safe_int(event.get("production_cost")))
            await _refund(
                db, artist_id, week=week, amount=refund,
                reason=f"Reserva de produção devolvida — {event.get('name')}",
                event_id=str(event.get("id")), add_finance=add_finance,
            )
            update = {
                "status": "rejected",
                "application_status": "rejected",
                "application_result": result,
                "rejected_week": int(week),
                "calendar_contract": _calendar_conflict_view(list(result.get("calendar_conflicts") or [])),
                "booking_integration_version": festival_booking_engine.FESTIVAL_BOOKING_INTEGRATION_VERSION,
                "updated_at": _now_iso(),
            }
            rejected += 1
            title = f"Decisão de lineup: {event.get('name')}"
            body = (
                f"A candidatura não pôde ser confirmada porque você já possui outro show na Semana {event.get('event_week')}. "
                "Sua reserva de produção foi devolvida; a taxa de inscrição não é reembolsável."
                if result.get("reason") == "player_calendar_conflict"
                else (
                    f"Você ficou em #{result.get('player_rank')} entre {result.get('candidate_count')} candidatos; "
                    f"havia {result.get('available_slots')} vaga(s). Sua reserva de produção foi devolvida; a taxa de inscrição não é reembolsável."
                    if result.get("player_rank") else
                    "A equipe de booking selecionou outro artista desta vez. Sua reserva de produção foi devolvida; a taxa de inscrição não é reembolsável."
                )
            )
            priority = "normal"
        relationship_after = await _update_festival_relationship(
            db, artist_id, {**event, **update}, week=int(week),
            action="application_accepted" if result.get("accepted") else "application_rejected",
        )
        update["relationship_snapshot"] = relationship_after
        await db.career_events.update_one({"artist_id": artist_id, "id": event.get("id")}, {"$set": update})
        if result.get("accepted"):
            await career_messages.create_career_message(
                db,
                artist_id=artist_id,
                message_type=MT.FESTIVAL_INVITE if event.get("festival") else MT.EVENT_INVITE,
                sender_name=f"Booking · {event.get('name')}",
                sender_type=MT.SENDER_INDUSTRY,
                body=body,
                created_week=int(week),
                read=False,
                priority=MT.PRIORITY_HIGH,
                expires_week=_safe_int(update.get("offer_expires_week"), int(week) + 2),
                action_type="event_invitation",
                action_payload={"event_id": event.get("id")},
                metadata={
                    "source_system": "events_agent",
                    "events_agent_version": events_agent.EVENTS_AGENT_VERSION,
                    "event_id": event.get("id"),
                    "event_name": event.get("name"),
                    "status": "pending_contract_review",
                    "contract": festival_contract_runtime.build_contract_view({**event, **update}, current_week=int(week)),
                    "manager_system_active": False,
                },
            )
        await notifications_service.create_notification(
            db,
            artist_id=artist_id,
            event_key=f"event_application_result:{event.get('id')}",
            created_week=int(week),
            title=title,
            body=body,
            category="events",
            source_app="career",
            priority=priority,
            metadata={"event_id": event.get("id"), "accepted": bool(result.get("accepted")), "contract_review_required": bool(result.get("accepted")), "source_system": "events_agent"},
        )
    return {"processed": len(rows), "accepted": accepted, "rejected": rejected}


async def _record_event_log(db, artist_id: str, event: Dict[str, Any], outcome: Dict[str, Any], week: int) -> None:
    event_key = f"live_event:{event.get('id')}:{week}"
    existing = await db.event_logs.find_one({"artist_id": artist_id, "event_key": event_key}, {"_id": 0, "id": 1})
    if existing:
        return
    await db.event_logs.insert_one({
        "id": str(uuid.uuid4()),
        "artist_id": artist_id,
        "event_key": event_key,
        "week": int(week),
        "year": festival_identity.game_year_for_week(int(week)),
        "kind": outcome.get("kind"),
        "title": event.get("name"),
        "description": (
            f"{event.get('billing') or 'Live set'} at {event.get('name')} in {event.get('market')}: "
            f"{outcome.get('attendance', 0):,}/{outcome.get('capacity', 0):,} attendance, {outcome.get('grade')} result."
        ),
        "market": event.get("market"),
        "venue_name": event.get("venue_name"),
        "event_type": event.get("event_type"),
        "event_tier": event.get("tier"),
        "attendance": outcome.get("attendance"),
        "capacity": outcome.get("capacity"),
        "weekly_streams": _safe_int(outcome.get("stream_boost"), 0),
        "billing": outcome.get("billing") or event.get("billing"),
        "stage_context": dict(outcome.get("stage_context") or {}),
        "preparation": dict(outcome.get("preparation") or {}),
        "festival_prestige_points": outcome.get("festival_prestige_points"),
        "source_system": "events_agent",
        "events_agent_version": events_agent.EVENTS_AGENT_VERSION,
        "festival_performance_runtime_version": outcome.get("festival_performance_runtime_version"),
        "is_player_event": True,
        "player_facing": True,
        "created_at": _now_iso(),
    })


def _callable_accepts_keyword(func: Callable[..., Any], keyword: str) -> bool:
    try:
        signature = inspect.signature(func)
    except (TypeError, ValueError):
        return False
    return keyword in signature.parameters or any(
        parameter.kind == inspect.Parameter.VAR_KEYWORD
        for parameter in signature.parameters.values()
    )


async def _maybe_inject_performance_fault(
    fault_injector: Optional[Callable[[str], Any]], stage: str,
) -> None:
    """Test-only hook used to prove crash/retry idempotency between effects."""
    if not fault_injector:
        return
    value = fault_injector(stage)
    if inspect.isawaitable(value):
        await value


async def _mark_execution_effect(
    db, artist_id: str, execution_key: str, effect_name: str,
) -> None:
    await db.festival_performance_executions.update_one(
        {"artist_id": artist_id, "execution_key": execution_key},
        {"$set": {
            f"effects.{effect_name}.status": "applied",
            f"effects.{effect_name}.updated_at": _now_iso(),
            "updated_at": _now_iso(),
        }},
    )


def _frozen_stream_candidates(releases: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return sorted(
        [dict(row) for row in releases],
        key=lambda row: (
            _safe_int(row.get("weekly_streams"), 0),
            _safe_int(row.get("release_week"), 0),
            str(row.get("id") or ""),
        ),
        reverse=True,
    )[:5]


async def process_scheduled_events(
    db,
    artist_id: str,
    *,
    week: int,
    add_finance: Optional[Callable[..., Awaitable[Any]]] = None,
    fault_injector: Optional[Callable[[str], Any]] = None,
) -> Dict[str, Any]:
    """Execute confirmed shows through a retry-safe persisted effect saga.

    D5.2A freezes the performance result and every variable allocation before
    the first mutation. Each money/career/catalog effect is then guarded by an
    atomic marker on its target document. A crash can leave the execution in
    ``processing``, but retrying reuses the frozen plan and cannot increment a
    target twice.
    """
    rows = await db.career_events.find(
        {"artist_id": artist_id, "status": "scheduled", "event_week": {"$lte": int(week)}},
        {"_id": 0},
    ).sort("event_week", 1).to_list(50)

    # Recovery path for a prior interrupted execution whose career event was
    # already moved by an older build. New D5.2A executions keep the event
    # scheduled until the saga itself is complete, but migrated saves may not.
    processing_rows = await db.festival_performance_executions.find(
        {"artist_id": artist_id, "status": "processing"},
        {"_id": 0, "event_id": 1},
    ).to_list(50)
    pending_event_ids = [str(row.get("event_id")) for row in processing_rows if row.get("event_id")]
    if pending_event_ids:
        recovery_events = await db.career_events.find(
            {"artist_id": artist_id, "id": {"$in": pending_event_ids}}, {"_id": 0},
        ).to_list(50)
        existing_ids = {str(row.get("id")) for row in rows}
        rows.extend(row for row in recovery_events if str(row.get("id")) not in existing_ids)
        rows.sort(key=lambda row: (_safe_int(row.get("event_week"), 0), str(row.get("id") or "")))

    completed: List[Dict[str, Any]] = []
    reused = 0
    recovered = 0
    reconciliation_required: List[Dict[str, Any]] = []

    for event in rows:
        event_id = str(event.get("id") or "")
        execution_key = f"performance:{artist_id}:{event_id}"
        prior = await db.festival_performance_executions.find_one(
            {"artist_id": artist_id, "execution_key": execution_key}, {"_id": 0},
        )
        if prior and prior.get("status") == "completed":
            outcome = dict(prior.get("outcome") or event.get("outcome") or {})
            persisted_update = dict(prior.get("event_update") or {})
            if not persisted_update:
                persisted_update = {"status": "completed", "outcome": outcome, "updated_at": _now_iso()}
            else:
                persisted_update["updated_at"] = _now_iso()
            await db.career_events.update_one(
                {"artist_id": artist_id, "id": event_id}, {"$set": persisted_update},
            )
            completed.append({
                "event_id": event_id,
                "name": event.get("name"),
                "outcome": outcome,
                "idempotent_reuse": True,
            })
            reused += 1
            continue

        if prior and prior.get("status") == "reconciliation_required":
            reconciliation_required.append({
                "event_id": event_id,
                "execution_key": execution_key,
                "reason": prior.get("reconciliation_reason") or "manual_reconciliation_required",
            })
            continue

        # Old D5.1 processing records did not freeze an outcome/effect plan.
        # Automatically replaying them could duplicate an unknowable subset of
        # effects, so quarantine them for explicit reconciliation instead.
        if prior and prior.get("status") == "processing" and not prior.get("effect_plan"):
            await db.festival_performance_executions.update_one(
                {"artist_id": artist_id, "execution_key": execution_key},
                {"$set": {
                    "status": "reconciliation_required",
                    "reconciliation_reason": "legacy_processing_without_frozen_effect_plan",
                    "saga_version": FESTIVAL_EXECUTION_SAGA_VERSION,
                    "updated_at": _now_iso(),
                }},
            )
            reconciliation_required.append({
                "event_id": event_id,
                "execution_key": execution_key,
                "reason": "legacy_processing_without_frozen_effect_plan",
            })
            continue

        artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
        state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {}
        if not artist or not state:
            raise RuntimeError(f"Cannot execute {execution_key}: save core documents are missing")

        if prior and prior.get("effect_plan") and prior.get("outcome"):
            effect_plan = dict(prior.get("effect_plan") or {})
            outcome = dict(prior.get("outcome") or {})
            preparation = dict(prior.get("preparation") or event.get("preparation") or {})
            recovered += 1
        else:
            releases = await _player_releases_for_live_runtime(db, artist_id)
            energy_before = _safe_int(state.get("energy"), 0)
            preparation = dict(event.get("preparation") or festival_performance_runtime.build_preparation_plan(
                artist,
                event,
                current_week=_safe_int(event.get("accepted_week") or event.get("applied_week"), int(week)),
                releases=releases,
            ))
            runtime_event = {**event, "preparation": preparation, "performance_releases": releases}
            outcome = events_agent.calculate_performance_outcome(
                {**artist, "current_energy": energy_before}, runtime_event, week=int(week),
            )
            outcome["scheduled_week"] = _safe_int(event.get("event_week"), int(week))
            outcome["executed_week"] = int(week)
            outcome["late_execution_weeks"] = max(
                0, int(week) - _safe_int(event.get("event_week"), int(week)),
            )
            outcome["executed_on_scheduled_week"] = outcome["late_execution_weeks"] == 0

            stream_plan = {"total": 0, "allocations": [], "model": "not_applicable"}
            if event.get("festival"):
                stream_plan = _build_festival_stream_boost_plan(
                    _frozen_stream_candidates(releases), event=event, outcome=outcome,
                )
            outcome["stream_impact"] = dict(stream_plan)
            outcome["stream_boost"] = _safe_int(
                stream_plan.get("total"), _safe_int(outcome.get("stream_boost"), 0),
            )

            market = str(event.get("market") or artist.get("home_market") or "USA")
            regional_after = market_engine.clean_market_map(artist.get("regional_popularity") or {})
            regional_after[market] = round(min(
                100.0,
                regional_after.get(market, 0.0) + _safe_float(outcome.get("market_popularity_gain")),
            ), 4)
            temp_gain = _safe_int(outcome.get("temporary_listener_gain"), 0)
            stream_boost = _safe_int(outcome.get("stream_boost"), 0)
            artist_inc: Dict[str, Any] = {
                "fans": _safe_int(outcome.get("fans_gained"), 0),
                "hype": _safe_float(outcome.get("hype_gain"), 0.0),
                "reputation": _safe_float(outcome.get("reputation_gain"), 0.0),
                "temporary_release_audience": temp_gain,
                "current_monthly_listeners": temp_gain,
                "monthly_listeners": temp_gain,
            }
            if stream_boost:
                artist_inc.update({
                    "total_streams": stream_boost,
                    "weekly_streams": stream_boost,
                    f"regional_weekly_streams.{market}": stream_boost,
                })
            if event.get("festival"):
                brand_id = str((event.get("festival") or {}).get("brand_id") or "festival")
                artist_inc.update({
                    "festival_performance_count": 1,
                    "festival_prestige": _safe_float(outcome.get("festival_prestige_points"), 0.0),
                    f"festival_reputation_by_brand.{brand_id}": max(
                        0.0, _safe_float(outcome.get("festival_prestige_points"), 0.0) / 10.0,
                    ),
                })
            artist_set: Dict[str, Any] = {
                "regional_popularity": regional_after,
                "events_agent_version": events_agent.EVENTS_AGENT_VERSION,
                "last_live_event_week": int(week),
                "last_live_event_id": event_id,
                "festival_performance_runtime_version": outcome.get("festival_performance_runtime_version"),
            }
            if event.get("festival"):
                artist_set["last_festival_performance"] = outcome

            effect_plan = {
                "version": FESTIVAL_EXECUTION_SAGA_VERSION,
                "stream_plan": stream_plan,
                "state": {
                    "energy_before": energy_before,
                    "energy_after": max(0, energy_before - _safe_int(outcome.get("energy_cost"))),
                    "money_delta": _safe_int(outcome.get("total_payout"), 0),
                },
                "artist": {"set": artist_set, "inc": artist_inc, "market": market},
            }
            await db.festival_performance_executions.update_one(
                {"artist_id": artist_id, "execution_key": execution_key},
                {
                    "$set": {
                        "artist_id": artist_id,
                        "execution_key": execution_key,
                        "event_id": event_id,
                        "festival_edition_id": event.get("festival_edition_id"),
                        "event_week": event.get("event_week"),
                        "status": "processing",
                        "runtime_version": festival_performance_runtime.FESTIVAL_PERFORMANCE_RUNTIME_VERSION,
                        "saga_version": FESTIVAL_EXECUTION_SAGA_VERSION,
                        "outcome": outcome,
                        "preparation": preparation,
                        "effect_plan": effect_plan,
                        "attempt_count": _safe_int((prior or {}).get("attempt_count"), 0) + 1,
                        "updated_at": _now_iso(),
                    },
                    "$setOnInsert": {"created_at": _now_iso()},
                },
                upsert=True,
            )
            await _maybe_inject_performance_fault(fault_injector, "after_plan")

        stream_plan = dict(effect_plan.get("stream_plan") or {})
        stream_impact = {"total": 0, "allocations": [], "model": "not_applicable"}
        if event.get("festival"):
            stream_impact = await _apply_festival_stream_boost(
                db,
                artist_id,
                event=event,
                outcome=outcome,
                week=int(week),
                execution_key=execution_key,
                plan=stream_plan,
            )
        outcome["stream_impact"] = stream_impact
        outcome["stream_boost"] = _safe_int(
            stream_impact.get("total"), _safe_int(outcome.get("stream_boost"), 0),
        )
        await _mark_execution_effect(db, artist_id, execution_key, "catalog_streams")
        await _maybe_inject_performance_fault(fault_injector, "after_streams")

        state_plan = dict(effect_plan.get("state") or {})
        state_effect_key = f"{execution_key}:game-state"
        await db.game_states.update_one(
            {
                "artist_id": artist_id,
                FESTIVAL_EFFECT_MARKER_FIELD: {"$ne": state_effect_key},
            },
            {
                "$set": {"energy": _safe_int(state_plan.get("energy_after"), 0)},
                "$inc": {"money": float(_safe_int(state_plan.get("money_delta"), 0))},
                "$addToSet": {FESTIVAL_EFFECT_MARKER_FIELD: state_effect_key},
            },
        )
        await _mark_execution_effect(db, artist_id, execution_key, "game_state")
        await _maybe_inject_performance_fault(fault_injector, "after_state")

        payout = _safe_int(state_plan.get("money_delta"), 0)
        if payout > 0:
            payout_reason = f"Live performance payout — {event.get('name')}"
            finance_key = f"{execution_key}:finance:payout"
            finance_metadata = {
                "event_id": event_id,
                "source_system": "events_agent",
                "attendance": outcome.get("attendance"),
                "billing": outcome.get("billing"),
                "contract_guarantee": outcome.get("contract_guarantee"),
                "guarantee_paid": outcome.get("guarantee_paid"),
                "guarantee_paid_in_full": outcome.get("contract_guarantee_paid_in_full"),
                "merch_bonus": outcome.get("merch_bonus"),
                "runtime_version": outcome.get("festival_performance_runtime_version"),
            }
            if add_finance and _callable_accepts_keyword(add_finance, "idempotency_key"):
                await add_finance(
                    artist_id,
                    int(week),
                    "income",
                    payout,
                    payout_reason,
                    category="event_performance",
                    metadata=finance_metadata,
                    idempotency_key=finance_key,
                )
            else:
                await _write_finance_fallback(
                    db,
                    artist_id,
                    week=int(week),
                    direction="income",
                    amount=payout,
                    reason=payout_reason,
                    category="event_performance",
                    event_id=event_id,
                    metadata=finance_metadata,
                    idempotency_key=finance_key,
                )
        await _mark_execution_effect(db, artist_id, execution_key, "finance_ledger")
        await _maybe_inject_performance_fault(fault_injector, "after_finance")

        artist_plan = dict(effect_plan.get("artist") or {})
        artist_effect_key = f"{execution_key}:artist-career"
        await db.artists.update_one(
            {"id": artist_id, FESTIVAL_EFFECT_MARKER_FIELD: {"$ne": artist_effect_key}},
            {
                "$set": dict(artist_plan.get("set") or {}),
                "$inc": dict(artist_plan.get("inc") or {}),
                "$addToSet": {FESTIVAL_EFFECT_MARKER_FIELD: artist_effect_key},
            },
        )
        await _mark_execution_effect(db, artist_id, execution_key, "artist_career")
        await _maybe_inject_performance_fault(fault_injector, "after_artist")

        if event.get("festival"):
            relationship_effect_key = f"{execution_key}:festival-relationship"
            relationship_after = await _update_festival_relationship(
                db,
                artist_id,
                event,
                week=int(week),
                action="completed",
                grade=str(outcome.get("grade") or "solid"),
                outcome=outcome,
                idempotency_key=relationship_effect_key,
            )
        else:
            relationship_after = dict(event.get("relationship_snapshot") or {})
        await _mark_execution_effect(db, artist_id, execution_key, "festival_relationship")
        await _maybe_inject_performance_fault(fault_injector, "after_relationship")

        contract_update = festival_contract_runtime.completion_update(event, week=int(week))
        event_update = {
            "status": "completed",
            "completed_week": int(week),
            **contract_update,
            "outcome": outcome,
            "preparation": preparation,
            "performance_execution_id": execution_key,
            "festival_performance_runtime_version": outcome.get("festival_performance_runtime_version"),
            "relationship_snapshot": relationship_after,
            "updated_at": _now_iso(),
        }

        if event.get("festival_edition_id"):
            await db.festival_editions.update_one(
                {"artist_id": artist_id, "id": event.get("festival_edition_id")},
                {"$set": {
                    "status": "completed",
                    "completed_week": int(week),
                    "player_result": {
                        "artist_id": artist_id,
                        "billing": event.get("billing"),
                        "schedule_entry": festival_truth_contract.schedule_entry_for(
                            event.get("schedule") or (event.get("festival") or {}).get("schedule") or {},
                            {"artist_id": artist_id, "is_player": True},
                        ),
                        "preparation": preparation,
                        "outcome": outcome,
                    },
                    "festival_performance_runtime_version": outcome.get("festival_performance_runtime_version"),
                    "updated_at": _now_iso(),
                }},
            )
        await _mark_execution_effect(db, artist_id, execution_key, "festival_edition")
        await _maybe_inject_performance_fault(fault_injector, "after_edition")

        await _record_event_log(db, artist_id, event, outcome, int(week))
        await notifications_service.create_notification(
            db,
            artist_id=artist_id,
            event_key=f"event_completed:{event_id}",
            created_week=int(week),
            title=f"{event.get('name')}: set {str(outcome.get('grade') or 'concluído')}",
            body=(
                f"Você se apresentou para {outcome.get('attendance', 0):,} pessoas em "
                f"{artist_plan.get('market') or event.get('market') or 'USA'}, recebeu "
                f"${outcome.get('total_payout', 0):,}, ganhou aproximadamente "
                f"{outcome.get('fans_gained', 0):,} fãs e gerou "
                f"{outcome.get('stream_boost', 0):,} streams adicionais no catálogo."
            ),
            category="events",
            source_app="career",
            priority="high" if outcome.get("grade") in {"breakout", "strong"} else "normal",
            metadata={
                "event_id": event_id,
                "outcome": outcome,
                "source_system": "events_agent",
                "festival_performance_runtime_version": outcome.get("festival_performance_runtime_version"),
            },
        )
        if event.get("festival"):
            # Keep the historical variable name used by the D1.2 static QA
            # while the persisted completion payload remains `event_update`.
            update = event_update
            recap_event = {**event, **update}
            await _ensure_festival_profile_and_media(db, artist_id, recap_event, week=int(week))
            await _festival_space_post(
                db, artist_id, recap_event, week=int(week), phase="recap", artist=artist, outcome=outcome,
            )
            await _write_billbowl_festival_article(
                db, artist_id, artist=artist, event=recap_event, outcome=outcome, week=int(week),
            )
        await _mark_execution_effect(db, artist_id, execution_key, "world_reactions")
        await _maybe_inject_performance_fault(fault_injector, "after_world_reactions")

        await db.festival_performance_executions.update_one(
            {"artist_id": artist_id, "execution_key": execution_key},
            {"$set": {
                "status": "completed",
                "outcome": outcome,
                "effect_plan": effect_plan,
                "event_update": event_update,
                "effects_applied": True,
                "completed_week": int(week),
                "saga_version": FESTIVAL_EXECUTION_SAGA_VERSION,
                "updated_at": _now_iso(),
            }},
            upsert=True,
        )
        await _maybe_inject_performance_fault(fault_injector, "after_execution_completed")

        # Event status moves last. If the process dies here, the completed saga
        # is found on retry and this exact persisted update is reapplied safely.
        await db.career_events.update_one(
            {"artist_id": artist_id, "id": event_id}, {"$set": event_update},
        )
        completed.append({"event_id": event_id, "name": event.get("name"), "outcome": outcome})

    return {
        "processed": len(rows),
        "completed": completed,
        "idempotent_reuse": reused,
        "recovered_processing": recovered,
        "reconciliation_required": reconciliation_required,
        "runtime_version": festival_performance_runtime.FESTIVAL_PERFORMANCE_RUNTIME_VERSION,
        "saga_version": FESTIVAL_EXECUTION_SAGA_VERSION,
    }


async def _process_festival_media_calendar(db, artist_id: str, *, week: int) -> Dict[str, int]:
    rows = await db.career_events.find(
        {"artist_id": artist_id, "annual_festival": True, "event_week": {"$gte": int(week), "$lte": int(week) + 4}},
        {"_id": 0},
    ).to_list(100)
    posted = 0
    for event in rows:
        distance = int(event.get("event_week") or week) - int(week)
        if distance == 4:
            await _festival_space_post(db, artist_id, event, week=int(week), phase="countdown_4_weeks")
            posted += 1
        elif distance == 0:
            await _festival_space_post(db, artist_id, event, week=int(week), phase="festival_week")
            posted += 1
    return {"checked": len(rows), "posted": posted}


async def process_week(
    db,
    artist_id: str,
    *,
    week: int,
    add_finance: Optional[Callable[..., Awaitable[Any]]] = None,
) -> Dict[str, Any]:
    expired = await expire_old_opportunities(db, artist_id, week=week)
    applications = await process_applications(db, artist_id, week=week, add_finance=add_finance)
    performances = await process_scheduled_events(db, artist_id, week=week, add_finance=add_finance)
    lifecycle = await advance_festival_annual_lifecycle(db, artist_id, week=int(week))
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {"week": week}
    generated = await ensure_weekly_opportunities(db, artist_id, week=week, artist=artist, state=state)
    festival_media = await _process_festival_media_calendar(db, artist_id, week=week)
    return {
        "events_system_version": EVENTS_SYSTEM_VERSION,
        "festival_performance_runtime_version": festival_performance_runtime.FESTIVAL_PERFORMANCE_RUNTIME_VERSION,
        "festival_lifecycle_version": festival_performance_runtime.FESTIVAL_EDITION_LIFECYCLE_VERSION,
        "festival_legacy_version": festival_legacy_runtime.FESTIVAL_LEGACY_VERSION,
        "expired": expired,
        "applications": applications,
        "performances": performances,
        "festival_lifecycle": lifecycle,
        "generated": generated,
        "festival_media": festival_media,
    }


async def get_overview(db, artist_id: str) -> Dict[str, Any]:
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {"week": 1, "money": 0, "energy": 0}
    week = _safe_int(state.get("week"), 1)
    lifecycle = await advance_festival_annual_lifecycle(db, artist_id, week=week)
    await ensure_weekly_opportunities(db, artist_id, week=week, artist=artist, state=state)
    await expire_old_opportunities(db, artist_id, week=week)
    rows = await db.career_events.find({"artist_id": artist_id}, {"_id": 0}).sort("event_week", 1).to_list(200)
    available = []
    applications = []
    offers = []
    scheduled = []
    history = []
    scheduled_by_week: Dict[int, List[Dict[str, Any]]] = {}
    for source in rows:
        if source.get("status") == "scheduled":
            scheduled_by_week.setdefault(_safe_int(source.get("event_week"), 0), []).append(source)
    for row in rows:
        public = _public_event(row, {**state, **artist})
        status = row.get("status")
        conflicts = [
            {k: item.get(k) for k in ("id", "name", "event_week", "status", "billing")}
            for item in scheduled_by_week.get(_safe_int(row.get("event_week"), 0), [])
            if str(item.get("id")) != str(row.get("id"))
        ]
        public["calendar_contract"] = _calendar_conflict_view(conflicts)
        public["can_book_calendar"] = not bool(conflicts)
        if status in {"open", "invited", "offer_pending", "locked"}:
            if not public.get("festival_eligibility", {}).get("eligible", True) and status == "open":
                public["status"] = "locked"
                public["status_label"] = "Exige 50K ouvintes mensais"
                public["can_apply"] = False
            available.append(public)
            if status in {"invited", "offer_pending"}:
                offers.append(public)
        elif status == "applied":
            applications.append(public)
        elif status == "scheduled":
            scheduled.append(public)
        else:
            history.append(public)
    available.sort(key=lambda r: (0 if r.get("status") in {"invited", "offer_pending"} else 1, r.get("tier", 1), r.get("event_week", 0)))
    offers.sort(key=lambda r: (r.get("event_week", 0), -r.get("tier", 1)))
    history.sort(key=lambda r: r.get("event_week", 0), reverse=True)
    core = _core_profile(artist, week)
    festival_profiles = await db.festival_profiles.find({"artist_id": artist_id}, {"_id": 0}).sort("display_name", 1).to_list(50)
    festival_editions = await db.festival_editions.find({"artist_id": artist_id}, {"_id": 0}).sort("event_week", 1).to_list(50)
    booking_calendars = await db.festival_booking_calendars.find({"artist_id": artist_id}, {"_id": 0}).sort("year", 1).to_list(10)
    booking_audit = festival_booking_engine.audit_booking_calendar(festival_editions)
    official_festival_rows = [x for x in rows if x.get("festival")]
    return {
        "events_system_version": EVENTS_SYSTEM_VERSION,
        "events_agent_version": events_agent.EVENTS_AGENT_VERSION,
        "festival_identity_version": festival_identity.FESTIVAL_IDENTITY_VERSION,
        "festival_media_model": festival_identity.FESTIVAL_MEDIA_MODEL,
        "language_policy": "pt-BR principal; termos de indústria preservados quando naturais: lineup, headliner, charts, post, trending, Hot 100.",
        "catalog_version": EVENTS_CATALOG.get("version"),
        "week": week,
        "artist": {
            "id": artist_id,
            "stage_name": artist.get("stage_name"),
            "career_stage": core.get("stage") or artist.get("core_reality_stage") or "unknown",
            "home_market": artist.get("home_market") or "USA",
            "money": _safe_float(state.get("money")),
            "energy": _safe_float(state.get("energy")),
        },
        "summary": {
            "available_count": len(available),
            "invite_count": sum(1 for x in available if x.get("status") == "invited"),
            "application_count": len(applications),
            "offer_count": len(offers),
            "scheduled_count": len(scheduled),
            "completed_count": sum(1 for x in history if x.get("status") == "completed"),
            "official_festival_count": len(official_festival_rows),
            "festival_profile_count": len(festival_profiles),
            "active_festival_edition_count": sum(1 for row in festival_editions if row.get("is_active") is not False and str(row.get("status")) not in {"completed", "archived"}),
            "archived_festival_edition_count": sum(1 for row in festival_editions if row.get("is_active") is False or str(row.get("status")) in {"completed", "archived"}),
            "next_event_week": min([_safe_int(x.get("event_week")) for x in scheduled] or [0]) or None,
            "career_stage": core.get("stage") or "unknown",
        },
        "festival_profiles": festival_profiles,
        "festival_editions": festival_editions,
        "festival_lifecycle": lifecycle,
        "festival_performance_runtime": {
            "version": festival_performance_runtime.FESTIVAL_PERFORMANCE_RUNTIME_VERSION,
            "outcome_model": festival_performance_runtime.FESTIVAL_PERFORMANCE_OUTCOME_MODEL,
            "preparation_model": festival_performance_runtime.FESTIVAL_PREPARATION_MODEL,
            "annual_lifecycle_version": festival_performance_runtime.FESTIVAL_EDITION_LIFECYCLE_VERSION,
            "manager_system_active": False,
        },
        "festival_legacy": {
            "version": festival_legacy_runtime.FESTIVAL_LEGACY_VERSION,
            "relationship_memory_model": festival_legacy_runtime.FESTIVAL_RELATIONSHIP_MEMORY_MODEL,
            "lineup_variety_model": festival_legacy_runtime.FESTIVAL_LINEUP_VARIETY_MODEL,
            "cultural_memory_model": festival_legacy_runtime.FESTIVAL_CULTURAL_MEMORY_MODEL,
            "billing_progression_model": festival_legacy_runtime.FESTIVAL_BILLING_PROGRESSION_MODEL,
            "relationship_count": len(artist.get("festival_relationships") or {}),
            "editions_with_cultural_memory": sum(1 for row in festival_editions if ((row.get("edition_result") or {}).get("cultural_memory"))),
            "manager_system_active": False,
        },
        "application_intelligence": {
            "version": festival_d4.D4_INTELLIGENCE_VERSION,
            "competition_model": festival_d4.APPLICATION_COMPETITION_MODEL,
            "negotiation_model": festival_d4.NEGOTIATION_MODEL,
            "relationship_model": festival_d4.FESTIVAL_RELATIONSHIP_MODEL,
            "contract_version": festival_contract_runtime.FESTIVAL_CONTRACT_VERSION,
            "contract_lifecycle_model": festival_contract_runtime.FESTIVAL_CONTRACT_LIFECYCLE_MODEL,
            "manager_system_active": False,
            "manual_negotiation": True,
            "locked_competition_snapshots": sum(1 for row in rows if (row.get("application_competition") or {}).get("snapshot_locked")),
            "negotiated_offers": sum(1 for row in rows if row.get("negotiation_history")),
            "festival_relationships": dict(artist.get("festival_relationships") or {}),
        },
        "booking_integration": {
            "version": festival_booking_engine.FESTIVAL_BOOKING_INTEGRATION_VERSION,
            "model": festival_booking_engine.FESTIVAL_BOOKING_MODEL,
            "calendar_rule": "one_confirmed_live_booking_per_week",
            "npc_calendar_audit": booking_audit,
            "persisted_calendars": booking_calendars,
            "player_calendar": [
                {
                    "event_id": item.get("id"),
                    "name": item.get("name"),
                    "event_week": item.get("event_week"),
                    "market": item.get("market"),
                    "billing": item.get("billing"),
                    "festival_edition_id": item.get("festival_edition_id"),
                }
                for item in scheduled
            ],
        },
        "available": available,
        "applications": applications,
        "offers": offers,
        "scheduled": scheduled,
        "history": history[:30],
        "festival_experience": {
            "version": "3.0C-festival-premium-experience-v1",
            "catalog_mode": "editorial_discovery_then_detail",
            "detail_route_enabled": True,
            "badges": ["Em destaque", "Inscrições abertas", "Exclusivo", "Você foi convidado", "Você está no lineup", "Headliner"],
            "prestige_scale": ["Regional", "Nacional", "Global", "Icônico", "Lendário"],
        },
        "special_events_foundation": {
            "version": "3.0C-special-events-contract-v1",
            "active": False,
            "category_label": "Eventos Especiais",
            "invite_only": True,
            "examples": ["Halftime show", "Concerto monumental", "Cerimônia global"],
            "festival_rules_reused": False,
        },
        "manager_foundation": {
            "contract_version": events_agent.MANAGER_BRIDGE_VERSION,
            "manager_system_active": False,
            "future_capabilities": [
                "buscar slots fechados em festivais invite-only",
                "melhorar o posicionamento da candidatura",
                "negociar cachê, billing e prioridade de palco",
                "garantir apoio de viagem e produção",
            ],
            "player_autonomy_preserved": True,
            "player_can_apply_without_manager": True,
            "organic_invites_without_manager": True,
        },
        "agent_audit": {
            "ok": all(not (x.get("eligibility") or {}).get("warnings") for x in rows),
            "runtime_events": len(rows),
            "background_artist_rows": sum(1 for x in rows if x.get("is_background_artist")),
            "official_festival_rows": len(official_festival_rows),
            "festival_profiles": len(festival_profiles),
            "festival_lineup_rows": sum(len(v or []) for x in official_festival_rows for v in ((x.get("lineup") or {}).values() if isinstance(x.get("lineup"), dict) else [])),
            "poster_rows": sum(1 for x in official_festival_rows if x.get("poster")),
            "manager_pitch_enabled": any(bool((x.get("manager_ready") or {}).get("manager_pitch_enabled")) for x in rows),
            "booking_integration_version": festival_booking_engine.FESTIVAL_BOOKING_INTEGRATION_VERSION,
            "npc_booking_calendar_ok": bool(booking_audit.get("ok")),
            "npc_same_week_conflicts": len(booking_audit.get("same_week_conflicts") or {}),
            "npc_annual_load_violations": len(booking_audit.get("annual_load_violations") or {}),
            "npc_missing_booking_snapshots": _safe_int(booking_audit.get("missing_snapshot_count"), 0),
            "player_calendar_conflicts": sum(1 for item in available + applications if (item.get("calendar_contract") or {}).get("has_conflict")),
            "festival_performance_runtime_version": festival_performance_runtime.FESTIVAL_PERFORMANCE_RUNTIME_VERSION,
            "festival_lifecycle_version": festival_performance_runtime.FESTIVAL_EDITION_LIFECYCLE_VERSION,
            "festival_legacy_version": festival_legacy_runtime.FESTIVAL_LEGACY_VERSION,
            "festival_relationship_memory_rows": sum(1 for row in (artist.get("festival_relationships") or {}).values() if row.get("memory_version")),
            "festival_cultural_memory_rows": sum(1 for row in festival_editions if ((row.get("edition_result") or {}).get("cultural_memory"))),
            "festival_lineup_variety_rows": sum(1 for row in festival_editions if row.get("lineup_memory_model") or ((row.get("edition_result") or {}).get("lineup_variety"))),
            "active_old_festival_editions": sum(1 for row in festival_editions if _safe_int(row.get("event_week"), 0) < week and row.get("is_active") is not False),
            "application_intelligence_version": festival_d4.D4_INTELLIGENCE_VERSION,
            "application_competition_model": festival_d4.APPLICATION_COMPETITION_MODEL,
            "negotiation_model": festival_d4.NEGOTIATION_MODEL,
            "relationship_model": festival_d4.FESTIVAL_RELATIONSHIP_MODEL,
            "locked_competition_snapshots": sum(1 for row in rows if (row.get("application_competition") or {}).get("snapshot_locked")),
            "competition_rows_missing_digest": sum(1 for row in rows if row.get("application_competition") and not (row.get("application_competition") or {}).get("candidate_digest")),
            "negotiated_offer_rows": sum(1 for row in rows if row.get("negotiation_history")),
            "contract_version": festival_contract_runtime.FESTIVAL_CONTRACT_VERSION,
            "pending_contract_reviews": sum(1 for row in rows if row.get("status") in {"invited", "offer_pending"}),
            "confirmed_contracts": sum(1 for row in rows if row.get("status") in {"scheduled", "completed"} and row.get("participation_contract_version")),
            "manager_system_active": False,
        },
    }


async def _festival_truth_read_model(
    db,
    artist_id: str,
    *,
    event: Dict[str, Any],
    artist: Dict[str, Any],
    state: Dict[str, Any],
) -> Dict[str, Any]:
    festival = dict(event.get("festival") or {})
    brand_id = festival.get("brand_id")
    if not brand_id:
        template_id = str(event.get("template_id") or "")
        brand_id = template_id.split("festival-brand:", 1)[-1] if template_id.startswith("festival-brand:") else None
    if not brand_id:
        return {}

    brand = festival_identity.brand_by_id(brand_id)
    edition = {}
    edition_id = event.get("festival_edition_id")
    if edition_id:
        edition = await db.festival_editions.find_one({"artist_id": artist_id, "id": edition_id}, {"_id": 0}) or {}
    lineup = edition.get("lineup") or event.get("lineup") or festival.get("lineup") or {}
    year = _safe_int(edition.get("year") or festival.get("edition_year"), festival_identity.game_year_for_week(_safe_int(event.get("event_week"), 1)))
    event_week = _safe_int(edition.get("event_week") or event.get("event_week"), 1)
    schedule = edition.get("schedule") or event.get("schedule") or festival.get("schedule") or {}
    schedule_rebuilt = False
    if brand and (not schedule or str(schedule.get("version")) != festival_truth_contract.FESTIVAL_SCHEDULE_VERSION):
        schedule = festival_truth_contract.build_schedule(brand, lineup, year=year, event_week=event_week)
        schedule_rebuilt = True
        if edition_id:
            await db.festival_editions.update_one(
                {"artist_id": artist_id, "id": edition_id},
                {"$set": {"schedule": schedule, "brand": brand, "truth_contract_version": festival_truth_contract.FESTIVAL_TRUTH_VERSION, "updated_at": _now_iso()}},
            )
    event_schedule = event.get("schedule") or festival.get("schedule") or {}
    if schedule and (schedule_rebuilt or str(event_schedule.get("version")) != festival_truth_contract.FESTIVAL_SCHEDULE_VERSION):
        await db.career_events.update_one(
            {"artist_id": artist_id, "id": event.get("id")},
            {"$set": {"schedule": schedule, "festival.schedule": schedule, "festival_truth_version": festival_truth_contract.FESTIVAL_TRUTH_VERSION, "updated_at": _now_iso()}},
        )
    audience_truth = festival_truth_contract.audience_contract(
        brand or event, schedule=schedule, edition_result=edition.get("edition_result") or {}
    )
    event["schedule"] = schedule
    event["audience_truth"] = audience_truth
    event["daily_capacity"] = audience_truth["daily_capacity"]
    event["edition_capacity"] = audience_truth["edition_capacity"]
    event["projected_attendance"] = audience_truth["projected_attendance"]
    event["media_reach"] = audience_truth["media_reach"]
    event["festival"] = {**festival, "schedule": schedule, "audience_truth": audience_truth}

    player_row = {"artist_id": artist_id, "is_player": True}
    schedule_entry = festival_truth_contract.schedule_entry_for(schedule, player_row)
    reward_preview = events_agent.build_reward_preview(
        {**artist, "current_energy": _safe_int(state.get("energy"), 0)},
        event,
        week=_safe_int(state.get("week"), 1),
    )

    all_editions = await db.festival_editions.find({"artist_id": artist_id}, {"_id": 0}).sort("event_week", -1).to_list(250)
    past_editions = []
    for row in all_editions:
        row_brand = (row.get("brand") or {}).get("id")
        if str(row_brand) != str(brand_id) or _safe_int(row.get("event_week"), 0) >= _safe_int(state.get("week"), 1):
            continue
        poster = row.get("poster") or {}
        row_lineup = row.get("lineup") or {}
        edition_result = dict(row.get("edition_result") or {})
        past_editions.append({
            "id": row.get("id"),
            "year": row.get("year"),
            "event_week": row.get("event_week"),
            "status": row.get("status") or "completed",
            "lifecycle_state": row.get("lifecycle_state") or ("archived" if row.get("is_active") is False else "completed"),
            "headliners": list(poster.get("headliners") or edition_result.get("headliners") or []),
            "artist_count": edition_result.get("artist_count") or (sum(len(values or []) for values in row_lineup.values()) if isinstance(row_lineup, dict) else 0),
            "total_attendance": edition_result.get("total_attendance"),
            "realized_attendance": edition_result.get("realized_attendance") or edition_result.get("total_attendance"),
            "projected_attendance": edition_result.get("projected_attendance"),
            "average_daily_attendance": edition_result.get("average_daily_attendance"),
            "audience_truth": dict(edition_result.get("audience_truth") or {}),
            "highlights": list(edition_result.get("highlights") or []),
            "player_result": dict(row.get("player_result") or edition_result.get("player_result") or {}),
            "edition_result": edition_result,
            "cultural_memory": dict(edition_result.get("cultural_memory") or row.get("cultural_memory") or {}),
            "lineup_variety": dict(edition_result.get("lineup_variety") or row.get("lineup_variety") or {}),
            "record_breaks": list(edition_result.get("record_breaks") or row.get("record_breaks") or []),
            "world_reaction_ids": list(edition_result.get("world_reaction_ids") or row.get("world_reaction_ids") or []),
            "festival_legacy_version": edition_result.get("legacy_version") or row.get("festival_legacy_version"),
            "poster": poster,
            "immutable_history": bool(edition_result.get("immutable_history")),
        })
        if len(past_editions) >= 12:
            break

    completed_events = await db.career_events.find({"artist_id": artist_id, "status": "completed"}, {"_id": 0}).sort("event_week", -1).to_list(100)
    player_history = []
    for row in completed_events:
        row_brand = ((row.get("festival") or {}).get("brand_id"))
        if str(row_brand) != str(brand_id):
            continue
        player_history.append({
            "event_id": row.get("id"),
            "edition_id": row.get("festival_edition_id"),
            "year": ((row.get("festival") or {}).get("edition_year")) or festival_identity.game_year_for_week(_safe_int(row.get("event_week"), 1)),
            "event_week": row.get("event_week"),
            "billing": row.get("billing"),
            "schedule_entry": festival_truth_contract.schedule_entry_for(row.get("schedule") or (row.get("festival") or {}).get("schedule") or {}, player_row),
            "outcome": dict(row.get("outcome") or {}),
        })

    billing = festival_truth_contract.billing_contract(event.get("billing"))
    relationship = _relationship_snapshot(artist, event, week=_safe_int(state.get("week"), 1))
    legacy_read_model = festival_legacy_runtime.legacy_read_model(relationship, past_editions)
    return {
        "truth_contract_version": festival_truth_contract.FESTIVAL_TRUTH_VERSION,
        "booking_integration_version": festival_booking_engine.FESTIVAL_BOOKING_INTEGRATION_VERSION,
        "festival_brand": festival_truth_contract.institutional_brand_view(brand),
        "edition": {
            "id": edition.get("id") or edition_id,
            "year": year,
            "event_week": event_week,
            "status": edition.get("status") or "announced",
            "capacity": audience_truth["daily_capacity"],
            "daily_capacity": audience_truth["daily_capacity"],
            "edition_capacity": audience_truth["edition_capacity"],
            "projected_attendance": audience_truth["projected_attendance"],
            "media_reach": audience_truth["media_reach"],
            "audience_truth": audience_truth,
            "lineup_model": edition.get("lineup_model") or festival_identity.FESTIVAL_LINEUP_MODEL,
            "schedule_version": schedule.get("version"),
            "lineup_count": sum(len(values or []) for values in lineup.values()) if isinstance(lineup, dict) else 0,
            "lifecycle_state": edition.get("lifecycle_state") or festival_performance_runtime.lifecycle_state(edition, current_week=_safe_int(state.get("week"), 1)),
            "is_active": edition.get("is_active", True),
            "edition_result": dict(edition.get("edition_result") or {}),
            "festival_lifecycle_version": edition.get("lifecycle_version") or festival_performance_runtime.FESTIVAL_EDITION_LIFECYCLE_VERSION,
            "festival_legacy_version": edition.get("festival_legacy_version") or festival_legacy_runtime.FESTIVAL_LEGACY_VERSION,
            "lineup_memory_model": edition.get("lineup_memory_model") or festival_legacy_runtime.FESTIVAL_LINEUP_VARIETY_MODEL,
            "lineup_memory_snapshot": dict(edition.get("lineup_memory_snapshot") or {}),
            "monumentum_awards": dict(edition.get("monumentum_awards") or event.get("monumentum_awards") or {}),
        },
        "schedule": schedule,
        "performance_runtime": {
            "version": festival_performance_runtime.FESTIVAL_PERFORMANCE_RUNTIME_VERSION,
            "outcome_model": festival_performance_runtime.FESTIVAL_PERFORMANCE_OUTCOME_MODEL,
            "preparation_model": festival_performance_runtime.FESTIVAL_PREPARATION_MODEL,
            "preparation": dict(event.get("preparation") or {}),
            "stage_context": festival_performance_runtime.build_stage_context(event, artist_id=artist_id),
            "completed_outcome": dict(event.get("outcome") or {}),
        },
        "player_booking": {
            "status": event.get("status"),
            "status_label": event.get("status_label"),
            "billing": billing,
            "schedule_entry": schedule_entry,
            "eligibility": dict(event.get("eligibility") or {}),
            "application_deadline_week": event.get("application_deadline_week"),
            "application_fee": event.get("application_fee"),
            "production_cost": event.get("production_cost"),
            "energy_cost": event.get("energy_cost"),
            "outcome": dict(event.get("outcome") or {}),
            "preparation": dict(event.get("preparation") or {}),
            "festival_performance_runtime_version": event.get("festival_performance_runtime_version") or festival_performance_runtime.FESTIVAL_PERFORMANCE_RUNTIME_VERSION,
            "calendar_contract": dict(event.get("calendar_contract") or _calendar_conflict_view([])),
            "can_book_calendar": bool(event.get("can_book_calendar", True)),
            "booking_integration_version": festival_booking_engine.FESTIVAL_BOOKING_INTEGRATION_VERSION,
            "participation_contract": festival_contract_runtime.build_contract_view(
                event, current_week=_safe_int(state.get("week"), 1), schedule_entry=schedule_entry,
            ),
        },
        "reward_preview": reward_preview,
        "audience_truth": audience_truth,
        "institutional_history": dict(brand.get("institutional_history") or {}),
        "edition_history": past_editions,
        "player_festival_history": player_history,
        "festival_legacy": legacy_read_model,
    }


async def get_event_detail(db, artist_id: str, event_id: str) -> Dict[str, Any]:
    overview = await get_overview(db, artist_id)
    collections = [overview.get("available") or [], overview.get("applications") or [], overview.get("offers") or [], overview.get("scheduled") or [], overview.get("history") or []]
    event = next((dict(row) for rows in collections for row in rows if str(row.get("id")) == str(event_id)), None)
    if not event:
        raise ValueError("Evento não encontrado")
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0}) or {}
    state = await db.game_states.find_one({"artist_id": artist_id}, {"_id": 0}) or {"week": overview.get("week") or 1, "energy": 0}
    truth = await _festival_truth_read_model(db, artist_id, event=event, artist=artist, state=state) if event.get("festival") else {}
    return {
        "events_system_version": EVENTS_SYSTEM_VERSION,
        "experience_version": "3.0C-festival-premium-experience-v1",
        "truth_contract_version": truth.get("truth_contract_version"),
        "booking_integration_version": truth.get("booking_integration_version") or festival_booking_engine.FESTIVAL_BOOKING_INTEGRATION_VERSION,
        "language_policy": overview.get("language_policy"),
        "week": overview.get("week"),
        "artist": overview.get("artist"),
        "event": event,
        "festival_profiles": overview.get("festival_profiles") or [],
        "special_events_foundation": overview.get("special_events_foundation") or {},
        **truth,
    }


async def ensure_indexes(db) -> None:
    await db.career_events.create_index([("artist_id", 1), ("id", 1)], unique=True)
    await db.career_events.create_index([("artist_id", 1), ("status", 1), ("event_week", 1)])
    await db.career_events.create_index([("artist_id", 1), ("season", 1), ("template_id", 1)])
    await db.festival_editions.create_index([("artist_id", 1), ("id", 1)], unique=True)
    await db.festival_editions.create_index([("artist_id", 1), ("brand.id", 1), ("event_week", -1)])
    await db.festival_profiles.create_index([("artist_id", 1), ("id", 1)], unique=True)
    await db.festival_booking_calendars.create_index([("artist_id", 1), ("year", 1)], unique=True)
    await db.festival_performance_executions.create_index([("artist_id", 1), ("execution_key", 1)], unique=True)
    await db.finance_transactions.create_index(
        [("artist_id", 1), ("idempotency_key", 1)],
        unique=True,
        partialFilterExpression={"idempotency_key": {"$type": "string"}},
    )
    await db.festival_edition_history.create_index([("artist_id", 1), ("id", 1)], unique=True)
    await db.festival_edition_history.create_index([("artist_id", 1), ("brand_id", 1), ("year", -1)])
    await db.billbowl_articles.create_index([("artist_id", 1), ("festival_edition_id", 1), ("week", -1)])
    await db.career_events.create_index([("artist_id", 1), ("negotiation_status", 1), ("application_deadline_week", 1)])
