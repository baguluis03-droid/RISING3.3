from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def text(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_space_agent_is_core_derived_and_background_safe():
    src = text("backend/system_agents/space_agent.py")
    assert 'SPACE_AGENT_VERSION = "2.6A-space-agent-v1.6"' in src
    assert "AgentAuthority.CORE_DERIVED" in src
    assert "background_artist_pool" in src
    assert "suppress_public_reaction" in src


def test_space_generation_avoids_full_history_scan_and_n_plus_one():
    src = text("backend/space_module.py")
    assert '"source_event_id": {"$in": recent_event_ids}' in src
    assert '"id": {"$in": npc_ids}' in src
    assert "npc_cache" in src
    assert "space_reaction_memory" in src
    assert "event_fingerprint" in src


def test_space_reads_are_bounded_cached_and_indexed():
    src = text("backend/space_module.py")
    assert "async def get_feed(db, artist_id: str, tab: str = \"foryou\", limit: int = 40)" in src
    assert "_SPACE_EXPLORE_CACHE_TTL_SECONDS" in src
    assert '"cache_hit": True' in src
    assert '[("artist_id", 1), ("reply_to_post_id", 1), ("importance_score", -1), ("created_at", -1)]' in src


def test_space_frontend_lazy_loads_heavy_tabs():
    src = text("frontend/components/social/apps/SpaceApp.tsx")
    assert "loadedViews" in src
    assert "loadedFeedTab" in src
    assert "loadExplore" in src and "loadNotifications" in src and "loadSelfProfile" in src
    assert "Promise.all" not in src[src.index("function Space("):src.index("// ── SPACE POST CARD")]
    assert "api.spaceFeed(aid, tab, 40)" in src


def test_frontend_api_has_short_get_cache_and_inflight_deduplication():
    src = text("frontend/src/api.ts")
    assert "artistIdMemory" in src
    assert "apiMemoryCache" in src
    assert "apiInflight" in src
    assert "GET_CACHE_TTL_MS = 2500" in src
    assert "clearApiMemoryCache" in src
    assert "[api slow]" in src


def test_qa03_covers_space_reality_and_loading_performance():
    src = text("dev_tools/local_qa/scripts/local_backend_qa.py")
    assert "run_space_agent_reality_qa" in src
    assert "run_performance_loading_qa" in src
    assert "Space Agent / Social Reality QA V1" in src
    assert "Performance / Loading QA V1" in src
    visual = text("dev_tools/local_qa/scripts/local_visual_qa.py")
    assert "Space Explore Lazy Load" in visual
    assert "Space Notifications Lazy Load" in visual
    assert "Space Profile Lazy Load" in visual
