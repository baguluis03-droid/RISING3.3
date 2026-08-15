"""FastAPI routes for Sprint 3.0 Events / Festival Foundation."""
from __future__ import annotations

from typing import Any, Awaitable, Callable, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import events_system

_db = None
_add_finance: Optional[Callable[..., Awaitable[Any]]] = None


class EventCounterOfferRequest(BaseModel):
    guarantee: Optional[int] = None
    billing: Optional[str] = None
    duration_minutes: Optional[int] = None
    production_support: Optional[bool] = None
    travel_support: Optional[bool] = None
    priority: Optional[str] = None
    deposit_percent: Optional[int] = None
    settlement_days: Optional[int] = None
    settlement_weeks: Optional[int] = None
    attendance_bonus: Optional[int] = None
    merchandise_share_percent: Optional[int] = None
    rehearsal_sessions: Optional[int] = None
    soundcheck_required: Optional[bool] = None
    arrival_hours_before: Optional[int] = None
    hotel_rooms: Optional[int] = None
    hotel_payer: Optional[str] = None
    travel_plan: Optional[str] = None
    travel_payer: Optional[str] = None
    flight_class: Optional[str] = None
    image_rights_scope: Optional[str] = None
    image_rights_months: Optional[int] = None
    livestream_allowed: Optional[bool] = None
    replay_days: Optional[int] = None
    documentary_use: Optional[str] = None
    paid_advertising_use: Optional[bool] = None
    sponsor_association: Optional[str] = None
    mandatory_interviews: Optional[int] = None
    meet_and_greet: Optional[bool] = None
    brand_activation: Optional[bool] = None
    regional_exclusivity_weeks_before: Optional[int] = None
    regional_exclusivity_weeks_after: Optional[int] = None
    competing_brand_restriction: Optional[bool] = None
    artist_cancellation_penalty_percent: Optional[int] = None
    festival_cancellation_payment_percent: Optional[int] = None
    late_payment_penalty_percent: Optional[int] = None


def bind_context(db, *, add_finance: Callable[..., Awaitable[Any]]) -> None:
    global _db, _add_finance
    _db = db
    _add_finance = add_finance


router = APIRouter(prefix="/api/events", tags=["events"])


@router.get("/{artist_id}")
async def events_overview(artist_id: str):
    return await events_system.get_overview(_db, artist_id)


@router.get("/{artist_id}/detail/{event_id}")
async def events_detail(artist_id: str, event_id: str):
    try:
        return await events_system.get_event_detail(_db, artist_id, event_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/{artist_id}/{event_id}/apply")
async def events_apply(artist_id: str, event_id: str):
    try:
        return await events_system.apply_to_event(_db, artist_id, event_id, add_finance=_add_finance)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{artist_id}/{event_id}/accept")
async def events_accept(artist_id: str, event_id: str):
    try:
        return await events_system.accept_invite(_db, artist_id, event_id, add_finance=_add_finance)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{artist_id}/{event_id}/decline")
async def events_decline(artist_id: str, event_id: str):
    try:
        return await events_system.decline_event(_db, artist_id, event_id, add_finance=_add_finance)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{artist_id}/{event_id}/counter-preview")
async def events_counter_preview(artist_id: str, event_id: str, payload: EventCounterOfferRequest):
    try:
        return await events_system.preview_event_offer(_db, artist_id, event_id, payload.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{artist_id}/{event_id}/counter")
async def events_counter(artist_id: str, event_id: str, payload: EventCounterOfferRequest):
    try:
        return await events_system.counter_event_offer(_db, artist_id, event_id, payload.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{artist_id}/{event_id}/accept-counter")
async def events_accept_counter(artist_id: str, event_id: str):
    try:
        return await events_system.accept_institution_counter(_db, artist_id, event_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{artist_id}/{event_id}/withdraw")
async def events_withdraw(artist_id: str, event_id: str):
    try:
        return await events_system.withdraw_event(_db, artist_id, event_id, add_finance=_add_finance)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
