from __future__ import annotations

import json
from pathlib import Path

from backend.tests.version_test_utils import assert_current_release_alignment

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_release_alignment_is_at_least_d5_2e6_build_38():
    release = assert_current_release_alignment(ROOT)
    assert tuple(int(part) for part in release["version"].split(".")) >= (3, 0, 38)
    assert release["build"] >= 38


def test_windows_qa_installs_async_plugin_and_uses_auto_mode():
    bat = read("QA_PRINCIPAL.bat")
    assert "pytest-asyncio" in bat
    assert "pytest-asyncio" in read("backend/requirements-local.txt")
    assert "pytest-asyncio" in read("backend/requirements.txt")
    assert "asyncio_mode = auto" in read("pytest.ini")


def test_static_source_scans_exclude_generated_dependencies():
    d1 = read("backend/tests/test_hotfix_3_0d5_2d_1.py")
    d2 = read("backend/tests/test_sprint_3_0d5_2d_build_dependency_typescript_eslint_closure.py")
    e = read("backend/tests/test_sprint_3_0d5_2e_full_visual_build_gate_integration.py")
    assert '"node_modules" in path.parts' in d1
    assert '"node_modules" not in path.parts' in d2
    assert 'ROOT.glob("*.bat")' in e


def test_lint_blockers_from_real_windows_qa_are_removed():
    events = read("frontend/app/events.tsx")
    wizard = read("frontend/app/release-wizard.tsx")
    api = read("frontend/src/api.ts")
    ui = read("frontend/src/ui.tsx")
    streamify = read("frontend/app/social/streamify.tsx")
    assert events.count('from "@/src/contracts"') == 1
    assert wizard.count('from "@/src/contracts"') == 1
    assert api.count('from "./contracts"') == 1
    assert 'require("react-native")' not in ui
    assert 'catch (e) {\n        if (!cancelled) setStatus("error")' not in streamify


def test_frontend_visual_stage_still_runs_after_build_gate():
    bat = read("QA_PRINCIPAL.bat")
    assert "if not \"%FRONTEND_EXIT%\"==\"0\"" in bat
    assert "Preparando Expo Web para o QA visual" in bat
    assert "expo start --web --port 3000 --clear" in bat
    assert "local_visual_qa.py" in bat
