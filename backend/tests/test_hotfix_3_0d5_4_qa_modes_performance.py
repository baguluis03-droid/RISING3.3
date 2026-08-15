from __future__ import annotations

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_expo_doctor_archive_wrapper_never_requires_git_and_is_strict():
    wrapper = read("frontend/scripts/run-expo-doctor.js")
    assert "Git is required" not in wrapper
    assert "git', ['init'" not in wrapper
    assert "onlyArchiveGitFalsePositive" in wrapper
    assert "failedCount === 1" in wrapper
    assert "No failure was suppressed" in wrapper

    env = dict(os.environ)
    env.update({
        "RISING_EXPO_DOCTOR_MOCK_EXIT": "1",
        "RISING_EXPO_DOCTOR_MOCK_OUTPUT": "The .expo directory is not ignored by Git\n1 check failed",
    })
    allowed = subprocess.run(
        ["node", "frontend/scripts/run-expo-doctor.js"], cwd=ROOT, env=env,
        capture_output=True, text=True, check=False,
    )
    assert allowed.returncode == 0, allowed.stdout + allowed.stderr

    env["RISING_EXPO_DOCTOR_MOCK_OUTPUT"] = "The .expo directory is not ignored by Git\nAnother real dependency issue\n2 checks failed"
    rejected = subprocess.run(
        ["node", "frontend/scripts/run-expo-doctor.js"], cwd=ROOT, env=env,
        capture_output=True, text=True, check=False,
    )
    assert rejected.returncode != 0


def test_single_qa_launcher_has_quick_targeted_and_complete_modes():
    bat = read("QA_PRINCIPAL.bat")
    assert "QA RAPIDO" in bat
    assert "QA DIRECIONADO" in bat
    assert "QA COMPLETO" in bat
    assert "--quality-only" in bat
    assert "local_performance_qa.py" in bat
    assert "RISING_STAR_QA_RAPIDO.zip" in bat
    assert "RISING_STAR_QA_DIRECIONADO.zip" in bat
    assert "RISING_STAR_QA_COMPLETO.zip" in bat
    root_bats = sorted(path.name for path in ROOT.glob("*.bat"))
    assert root_bats == ["QA_PRINCIPAL.bat", "start_rising_local.bat"]


def test_partial_reports_are_honest_and_skip_unexecuted_stages():
    master = read("dev_tools/local_qa/scripts/local_master_qa_report.py")
    bundle = read("dev_tools/local_qa/scripts/local_qa_delivery_bundle.py")
    assert 'choices=("quick", "targeted", "complete")' in master
    assert "PASS (PARCIAL)" not in master  # generated dynamically, not hardcoded as a fake success
    assert "não substitui o QA COMPLETO" in master
    assert "RISING_STAR_QA_RAPIDO.zip" in bundle
    assert "RISING_STAR_QA_DIRECIONADO.zip" in bundle
    assert "value != 125" in master


def test_streamify_library_reuses_prepared_candidates_without_changing_scoring_authority():
    source = read("backend/streamify_router.py")
    assert "_prepare_playlist_source_candidates" in source
    assert '"player_playlist_candidates": player_candidates' in source
    assert '"npc_playlist_candidates": npc_candidates' in source
    assert "_playlist_editorial_score(" in source
    assert "_playlist_candidate_allowed(" in source
    assert "finalize_visible_tracks" in source
    assert "3.0D5.4-playlist-library-prepared-v3" in source


def test_frontend_gate_supports_quality_only_without_mutating_manifests():
    gate = read("dev_tools/local_qa/scripts/run_frontend_build_gate.js")
    assert "--quality-only" in gate
    assert "quality-only (no exports/prebuild)" in gate
    assert "protectedFiles" in gate
    assert "qa:quality" in gate


def test_targeted_performance_health_contract_matches_runtime_payloads():
    import importlib.util
    import sys

    scripts = ROOT / "dev_tools" / "local_qa" / "scripts"
    sys.path.insert(0, str(scripts))
    try:
        spec = importlib.util.spec_from_file_location("local_performance_qa_contract", scripts / "local_performance_qa.py")
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        assert module.runtime_live_ok({"status": "ok", "service": "rising-star-api", "version": "3.0D5.4"})
        assert module.runtime_live_ok({"ok": True})
        assert not module.runtime_live_ok({"status": "error", "service": "rising-star-api"})
        assert not module.runtime_live_ok({"status": "ok", "service": "unknown"})

        assert module.mongo_ready_ok({"status": "ready", "database": "mongodb", "version": "3.0D5.4"})
        assert module.mongo_ready_ok({"ready": True})
        assert not module.mongo_ready_ok({"status": "not_ready", "database": "mongodb"})
        assert not module.mongo_ready_ok({"status": "ready", "database": "unknown"})
    finally:
        sys.path.remove(str(scripts))


def test_targeted_master_report_uses_profile_specific_stage_names():
    master = read("dev_tools/local_qa/scripts/local_master_qa_report.py")
    assert 'backend_stage = "Targeted runtime + performance QA"' in master
    assert 'frontend_stage = "Targeted frontend build + Expo gate"' in master
    assert 'visual_stage = "Targeted Playwright visual QA"' in master


def test_targeted_performance_measures_first_view_before_creating_next_save():
    source = read("dev_tools/local_qa/scripts/local_performance_qa.py")
    home_create = source.index('create_test_artist(api, f"Home Performance QA')
    home_cold = source.index('measured_get(api, f"/world/home/{home_artist_id}")')
    library_create = source.index('create_test_artist(api, f"Library Performance QA')
    library_cold = source.index('measured_get(api, f"/world/playlist-library/{library_artist_id}")')
    assert home_create < home_cold < library_create < library_cold
    assert "first request immediately after init; may coalesce with background prewarm" in source
