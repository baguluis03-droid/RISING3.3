"""FastAPI router for Messages endpoints.

All Messages HTTP routes live here. `server.py` only needs to include this
router (`app.include_router(messages_router.router)`). The router owns:

  Messages 2.0/2.1 (flat inbox):
    GET  /api/messages/career/{artist_id}/messages
    POST /api/messages/career/{artist_id}/message/{message_id}/read
    POST /api/messages/career/{artist_id}/message/{message_id}/action
    GET  /api/meta/messages

  Legacy (old in-app messages):
    GET  /api/messages/{artist_id}
    POST /api/messages/{message_id}/read

  Legacy (feat negotiation threads):
    GET  /api/messages/career/{artist_id}
    GET  /api/messages/career/{artist_id}/thread/{thread_id}
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter
from pydantic import BaseModel

import career_messages
import feat_system
import message_types

# The DB handle is bound at app startup via `bind_db(...)` to keep this
# module import-side-effect free and to avoid a circular import with
# server.py.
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


router = APIRouter(prefix="/api", tags=["messages"])


# --- Legacy (old db.messages notifications) -------------------------------
@router.get("/messages/{artist_id}")
async def list_legacy_messages(artist_id: str):
    """Legacy notifications inbox backed by db.messages.

    Preserved for older UI/tests that still call /api/messages/{artist_id}.
    Modern career inbox data lives in career_messages and uses the flat
    /api/messages/career/{artist_id}/messages endpoint below.
    """
    messages = await _db.messages.find(
        {"artist_id": artist_id}, {"_id": 0}
    ).sort("created_at", -1).limit(50).to_list(50)
    return [_strip_id(m) for m in messages]


@router.post("/messages/{message_id}/read")
async def mark_legacy_message_read(message_id: str):
    """Mark a legacy db.messages notification as read."""
    await _db.messages.update_one({"id": message_id}, {"$set": {"read": True}})
    return {"ok": True}


# --- Legacy (feat negotiation threads) ------------------------------------
@router.get("/messages/career/{artist_id}")
async def messages_career_inbox(artist_id: str):
    """Career messages inbox — list of feat threads with last preview.

    Preserved for the legacy feat negotiation UI (thread view). The modern
    Messages 2.0 flat inbox is served by the endpoint below.
    """
    threads = await feat_system.list_threads(_db, artist_id)
    unread_total = sum(t["unread_count"] for t in threads)
    return {"threads": threads, "unread_total": unread_total}


@router.get("/messages/career/{artist_id}/thread/{thread_id}")
async def messages_career_thread(artist_id: str, thread_id: str):
    return await feat_system.get_thread(_db, artist_id, thread_id)


# --- Messages 2.0/2.1 flat inbox -----------------------------------------
@router.get("/messages/career/{artist_id}/messages")
async def messages_career_flat(
    artist_id: str,
    unread: Optional[bool] = None,
    message_type: Optional[str] = None,
    category: Optional[str] = None,
    priority: Optional[str] = None,
    limit: int = 200,
):
    """Flat, newest-first career messages list powering Messages 2.0/2.1.

    Filters (all optional):
      - unread=true/false     : only unread / only read
      - message_type=<mt>     : exact match on message_type
      - category=<cat>        : one of billbowl/feats/industry/awards/events/system
      - priority=<p>          : low/normal/high/urgent
      - limit=<n>             : cap results (default 200)
    """
    messages = await career_messages.list_career_messages(
        _db, artist_id,
        unread=unread, message_type=message_type,
        category=category, priority=priority, limit=int(limit),
    )
    unread_total = await career_messages.count_unread_career_messages(_db, artist_id)
    return {"messages": messages, "unread_total": unread_total}


class MessageActionPayload(BaseModel):
    action: str
    payload: Optional[Dict[str, Any]] = None


@router.post("/messages/career/{artist_id}/message/{message_id}/read")
async def messages_career_mark_read(artist_id: str, message_id: str):
    return await career_messages.mark_message_read(_db, artist_id, message_id)


@router.post("/messages/career/{artist_id}/message/{message_id}/action")
async def messages_career_action(
    artist_id: str, message_id: str, payload: MessageActionPayload
):
    return await career_messages.dispatch_message_action(
        _db, artist_id, message_id, payload.action, payload.payload or {},
    )


@router.get("/meta/messages")
async def messages_meta():
    """Static metadata (labels + categories) so frontend + backend stay aligned."""
    return {
        "type_labels": message_types.TYPE_LABELS,
        "categories": {k: sorted(list(v)) for k, v in message_types.CATEGORIES.items()},
        "priorities": sorted(list(message_types.VALID_PRIORITIES)),
    }
