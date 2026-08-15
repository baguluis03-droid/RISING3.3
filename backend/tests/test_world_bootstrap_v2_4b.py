from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import world_bootstrap


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _bundle():
    npcs = [
        {"id": "npc_rihanna", "artist_id": "template", "slug": "rihanna", "name": "Rihanna", "relationship_with_player": "stranger"},
        {"id": "npc_drake", "artist_id": "template", "slug": "drake", "name": "Drake", "relationship_with_player": "stranger"},
    ]
    releases = [
        {"id": "rel-rihanna", "artist_id": "template", "npc_id": "npc_rihanna", "npc_slug": "rihanna", "title": "A", "tracks": [{"song_id": "song-a", "release_id": "rel-rihanna"}]},
        {"id": "rel-drake", "artist_id": "template", "npc_id": "npc_drake", "npc_slug": "drake", "title": "B", "tracks": [{"song_id": "song-b", "release_id": "rel-drake"}]},
    ]
    plans = [
        {"id": "plan-r", "artist_id": "template", "npc_id": "npc_rihanna", "year": 1},
        {"id": "plan-d", "artist_id": "template", "npc_id": "npc_drake", "year": 1},
    ]
    events = [
        {"id": "event-d", "artist_id": "template", "npc_id": "npc_drake", "related_release_id": "rel-drake", "event_key": "old"},
    ]
    posts = [
        {
            "id": "post-d", "artist_id": "template", "related_npc_id": "npc_drake",
            "source_event_id": "event-d", "related_release_id": "rel-drake",
            "author_type": "chart_account", "metadata": {},
            "attached_music_card": {"release_id": "rel-drake"},
            "source_signals": {"release_id": "rel-drake"},
        },
    ]
    trends = [
        {"id": "trend-d", "artist_id": "template", "related_artist_id": "npc_drake", "related_event_ids": ["event-d"]},
    ]
    return npcs, releases, plans, events, posts, trends


def test_clone_filters_player_identity_and_remaps_mutable_ids():
    npcs, releases, plans, events, posts, trends = _bundle()
    out = world_bootstrap.clone_template_bundle(
        artist_id="save-1",
        player_stage_name="Rihanna",
        npcs=npcs,
        releases=releases,
        plans=plans,
        event_logs=events,
        space_posts=posts,
        space_trends=trends,
    )
    assert [n["id"] for n in out["npc_artists"]] == ["npc_drake"]
    assert len(out["npc_releases"]) == 1
    release = out["npc_releases"][0]
    assert release["artist_id"] == "save-1"
    assert release["id"] != "rel-drake"
    assert release["tracks"][0]["song_id"] != "song-b"
    assert release["tracks"][0]["release_id"] == release["id"]
    event = out["event_logs"][0]
    post = out["space_posts"][0]
    trend = out["space_trends"][0]
    assert event["id"] != "event-d"
    assert event["related_release_id"] == release["id"]
    assert post["source_event_id"] == event["id"]
    assert post["related_release_id"] == release["id"]
    assert post["attached_music_card"]["release_id"] == release["id"]
    assert post["source_signals"]["release_id"] == release["id"]
    assert trend["related_event_ids"] == [event["id"]]


def test_two_saves_never_share_mutable_release_event_or_post_ids():
    args = _bundle()
    first = world_bootstrap.clone_template_bundle(
        artist_id="save-a", player_stage_name="Player A",
        npcs=args[0], releases=args[1], plans=args[2], event_logs=args[3], space_posts=args[4], space_trends=args[5],
    )
    second = world_bootstrap.clone_template_bundle(
        artist_id="save-b", player_stage_name="Player B",
        npcs=args[0], releases=args[1], plans=args[2], event_logs=args[3], space_posts=args[4], space_trends=args[5],
    )
    assert {r["id"] for r in first["npc_releases"]}.isdisjoint({r["id"] for r in second["npc_releases"]})
    assert {e["id"] for e in first["event_logs"]}.isdisjoint({e["id"] for e in second["event_logs"]})
    assert {p["id"] for p in first["space_posts"]}.isdisjoint({p["id"] for p in second["space_posts"]})
    assert all(r["artist_id"] == "save-a" for r in first["npc_releases"])
    assert all(r["artist_id"] == "save-b" for r in second["npc_releases"])


def test_bootstrap_version_and_template_barrier_are_wired():
    assert world_bootstrap.WORLD_BOOTSTRAP_VERSION.startswith("2.4D|")
    assert world_bootstrap.TEMPLATE_VARIANTS == 3
    route = _read("backend/game_core_router.py")
    assert '@router.get("/bootstrap/status")' in route
    assert '@router.post("/bootstrap/start")' in route
    assert "instantiate_world_for_save" in route
    init_start = route.index('@router.post("/game/init")')
    state_start = route.index('@router.get("/game/state/{artist_id}")', init_start)
    init_block = route[init_start:state_start]
    assert "await seed_npcs" not in init_block
    assert "can_create_save" in init_block
    assert '"world_status": "creating"' in init_block


def test_frontend_enters_bootstrap_before_save_select_and_passes_slot_variant():
    index = _read("frontend/app/index.tsx")
    layout = _read("frontend/app/_layout.tsx")
    screen = _read("frontend/app/bootstrap.tsx")
    onboarding = _read("frontend/app/onboarding.tsx")
    api = _read("frontend/src/api.ts")
    assert '<Redirect href="/bootstrap" />' in index
    assert "bootstrapChecked" in layout
    assert 'router.replace("/bootstrap")' in layout
    assert "once-per-app-session gate" in layout
    assert "world-bootstrap-card" in screen
    assert "Construindo o mundo completo" in screen
    assert "bootstrapStatus" in api and "bootstrapStart" in api and "bootstrapRetry" in api
    assert "useLocalSearchParams" in onboarding
    assert "slot," in onboarding


def test_template_collections_are_not_save_collections():
    src = _read("backend/world_bootstrap.py")
    for name in (
        "world_template_npc_artists",
        "world_template_npc_releases",
        "world_template_npc_annual_plans",
        "world_template_event_logs",
        "world_template_space_posts",
        "world_template_space_trends",
    ):
        assert name in src
    assert "Only now does the new generation become visible" in src
    assert '"status": "ready"' in src or 'status="ready"' in src


def test_expensive_world_seed_runs_once_per_bootstrap_generation():
    src = _read("backend/world_bootstrap.py")
    build_start = src.index("async def _build_bootstrap")
    clone_start = src.index("def _strip_template_fields", build_start)
    build_block = src[build_start:clone_start]
    assert build_block.count("await world_engine.seed_world") == 1
    assert "for variant in range(1, TEMPLATE_VARIANTS + 1)" in build_block
    assert "variant_scope_id" in build_block
