"""Career messages — canonical service/repository for the flat Messages
inbox (Messages 2.0 + 2.1).

This module owns everything related to the `career_messages` MongoDB
collection: creation, read/list, enrichment for the UI, and the action
dispatcher (accept / decline / negotiate / view_contract / open_billbowl…).

Other modules (feat_system, billbowl_v1, game_core/game_loop hooks)
must go through `create_career_message` to insert new documents so we
keep a single canonical shape. Route handlers live in `messages_router.py`.

Reality rule: Messages must only surface events backed by systems that
currently exist. Future/dormant message types stay defined for UI readiness,
but accidental generation is suppressed until the owning system is built.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import message_types as MT


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _strip_id(doc: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in doc.items() if k != "_id"}


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------
async def create_career_message(
    db,
    *,
    artist_id: str,
    message_type: str,
    body: str,
    sender_name: str,
    sender_type: str = "system",
    thread_id: Optional[str] = None,
    target_npc_id: Optional[str] = None,
    related_song_id: Optional[str] = None,
    related_negotiation_id: Optional[str] = None,
    created_week: int = 1,
    read: Optional[bool] = None,
    priority: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    expires_week: Optional[int] = None,
    action_type: Optional[str] = None,
    action_payload: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Insert a career message with a canonical shape.

    Returns the persisted doc (without the Mongo `_id`).
    If a future/dormant message type is accidentally requested before its
    owning gameplay system exists, the insert is suppressed and a small
    `{suppressed: True}` result is returned. Future system sprints can opt in
    deliberately by passing metadata.allow_future_system_message = True after
    implementing the real state/consequence layer.
    """
    metadata = metadata or {}
    if MT.is_dormant_future_message_type(message_type) and not metadata.get("allow_future_system_message"):
        return {
            "id": None,
            "artist_id": artist_id,
            "message_type": message_type,
            "suppressed": True,
            "reason": "dormant_future_system",
        }
    if read is None:
        # Player-authored messages are already "read" by the player.
        read = sender_type == "player"
    doc: Dict[str, Any] = {
        "id": str(uuid.uuid4()),
        "artist_id": artist_id,
        "thread_id": thread_id or str(uuid.uuid4()),
        "message_type": message_type,
        "sender_type": sender_type,
        "sender_name": sender_name,
        "target_npc_id": target_npc_id,
        "related_song_id": related_song_id,
        "related_negotiation_id": related_negotiation_id,
        "body": body,
        "created_week": int(created_week),
        "read": bool(read),
        "metadata": metadata,
        "created_at": _now_iso(),
    }
    if priority:
        doc["priority"] = priority
    if expires_week is not None:
        doc["expires_week"] = int(expires_week)
    if action_type:
        doc["action_type"] = action_type
    if action_payload is not None:
        doc["action_payload"] = action_payload
    await db.career_messages.insert_one(doc.copy())
    return _strip_id(doc)


# ---------------------------------------------------------------------------
# Enrichment (UI-friendly derived fields — never persisted)
# ---------------------------------------------------------------------------
def enrich_message_view(msg: Dict[str, Any]) -> Dict[str, Any]:
    """Add UI-friendly derived fields without mutating the persisted doc."""
    mt = msg.get("message_type") or "system_notice"
    priority = msg.get("priority")
    if priority not in MT.VALID_PRIORITIES:
        priority = MT.default_priority(mt)
    metadata = msg.get("metadata") or {}
    action_type = msg.get("action_type") or metadata.get("action_type")
    action_payload = msg.get("action_payload") or metadata.get("action_payload")
    status = metadata.get("status")
    if msg.get("read") and not status:
        status = "read"
    elif not msg.get("read"):
        status = status or "unread"

    # Messages 2.1 — expiration hint.
    expires_week = msg.get("expires_week") or metadata.get("expires_week")
    current_week = msg.get("current_week")  # optional context injected upstream
    expired = bool(status == "expired")
    if not expired and expires_week and isinstance(current_week, int):
        expired = int(current_week) > int(expires_week)

    # Terminal statuses that should hide primary decision buttons.
    terminal = {"accepted", "declined", "completed", "expired", "dismissed"}
    action_required = bool(action_type or action_payload) and status not in terminal
    if expired:
        action_required = False

    # Messages 2.1 — detail mode hint + contract availability.
    sender_type = msg.get("sender_type") or ""
    detail_mode = metadata.get("detail_mode") or MT.default_detail_mode(
        mt, sender_type=sender_type, action_required=action_required
    )
    contract_available = mt in MT.CONTRACT_TYPES

    # Suggested available actions the UI can render buttons for. Terminal
    # states collapse to dismiss-only. Frontend is free to filter further.
    if status in terminal or expired:
        available_actions = [MT.ACTION_DISMISS]
    elif detail_mode == MT.DETAIL_CONVERSATION:
        available_actions = [MT.ACTION_READ, MT.ACTION_DISMISS]
        if mt == MT.BILLBOWL_COVER_INVITE:
            available_actions.extend([
                MT.ACTION_BILLBOWL_COVER_ACCEPT,
                MT.ACTION_BILLBOWL_COVER_DECLINE,
                MT.ACTION_OPEN_BILLBOWL,
            ])
    elif detail_mode == MT.DETAIL_PROPOSAL:
        if mt == MT.FEAT_INVITE:
            available_actions = [
                MT.ACTION_FEAT_INVITE_ACCEPT,
                MT.ACTION_NEGOTIATE,
                MT.ACTION_FEAT_INVITE_DECLINE,
            ]
        elif mt in {MT.FESTIVAL_INVITE, MT.EVENT_INVITE}:
            # Sprint 3.0: player can accept/decline real event invitations.
            # Negotiation remains reserved for the future Manager Agent.
            available_actions = [MT.ACTION_ACCEPT, MT.ACTION_DECLINE]
        else:
            available_actions = [
                MT.ACTION_ACCEPT, MT.ACTION_NEGOTIATE, MT.ACTION_DECLINE,
            ]
        if contract_available:
            available_actions.insert(0, MT.ACTION_VIEW_CONTRACT)
        if mt == MT.BILLBOWL_COVER_INVITE:
            available_actions.append(MT.ACTION_OPEN_BILLBOWL)
    else:  # alert
        available_actions = [MT.ACTION_DISMISS]
        if mt.startswith("billbowl_"):
            available_actions.append(MT.ACTION_OPEN_BILLBOWL)

    return {
        **msg,
        "priority": priority,
        "type_label": MT.label_for(mt),
        "action_type": action_type,
        "action_payload": action_payload,
        "action_required": action_required,
        "status": status,
        "expires_week": expires_week,
        "expired": expired,
        "detail_mode": detail_mode,
        "contract_available": contract_available,
        "available_actions": available_actions,
    }



# ---------------------------------------------------------------------------
# Conversation persistence + real-system notices (Living Messages V1)
# ---------------------------------------------------------------------------
def _trim_text(value: Any, limit: int = 500) -> str:
    return str(value or "").strip()[:limit]


def _conversation_turns(metadata: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Return existing persisted chat turns in a safe canonical shape.

    The original message body remains stored on the root document. This list
    stores replies/follow-ups only, so the frontend can render:
      root body -> player quick reply -> persisted system/editorial reply.
    """
    raw = metadata.get("thread_messages")
    if raw is None:
        raw = metadata.get("conversation")
    if not isinstance(raw, list):
        return []
    out: List[Dict[str, Any]] = []
    for item in raw[-80:]:
        if not isinstance(item, dict):
            continue
        body = _trim_text(item.get("body"), 700)
        if not body:
            continue
        sender = str(item.get("sender") or item.get("sender_type") or "them").strip().lower()
        if sender in ("player", "me"):
            sender = "player"
        elif sender in ("system", "guide"):
            sender = "system"
        else:
            sender = "them"
        turn: Dict[str, Any] = {
            "sender": sender,
            "body": body,
        }
        if item.get("sender_name"):
            turn["sender_name"] = _trim_text(item.get("sender_name"), 80)
        if item.get("week") is not None:
            try:
                turn["week"] = int(item.get("week"))
            except Exception:
                pass
        if item.get("created_at"):
            turn["created_at"] = str(item.get("created_at"))
        if item.get("action"):
            turn["action"] = str(item.get("action"))[:80]
        out.append(turn)
    return out


def _configured_reply(metadata: Dict[str, Any], *, action: str, text: str) -> Optional[str]:
    quick_replies = metadata.get("quick_replies") or []
    if not isinstance(quick_replies, list):
        return None
    norm_text = text.strip().lower()
    for q in quick_replies:
        if not isinstance(q, dict):
            continue
        if str(q.get("action") or "") == action or str(q.get("text") or "").strip().lower() == norm_text:
            if q.get("configured_reply"):
                return _trim_text(q.get("configured_reply"), 700)
    return None


def _auto_reply_for_quick_reply(doc: Dict[str, Any], *, action: str, text: str) -> Optional[str]:
    """Deterministic replies for systems that exist today.

    No manager/label/festival/tour/award fiction here: only system guide,
    Billbowl, and generic real event notices.
    """
    metadata = dict(doc.get("metadata") or {})
    configured = _configured_reply(metadata, action=action, text=text)
    if configured:
        return configured

    mt = str(doc.get("message_type") or "")
    lower = text.strip().lower()
    source = str(metadata.get("source_system") or "")

    if mt == MT.SYSTEM_WELCOME:
        if "explica" in lower or "próximo" in lower or "proximo" in lower:
            return (
                "Claro. O loop básico é: componha uma música, grave no Studio, "
                "monte um release e avance uma semana para ver streams, charts e relatórios."
            )
        if "come" in lower or "começar" in lower or "comecar" in lower:
            return (
                "Perfeito. O primeiro passo recomendado é compor uma música. "
                "Se energia ou inspiração estiverem baixas, treine ou faça um trabalho antes."
            )
        if "agora" in lower or "não" in lower or "nao" in lower:
            return "Tudo bem. Esta conversa fica salva aqui quando você quiser voltar."
        return "Entendido. Quando sua carreira gerar eventos reais, novas atualizações aparecem aqui."

    if mt == MT.BILLBOWL_COVER_INVITE:
        if action == MT.ACTION_OPEN_BILLBOWL:
            return "Abrindo a Billbowl para você continuar o fluxo original da capa."
        if action == MT.ACTION_BILLBOWL_COVER_DECLINE:
            return "Convite recusado por enquanto. A decisão ficou registrada no histórico."

    if mt == MT.SYSTEM_NOTICE:
        if source == "studio":
            return "Registrado. Continue pelo fluxo de música, gravação, release e semana para ver consequência real."
        if source == "release":
            return "Registrado. Avance a semana para processar streams, charts e repercussão desse lançamento."
        if source == "weekly_report":
            return "Relatório salvo. Confira Charts, Streamify e Billbowl para detalhes da semana."

    if action == MT.ACTION_DISMISS:
        return "Ok. A atualização foi dispensada e continuará no histórico."
    if action == MT.ACTION_READ:
        return "Entendido."
    return None


def _append_quick_reply_turns(
    doc: Dict[str, Any],
    metadata: Dict[str, Any],
    *,
    action: str,
    quick_reply_text: str,
    now: str,
) -> Dict[str, Any]:
    """Append player quick reply + optional real-system auto reply to metadata."""
    text = _trim_text(quick_reply_text, 300)
    if not text:
        return metadata
    turns = _conversation_turns(metadata)
    week = doc.get("created_week")
    try:
        week = int(week) if week is not None else None
    except Exception:
        week = None
    turns.append({
        "sender": "player",
        "body": text,
        "week": week,
        "created_at": now,
        "action": action,
    })
    auto = _auto_reply_for_quick_reply(doc, action=action, text=text)
    if auto:
        turns.append({
            "sender": "them" if doc.get("sender_type") != "system" else "system",
            "sender_name": _trim_text(doc.get("sender_name") or "Rising Star Guide", 80),
            "body": auto,
            "week": week,
            "created_at": now,
            "action": f"auto_reply:{action}",
        })
    metadata["thread_messages"] = turns[-80:]
    metadata["last_quick_reply_text"] = text
    metadata["last_quick_reply_action"] = action
    metadata["last_reply_at"] = now
    # Keep older clients from reading stale pre-V1 conversation data.
    metadata.pop("conversation", None)
    return metadata


async def create_system_notice_once(
    db,
    *,
    artist_id: str,
    event_key: str,
    body: str,
    created_week: int,
    sender_name: str = "Rising Star Guide",
    priority: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    action_type: Optional[str] = None,
    action_payload: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Create a system_notice once per artist/event_key.

    Used by existing systems only (studio/release/week/Billbowl/Streamify).
    This prevents message spam while making real events visible in Messages.
    """
    key = _trim_text(event_key, 140)
    if not key:
        raise ValueError("event_key is required")
    existing = await db.career_messages.find_one({
        "artist_id": artist_id,
        "message_type": MT.SYSTEM_NOTICE,
        "metadata.event_key": key,
    }, {"_id": 0, "id": 1})
    if existing:
        return {
            "id": existing.get("id"),
            "artist_id": artist_id,
            "message_type": MT.SYSTEM_NOTICE,
            "suppressed": True,
            "reason": "duplicate_event_key",
            "event_key": key,
        }
    md = dict(metadata or {})
    md["event_key"] = key
    md.setdefault("source_system", "system")
    return await create_career_message(
        db,
        artist_id=artist_id,
        message_type=MT.SYSTEM_NOTICE,
        sender_type="system",
        sender_name=sender_name,
        body=body,
        created_week=created_week,
        read=False,
        priority=priority,
        metadata=md,
        action_type=action_type,
        action_payload=action_payload,
    )

# ---------------------------------------------------------------------------
# Read
# ---------------------------------------------------------------------------
async def list_career_messages(
    db,
    artist_id: str,
    *,
    unread: Optional[bool] = None,
    message_type: Optional[str] = None,
    category: Optional[str] = None,
    priority: Optional[str] = None,
    limit: int = 200,
) -> List[Dict[str, Any]]:
    """Flat, newest-first career messages list for Messages 2.0."""
    q: Dict[str, Any] = {"artist_id": artist_id}
    if unread is True:
        q["read"] = False
    elif unread is False:
        q["read"] = True
    if message_type:
        q["message_type"] = message_type
    elif category:
        types = MT.types_for_category(category)
        if types:
            # Informational system notices moved to Notifications. Keep
            # system_welcome available in Messages, but avoid turning the
            # Messenger into a general notification center.
            types = set(types) - {MT.SYSTEM_NOTICE}
            q["message_type"] = {"$in": list(types)}
    else:
        # Default inbox = actionable/conversational messages only. Weekly
        # reports and other informational receipts live in game_notifications.
        q["message_type"] = {"$ne": MT.SYSTEM_NOTICE}
    if priority in MT.VALID_PRIORITIES:
        q["priority"] = priority
    cursor = db.career_messages.find(q, {"_id": 0}).sort("created_at", -1).limit(int(limit))
    rows = await cursor.to_list(int(limit))
    return [enrich_message_view(r) for r in rows]


async def count_unread_career_messages(db, artist_id: str) -> int:
    # Badge count follows the same reality rule as the default inbox: count
    # only messages that belong in Messages, not informational system notices.
    return int(await db.career_messages.count_documents(
        {"artist_id": artist_id, "read": False, "message_type": {"$ne": MT.SYSTEM_NOTICE}}
    ))


async def mark_message_read(db, artist_id: str, message_id: str) -> Dict[str, Any]:
    res = await db.career_messages.update_one(
        {"artist_id": artist_id, "id": message_id},
        {"$set": {"read": True}},
    )
    if res.matched_count == 0:
        return {"ok": False, "reason": "not_found"}
    doc = await db.career_messages.find_one(
        {"artist_id": artist_id, "id": message_id}, {"_id": 0}
    )
    return {"ok": True, "message": enrich_message_view(doc) if doc else None}


# ---------------------------------------------------------------------------
# Action dispatcher (Messages 2.0/2.1)
# ---------------------------------------------------------------------------
async def dispatch_message_action(
    db,
    artist_id: str,
    message_id: str,
    action: str,
    payload: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Central action dispatcher for Messages 2.0/2.1.

    Returns a dict of shape:
      { ok: bool, supported: bool, status: str, next_route?: str,
        message: <refreshed message>, reason?: str }

    Unknown actions never raise — they return supported:false so the UI
    can show a friendly hint without breaking.
    """
    action = (action or "").strip()
    payload = payload or {}  # noqa: F841 — reserved for future action arguments
    doc = await db.career_messages.find_one(
        {"artist_id": artist_id, "id": message_id}, {"_id": 0}
    )
    if not doc:
        return {"ok": False, "supported": False, "reason": "message_not_found"}

    metadata = dict(doc.get("metadata") or {})
    now = _now_iso()
    quick_reply_text = _trim_text((payload or {}).get("quick_reply_text"), 300)
    if quick_reply_text:
        metadata = _append_quick_reply_turns(
            doc, metadata, action=action, quick_reply_text=quick_reply_text, now=now,
        )

    async def _set_status(new_status: str) -> None:
        metadata["status"] = new_status
        metadata["last_action"] = action
        metadata["last_action_at"] = now
        await db.career_messages.update_one(
            {"artist_id": artist_id, "id": message_id},
            {"$set": {"read": True, "metadata": metadata}},
        )

    result: Dict[str, Any] = {"ok": True, "supported": True, "status": None}

    if action in (MT.ACTION_READ,):
        set_doc: Dict[str, Any] = {"read": True}
        if quick_reply_text:
            set_doc["metadata"] = metadata
        await db.career_messages.update_one(
            {"artist_id": artist_id, "id": message_id},
            {"$set": set_doc},
        )
        result["status"] = metadata.get("status") or "read"

    elif action == MT.ACTION_DISMISS:
        await _set_status("dismissed")
        result["status"] = "dismissed"

    elif action == MT.ACTION_OPEN_BILLBOWL:
        set_doc: Dict[str, Any] = {"read": True}
        if quick_reply_text:
            set_doc["metadata"] = metadata
        await db.career_messages.update_one(
            {"artist_id": artist_id, "id": message_id},
            {"$set": set_doc},
        )
        result.update({"next_route": "billbowl", "status": metadata.get("status") or "read"})

    elif action == MT.ACTION_OPEN_STREAMIFY:
        set_doc: Dict[str, Any] = {"read": True}
        if quick_reply_text:
            set_doc["metadata"] = metadata
        await db.career_messages.update_one(
            {"artist_id": artist_id, "id": message_id},
            {"$set": set_doc},
        )
        result.update({"next_route": "streamify", "status": metadata.get("status") or "read"})

    elif action == MT.ACTION_BILLBOWL_COVER_ACCEPT:
        # Billbowl owns the real invite state. Keep Messages honest by syncing
        # the message action with billbowl_cover_invites, then open Billbowl.
        try:
            import billbowl_v1  # local import avoids top-level import cycle
            invite_result = await billbowl_v1.respond_cover_invite(db, artist_id, True)
            metadata["billbowl_invite"] = invite_result
            await _set_status("accepted")
            result.update({"next_route": "billbowl", "status": "accepted"})
        except Exception as exc:
            await _set_status("error")
            result.update({
                "ok": False,
                "supported": True,
                "status": "error",
                "reason": str(exc) or "billbowl_invite_accept_failed",
            })

    elif action == MT.ACTION_BILLBOWL_COVER_DECLINE:
        try:
            import billbowl_v1  # local import avoids top-level import cycle
            invite_result = await billbowl_v1.respond_cover_invite(db, artist_id, False)
            metadata["billbowl_invite"] = invite_result
            await _set_status("declined")
            result["status"] = "declined"
        except Exception as exc:
            await _set_status("error")
            result.update({
                "ok": False,
                "supported": True,
                "status": "error",
                "reason": str(exc) or "billbowl_invite_decline_failed",
            })

    elif doc.get("message_type") == MT.PRESS_REQUEST and action in (MT.ACTION_ACCEPT, MT.ACTION_DECLINE):
        opportunity_id = (
            metadata.get("press_opportunity_id")
            or (doc.get("action_payload") or {}).get("opportunity_id")
            or (payload or {}).get("opportunity_id")
        )
        if not opportunity_id:
            await _set_status("error")
            result.update({"supported": False, "status": "error", "reason": "missing_press_opportunity_id"})
        else:
            try:
                import press_media_system  # local import avoids top-level coupling
                if action == MT.ACTION_ACCEPT:
                    press_result = await press_media_system.accept_opportunity(
                        db, artist_id, str(opportunity_id)
                    )
                    metadata["status"] = "accepted"
                    result["status"] = "accepted"
                else:
                    press_result = await press_media_system.decline_opportunity(
                        db, artist_id, str(opportunity_id)
                    )
                    metadata["status"] = "declined"
                    result["status"] = "declined"
                metadata["last_action"] = action
                metadata["last_action_at"] = now
                metadata["press_result"] = press_result
                await db.career_messages.update_one(
                    {"artist_id": artist_id, "id": message_id},
                    {"$set": {"read": True, "metadata": metadata}},
                )
                result.update({"supported": True, "press_result": press_result})
            except ValueError as e:
                metadata["last_action"] = action
                metadata["last_action_at"] = now
                await db.career_messages.update_one(
                    {"artist_id": artist_id, "id": message_id},
                    {"$set": {"read": True, "metadata": metadata}},
                )
                result.update({
                    "supported": False,
                    "status": metadata.get("status") or "read",
                    "reason": "press_request_action_failed",
                    "message_text": str(e),
                })

    elif doc.get("message_type") in {MT.FESTIVAL_INVITE, MT.EVENT_INVITE} and action in (MT.ACTION_ACCEPT, MT.ACTION_DECLINE):
        event_id = (
            metadata.get("event_id")
            or (doc.get("action_payload") or {}).get("event_id")
            or (payload or {}).get("event_id")
        )
        if not event_id:
            await _set_status("error")
            result.update({"supported": False, "status": "error", "reason": "missing_event_id"})
        else:
            try:
                import events_system
                if action == MT.ACTION_ACCEPT:
                    event_result = await events_system.accept_invite(db, artist_id, str(event_id))
                    metadata["status"] = "accepted"
                    result["status"] = "accepted"
                    result["next_route"] = "events"
                else:
                    event_result = await events_system.decline_event(db, artist_id, str(event_id))
                    metadata["status"] = "declined"
                    result["status"] = "declined"
                metadata["last_action"] = action
                metadata["last_action_at"] = now
                metadata["event_result"] = event_result
                await db.career_messages.update_one(
                    {"artist_id": artist_id, "id": message_id},
                    {"$set": {"read": True, "metadata": metadata}},
                )
                result.update({"supported": True, "event_id": str(event_id), "event_result": event_result})
            except ValueError as e:
                result.update({
                    "supported": False,
                    "status": metadata.get("status") or "read",
                    "reason": "event_invite_action_failed",
                    "message_text": str(e),
                })

    elif (
        action in (MT.ACTION_FEAT_INVITE_ACCEPT, MT.ACTION_FEAT_INVITE_DECLINE)
        or (
            doc.get("message_type") == MT.FEAT_INVITE
            and action in (MT.ACTION_ACCEPT, MT.ACTION_DECLINE, MT.ACTION_NEGOTIATE)
        )
    ):
        # Feat Invite Real V1. The invite is now backed by actual feat_system
        # state/consequence: accept attaches the NPC feat to the composed song,
        # decline closes the invite, negotiate holds it as a real pending state.
        negotiation_id = (
            metadata.get("negotiation_id")
            or doc.get("related_negotiation_id")
            or (doc.get("action_payload") or {}).get("negotiation_id")
            or (payload or {}).get("negotiation_id")
        )
        if not negotiation_id:
            await _set_status("error")
            result.update({
                "supported": False,
                "status": "error",
                "reason": "missing_negotiation_id",
            })
        else:
            try:
                import feat_system  # local import avoids a module import cycle
                if action in (MT.ACTION_FEAT_INVITE_ACCEPT, MT.ACTION_ACCEPT):
                    feat_result = await feat_system.accept_incoming_invite(
                        db, artist_id=artist_id, negotiation_id=str(negotiation_id)
                    )
                    metadata["status"] = "accepted"
                    result["status"] = "accepted"
                elif action in (MT.ACTION_FEAT_INVITE_DECLINE, MT.ACTION_DECLINE):
                    feat_result = await feat_system.decline_incoming_invite(
                        db, artist_id=artist_id, negotiation_id=str(negotiation_id)
                    )
                    metadata["status"] = "declined"
                    result["status"] = "declined"
                else:
                    feat_result = await feat_system.negotiate_incoming_invite(
                        db, artist_id=artist_id, negotiation_id=str(negotiation_id)
                    )
                    metadata["status"] = "negotiating"
                    result["status"] = "negotiating"
                metadata["last_action"] = action
                metadata["last_action_at"] = now
                metadata["feat_result"] = feat_result
                await db.career_messages.update_one(
                    {"artist_id": artist_id, "id": message_id},
                    {"$set": {"read": True, "metadata": metadata}},
                )
                result.update({
                    "supported": True,
                    "negotiation_id": str(negotiation_id),
                    "feat_result": feat_result,
                })
            except ValueError as e:
                metadata["last_action"] = action
                metadata["last_action_at"] = now
                await db.career_messages.update_one(
                    {"artist_id": artist_id, "id": message_id},
                    {"$set": {"read": True, "metadata": metadata}},
                )
                result.update({
                    "supported": False,
                    "status": metadata.get("status") or "read",
                    "reason": "feat_invite_action_failed",
                    "message_text": str(e),
                })

    elif action == MT.ACTION_ACCEPT:
        await _set_status("accepted")
        result["status"] = "accepted"

    elif action == MT.ACTION_DECLINE:
        await _set_status("declined")
        result["status"] = "declined"

    elif action == MT.ACTION_NEGOTIATE:
        # Messages 2.1 — negotiate is stub-safe. It marks the proposal as
        # "negotiating" so the UI reflects the intent, but no counter-offer
        # system is shipped yet. Real negotiation flow (label/tour/festival)
        # is a future sprint.
        await _set_status("negotiating")
        result.update({
            "status": "negotiating",
            "supported": True,
            "reason": "negotiation_flow_pending",
        })

    elif action == MT.ACTION_VIEW_CONTRACT:
        # Frontend-only modal. We just mark read and return so the UI can
        # log opens if needed. Status is left untouched.
        set_doc: Dict[str, Any] = {"read": True}
        if quick_reply_text:
            set_doc["metadata"] = metadata
        await db.career_messages.update_one(
            {"artist_id": artist_id, "id": message_id},
            {"$set": set_doc},
        )
        result.update({
            "status": metadata.get("status") or "read",
            "next_route": "contract",
        })

    else:
        # Unknown action — mark as read but do not fail the UI.
        set_doc: Dict[str, Any] = {"read": True}
        if quick_reply_text:
            set_doc["metadata"] = metadata
        await db.career_messages.update_one(
            {"artist_id": artist_id, "id": message_id},
            {"$set": set_doc},
        )
        result.update({
            "ok": True,
            "supported": False,
            "reason": "unsupported_action",
            "status": metadata.get("status") or "read",
        })

    refreshed = await db.career_messages.find_one(
        {"artist_id": artist_id, "id": message_id}, {"_id": 0}
    )
    if refreshed:
        result["message"] = enrich_message_view(refreshed)
    return result
