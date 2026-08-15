"""FastAPI router for Billbowl endpoints.

Billbowl business logic lives in `billbowl_v1.py`. This module owns the
HTTP surface for Billbowl so `server.py` can stay a bootstrap/router hub.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Dict, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import billbowl_v1

logger = logging.getLogger(__name__)

_db = None


def _truthy_env(value: str | None) -> bool:
    """Return True for common truthy env flag values."""
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _flag_from_env_file(name: str) -> bool:
    """Read a dev flag directly from known .env locations.

    Some preview runners preserve process env values or do not reload dotenv after
    a zip swap. Reading the local backend/.env here keeps the DEV button and the
    DEV endpoint using the same source of truth.
    """
    candidates = [
        Path(__file__).with_name(".env"),
        Path.cwd() / "backend" / ".env",
        Path.cwd() / ".env",
    ]
    for env_path in candidates:
        try:
            if not env_path.exists():
                continue
            for raw in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                if key.strip() == name and _truthy_env(value.strip().strip('"').strip("'")):
                    return True
        except Exception:
            continue
    return False


def _dev_tools_enabled() -> bool:
    """Billbowl DEV endpoints are disabled unless explicitly enabled.

    Official flag: BILLBOWL_ENABLE_DEV_TOOLS=true. The direct .env read is
    intentional so the frontend config and this guarded endpoint cannot drift.
    """
    return _truthy_env(os.environ.get("BILLBOWL_ENABLE_DEV_TOOLS")) or _flag_from_env_file("BILLBOWL_ENABLE_DEV_TOOLS")


def _require_dev_tools() -> None:
    """Block DEV-only routes when the flag is not enabled.

    Uses 403 with a clear message so the frontend/console shows the real
    reason instead of a misleading 404 "Not found".
    """
    if not _dev_tools_enabled():
        logger.warning(
            "Billbowl DEV endpoint called but BILLBOWL_ENABLE_DEV_TOOLS is not enabled"
        )
        raise HTTPException(403, "Billbowl DEV tools are disabled")


def bind_db(db) -> None:
    """Bind the Motor database. Called once from server.py at startup."""
    global _db
    _db = db
    enabled = _dev_tools_enabled()
    logger.info(
        "Billbowl router bound. DEV tools enabled=%s (flag: BILLBOWL_ENABLE_DEV_TOOLS)",
        enabled,
    )


async def _get_game_state(artist_id: str):
    if _db is None:
        raise HTTPException(500, "Billbowl router database is not bound")
    return await _db.game_states.find_one({"artist_id": artist_id}, {"_id": 0})


router = APIRouter(prefix="/api", tags=["billbowl"])


@router.get("/billbowl/{artist_id}/home")
async def billbowl_home(artist_id: str):
    return await billbowl_v1.fetch_home(_db, artist_id)


@router.get("/billbowl/{artist_id}/charts")
async def billbowl_charts(artist_id: str):
    return await billbowl_v1.fetch_all_charts_summary(_db, artist_id)


@router.get("/billbowl/{artist_id}/charts/{chart_id}")
async def billbowl_chart_detail(artist_id: str, chart_id: str, limit: int = 200):
    data = await billbowl_v1.fetch_chart(_db, artist_id, chart_id, limit=limit)
    if not data.get("chart"):
        raise HTTPException(404, "Chart not found")
    return data


@router.get("/billbowl/{artist_id}/articles")
async def billbowl_articles(artist_id: str, limit: int = 30):
    return await billbowl_v1.fetch_articles(_db, artist_id, limit=limit)


@router.get("/billbowl/{artist_id}/articles/{article_id}")
async def billbowl_article_detail(artist_id: str, article_id: str):
    article = await billbowl_v1.fetch_article_detail(_db, artist_id, article_id)
    if not article:
        raise HTTPException(404, "Article not found")
    return article


@router.post("/billbowl/{artist_id}/regenerate")
async def billbowl_regenerate(artist_id: str):
    """Manual regenerate hook for saves without a Billbowl snapshot."""
    state = await _get_game_state(artist_id)
    if not state:
        raise HTTPException(404, "Save not found")
    result = await billbowl_v1.generate_weekly_snapshot(_db, artist_id, int(state["week"]))
    return {"ok": True, "summary": result}


@router.post("/billbowl/{artist_id}/dev/player-cover")
async def billbowl_dev_player_cover(artist_id: str):
    """DEV-ONLY hook to force-create a player Cover Story for the current cycle."""
    _require_dev_tools()
    logger.info("DEV player-cover requested for artist_id=%s", artist_id)
    state = await _get_game_state(artist_id)
    if not state:
        raise HTTPException(404, "Save not found")
    article = await billbowl_v1.dev_force_player_cover(_db, artist_id)
    if not article:
        raise HTTPException(400, "Could not build player cover story")
    return {"ok": True, "article": article}


class CoverInviteRespond(BaseModel):
    accept: bool


class CoverPendingUpdate(BaseModel):
    selected_photo_b64: Optional[str] = None
    selected_theme: Optional[str] = None
    selected_template: Optional[str] = None
    selected_typography_style: Optional[str] = None
    selected_primary_typography_style: Optional[str] = None
    selected_secondary_typography_style: Optional[str] = None
    selected_text_color_style: Optional[str] = None
    selected_primary_text_color: Optional[str] = None
    selected_secondary_text_color: Optional[str] = None
    interview_answers: Optional[Dict[str, str]] = None


@router.get("/billbowl/{artist_id}/cover-invite")
async def billbowl_cover_invite(artist_id: str):
    return await billbowl_v1.get_cover_invite(_db, artist_id)


@router.post("/billbowl/{artist_id}/cover-invite/respond")
async def billbowl_cover_invite_respond(artist_id: str, payload: CoverInviteRespond):
    try:
        invite = await billbowl_v1.respond_cover_invite(_db, artist_id, payload.accept)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "invite": invite}


@router.post("/billbowl/{artist_id}/cover-pending")
async def billbowl_cover_pending_update(artist_id: str, payload: CoverPendingUpdate):
    try:
        invite = await billbowl_v1.update_pending_cover(
            _db, artist_id, payload.dict(exclude_unset=True)
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "invite": invite}


@router.post("/billbowl/{artist_id}/cover-pending/publish")
async def billbowl_cover_pending_publish(artist_id: str):
    try:
        article = await billbowl_v1.publish_player_cover(_db, artist_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "article": article}


@router.post("/billbowl/{artist_id}/dev/cover-invite")
async def billbowl_dev_cover_invite(artist_id: str):
    """DEV-ONLY hook to force a Billbowl Cover Story invite for the current cycle."""
    _require_dev_tools()
    logger.info("DEV cover-invite requested for artist_id=%s", artist_id)
    state = await _get_game_state(artist_id)
    if not state:
        raise HTTPException(404, "Save not found")
    invite = await billbowl_v1.dev_force_cover_invite(_db, artist_id)
    return {"ok": True, "invite": invite}
