from __future__ import annotations

import ast
import asyncio
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import game_loop_router


def _advance_impl() -> ast.AsyncFunctionDef:
    tree = ast.parse((ROOT / "backend" / "game_loop_router.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "_advance_week_impl":
            return node
    raise AssertionError("_advance_week_impl not found")


def test_reg_share_is_materialized_once_before_positive_revenue_report():
    function = _advance_impl()
    assignments = [
        node
        for node in ast.walk(function)
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "reg_share" for target in node.targets)
    ]
    assert len(assignments) == 1
    assignment_line = assignments[0].lineno

    report_load_lines = []
    for node in ast.walk(function):
        if not isinstance(node, ast.Dict):
            continue
        for key, value in zip(node.keys, node.values):
            if (
                isinstance(key, ast.Constant)
                and key.value == "market_weekly_streams"
                and isinstance(value, ast.Name)
                and value.id == "reg_share"
            ):
                report_load_lines.append(value.lineno)
    assert report_load_lines
    assert assignment_line < min(report_load_lines)


def test_runtime_fix_does_not_change_stream_or_revenue_formula_inputs():
    source = (ROOT / "backend" / "game_loop_router.py").read_text(encoding="utf-8")
    assert source.count("market_engine.distribute_player_release_streams(") == 1
    assert "streamify_world_v1.compute_streaming_revenue(rel_streams_by_market)" in source
    assert "weekly = int(stream_calc.get(\"streams\") or 0)" in source
    assert "reg_share = {reg: int(rel_streams_by_market.get(reg, 0) or 0) for reg in REGIONS}" in source


def test_advance_week_wrapper_logs_exact_stage_and_preserves_exception(monkeypatch):
    captured = []

    async def fail_after_revenue(_artist_id: str):
        game_loop_router._set_advance_week_stage("release:test-release:streaming_revenue_report")
        raise RuntimeError("synthetic regression failure")

    monkeypatch.setattr(game_loop_router, "_advance_week_impl", fail_after_revenue)
    monkeypatch.setattr(
        game_loop_router.logger,
        "exception",
        lambda *args, **kwargs: captured.append((args, kwargs)),
    )

    with pytest.raises(RuntimeError, match="synthetic regression failure"):
        asyncio.run(game_loop_router.advance_week("artist-test"))

    assert captured
    assert "streaming_revenue_report" in captured[0][0][2]
    assert game_loop_router._ADVANCE_WEEK_STAGE.get() == "not_started"


def test_backend_runner_and_delivery_bundle_capture_tracebacks():
    runner = (ROOT / "dev_tools" / "local_qa" / "scripts" / "run_backend_with_log.py").read_text(encoding="utf-8")
    launcher = (ROOT / "QA_PRINCIPAL.bat").read_text(encoding="utf-8")
    bundle = (ROOT / "dev_tools" / "local_qa" / "scripts" / "local_qa_delivery_bundle.py").read_text(encoding="utf-8")
    assert "LATEST_BACKEND_RUNTIME.log" in runner
    assert "run_backend_with_log.py" in launcher
    assert "LATEST_BACKEND_RUNTIME.log" in bundle


def test_release_metadata_keeps_d5_5e_lineage_marker():
    backend_version = (ROOT / "backend" / "app_version.py").read_text(encoding="utf-8")
    frontend_version = (ROOT / "frontend" / "src" / "version.ts").read_text(encoding="utf-8")
    assert 'Previous runtime closure: APP_VERSION = "3.0D5.5E"' in backend_version
    assert 'Previous runtime closure: APP_VERSION = "3.0D5.5E"' in frontend_version
