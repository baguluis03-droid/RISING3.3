from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import billbowl_catalog_bridge
import cover_resolver
from system_agents import release_catalog_agent

ROOT = Path(__file__).resolve().parents[2]


def _npc(i: int, *, background: bool = False):
    return {
        "id": f"npc_{i:03d}",
        "name": f"Artist {i}",
        "display_name": f"Artist {i}",
        "career_tier": "established" if i % 3 else "legend",
        "rating": 72 + (i % 20),
        "monthly_listeners": 500_000 + i * 20_000,
        "fanbase": 900_000 + i * 15_000,
        "hype": i % 50,
        "main_genre": "Pop",
        "is_background_artist": background,
        "career_history": {
            "history_mode": "aggregate_only",
            "historical_album_count": 4 + (i % 5),
            "historical_ep_count": 1,
            "historical_hit_count": 5 + (i % 8),
            "catalog_strength": 55 + (i % 40),
            "years_active": 6 + (i % 18),
            "last_major_era_age_weeks": 32 + (i % 90),
        },
    }


def test_release_agent_classifies_current_catalog_and_chart_only():
    current = release_catalog_agent.classify_release(
        {"id": "r1", "release_type": "album", "release_week": 9, "status": "released"},
        current_week=10,
    )
    assert current["surface_state"] == "current"
    assert current["new_release_eligible"] is True
    assert current["billbowl200_eligible"] is True

    old = release_catalog_agent.classify_release(
        {"id": "r2", "release_type": "album", "release_week": 1, "status": "released"},
        current_week=80,
    )
    assert old["surface_state"] == "catalog"
    assert old["new_release_eligible"] is False
    assert old["streamify_catalog_eligible"] is True

    anchor = release_catalog_agent.classify_release(
        {"id": "a1", "release_type": "album", "chart_only": True, "catalog_anchor": True},
        current_week=80,
    )
    assert anchor["surface_state"] == "catalog_anchor"
    assert anchor["streamify_catalog_eligible"] is False
    assert anchor["billbowl200_eligible"] is True


def test_cover_agent_preserves_parent_cover_and_extracted_single_override():
    release = {
        "id": "album-1",
        "release_type": "album",
        "cover_asset_id": "npc_cover_001",
        "cover_image_url": "/api/assets/npc-covers/npc_cover_001.jpg",
    }
    ordinary = cover_resolver.resolve_cover_payload(
        release,
        track={"id": "t1", "title": "Album Track"},
    )
    assert ordinary["cover_rule"] == "parent_project_cover"
    assert ordinary["cover_owner"] == "release"
    assert ordinary["release_catalog_agent_version"] == release_catalog_agent.RELEASE_CATALOG_AGENT_VERSION

    extracted = cover_resolver.resolve_cover_payload(
        release,
        track={
            "id": "t2",
            "is_promoted_single": True,
            "single_cover_asset_id": "npc_cover_002",
            "single_cover_image_url": "/api/assets/npc-covers/npc_cover_002.jpg",
        },
    )
    assert extracted["cover_rule"] == "track_single_cover"
    assert extracted["cover_owner"] == "track_single"
    assert extracted["cover_asset_id"] == "npc_cover_002"


def test_billbowl_catalog_bridge_fills_200_without_background_artists():
    npcs = {f"npc_{i:03d}": _npc(i) for i in range(1, 231)}
    npcs["bg_001"] = {**_npc(999, background=True), "id": "bg_001"}
    existing = [
        {
            "npc_id": f"npc_{i:03d}",
            "entity_type": "release",
            "entity_id": f"release-{i}",
            "points": 1000 - i,
        }
        for i in range(1, 89)
    ]
    fill = billbowl_catalog_bridge.fill_billbowl200_rows(
        save_artist_id="save-1",
        current_week=14,
        npcs=npcs,
        existing_rows=existing,
        target_size=200,
    )
    assert len(existing) + len(fill) == 200
    assert all(row["chart_only"] and row["catalog_anchor"] for row in fill)
    assert all(row["entity_type"] == "catalog_project" for row in fill)
    assert all(row["npc_id"] != "bg_001" for row in fill)
    assert len({row["entity_id"] for row in fill}) == len(fill)
    assert all(row["release_id"] is None for row in fill)


def test_billbowl_196_case_is_filled_by_four_catalog_rows():
    npcs = {f"npc_{i:03d}": _npc(i) for i in range(1, 231)}
    existing = [
        {"npc_id": f"npc_{((i - 1) % 230) + 1:03d}", "entity_id": f"real-{i}", "points": i}
        for i in range(1, 197)
    ]
    fill = billbowl_catalog_bridge.fill_billbowl200_rows(
        save_artist_id="save-2",
        current_week=52,
        npcs=npcs,
        existing_rows=existing,
        target_size=200,
    )
    assert len(fill) == 4
    assert all(row["billbowl_catalog_bridge_version"] == billbowl_catalog_bridge.CATALOG_BRIDGE_VERSION for row in fill)


def test_2_5_static_wiring_and_social_state_gate():
    billbowl = (ROOT / "backend/billbowl_v1.py").read_text(encoding="utf-8")
    streamify = (ROOT / "backend/streamify_router.py").read_text(encoding="utf-8")
    social = (ROOT / "frontend/app/(tabs)/social.tsx").read_text(encoding="utf-8")
    billbowl_ui = (ROOT / "frontend/app/social/billbowl.tsx").read_text(encoding="utf-8")
    backend_qa = (ROOT / "dev_tools/local_qa/scripts/local_backend_qa.py").read_text(encoding="utf-8")
    visual_qa = (ROOT / "dev_tools/local_qa/scripts/local_visual_qa.py").read_text(encoding="utf-8")
    app_version = (ROOT / "backend/app_version.py").read_text(encoding="utf-8")

    assert "fill_billbowl200_rows" in billbowl
    assert '"chart_only": bool(row.get("chart_only"))' in billbowl
    assert "release_catalog_agent.classify_release" in streamify
    assert "Carregando seu mundo social" in social
    assert "stateLoading || !state?.artist?.stage_name" in social
    assert "entry.release_id && !entry.chart_only" in billbowl_ui
    assert "isArtist || isRising || entry.chart_only" in billbowl_ui
    assert "run_release_catalog_billbowl_qa" in backend_qa
    assert "Billbowl 200 — complete chart depth" in backend_qa
    assert "Social Hub selected-save binding" in visual_qa
    assert 'APP_VERSION = "3.0C2"' in app_version


def test_real_230_roster_has_enough_aggregate_catalog_depth_without_expansion():
    import roster_loader
    import npc_catalog_timeline

    npcs = {}
    for raw in roster_loader.get_artists():
        npc = dict(raw)
        npc["career_tier"] = roster_loader.career_tier_for(str(npc.get("tier") or ""))
        npc["career_history"] = npc_catalog_timeline.build_legacy_history(npc)
        npcs[str(npc["id"])] = npc

    existing = [
        {"npc_id": npc_id, "entity_type": "release", "entity_id": f"opening-{index}", "points": 1_000 - index}
        for index, npc_id in enumerate(list(npcs)[:88], start=1)
    ]
    fill = billbowl_catalog_bridge.fill_billbowl200_rows(
        save_artist_id="real-roster-save",
        current_week=1,
        npcs=npcs,
        existing_rows=existing,
        target_size=200,
    )

    assert len(npcs) == 230
    assert len(existing) + len(fill) == 200
    assert all(str(row["npc_id"]).startswith("npc_") for row in fill)
    assert all(row["release_id"] is None for row in fill)
