from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from backend.tests.version_test_utils import assert_current_release_alignment

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def load(relative: str):
    return json.loads(read(relative))


def test_current_release_alignment_preserves_recovery_lineage_or_final_checkpoint():
    release = assert_current_release_alignment(ROOT)
    assert release["logical_version"].startswith("3.0D5.2") or release["logical_version"] in {"3.0D5.4", "3.0D5.5A", "3.0D5.5B", "3.0D5.5C", "3.0D5.5D", "3.0D5.5E", "3.0D5.5F1", "3.0D5.5F1.1", "3.0D5.5F2", "3.0D5.5F3", "3.0D5.5F4", "3.0D5.5F5C", "3.0D5.5F6D2", "3.0D5.5F6D3.2"}
    assert "Windows Expo Environment Recovery" in read("docs/QA_3_0D5_2E_10_WINDOWS_EXPO_ENVIRONMENT_RECOVERY.md")


def test_dependency_tree_is_pinned_and_excluded_from_auto_repair():
    package = load("frontend/package.json")
    expected = {
        "expo": "54.0.35",
        "expo-router": "6.0.24",
        "@react-navigation/bottom-tabs": "7.4.1",
        "@react-navigation/native": "7.1.14",
        "@react-navigation/native-stack": "7.3.20",
    }
    for name, version in expected.items():
        assert package["dependencies"][name] == version
    excluded = set(package["expo"]["install"]["exclude"])
    assert {"expo", "@react-navigation/bottom-tabs", "@react-navigation/native", "@react-navigation/native-stack"} <= excluded


def test_qa_never_runs_expo_dependency_fix_and_is_manifest_immutable():
    gate = read("dev_tools/local_qa/scripts/run_frontend_build_gate.js")
    qa = read("QA_PRINCIPAL.bat")
    assert "expo install --fix" not in gate
    assert "'--fix'" not in gate
    assert "protectedFiles" in gate
    assert "sha256" in gate
    assert "QA visual sera tentado" in qa


def test_postinstall_applies_windows_metro_patch_before_navigation_patch():
    package = load("frontend/package.json")
    assert package["scripts"]["postinstall"] == (
        "node ./scripts/patch-metro-windows-config.js && "
        "node ./scripts/patch-react-navigation-web.js"
    )


def test_metro_patch_is_idempotent_on_a_fixture(tmp_path: Path):
    fixture = tmp_path / "loadConfig.js"
    fixture.write_text(
        "var path = require('path');\n"
        "async function loadConfigFile(absolutePath) {\n"
        "  const configModule = await import(absolutePath);\n"
        "  return configModule.default;\n"
        "}\n",
        encoding="utf-8",
    )
    script = FRONTEND / "scripts" / "patch-metro-windows-config.js"
    first = subprocess.run(["node", str(script), "--target", str(fixture)], capture_output=True, text=True)
    assert first.returncode == 0, first.stderr
    second = subprocess.run(["node", str(script), "--target", str(fixture), "--check"], capture_output=True, text=True)
    assert second.returncode == 0, second.stderr
    text = fixture.read_text(encoding="utf-8")
    assert "pathToFileURL(absolutePath).href" in text
    assert "await import(configImportPath)" in text
    assert "await import(absolutePath)" not in text


def test_launcher_sanitizes_expo_boolean_environment_and_checks_metro_patch():
    launcher = read("start_rising_local.bat")
    assert 'set "CI="' in launcher
    assert 'set "EXPO_NO_INTERACTIVE="' in launcher
    assert "set CI= ^&^&" not in launcher
    assert "npm.cmd exec -- expo start --lan --clear" in launcher
    assert "patch-metro-windows-config.js --check" in launcher
    assert "expo install --fix" not in launcher
    assert "node node" not in launcher


def test_qa_sanitizes_interactive_expo_environment_without_auto_fix():
    qa = read("QA_PRINCIPAL.bat")
    assert 'set "CI="' in qa
    assert 'set "EXPO_NO_INTERACTIVE="' in qa
    assert "expo install --fix" not in qa
    assert "expo start --web --port 3000 --clear --localhost" in qa


def test_build_gate_normalizes_ci_even_when_the_parent_environment_is_malformed():
    gate = read("dev_tools/local_qa/scripts/run_frontend_build_gate.js")
    assert "CI: '1'" in gate
    assert "process.env.CI || '1'" not in gate
    assert "delete childEnv.EXPO_NO_INTERACTIVE" in gate
