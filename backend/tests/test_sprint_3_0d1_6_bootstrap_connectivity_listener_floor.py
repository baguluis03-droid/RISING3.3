from __future__ import annotations

import json
from pathlib import Path

from system_agents import listener_agent


ROOT = Path(__file__).resolve().parents[2]


def test_listener_floor_uses_the_same_persisted_integer_components() -> None:
    """Regression for npc_051's exact .5 quiet-week rounding boundary."""
    baseline = 26_413_183
    npc = {
        "id": "npc_051",
        "base_tier": "big",
        "base_tier_locked": True,
        "artist_reality_contract_version": "3.0D1.3-canonical-artist-reality-v1",
        "immutable_real_listener_base": baseline,
        "earned_loyal_listeners": 7_500,
        "loyal_monthly_listeners": baseline + 7_500,
        "current_monthly_listeners": baseline + 7_500,
        "temporary_release_audience": 0,
        "listener_momentum": 0,
    }

    out = listener_agent.evaluate_listener_dynamics(
        npc,
        weekly_streams=0,
        has_release_this_week=False,
        hype=57,
        week=14,
    )

    expected_floor = baseline + out["earned_loyal_listeners"]
    assert out["protected_listener_floor"] == expected_floor
    assert out["loyal_monthly_listeners"] == expected_floor
    assert out["current_monthly_listeners"] >= expected_floor


def test_bootstrap_client_has_timeout_fallback_and_no_blind_start() -> None:
    api_source = (ROOT / "frontend/src/api.ts").read_text(encoding="utf-8")
    screen_source = (ROOT / "frontend/app/bootstrap.tsx").read_text(encoding="utf-8")

    assert "BOOTSTRAP_REQUEST_TIMEOUT_MS" in api_source
    assert "developmentHostFallback: true" in api_source
    assert "expoDevelopmentBase" in api_source
    assert "webDevelopmentBase" in api_source
    assert "if (next && !next.ready" in screen_source
    assert 'testID="world-bootstrap-retry"' in screen_source
    assert "Não foi possível conectar ao jogo" in screen_source


def test_visual_readiness_requires_the_real_saves_route() -> None:
    source = (
        ROOT / "dev_tools/local_qa/scripts/local_web_ready.py"
    ).read_text(encoding="utf-8")
    assert 'save-slot-1' in source
    assert 'bootstrap gate still visible' in source


def test_version_surfaces_keep_3_0d1_6_history_and_preserve_festival_contract() -> None:
    backend_version = (ROOT / "backend/app_version.py").read_text(encoding="utf-8")
    frontend_version = (ROOT / "frontend/src/version.ts").read_text(encoding="utf-8")
    app_json = json.loads((ROOT / "frontend/app.json").read_text(encoding="utf-8"))
    package = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))

    assert 'APP_VERSION = "3.0D1.6"' in backend_version
    assert 'APP_VERSION = "3.0D1.6"' in frontend_version
    assert "Bootstrap Connectivity & Listener Floor QA Closure" in backend_version
    assert tuple(map(int, app_json["expo"]["version"].split("."))) >= (3, 0, 16)
    assert tuple(map(int, package["version"].split("."))) >= (3, 0, 16)
    assert 'FESTIVAL_TRUTH_CONTRACT_VERSION = "3.0D1-festival-truth-contract-v1"' in backend_version
