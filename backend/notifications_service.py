"""Game notifications service.

Notifications are informational career events (weekly summaries, stream/chart
updates, system receipts). They are intentionally separate from
`career_messages`, which is the actionable inbox for conversations, proposals,
contracts and decisions.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _strip_id(doc: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in dict(doc or {}).items() if k != "_id"}


def _trim(value: Any, limit: int) -> str:
    return str(value or "").strip()[:limit]


async def create_notification(
    db,
    *,
    artist_id: str,
    title: str,
    body: str = "",
    category: str = "system",
    source_app: str = "notifications",
    created_week: int = 1,
    priority: str = "normal",
    metadata: Optional[Dict[str, Any]] = None,
    event_key: Optional[str] = None,
    read: bool = False,
) -> Dict[str, Any]:
    """Create a notification.

    If `event_key` is provided, it is unique per artist so repeated weekly
    recalculations do not spam the player.
    """
    metadata = dict(metadata or {})
    if event_key:
        metadata["event_key"] = _trim(event_key, 140)
        existing = await db.game_notifications.find_one(
            {"artist_id": artist_id, "metadata.event_key": metadata["event_key"]},
            {"_id": 0},
        )
        if existing:
            return _strip_id(existing)

    doc: Dict[str, Any] = {
        "id": str(uuid.uuid4()),
        "artist_id": artist_id,
        "title": _trim(title, 120) or "Atualização",
        "body": _trim(body, 800),
        "category": _trim(category, 40) or "system",
        "source_app": _trim(source_app, 40) or "notifications",
        "created_week": int(created_week or 1),
        "priority": priority if priority in {"low", "normal", "high", "urgent"} else "normal",
        "read": bool(read),
        "metadata": metadata,
        "created_at": _now_iso(),
    }
    await db.game_notifications.insert_one(doc.copy())
    return _strip_id(doc)


async def list_notifications(db, artist_id: str, *, unread: Optional[bool] = None, limit: int = 120) -> List[Dict[str, Any]]:
    q: Dict[str, Any] = {"artist_id": artist_id}
    if unread is True:
        q["read"] = False
    elif unread is False:
        q["read"] = True
    cursor = db.game_notifications.find(q, {"_id": 0}).sort("created_at", -1).limit(int(limit))
    rows = await cursor.to_list(int(limit))
    return [_strip_id(r) for r in rows]


async def count_unread_notifications(db, artist_id: str) -> int:
    return int(await db.game_notifications.count_documents({"artist_id": artist_id, "read": False}))


async def mark_notification_read(db, artist_id: str, notification_id: str) -> Dict[str, Any]:
    res = await db.game_notifications.update_one(
        {"artist_id": artist_id, "id": notification_id},
        {"$set": {"read": True}},
    )
    return {"ok": bool(res.matched_count), "matched": int(res.matched_count)}


async def mark_all_notifications_read(db, artist_id: str) -> Dict[str, Any]:
    res = await db.game_notifications.update_many(
        {"artist_id": artist_id, "read": False},
        {"$set": {"read": True}},
    )
    return {"ok": True, "modified": int(res.modified_count)}
