from pathlib import Path
import json

from backend.tests.version_test_utils import assert_current_release_alignment

ROOT = Path(__file__).resolve().parents[2]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_windows_launcher_never_duplicates_node_in_preinstall():
    package = json.loads(read("frontend/package.json"))
    assert package["scripts"]["preinstall"] == "node ./scripts/cmd-guard.js --preinstall"
    launcher = read("start_rising_local.bat")
    assert "node node ./scripts/cmd-guard.js --preinstall" not in launcher
    assert "-replace" not in launcher
    assert "Set-Content $p" not in launcher
    assert "This launcher NEVER rewrites frontend\\package.json" in launcher
    assert 'node -e' not in launcher
    assert 'verify-launcher-package.js' in launcher
    assert '!==' not in launcher


def test_launcher_rejects_unsupported_node_and_partial_install_cache():
    launcher = read("start_rising_local.bat")
    assert "if !NODE_MAJOR! GEQ 23 goto BAD_NODE" in launcher
    assert "npm ci" in launcher
    assert ".rising-lock-sha256" in launcher
    assert "Nenhuma instalacao parcial sera considerada valida" in launcher


def test_hotfix_version_is_synchronized():
    assert_current_release_alignment(ROOT)
