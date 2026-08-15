"""Rising Star: Music Mogul - Backend API
Music career simulator game with AI-driven world.
"""
from fastapi import FastAPI
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient
from pathlib import Path
import os
import logging

import ai_generation_runtime
import game_core
import game_core_router
import world_engine_sim
import feat_router
import world_router
import space_module
import space_router
import streamify_router
import releases_router
import career_actions_router
import charts_router
import game_loop_router
import billbowl_router
import messages_router
import profile_router
import system_router
import notifications_router
import events_router
import events_system
import runtime_settings
import runtime_middleware
import economy_router
import economy_service
import dev_layout_router

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env', override=False)

MONGO_URL = os.environ['MONGO_URL']
DB_NAME = os.environ['DB_NAME']
client = AsyncIOMotorClient(MONGO_URL)
db = client[DB_NAME]
game_core.bind_db(db)

RUNTIME = runtime_settings.load_runtime_settings()
app = FastAPI(
    title="Rising Star: Music Mogul",
    docs_url="/docs" if RUNTIME.docs_enabled else None,
    redoc_url="/redoc" if RUNTIME.docs_enabled else None,
    openapi_url="/openapi.json" if RUNTIME.docs_enabled else None,
)

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# =========================================================================
# CONSTANTS / CORE HELPERS
# =========================================================================
# Core constants/helpers live in backend/game_core.py. These aliases keep the
# remaining legacy routes and router bind_context calls readable while server.py
# stays a bootstrap/router hub.
STUDIOS = game_core.STUDIOS
PRODUCERS = game_core.PRODUCERS
PLATFORMS = game_core.PLATFORMS
REGIONS = game_core.REGIONS
MARKETING_CHANNELS = game_core.MARKETING_CHANNELS
FINANCE_CATEGORIES_INCOME = game_core.FINANCE_CATEGORIES_INCOME
FINANCE_CATEGORIES_EXPENSE = game_core.FINANCE_CATEGORIES_EXPENSE

normalize_markets = game_core.normalize_markets
apply_regional_popularity_gain = game_core.apply_regional_popularity_gain
_color_from_id = game_core._color_from_id
now_utc = game_core.now_utc
strip_id = game_core.strip_id
safe_num = game_core.safe_num
get_artist = game_core.get_artist
get_game_state = game_core.get_game_state
add_finance = game_core.add_finance

# Career action catalogs and routes live in backend/career_actions_router.py.

# =========================================================================
# CORE HELPERS
# =========================================================================
# Shared helper implementations live in backend/game_core.py.

# Optional provider integrations live outside the composition root.
ai_text = ai_generation_runtime.ai_text
ai_json = ai_generation_runtime.ai_json
ai_generate_cover = ai_generation_runtime.ai_generate_cover

# =========================================================================
# GAME CORE / INIT / SAVES
# =========================================================================
# Game init/state/saves/reset/assets routes live in backend/game_core_router.py.

# =========================================================================
# RELEASE / STUDIO ROUTES
# =========================================================================
# Release/studio routes live in backend/releases_router.py.

# =========================================================================
# GAME LOOP / ADVANCE WEEK
# =========================================================================
# Weekly simulation endpoint and helpers live in backend/game_loop_router.py.

# =========================================================================
# WORLD / LEGACY SOCIAL ROUTES
# =========================================================================
# Legacy social/world/NPC/news endpoints live in backend/world_router.py.

# System/config/debug routes live in backend/system_router.py.
system_router.bind_context(root_dir=ROOT_DIR, db=db, runtime_public_config=RUNTIME.public_config())
app.include_router(system_router.router)

# DEV-only visual layout tuner export. It writes reports under docs/qa/ENTREGA_CHATGPT and never mutates game state.
dev_layout_router.bind_context(root_dir=ROOT_DIR)
app.include_router(dev_layout_router.router)

# Game core/init/save lifecycle routes live in backend/game_core_router.py.
game_core_router.bind_context(db, root_dir=ROOT_DIR)
app.include_router(game_core_router.router)

# Billbowl routes live in the dedicated router module.
billbowl_router.bind_db(db)
app.include_router(billbowl_router.router)

# Notifications center — informational game events separate from Messages.
notifications_router.bind_db(db)
app.include_router(notifications_router.router)

# Messages 2.0/2.1 — endpoints live in the dedicated router module.
messages_router.bind_db(db)
app.include_router(messages_router.router)

# Feat negotiation routes live in the dedicated router module.
feat_router.bind_db(db)
app.include_router(feat_router.router)

# World / legacy social routes live in the dedicated router module.
world_router.bind_context(
    db,
    get_artist=get_artist,
    get_game_state=get_game_state,
    ai_json=ai_json,
    now_utc=now_utc,
    strip_id=strip_id,
    color_from_id=_color_from_id,
)
app.include_router(world_router.router)

# Canonical economy catalog/context endpoints.
app.include_router(economy_router.router)

# Profile/dashboard routes live in the dedicated router module.
profile_router.bind_context(
    db,
    get_artist=get_artist,
    get_game_state=get_game_state,
    platforms=PLATFORMS,
    regions=REGIONS,
    finance_income=FINANCE_CATEGORIES_INCOME,
    finance_expense=FINANCE_CATEGORIES_EXPENSE,
)
app.include_router(profile_router.router)

# Space routes live in the dedicated router module.
space_router.bind_db(db)
app.include_router(space_router.router)

# Streamify/world music routes live in backend/streamify_router.py.
streamify_router.bind_context(
    db,
    get_artist=get_artist,
    get_game_state=get_game_state,
    add_finance=add_finance,
    regions=REGIONS,
    platforms=PLATFORMS,
)
app.include_router(streamify_router.router)

# Release/studio routes live in backend/releases_router.py.
releases_router.bind_context(
    db,
    get_artist=get_artist,
    get_game_state=get_game_state,
    add_finance=add_finance,
    ai_text=ai_text,
    ai_generate_cover=ai_generate_cover,
    now_utc=now_utc,
    safe_num=safe_num,
    strip_id=strip_id,
    normalize_markets=normalize_markets,
    color_from_id=_color_from_id,
    studios=STUDIOS,
    producers=PRODUCERS,
    marketing_channels=MARKETING_CHANNELS,
    platforms=PLATFORMS,
    regions=REGIONS,
)
app.include_router(releases_router.router)

# Events / Festival Foundation routes live in backend/events_router.py.
events_router.bind_context(db, add_finance=add_finance)
app.include_router(events_router.router)

# Early career actions (jobs/gigs/skills) live in backend/career_actions_router.py.
career_actions_router.bind_context(
    db,
    get_artist_func=get_artist,
    get_game_state_func=get_game_state,
    safe_num_func=safe_num,
    apply_regional_popularity_gain_func=apply_regional_popularity_gain,
    add_finance_func=add_finance,
)
app.include_router(career_actions_router.router)

# Legacy charts/rankings routes live in backend/charts_router.py.
charts_router.bind_context(
    db,
    get_artist_func=get_artist,
    strip_id_func=strip_id,
)
app.include_router(charts_router.router)

# Weekly game loop / advance-week flow lives in backend/game_loop_router.py.
game_loop_router.bind_context(
    db,
    get_artist=get_artist,
    get_game_state=get_game_state,
    add_finance=add_finance,
    ai_json=ai_json,
    now_utc=now_utc,
    safe_num=safe_num,
    normalize_markets=normalize_markets,
    marketing_channels=MARKETING_CHANNELS,
    platforms=PLATFORMS,
    regions=REGIONS,
)
app.include_router(game_loop_router.router)

runtime_middleware.install_runtime_middleware(app, RUNTIME, logger=logger)

@app.on_event("startup")
async def startup_event():
    """Create indexes the simulator relies on (idempotent)."""
    try:
        await world_engine_sim.ensure_indexes(db)
        await space_module.ensure_indexes(db)
        await events_system.ensure_indexes(db)
        await economy_service.ensure_indexes(db)
        logger.info("World Engine, Events and Economy indexes ensured.")
    except Exception as e:
        logger.warning(f"ensure_indexes failed: {e}")

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
