from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from performance_runtime import AsyncTTLCache, StageTimer


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_game_state_fast_path_is_parallel_and_nonblocking():
    src = _read("backend/game_core_router.py")
    start = src.index('@router.get("/game/state/{artist_id}")')
    end = src.index('@router.get("/saves")', start)
    route = src[start:end]
    assert "asyncio.gather" in route
    assert "BackgroundTasks" in route
    assert "repair_world_background" in route
    assert "blocking_world_seed=False" in route
    assert "await world_engine.seed_world" not in route


def test_artist_zero_state_migration_is_one_shot():
    src = _read("backend/game_core.py")
    assert "ZERO_STATE_MIGRATION_VERSION" in src
    get_start = src.index("async def get_artist")
    migrate_start = src.index("async def _migrate_zero_state_player", get_start)
    get_block = src[get_start:migrate_start]
    assert 'art.get("zero_state_migration_version") != ZERO_STATE_MIGRATION_VERSION' in get_block
    migrate_end = src.index("async def get_game_state", migrate_start)
    migrate_block = src[migrate_start:migrate_end]
    assert '"zero_state_migration_version": ZERO_STATE_MIGRATION_VERSION' in migrate_block
    assert "await _db.artists.update_one" in migrate_block


def test_world_roster_repair_is_moved_off_hot_read_path():
    src = _read("backend/world_engine.py")
    assert "WORLD_READINESS_VERSION" in src
    assert "world_needs_background_repair" in src
    assert "repair_world_background" in src
    assert "_WORLD_REPAIR_INFLIGHT" in src
    assert "await _mark_world_ready(db, artist_id)" in src


def test_playlist_library_removes_pitch_query_waterfall_and_caches_read_model():
    src = _read("backend/streamify_router.py")
    start = src.index('@router.get("/world/playlist-library/{artist_id}")')
    end = src.index('@router.get("/world/promote-info/{artist_id}")', start)
    route = src[start:end]
    assert "asyncio.gather" in route
    assert "_PLAYLIST_LIBRARY_CACHE.get_or_create" in route
    assert "active_pitch_map=active_pitch_map" in route
    snapshot_start = src.index("async def _playlist_source_snapshot")
    snapshot_end = src.index("def invalidate_streamify_read_models", snapshot_start)
    snapshot = src[snapshot_start:snapshot_end]
    assert snapshot.count("db.playlist_pitches.find") == 1
    assert "snapshot = await _playlist_source_snapshot(artist_id)" in route
    builder_start = src.index("async def _build_editorial_playlist_tracks")
    builder_end = src.index("@router.get", builder_start)
    builder = src[builder_start:builder_end]
    assert "active_pitch_map: Optional" in builder
    assert "if active_pitch_map is None" in builder


def test_hot_path_indexes_are_declared():
    src = _read("backend/world_engine_sim.py")
    for expected in (
        'db.artists.create_index([("id", 1)])',
        'db.game_states.create_index([("artist_id", 1)])',
        'db.releases.create_index([("artist_id", 1), ("status", 1), ("release_week", -1)])',
        'db.playlist_pitches.create_index([("artist_id", 1), ("status", 1), ("playlist_id", 1)])',
        'db.npc_artists.create_index([("artist_id", 1), ("slug", 1)])',
    ):
        assert expected in src


def test_frontend_has_shared_state_swr_and_request_metrics():
    src = _read("frontend/src/api.ts")
    assert "staleWhileRevalidateMs" in src
    assert "__RS_API_PERF__" in src
    assert "getApiPerformanceSnapshot" in src
    assert 'getState: (id: string) => req<GameStateResponse>(`/game/state/${id}`, {}, { ttlMs: 15000' in src
    assert 'worldPlaylistLibrary: (id: string) => req<WorldPlaylistLibraryResponse>(`/world/playlist-library/${id}`, {}, { ttlMs: 45000' in src
    assert 'source: "inflight"' in src
    assert 'source: "stale"' in src
    assert "apiCacheGeneration" in src


def test_qa_reports_real_ready_time_and_global_bottlenecks():
    backend_qa = _read("dev_tools/local_qa/scripts/local_backend_qa.py")
    visual_qa = _read("dev_tools/local_qa/scripts/local_visual_qa.py")
    assert "2.4A-global-performance-qa-v2" in backend_qa
    assert "ranked_bottlenecks" in backend_qa
    assert "blocking_world_seed" in backend_qa
    assert "ready_elapsed_ms" in visual_qa
    assert "duplicate_network_paths" in visual_qa
    assert "wait_ms: int = 350" in visual_qa


def test_async_ttl_cache_hits_copies_and_coalesces():
    async def scenario():
        cache = AsyncTTLCache(ttl_seconds=10, max_entries=4)
        calls = 0

        async def factory():
            nonlocal calls
            calls += 1
            await asyncio.sleep(0.01)
            return {"items": [1]}

        a, a_hit, a_coalesced = await cache.get_or_create("x", factory)
        assert not a_hit and not a_coalesced
        a["items"].append(2)
        b, b_hit, b_coalesced = await cache.get_or_create("x", factory)
        assert b_hit and not b_coalesced
        assert b == {"items": [1]}

        cache.invalidate("x")
        c, d = await asyncio.gather(
            cache.get_or_create("x", factory),
            cache.get_or_create("x", factory),
        )
        assert calls == 2
        assert c[0] == d[0] == {"items": [1]}
        assert c[2] is False
        assert d[2] is True

    asyncio.run(scenario())


def test_stage_timer_payload_shape():
    timer = StageTimer()
    timer.mark("mongo")
    payload = timer.payload(model="qa")
    assert payload["model"] == "qa"
    assert payload["server_elapsed_ms"] >= 0
    assert "mongo" in payload["stages_ms"]
