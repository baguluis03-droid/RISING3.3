from pathlib import Path
import json

from backend.tests.version_test_utils import assert_current_release_alignment

ROOT = Path(__file__).resolve().parents[2]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding='utf-8')


def test_launcher_uses_standalone_node_validator_instead_of_inline_eval():
    launcher = read('start_rising_local.bat')
    assert 'verify-launcher-package.js' in launcher
    assert 'node -e' not in launcher
    assert '!==' not in launcher
    assert 'EnableDelayedExpansion' in launcher


def test_launcher_validator_accepts_only_the_canonical_preinstall():
    validator = read('frontend/scripts/verify-launcher-package.js')
    package = json.loads(read('frontend/package.json'))
    assert package['scripts']['preinstall'] == 'node ./scripts/cmd-guard.js --preinstall'
    assert "actualPreinstall === expectedPreinstall" in validator
    assert "Package launcher integrity: PASS" in validator


def test_cmd_quoting_hotfix_version_is_synchronized():
    assert_current_release_alignment(ROOT)
