from __future__ import annotations

import json
import time
from pathlib import Path

from backend.performance_runtime import StageTimer

ROOT = Path(__file__).resolve().parents[2]


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def load(relative: str):
    return json.loads(read(relative))


def test_release_metadata_advances_to_f3_build_53() -> None:
    backend_version = read("backend/app_version.py")
    frontend_version = read("frontend/src/version.ts")
    package = load("frontend/package.json")
    lock = load("frontend/package-lock.json")
    expo = load("frontend/app.json")["expo"]
    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in backend_version
    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in frontend_version
    assert package["version"] == lock["version"] == lock["packages"][""]["version"] == "3.0.67"
    assert expo["version"] == "3.0.67"
    assert expo["ios"]["buildNumber"] == "67"
    assert expo["android"]["versionCode"] == 67


def test_weekly_runtime_exposes_truthful_progress_and_performance() -> None:
    source = read("backend/game_loop_router.py")
    assert '@router.get("/game/advance-week-progress/{artist_id}")' in source
    assert "_ADVANCE_WEEK_PROGRESS" in source
    assert "StageTimer()" in source
    assert 'timer.mark("billbowl_snapshot")' in source
    assert '"runtime_performance": performance' in source
    assert '"performance": performance' in source
    assert 'slow_threshold_ms=20_000' in source
    assert 'status="completed", progress=100' in source
    assert 'status="failed", progress=100' in source


def test_billbowl_removes_sequential_history_round_trips() -> None:
    source = read("backend/billbowl_v1.py")
    assert "await asyncio.gather(" in source
    assert "UpdateOne(filt, upd, upsert=True)" in source
    assert "billbowl_chart_history.bulk_write(history_ops, ordered=False)" in source
    assert "history_write_mode=\"bulk_write\"" in source
    assert "source_reads_parallel=True" in source
    assert "for filt, upd in all_history_updates:\n        await db.billbowl_chart_history.update_one" not in source
    assert '"id": {"$in": list(related_npc_ids)}' in source


def test_loading_screen_uses_real_progress_and_elapsed_time() -> None:
    api = read("frontend/src/api.ts")
    home = read("frontend/app/(tabs)/home.tsx")
    loading = read("frontend/components/home/AdvanceLoadingModal.tsx")
    assert "advanceWeekProgress" in api
    assert "/game/advance-week-progress/" in api
    assert "AdvanceLoadingModal" in home
    assert "PROGRESSO DO SERVIDOR" in loading
    assert "advance-week-real-progress" in loading
    assert "advance-week-elapsed" in loading
    assert "A semana só abre quando os sistemas essenciais terminarem." in loading
    assert "Conectando ao progresso real do servidor" in loading
    assert "ADVANCE_STEPS" not in home + loading
    # Summary becomes visible after the authoritative POST and Home refreshes behind it.
    assert home.index("setShowSummary(true)") < home.index("void load();", home.index("const advance = async"))


def test_economy_launcher_includes_current_regressions() -> None:
    launcher = read("dev_tools/local_qa/scripts/run_economy_qa.py")
    for filename in (
        "test_sprint_3_0d5_5e_advance_week_runtime_closure.py",
        "test_sprint_3_0d5_5f1_audience_timing_progression.py",
        "test_sprint_3_0d5_5f1_1_catalog_tail_closure.py",
        "test_sprint_3_0d5_5f2_weekly_runtime_loading.py",
        "test_sprint_3_0d5_5f3_project_track_truth.py",
    ):
        assert filename in launcher


def test_economy_robot_reserves_campaign_and_understands_pending_promotion() -> None:
    runtime = read("dev_tools/local_qa/scripts/local_economy_runtime_qa.py")
    assert "CAMPAIGN_RESERVE_FALLBACK" in runtime
    assert "_campaign_reserve_required" in runtime
    assert 'actions["campaign_reserve_skips"]' in runtime
    assert 'final.get("stage_transition_reason") == "promotion_consistency_pending"' in runtime
    assert 'advance_server_durations_ms' in runtime
    launcher = read("dev_tools/local_qa/scripts/run_economy_qa.py")
    assert '"--mode",\n            "--mode"' not in launcher
    assert 'slowest_server_stages_ms' in runtime


def test_stage_timer_reports_real_wall_clock_intervals() -> None:
    timer = StageTimer()
    time.sleep(0.002)
    first = timer.mark("first")
    time.sleep(0.002)
    second = timer.mark("second")
    payload = timer.payload(version="f2-test")
    assert first >= 1.0
    assert second >= 1.0
    assert payload["server_elapsed_ms"] >= first + second - 1.0
    assert payload["stages_ms"]["first"] == first
    assert payload["version"] == "f2-test"
