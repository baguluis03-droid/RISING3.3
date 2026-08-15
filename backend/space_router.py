"""FastAPI router for Space endpoints.

Space feed/social-network business logic lives in `space_module.py`. This
module owns the HTTP surface for Space so `server.py` remains a bootstrap /
router hub instead of accumulating app-specific route logic.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import space_module

_db = None


def bind_db(db) -> None:
    """Bind the Motor database. Called once from server.py at startup."""
    global _db
    _db = db


router = APIRouter(prefix="/api", tags=["space"])


class SpacePostCreate(BaseModel):
    body: str
    related_song_id: Optional[str] = None
    related_release_id: Optional[str] = None
    tone: Optional[str] = None
    image_b64: Optional[str] = None


class SpaceReplyCreate(BaseModel):
    body: str


class SpacePromoteRequest(BaseModel):
    tier: str  # "small" | "standard" | "major"
    request_id: Optional[str] = None


class SpaceProfileUpdate(BaseModel):
    display_name: Optional[str] = None
    handle: Optional[str] = None
    bio: Optional[str] = None
    country: Optional[str] = None
    primary_color: Optional[str] = None
    website: Optional[str] = None
    avatar_b64: Optional[str] = None
    banner_b64: Optional[str] = None


@router.get("/space/{artist_id}/feed")
async def space_feed(artist_id: str, tab: str = "foryou", limit: int = 40):
    if tab not in ("foryou", "following", "latest"):
        tab = "foryou"
    return await space_module.get_feed(_db, artist_id, tab, limit=limit)


@router.get("/space/{artist_id}/explore")
async def space_explore(artist_id: str):
    return await space_module.get_explore(_db, artist_id)


@router.get("/space/{artist_id}/notifications")
async def space_notifications(artist_id: str, limit: int = 40):
    return await space_module.get_notifications(_db, artist_id, limit=limit)


@router.get("/space/{artist_id}/agent-status")
async def space_agent_status(artist_id: str):
    return await space_module.get_space_agent_status(_db, artist_id)


@router.get("/space/{artist_id}/profile")
async def space_profile_self(artist_id: str):
    return await space_module.get_profile(_db, artist_id)


@router.get("/space/{artist_id}/profile/{profile_id}")
async def space_profile_other(artist_id: str, profile_id: str):
    return await space_module.get_profile(_db, artist_id, profile_id)


@router.get("/space/{artist_id}/attachables")
async def space_attachables(artist_id: str):
    releases = await space_module.list_attachable_releases(_db, artist_id)
    songs = await space_module.list_attachable_songs(_db, artist_id)
    return {"releases": releases, "songs": songs}


@router.post("/space/{artist_id}/posts")
async def space_post_create(artist_id: str, payload: SpacePostCreate):
    try:
        return await space_module.create_player_post(
            _db,
            artist_id=artist_id,
            body=payload.body,
            related_song_id=payload.related_song_id,
            related_release_id=payload.related_release_id,
            tone=payload.tone,
            image_b64=payload.image_b64,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/space/{artist_id}/posts/{post_id}/thread")
async def space_post_thread(artist_id: str, post_id: str):
    try:
        return await space_module.get_post_thread(
            _db, artist_id=artist_id, post_id=post_id,
        )
    except ValueError as e:
        raise HTTPException(404, str(e))


@router.post("/space/{artist_id}/posts/{post_id}/like")
async def space_post_like(artist_id: str, post_id: str):
    return await space_module.like_post(_db, artist_id=artist_id, post_id=post_id)


@router.post("/space/{artist_id}/posts/{post_id}/repost")
async def space_post_repost(artist_id: str, post_id: str):
    return await space_module.repost(_db, artist_id=artist_id, post_id=post_id)


@router.post("/space/{artist_id}/posts/{post_id}/reply")
async def space_post_reply(artist_id: str, post_id: str, payload: SpaceReplyCreate):
    try:
        return await space_module.reply_to_post(
            _db, artist_id=artist_id, post_id=post_id, body=payload.body,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/space/{artist_id}/posts/{post_id}/quote")
async def space_post_quote(artist_id: str, post_id: str, payload: SpaceReplyCreate):
    try:
        return await space_module.quote_post(
            _db, artist_id=artist_id, post_id=post_id, body=payload.body,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/space/{artist_id}/follow/{profile_id}")
async def space_follow(artist_id: str, profile_id: str):
    return await space_module.follow_profile(
        _db, artist_id=artist_id, profile_id=profile_id,
    )


@router.get("/space/{artist_id}/search")
async def space_search(artist_id: str, q: str = ""):
    return await space_module.search_space(_db, artist_id, q)


@router.delete("/space/{artist_id}/posts/{post_id}")
async def space_post_delete(artist_id: str, post_id: str):
    try:
        return await space_module.delete_player_post(
            _db, artist_id=artist_id, post_id=post_id,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.patch("/space/{artist_id}/profile")
async def space_profile_update(artist_id: str, payload: SpaceProfileUpdate):
    try:
        return await space_module.update_player_profile(
            _db,
            artist_id=artist_id,
            payload=payload.model_dump(exclude_unset=True),
        )
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/promotion/tiers")
async def promotion_tiers():
    return {"tiers": list(space_module.PROMOTION_TIERS.values())}


@router.post("/space/{artist_id}/posts/{post_id}/promote")
async def space_post_promote(artist_id: str, post_id: str, payload: SpacePromoteRequest):
    try:
        return await space_module.promote_post(
            _db, artist_id=artist_id, post_id=post_id, tier=payload.tier, request_id=payload.request_id,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
