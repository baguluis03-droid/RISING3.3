from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = ROOT / "dev_tools" / "local_qa" / "scripts"
SCRIPT = SCRIPT_DIR / "local_economy_runtime_qa.py"
sys.path.insert(0, str(SCRIPT_DIR))


def _load_module():
    spec = importlib.util.spec_from_file_location("economy_runtime_qa", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_runtime_qa_defines_all_official_scenarios_and_horizons():
    qa = _load_module()
    catalog = json.loads((ROOT / "backend" / "data" / "economy_catalog_v1.json").read_text(encoding="utf-8"))
    assert set(qa.SCENARIOS) == set(catalog["qa_scenarios"])
    assert {h for _, h in qa.MODE_MATRIX["deep"]} == set(catalog["qa_horizons_weeks"])
    assert len(qa.MODE_MATRIX["deep"]) == len(catalog["qa_scenarios"]) * len(catalog["qa_horizons_weeks"])


def test_quick_and_standard_modes_are_real_runtime_not_inventory_aliases():
    qa = _load_module()
    assert qa.MODE_MATRIX["quick"] == [
        ("independent_conservative", 26),
        ("independent_balanced", 26),
        ("marketing_aggressive", 26),
    ]
    assert len(qa.MODE_MATRIX["standard"]) == 12
    assert all(h in {26, 52} for _, h in qa.MODE_MATRIX["standard"])


def test_deep_mode_is_resumable_and_writes_checkpoint():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "ECONOMY_RUNTIME_CHECKPOINT.json" in text
    assert "_load_checkpoint" in text
    assert "_save_checkpoint" in text
    assert "Reaproveitando checkpoint" in text


def test_runtime_qa_executes_real_gameplay_surfaces():
    text = SCRIPT.read_text(encoding="utf-8")
    for endpoint in (
        "/game/advance-week/",
        "/work/start",
        "/releases/{artist_id}",
        "/campaign",
        "/world/promote",
        "/space/",
        "/events/",
        "/finances/",
        "/health/ready",
    ):
        assert endpoint in text
    assert "create_song_release" in text
    assert "ledger_delta" in text
    assert "cost_per_new_listener" in text
    assert "overall_operating_roi" in text
    assert "campaign_direct_roi" in text


def test_only_declared_synthetic_scenarios_receive_seed_capital():
    qa = _load_module()
    assert qa.SCENARIOS["established_artist"].synthetic_projection is True
    assert qa.SCENARIOS["label_financed_future"].synthetic_projection is True
    assert qa.SCENARIOS["independent_conservative"].synthetic_projection is False
    assert qa.SCENARIOS["festival_career"].seed_preset == "festival_ready"
    assert qa.SCENARIOS["festival_career"].synthetic_projection is True


def test_windows_menu_exposes_economy_runtime_depths():
    bat = (ROOT / "QA_PRINCIPAL.bat").read_text(encoding="utf-8", errors="ignore")
    assert "QA DIRECIONADO - ECONOMIA REAL" in bat
    assert "3 carreiras ativas x 26 semanas" in bat
    assert "6 estrategias x 26 e 52 semanas" in bat
    assert "9 estrategias x 26/52/156/260" in bat
    assert "--mode !ECONOMY_MODE!" in bat
    assert "call :ENSURE_BACKEND" in bat
    assert 'if /I "!ECONOMY_MODE!"=="quick" set "ECONOMY_RESET_ARG=--reset-progress"' in bat


def test_economy_delivery_includes_runtime_foundation_log_and_checkpoint():
    bundle = (ROOT / "dev_tools" / "local_qa" / "scripts" / "local_qa_delivery_bundle.py").read_text(encoding="utf-8")
    for name in (
        "LATEST_ECONOMY_QA_REPORT.md",
        "LATEST_ECONOMY_QA_REPORT.json",
        "LATEST_ECONOMY_FOUNDATION_QA_REPORT.md",
        "LATEST_ECONOMY_QA_CONSOLE.log",
        "ECONOMY_RUNTIME_CHECKPOINT.json",
    ):
        assert name in bundle
