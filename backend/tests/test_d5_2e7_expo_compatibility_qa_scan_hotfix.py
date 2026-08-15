from __future__ import annotations

import json
from pathlib import Path

from backend.tests.version_test_utils import assert_current_release_alignment

ROOT = Path(__file__).resolve().parents[2]


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_release_alignment_remains_current_after_e7():
    assert_current_release_alignment(ROOT)


def test_frontend_gate_is_immutable_and_never_repairs_dependencies():
    source = read("dev_tools/local_qa/scripts/run_frontend_build_gate.js")
    assert "expo install --fix" not in source
    assert "'install', '--fix'" not in source
    assert "protectedFiles" in source
    assert "mutatedFiles" in source


def test_console_warning_scans_ignore_installed_and_generated_trees():
    source = read("backend/tests/test_sprint_3_0d1_7_2_console_warning_latency_closure.py")
    for name in ("node_modules", ".venv", "dist", ".expo", "android", "ios"):
        assert f'"{name}"' in source
    assert "frontend_source_files" in source


def test_qa_delivery_contains_post_sync_frontend_lockfiles():
    source = read("dev_tools/local_qa/scripts/local_qa_delivery_bundle.py")
    assert "FRONTEND_PACKAGE_AFTER_QA.json" in source
    assert "FRONTEND_PACKAGE_LOCK_AFTER_QA.json" in source
