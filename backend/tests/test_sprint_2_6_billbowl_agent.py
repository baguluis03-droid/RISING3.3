from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from system_agents import billbowl_agent
import billbowl_chart_engine

ROOT = Path(__file__).resolve().parents[2]


def test_bounded_memory_follows_support_instead_of_freezing_top_rank():
    held = billbowl_agent.bounded_chart_memory(
        chart_id="hot100",
        base_points=96,
        previous={"rank": 1, "points": 100},
        chart_size=100,
        release_age_weeks=8,
    )
    dropped = billbowl_agent.bounded_chart_memory(
        chart_id="hot100",
        base_points=55,
        previous={"rank": 1, "points": 100},
        chart_size=100,
        release_age_weeks=8,
    )
    assert held["multiplier"] > 1
    assert dropped["multiplier"] < 1
    assert "support_dropped_sharply" in dropped["reasons"]


def test_chart_wide_badges_are_unique_and_causal():
    rows = [
        {"rank": 1, "movement": "new", "delta": None, "peak_position": 1, "weeks_on_chart": 1, "career_tier": "emerging"},
        {"rank": 8, "movement": "new", "delta": None, "peak_position": 8, "weeks_on_chart": 1, "career_tier": "mid"},
        {"rank": 12, "movement": "up", "delta": 15, "peak_position": 12, "weeks_on_chart": 3, "career_tier": "emerging"},
        {"rank": 20, "movement": "up", "delta": 9, "peak_position": 20, "weeks_on_chart": 2, "career_tier": "mid"},
    ]
    billbowl_agent.assign_chart_wide_badges(rows, "hot100")
    assert sum("hot_shot_debut" in r["statuses"] for r in rows) == 1
    assert sum("biggest_gainer" in r["statuses"] for r in rows) == 1
    assert "hot_shot_debut" in rows[0]["statuses"]
    assert "biggest_gainer" in rows[2]["statuses"]


def test_rising_watch_excludes_established_and_catalog_rows():
    for row in (
        {"career_tier": "legend", "movement": "up", "delta": 12},
        {"career_tier": "AAA++", "movement": "new"},
        {"career_tier": "emerging", "chart_only": True, "movement": "up", "delta": 9},
        {"career_tier": "emerging", "monthly_listeners": 30_000_000, "movement": "up", "delta": 9},
        {"career_tier": "established", "movement": "up", "delta": 9},
    ):
        ok, _ = billbowl_agent.rising_watch_eligibility(row)
        assert ok is False

    ok, reasons = billbowl_agent.rising_watch_eligibility(
        {"career_tier": "emerging", "movement": "up", "delta": 9, "rank": 44}
    )
    assert ok is True
    assert "positive_chart_movement" in reasons

    ok, reasons = billbowl_agent.rising_watch_eligibility(
        {"career_tier": "BBB+", "movement": "watch", "weekly_streams": 1500, "rank": 140}
    )
    assert ok is True
    assert "current_discovery_signal" in reasons


def test_editorial_events_are_bounded_and_derived_from_badges():
    hot = [
        {
            "rank": 1, "previous_rank": 2, "movement": "up", "delta": 1,
            "statuses": ["number_one", "new_peak"], "title": "Signal",
            "artist_name": "Artist A", "entity_type": "release", "entity_id": "r1",
        },
        {
            "rank": 7, "previous_rank": None, "movement": "new", "delta": None,
            "statuses": ["new", "hot_shot_debut"], "title": "Debut",
            "artist_name": "Artist B", "entity_type": "release", "entity_id": "r2",
        },
    ]
    events = billbowl_agent.select_editorial_events({"hot100": hot}, limit=3)
    assert 1 <= len(events) <= 3
    assert events[0]["kind"] == "chart_number_one"
    assert any(e["kind"] == "hot_shot_debut" for e in events)
    assert all(e["billbowl_agent_version"] == billbowl_agent.BILLBOWL_AGENT_VERSION for e in events)


def test_agent_audit_detects_duplicate_entities():
    audit = billbowl_agent.audit_snapshot({
        "hot100": [
            {"entity_type": "release", "entity_id": "same", "statuses": []},
            {"entity_type": "release", "entity_id": "same", "statuses": []},
        ]
    })
    assert audit["ok"] is False
    assert audit["duplicate_entity_keys"]["hot100"]


def test_chart_engine_version_and_age_metadata_are_v3():
    assert billbowl_chart_engine.FORMULA_VERSION == "billbowl_charts_v3"
    source = (ROOT / "backend" / "billbowl_chart_engine.py").read_text(encoding="utf-8")
    assert "release_age_factor" in source
    assert "is_catalog_anchor" in source


def test_sprint_26_static_wiring_and_live_radar_contract():
    billbowl = (ROOT / "backend" / "billbowl_v1.py").read_text(encoding="utf-8")
    game_loop = (ROOT / "backend" / "game_loop_router.py").read_text(encoding="utf-8")
    space = (ROOT / "backend" / "space_module.py").read_text(encoding="utf-8")
    ui = (ROOT / "frontend" / "app" / "social" / "billbowl.tsx").read_text(encoding="utf-8")
    backend_qa = (ROOT / "dev_tools" / "local_qa" / "scripts" / "local_backend_qa.py").read_text(encoding="utf-8")
    visual_qa = (ROOT / "dev_tools" / "local_qa" / "scripts" / "local_visual_qa.py").read_text(encoding="utf-8")

    assert "billbowl_agent.bounded_chart_memory" in billbowl
    assert "billbowl_agent.select_editorial_events" in billbowl
    assert '"roster_tier": row.get("roster_tier")' in billbowl
    assert "artist_watch_pool" in billbowl
    assert "log_billbowl_world_highlights" in game_loop
    assert "async def log_billbowl_world_highlights" in space
    assert 'testID="billbowl-ticker-track"' in ui
    assert 'Platform.OS !== "web"' in ui
    assert "run_billbowl_agent_v2_qa" in backend_qa
    assert "Billbowl ON THE RADAR live marquee" in visual_qa


def test_billbowl_regressions_survive_current_version():
    version = (ROOT / "backend" / "app_version.py").read_text(encoding="utf-8")
    frontend_version = (ROOT / "frontend" / "src" / "version.ts").read_text(encoding="utf-8")
    assert 'APP_VERSION = "3.0C2"' in version
    assert 'APP_VERSION = "3.0C2"' in frontend_version
