from pathlib import Path
import json

from backend.tests.version_test_utils import assert_current_release_alignment

ROOT = Path(__file__).resolve().parents[2]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_d5_2e_1_version_alignment():
    assert_current_release_alignment(ROOT)


def test_only_one_qa_bat_exists_and_starter_is_separate():
    bats = sorted(path.relative_to(ROOT).as_posix() for path in ROOT.glob("*.bat"))
    assert bats == ["QA_PRINCIPAL.bat", "start_rising_local.bat"]


def test_single_main_qa_contains_every_gate():
    bat = read("QA_PRINCIPAL.bat")
    required = [
        "run_frontend_build_gate.js",
        "-m compileall",
        "-m pytest -q",
        "local_visual_qa.py",
        "local_backend_qa.py",
        "local_alpha_playable_qa.py",
        "local_master_qa_report.py",
        "LATEST_MASTER_QA_REPORT.md",
    ]
    for token in required:
        assert token in bat


def test_build_gate_runner_executes_clean_install_and_complete_gate():
    runner = read("dev_tools/local_qa/scripts/run_frontend_build_gate.js")
    assert "['ci']" in runner
    assert "['run', 'qa:build']" in runner
    assert "LATEST_FRONTEND_BUILD_GATE.md" in runner
    assert "process.exit(report.status === 'passed'" in runner


def test_local_starter_uses_reproducible_npm_install():
    bat = read("start_rising_local.bat")
    assert "call npm ci" in bat
    assert "npm install --legacy-peer-deps" not in bat


def test_visual_route_matrix_covers_previously_missing_core_surfaces():
    visual = read("dev_tools/local_qa/scripts/local_visual_qa.py")
    for label, route in [
        ("Studio", "/studio"),
        ("Finances", "/finances"),
        ("Releases", "/releases"),
        ("Release Wizard", "/release-wizard"),
        ("Notifications", "/notifications"),
        ("Onboarding", "/onboarding"),
        ("Lens", "/social/lens"),
        ("TokTok", "/social/toktok"),
    ]:
        assert f'(\"{label}\", \"{route}\"' in visual


def test_master_report_helper_tracks_all_stages():
    script = read("dev_tools/local_qa/scripts/local_master_qa_report.py")
    for stage in ("frontend", "offline", "visual", "backend", "alpha"):
        assert f'--{stage}-exit' in script
    assert "LATEST_MASTER_QA_REPORT.md" in script
