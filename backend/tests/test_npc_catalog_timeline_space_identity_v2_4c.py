from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import npc_catalog_timeline
import space_identity
import world_bootstrap
import world_engine
import world_engine_sim


def test_legacy_history_is_aggregate_only_and_deterministic():
    npc = {
        "id": "npc_001",
        "slug": "taylor-swift",
        "career_tier": "legend",
        "debut_year": 2006,
        "rating": 97,
        "fanbase": 80_000_000,
        "legacy_score": 800,
    }
    a = npc_catalog_timeline.build_legacy_history(npc)
    b = npc_catalog_timeline.build_legacy_history(npc)
    assert a == b
    assert a["history_mode"] == "aggregate_only"
    assert a["historical_catalog_materialized"] is False
    assert a["content_budget_preserved"] is True
    assert a["historical_album_count"] >= 1


def test_opening_cycle_materializes_at_most_one_major_project_per_npc():
    npcs = world_engine.build_world_npcs("save", "")
    release_weeks = set()
    total_releases = 0
    for npc in npcs:
        specs = npc_catalog_timeline.opening_release_specs(npc)
        total_releases += len(specs)
        release_weeks.update(int(s["release_week"]) for s in specs)
        majors = [s for s in specs if s["release_type"] in {"album", "ep"}]
        assert len(majors) <= 1
        assert 1 <= len(specs) <= 2
        assert all(s["catalog_role"] == "current" for s in specs)
        assert all(s["release_origin"] == "pre_game_opening_cycle" for s in specs)
    assert 250 <= total_releases <= 400
    assert len(release_weeks) >= 8


def test_timeline_audit_preserves_future_content_budget():
    npcs = world_engine.build_world_npcs("save", "")
    releases = []
    for npc in npcs:
        npc["career_history"] = npc_catalog_timeline.build_legacy_history(npc)
        for idx, spec in enumerate(npc_catalog_timeline.opening_release_specs(npc)):
            releases.append({
                "id": f"{npc['id']}-{idx}",
                "npc_id": npc["id"],
                "release_type": spec["release_type"],
                "release_week": spec["release_week"],
                "is_current_release": True,
                "catalog_role": "current",
            })
    audit = npc_catalog_timeline.audit_opening_timeline(npcs, releases)
    assert audit["career_history_ready"] == len(npcs)
    assert audit["historical_materialized_count"] == 0
    assert audit["content_budget_preserved"] is True
    assert audit["current_major_project_violations"] == {}
    assert audit["album_cap_violations"] == {}


def test_existing_three_album_cap_is_a_hard_policy():
    assert npc_catalog_timeline.NPC_MAX_ALBUMS_PER_YEAR == 3
    plan = {
        "weeks": {"2": ["album"], "8": ["album"], "16": ["album"], "24": ["album"], "30": ["single"]},
        "album_target": 4,
    }
    clean = npc_catalog_timeline.sanitize_annual_plan(plan)
    albums = [kind for kinds in clean["weeks"].values() for kind in kinds if kind == "album"]
    assert len(albums) == 3
    assert clean["album_target"] == 3
    assert clean["npc_album_cap"] == 3
    source = (ROOT / "backend/world_engine_sim.py").read_text(encoding="utf-8")
    assert "NPC_MAX_ALBUMS_PER_YEAR" in source
    assert "NPC_MAJOR_PROJECT_COOLDOWN_WEEKS" in source
    assert "if rel is None" in source


def test_bootstrap_space_feed_is_interleaved_and_uses_owned_avatars():
    npcs = world_engine.build_world_npcs("save", "")[:30]
    releases = []
    for i, npc in enumerate(npcs):
        npc["career_history"] = npc_catalog_timeline.build_legacy_history(npc)
        spec = npc_catalog_timeline.opening_release_specs(npc)[0]
        releases.append({
            "id": f"rel-{i}",
            "npc_id": npc["id"],
            "npc_name": npc["name"],
            "title": f"Title {i}",
            "release_type": spec["release_type"],
            "release_week": spec["release_week"],
            "weekly_streams": 50_000_000 - i * 500_000,
            "total_streams": 100_000_000,
            "is_current_release": True,
            "cover_color": "#111111",
        })
    social = world_bootstrap._initial_social_template(
        scope_id="template", variant=1, npcs=npcs, releases=releases
    )
    posts = social["space_posts"]
    assert len(posts) == 24
    assert len({p["account_type"] for p in posts}) >= 6
    assert sum(1 for p in posts if p["author_type"] == "npc_artist") <= 4
    assert all(space_identity.is_policy_compliant(p) for p in posts)
    non_official = [p for p in posts if p["account_type"] != "artist_official"]
    assert all((p.get("author_avatar") or "").startswith("/api/assets/space-avatars/") for p in non_official)
    announcement_share = sum(p["reaction_family"] in {"announcement", "first_listen"} for p in posts) / len(posts)
    assert announcement_share <= 0.65


def test_streamify_new_album_shelf_dedupes_npc_major_projects():
    src = (ROOT / "backend/streamify_router.py").read_text(encoding="utf-8")
    block = src[src.index("async def world_new_releases"):src.index("async def world_trending_this_week")]
    assert "_dedupe_npc_major_projects" in block
    assert '"catalog_role": {"$ne": "historical"}' in block
    assert "album_floor" in block and "single_floor" in block


def test_space_avatar_assets_and_frontend_relative_url_support_exist():
    for filename in (
        "chart-account.png", "critic.png", "media.png", "insider.png",
        "fanpage.png", "fan.png", "system.png",
    ):
        path = ROOT / "backend/assets/space_avatars" / filename
        assert path.exists() and path.stat().st_size > 100
    route = (ROOT / "backend/game_core_router.py").read_text(encoding="utf-8")
    frontend = (ROOT / "frontend/components/social/apps/SpaceApp.tsx").read_text(encoding="utf-8")
    assert '@router.get("/assets/space-avatars/{filename}")' in route
    assert 'if (v.startsWith("/")) return assetUrl(v);' in frontend


def test_world_bootstrap_uses_2_4d_timeline_version_and_smaller_active_world():
    assert world_bootstrap.WORLD_BOOTSTRAP_VERSION.startswith("2.4D|")
    assert world_bootstrap.MIN_TEMPLATE_RELEASES == 250
    assert npc_catalog_timeline.CATALOG_TIMELINE_VERSION in world_bootstrap.WORLD_BOOTSTRAP_VERSION
    assert world_engine.WORLD_READINESS_VERSION.startswith("2.4D|")


def test_runtime_major_release_closes_previous_current_era_in_source():
    source = (ROOT / "backend/world_engine_sim.py").read_text(encoding="utf-8")
    assert '"is_current_release": False' in source
    assert '"timeline_status": "catalog"' in source
    assert '"replaced_by_era_id": era_id' in source
    assert "NPC_MAJOR_PROJECT_ACTIVE_WINDOW_WEEKS" in source


def test_existing_save_reconciliation_is_idempotent_and_non_destructive_in_source():
    source = (ROOT / "backend/world_engine.py").read_text(encoding="utf-8")
    assert "async def _reconcile_current_major_projects" in source
    assert '"is_current_release": False' in source
    assert '"catalog_role": "catalog"' in source
    assert "delete_many" not in source[source.index("async def _reconcile_current_major_projects"):source.index("async def seed_world")]
