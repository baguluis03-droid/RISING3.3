"""FastAPI router for feat negotiation endpoints.

Feat contract/business logic lives in `backend/feat_system.py`. This router
owns only the HTTP surface so `server.py` can remain a small bootstrap/router
hub.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

import feat_system

_db = None


def bind_db(db) -> None:
    """Bind the Motor database. Called once from server.py at startup."""
    global _db
    _db = db


def _strip_id(doc: Dict[str, Any]) -> Dict[str, Any]:
    """Return a JSON-safe copy without Mongo's internal _id field."""
    if not isinstance(doc, dict):
        return doc
    out = dict(doc)
    out.pop("_id", None)
    return out


router = APIRouter(prefix="/api", tags=["feat-negotiations"])


class FeatNegotiationCreate(BaseModel):
    artist_id: str
    song_id: str
    npc_id: str
    offer_tier: str  # "low" | "fair" | "premium" | "custom"
    custom_fee: Optional[int] = None


@router.get("/negotiations/feat/{artist_id}/eligible-songs")
async def feat_eligible_songs(artist_id: str):
    return await feat_system.list_eligible_songs(_db, artist_id)


@router.get("/negotiations/feat/{artist_id}/eligible-npcs")
async def feat_eligible_npcs(artist_id: str, song_id: Optional[str] = None):
    return await feat_system.list_eligible_npcs(_db, artist_id, song_id)


@router.get("/negotiations/feat/{artist_id}/quote")
async def feat_quote(
    artist_id: str,
    song_id: str = Query(...),
    npc_id: str = Query(...),
    offer_tier: str = Query("fair"),
    custom_fee: Optional[int] = Query(None),
):
    """Read-only feat proposal quote; create uses the same backend helper."""
    try:
        return await feat_system.preview_negotiation(
            _db,
            artist_id=artist_id,
            song_id=song_id,
            npc_id=npc_id,
            offer_tier=offer_tier,
            custom_fee=custom_fee,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.post("/negotiations/feat/create")
async def feat_create(payload: FeatNegotiationCreate):
    try:
        neg = await feat_system.create_negotiation(
            _db,
            artist_id=payload.artist_id,
            song_id=payload.song_id,
            npc_id=payload.npc_id,
            offer_tier=payload.offer_tier,
            custom_fee=payload.custom_fee,
        )
        return _strip_id(neg)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/negotiations/{artist_id}")
async def feat_list_negotiations(artist_id: str, status: Optional[str] = None):
    q: Dict[str, Any] = {"artist_id": artist_id}
    if status:
        q["status"] = status
    cursor = _db.feat_negotiations.find(q, {"_id": 0}).sort("created_at", -1).limit(200)
    return [_strip_id(n) async for n in cursor]


@router.get("/negotiations/detail/{negotiation_id}")
async def feat_negotiation_detail(negotiation_id: str):
    neg = await _db.feat_negotiations.find_one({"id": negotiation_id}, {"_id": 0})
    if not neg:
        raise HTTPException(404, "Negociação não encontrada")
    return _strip_id(neg)


@router.post("/negotiations/{negotiation_id}/accept-counter")
async def feat_accept_counter(negotiation_id: str, artist_id: str = Query(...)):
    try:
        return await feat_system.accept_counter(_db, artist_id=artist_id, negotiation_id=negotiation_id)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/negotiations/{negotiation_id}/decline-counter")
async def feat_decline_counter(negotiation_id: str, artist_id: str = Query(...)):
    try:
        return await feat_system.decline_counter(_db, artist_id=artist_id, negotiation_id=negotiation_id)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/negotiations/{negotiation_id}/confirm")
async def feat_confirm(negotiation_id: str, artist_id: str = Query(...)):
    try:
        return await feat_system.confirm_negotiation(_db, artist_id=artist_id, negotiation_id=negotiation_id)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/negotiations/{negotiation_id}/cancel")
async def feat_cancel(negotiation_id: str, artist_id: str = Query(...)):
    try:
        return await feat_system.cancel_negotiation(_db, artist_id=artist_id, negotiation_id=negotiation_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
