"""Notifications API.

This router powers the global notification center. It deliberately does not own
Messages/Inbox decisions; those live in career_messages/messages_router.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter

import notifications_service

router = APIRouter(prefix="/api", tags=["notifications"])
_db = None


def bind_db(db_param) -> None:
    global _db
    _db = db_param


def _require_db():
    if _db is None:
        raise RuntimeError("notifications_router.bind_db() was not called")


@router.get("/notifications/{artist_id}")
async def get_notifications(artist_id: str, unread: Optional[bool] = None, limit: int = 120):
    _require_db()
    items = await notifications_service.list_notifications(_db, artist_id, unread=unread, limit=limit)
    unread_total = await notifications_service.count_unread_notifications(_db, artist_id)
    return {"notifications": items, "unread_total": unread_total}


@router.post("/notifications/{artist_id}/{notification_id}/read")
async def read_notification(artist_id: str, notification_id: str):
    _require_db()
    return await notifications_service.mark_notification_read(_db, artist_id, notification_id)


@router.post("/notifications/{artist_id}/read-all")
async def read_all_notifications(artist_id: str):
    _require_db()
    return await notifications_service.mark_all_notifications_read(_db, artist_id)
