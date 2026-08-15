from __future__ import annotations

from pathlib import Path

from backend.tests.version_test_utils import assert_current_release_alignment

ROOT = Path(__file__).resolve().parents[2]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_web_negotiation_is_mounted_in_document_body() -> None:
    contract = read("frontend/app/festival-contract.tsx")
    portal = read("frontend/components/festival/FestivalNegotiationPortal.web.tsx")
    assert '<FestivalNegotiationPortal>{sheet}</FestivalNegotiationPortal>' in contract
    assert 'import { createPortal } from "react-dom"' in portal
    assert 'document.body.appendChild(node)' in portal
    assert 'position: "fixed"' in portal
    assert 'zIndex: "2147483647"' in portal
    assert 'pointerEvents: "auto"' in portal
    assert 'isolation: "isolate"' in portal


def test_native_negotiation_keeps_platform_modal_without_react_dom() -> None:
    contract = read("frontend/app/festival-contract.tsx")
    native_portal = read("frontend/components/festival/FestivalNegotiationPortal.native.tsx")
    assert '<Modal visible transparent animationType="slide"' in contract
    assert "react-dom" not in native_portal


def test_visual_qa_detects_real_pointer_interception() -> None:
    qa = read("dev_tools/local_qa/scripts/local_visual_qa.py")
    assert 'festival-negotiation-portal-host' in qa
    assert 'parent_is_body: node.parentElement === document.body' in qa
    assert 'document.elementFromPoint' in qa
    assert 'row["topmost"]' in qa
    assert 'trial=True' in qa


def test_versions_and_docs_are_current() -> None:
    assert 'APP_VERSION = "3.0F1.5.5"' in read("backend/app_version.py")
    assert 'APP_VERSION = "3.0F1.5.5"' in read("frontend/src/version.ts")
    assert_current_release_alignment(ROOT)
    assert (ROOT / "docs/sprints/3.0F1.5.4/SPRINT_3_0F1_5_4.md").exists()
