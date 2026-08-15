from __future__ import annotations

import json
from pathlib import Path

from backend.tests.version_test_utils import assert_current_release_alignment

ROOT = Path(__file__).resolve().parents[2]


def test_httpx_is_pinned_for_local_and_full_backend_requirements():
    for relative in ("backend/requirements.txt", "backend/requirements-local.txt"):
        text = (ROOT / relative).read_text(encoding="utf-8")
        assert "httpx>=0.27.0,<0.29.0" in text


def test_frontend_gate_reads_versions_dynamically():
    text = (ROOT / "dev_tools/local_qa/scripts/run_frontend_build_gate.js").read_text(encoding="utf-8")
    assert "function currentVersions()" in text
    assert "logicalVersion: '3.0D5.2E.2'" not in text
    assert "applicationVersion: '3.0.34'" not in text


def test_single_qa_runner_installs_httpx_before_pytest():
    text = (ROOT / "QA_PRINCIPAL.bat").read_text(encoding="utf-8")
    install_at = text.index('httpx>=0.27.0,<0.29.0')
    pytest_at = text.index('-m pytest')
    assert install_at < pytest_at
    assert len(list(ROOT.glob("QA*.bat"))) == 1


def test_advance_week_qa_uses_slow_write_timeout_without_blind_retry():
    text = (ROOT / "dev_tools/local_qa/scripts/local_qa_common.py").read_text(encoding="utf-8")
    assert "timeout_seconds: int = 120" in text
    assert "intentionally do not retry" in text


def test_version_alignment_for_d5_2e5():
    release = assert_current_release_alignment(ROOT)
    assert tuple(int(part) for part in release["version"].split(".")) >= (3, 0, 38)
