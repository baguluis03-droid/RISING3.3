"""FastAPI router for game init/state/save lifecycle endpoints.

This module owns the core save lifecycle HTTP routes that used to live in
server.py. Shared helper implementations live in game_core.py, while server.py
only binds/includes this router.
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Dict, Optional
import logging
import uuid

from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

import career_messages
import core_reality_engine
import game_core
import save_scope_registry

# Reset compatibility note: the canonical registry includes "career_events"
# and every other save-scoped collection; route-local lists are forbidden.
import world_engine
import world_bootstrap
from performance_runtime import StageTimer

logger = logging.getLogger(__name__)

_db = None
_ROOT_DIR: Optional[Path] = None

router = APIRouter(prefix="/api", tags=["game-core"])

GAME_STATE_READ_MODEL_VERSION = "2.4C-game-state-read-model-v3"


class ArtistCreate(BaseModel):
    stage_name: str
    genre: str
    home_market: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    # Test/dev marker — when true, the save is hidden from /api/saves so
    # automated test runs don't pollute the player Save Select screen.
    is_test: Optional[bool] = False
    slot: Optional[int] = 1


def bind_context(db, *, root_dir: Path) -> None:
    """Bind database/root context. Called once from server.py at startup."""
    global _db, _ROOT_DIR
    _db = db
    _ROOT_DIR = root_dir


def _require_bound() -> None:
    if _db is None or _ROOT_DIR is None:
        raise RuntimeError("game_core_router context is not bound")


async def _prewarm_new_save_read_models(artist_id: str) -> None:
    """Warm the expensive Streamify home model immediately after save creation.

    The task runs after the init response, so onboarding is not delayed. It
    removes the one-time cold rebuild that previously surfaced as an API-slow
    warning on the Saves route before the player even opened Streamify.
    """
    try:
        import streamify_router
        await streamify_router.world_streamify_home(artist_id)
    except Exception:
        logger.exception("New-save Streamify read-model prewarm failed for %s", artist_id)


async def seed_npcs(artist_id: str, player_stage_name: str = ""):
    """Seed the World Engine universe for a save.

    Delegates to world_engine.seed_world which inserts ~230 NPCs (real artists
    + fictional) with full attributes. Player Identity Override: any real NPC
    sharing the player's stage_name is skipped — the player does NOT inherit
    that artist's career.
    """
    _require_bound()
    return await world_engine.seed_world(_db, artist_id, player_stage_name)


@router.get("/bootstrap/status")
async def bootstrap_status():
    _require_bound()
    return await world_bootstrap.get_bootstrap_status(_db)


@router.post("/bootstrap/start")
async def bootstrap_start(force: bool = False):
    _require_bound()
    return await world_bootstrap.start_bootstrap(_db, force=force)


@router.post("/bootstrap/retry")
async def bootstrap_retry():
    _require_bound()
    return await world_bootstrap.start_bootstrap(_db, force=True)


@router.post("/game/init")
async def init_game(payload: ArtistCreate, background_tasks: BackgroundTasks):
    _require_bound()
    bootstrap = await world_bootstrap.get_bootstrap_status(_db)
    if not bootstrap.get("can_create_save"):
        raise HTTPException(503, "O universo ainda está sendo preparado. Aguarde a tela inicial terminar.")
    artist_id = str(uuid.uuid4())
    home_market = game_core.normalize_market(payload.home_market) or "USA"
    # Regional popularity starts at 0 in every market — home market does NOT
    # give automatic fame, only context.
    regional_popularity = game_core.init_regional_popularity_safe({})
    # Save pollution guard: mark a save as test/dev (hidden from /api/saves)
    # if the caller asks explicitly OR the stage_name carries a well-known
    # automated-test prefix. Real players never type these prefixes.
    raw_name = (payload.stage_name or "").strip()
    auto_test = raw_name.upper().startswith(("TEST_", "QA_", "DEV_", "__TEST_")) \
        or any(raw_name.upper().startswith(p) for p in (
            "REGCOST_", "REGBKDWN_", "FORART_", "PLCOVER_", "COMPOSERES_",
            "LOWINSP_", "RECRES_", "RECLOWE_", "NONEG_", "SKILLCOST_",
            "SKILLUP_", "SKILLBLK_", "NEWSPLIT_", "JOBBASIC_", "JOBDUP_",
            "JOBLOWE_", "ISOLATIONA_", "ISOLATIONB_", "LONGRUN_",
        ))
    is_test_save = bool(payload.is_test) or auto_test
    artist = {
        "id": artist_id,
        "stage_name": raw_name[:40] or "New Star",
        "primary_genre": payload.genre,
        "home_market": home_market,
        "age": int(payload.age) if payload.age and 14 <= int(payload.age) <= 90 else None,
        "gender": (payload.gender or "").strip()[:24] or None,
        "regional_popularity": regional_popularity,
        "regional_listeners": {m: 0 for m in game_core.REGIONS},
        "regional_weekly_streams": {m: 0 for m in game_core.REGIONS},
        "primary_market": home_market,
        "market_profile_updated_week": 1,
        "avatar_url": None,
        "level": 1,
        "fame": 0,
        "hype": 0,
        "reputation": 50,
        "fans": 0,
        "followers": 0,
        "monthly_listeners": 0,
        "current_monthly_listeners": 0,
        "loyal_monthly_listeners": 0,
        "temporary_release_audience": 0,
        "listener_momentum": 0.0,
        "total_streams": 0,
        "core_reality_stage": "unknown",
        "core_reality_stage_score": 0.0,
        "core_legend_locked": False,
        "core_stage_candidate": "unknown",
        "core_stage_candidate_weeks": 0,
        "core_stage_decline_weeks": 0,
        "core_stage_peak": "unknown",
        "core_stage_progression_version": core_reality_engine.CORE_STAGE_PROGRESSION_VERSION,
        "core_reality_version": core_reality_engine.CORE_REALITY_VERSION,
        "skills": {
            "songwriting": 0, "vocals": 0, "production": 0,
            "performance": 0, "charisma": 0, "business": 0
        },
        "is_test": is_test_save,
        "source": "automated_test" if is_test_save else "player",
        "world_status": "creating",
        "world_bootstrap_version": world_bootstrap.WORLD_BOOTSTRAP_VERSION,
        "world_template_variant": max(1, min(world_bootstrap.TEMPLATE_VARIANTS, int(payload.slot or 1))),
        "zero_state_migration_version": game_core.ZERO_STATE_MIGRATION_VERSION,
        "game_state_read_model_version": GAME_STATE_READ_MODEL_VERSION,
        "created_at": game_core.now_utc()
    }
    await _db.artists.insert_one(artist.copy())

    state = {
        "artist_id": artist_id,
        "week": 1,
        "fictional_date": "2026-01-05",
        "money": 5000,
        "energy": 100,
        "inspiration": 80,
        "last_advanced_at": game_core.now_utc()
    }
    await _db.game_states.insert_one(state.copy())

    # Sprint 2.4C: clone the complete pre-game world template. This preserves
    # full save isolation while making onboarding fast and never releasing a
    # half-built universe to the player.
    try:
        world_summary = await world_bootstrap.instantiate_world_for_save(
            _db,
            artist_id=artist_id,
            player_stage_name=payload.stage_name,
            variant=max(1, min(world_bootstrap.TEMPLATE_VARIANTS, int(payload.slot or 1))),
        )
    except Exception as exc:
        await world_bootstrap.cleanup_save_world(_db, artist_id)
        await _db.game_states.delete_many({"artist_id": artist_id})
        await _db.artists.delete_many({"id": artist_id})
        logger.exception("Save instantiation failed")
        raise HTTPException(500, f"Falha ao criar o universo do save: {str(exc)[:180]}")
    # Initial transaction
    await game_core.add_finance(
        artist_id, 1, "income", 5000, "Bônus inicial de carreira",
        category="career_bonus",
        metadata={"source_system": "game_core", "capital_class": "opening_capital"},
        idempotency_key=f"opening-capital:{artist_id}",
    )
    # Welcome message — written to career_messages so it shows in the modern
    # Messages app AND drives the unread badge from the same source.
    # Product rule: do not pretend a manager/team exists before the Manager
    # system is implemented. This is a system guide, not a character.
    await career_messages.create_career_message(
        _db,
        artist_id=artist_id,
        message_type="system_welcome",
        sender_type="system",
        sender_name="Rising Star Guide",
        body=(
            f"Bem-vindo, {artist['stage_name']}! Sua carreira foi criada. "
            "Comece compondo uma música, treinando uma habilidade ou planejando "
            "seu primeiro lançamento."
        ),
        created_week=1,
        metadata={"source_system": "game_core", "guide_type": "career_setup"},
    )
    await _db.news_articles.insert_one({
        "id": str(uuid.uuid4()),
        "artist_id": artist_id,
        "headline": f"{artist['stage_name']} entra no radar da cena {payload.genre}",
        "body": f"O novo artista {artist['stage_name']} chega prometendo agitar a cena {payload.genre}.",
        "category": "debut",
        "week": 1,
        "created_at": game_core.now_utc()
    })

    fresh_artist = await _db.artists.find_one({"id": artist_id}, {"_id": 0}) or artist
    background_tasks.add_task(_prewarm_new_save_read_models, artist_id)
    return {
        "artist": game_core.strip_id(fresh_artist),
        "state": game_core.strip_id(state),
        "world": world_summary,
    }


@router.get("/game/state/{artist_id}")
async def game_state(artist_id: str, background_tasks: BackgroundTasks):
    """Fast global HUD/read-model endpoint.

    Sprint 2.4C keeps the 2.4A fast path after the pre-game world barrier,
    collapses artist/state reads in parallel, and moves legacy world repair to
    a coalesced background task. This endpoint is shared by nearly every page,
    so keeping it cheap removes the app-wide loading waterfall.
    """
    _require_bound()
    timer = StageTimer()
    artist, state = await asyncio.gather(
        game_core.get_artist(artist_id),
        game_core.get_game_state(artist_id),
    )
    timer.mark("mongo_artist_and_state")
    if not artist or not state:
        raise HTTPException(404, "Save not found")
    if artist.get("world_status") in {"creating", "failed"}:
        raise HTTPException(409, "Este save ainda não está pronto para entrar.")

    # Sanitize HUD numbers without extra database reads.
    for key in ("money", "energy", "inspiration"):
        state[key] = round(game_core.safe_num(state.get(key)), 2)
    artist["hype"] = round(game_core.safe_num(artist.get("hype")), 2)

    # One-shot legacy read-model healing. New saves already carry the marker.
    repair_fields: Dict[str, Any] = {}
    regional = artist.get("regional_popularity") or {}
    canonical_regional = game_core.init_regional_popularity_safe(regional)
    if canonical_regional != regional:
        repair_fields["regional_popularity"] = canonical_regional
        artist["regional_popularity"] = canonical_regional
    if not artist.get("home_market") or game_core.normalize_market(artist.get("home_market")) is None:
        repair_fields["home_market"] = "USA"
        artist["home_market"] = "USA"
    if artist.get("game_state_read_model_version") != GAME_STATE_READ_MODEL_VERSION:
        repair_fields["game_state_read_model_version"] = GAME_STATE_READ_MODEL_VERSION
        artist["game_state_read_model_version"] = GAME_STATE_READ_MODEL_VERSION
    if repair_fields:
        await _db.artists.update_one({"id": artist_id}, {"$set": repair_fields})
    timer.mark("sanitize_and_legacy_heal")

    world_repair_scheduled = world_engine.world_needs_background_repair(artist)
    if world_repair_scheduled:
        background_tasks.add_task(
            world_engine.repair_world_background,
            _db,
            artist_id,
            artist.get("stage_name", ""),
        )
    timer.mark("world_readiness_check")

    return {
        "artist": artist,
        "state": state,
        "performance": timer.payload(
            model="2.4C-global-state-fast-path",
            world_repair_scheduled=world_repair_scheduled,
            blocking_world_seed=False,
        ),
    }


@router.get("/saves")
async def list_saves(include_test: bool = False):
    """List every real save/artist that exists on this device's backend.

    Save pollution guard: any save flagged `is_test=True` or
    `source="automated_test"` is hidden by default. Pass `include_test=true`
    to inspect them (used by tests / cleanup scripts).
    """
    _require_bound()
    query: Dict[str, Any] = {}
    if not include_test:
        # Hide test/dev saves from the player Save Select UI.
        query = {
            "$and": [
                {"$or": [{"is_test": {"$exists": False}}, {"is_test": False}, {"is_test": None}]},
                {"$or": [{"source": {"$exists": False}}, {"source": {"$ne": "automated_test"}}]},
            ]
        }
    artists = await _db.artists.find(query, {"_id": 0}).sort("created_at", -1).to_list(50)
    states_by_aid = {}
    if artists:
        aids = [a["id"] for a in artists]
        async for st in _db.game_states.find({"artist_id": {"$in": aids}}, {"_id": 0}):
            states_by_aid[st["artist_id"]] = st
    # Heal phantom 116.7K monthly_listeners on legacy saves so the
    # Save Select slot preview shows the corrected zero-state immediately.
    for a in artists:
        await game_core._migrate_zero_state_player(a)
    out = []
    for a in artists:
        if a.get("world_status") in {"creating", "failed"}:
            continue
        st = states_by_aid.get(a["id"]) or {}
        out.append({
            "artist_id": a["id"],
            "stage_name": a.get("stage_name"),
            "primary_genre": a.get("primary_genre"),
            "home_market": a.get("home_market"),
            "level": a.get("level", 1),
            "fame": a.get("fame", 0),
            "fans": a.get("fans", 0),
            "monthly_listeners": a.get("monthly_listeners", 0),
            "week": int(st.get("week", 1)),
            "money": round(game_core.safe_num(st.get("money", 0)), 2),
            "fictional_date": st.get("fictional_date"),
            "created_at": a.get("created_at"),
            "last_advanced_at": st.get("last_advanced_at"),
            "is_test": bool(a.get("is_test")),
            "source": a.get("source") or "player",
            "world_status": a.get("world_status") or "ready",
            "world_bootstrap_version": a.get("world_bootstrap_version"),
            "world_template_variant": a.get("world_template_variant"),
        })
    return {"saves": out}


@router.delete("/saves/test-cleanup")
async def cleanup_test_saves():
    """Delete every save flagged as test/dev through the canonical registry."""
    _require_bound()
    test_artists = await _db.artists.find(
        {"$or": [{"is_test": True}, {"source": "automated_test"}]},
        {"_id": 0, "id": 1, "stage_name": 1},
    ).to_list(10000)
    if not test_artists:
        return {
            "deleted": 0,
            "artist_ids": [],
            "registry_version": save_scope_registry.SAVE_SCOPE_REGISTRY_VERSION,
        }
    aids = [a["id"] for a in test_artists]
    cleanup = await save_scope_registry.delete_save_scoped_data(_db, aids)
    return {
        "deleted": len(aids),
        "artist_ids": aids,
        "names": [a.get("stage_name") for a in test_artists],
        **cleanup,
    }


@router.get("/assets/npc-covers/{filename}")
async def npc_cover_asset(filename: str):
    """Serve static generic NPC release covers from the local asset pool.

    Only files present in backend/assets/npc_covers are served. This is used by
    NPC Cover Asset Pool V1 so mobile/web clients can render normal cover images
    without relying on external APIs or runtime AI generation.
    """
    _require_bound()
    safe = Path(filename).name
    if safe != filename or not safe.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
        raise HTTPException(404, "Cover asset not found")
    path = _ROOT_DIR / "assets" / "npc_covers" / safe
    if not path.exists() or not path.is_file():
        raise HTTPException(404, "Cover asset not found")
    return FileResponse(path)


@router.get("/assets/space-avatars/{filename}")
async def space_avatar_asset(filename: str):
    """Serve local institutional/community avatars used by Space accounts."""
    _require_bound()
    safe = Path(filename).name
    if safe != filename or not safe.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
        raise HTTPException(404, "Space avatar asset not found")
    path = _ROOT_DIR / "assets" / "space_avatars" / safe
    if not path.exists() or not path.is_file():
        raise HTTPException(404, "Space avatar asset not found")
    return FileResponse(path)


@router.post("/game/reset/{artist_id}")
async def reset_game(artist_id: str):
    _require_bound()
    cleanup = await save_scope_registry.delete_save_scoped_data(_db, [artist_id])
    return {
        "ok": True,
        "cleared": list(cleanup.get("deleted_by_collection") or {}),
        **cleanup,
    }
