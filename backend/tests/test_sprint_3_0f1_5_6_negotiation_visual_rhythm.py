from __future__ import annotations

import json
from pathlib import Path

from backend.tests.version_test_utils import assert_current_release_alignment

ROOT = Path(__file__).resolve().parents[2]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_rights_cards_use_dedicated_vertical_stack() -> None:
    contract = read("frontend/app/festival-contract.tsx")
    assert "style={[s.advancedContentStack" in contract
    assert 'advancedContentStack: { width: "100%", gap: 20 }' in contract
    assert 'exclusivityStack: { flexDirection: "column", gap: 18' in contract


def test_page_and_card_spacing_is_visibly_premium() -> None:
    contract = read("frontend/app/festival-contract.tsx")
    assert 'stepPage: { paddingHorizontal: 16, paddingTop: 20, paddingBottom: 36, gap: 20 }' in contract
    assert 'stepIntro: { color: "#AAA69E", fontSize: 12, lineHeight: 18, marginBottom: 8 }' in contract
    assert "paddingHorizontal: 18" in contract
    assert "paddingVertical: 18" in contract
    assert 'guidedFieldControl: { marginTop: 16, gap: 14' in contract
    assert 'guidedFieldExplanation: { color: "#B8B2A7", fontSize: 10.5, lineHeight: 16, marginTop: 8 }' in contract


def test_risk_and_internal_sections_have_real_breathing_room() -> None:
    contract = read("frontend/app/festival-contract.tsx")
    assert 'riskBanner:{marginHorizontal:16,marginTop:14,marginBottom:12' in contract
    assert 'dualRiskRow:{flexDirection:"row",gap:12' in contract
    assert 'impactLine:{marginTop:12,paddingHorizontal:12,paddingVertical:12' in contract


def test_visual_qa_enforces_visible_separation_not_just_non_overlap() -> None:
    visual = read("dev_tools/local_qa/scripts/local_visual_qa.py")
    assert 'all(gap >= 18' in visual
    assert 'risk_to_first_gap") >= 24' in visual
    assert "at least 18px separation" in visual


def test_versions_are_current() -> None:
    assert 'APP_VERSION = "3.0F1.5.6"' in read("backend/app_version.py")
    assert 'APP_VERSION = "3.0F1.5.6"' in read("frontend/src/version.ts")
    package = json.loads(read("frontend/package.json"))
    app = json.loads(read("frontend/app.json"))
    lock = json.loads(read("frontend/package-lock.json"))
    assert_current_release_alignment(ROOT)
    assert (ROOT / "docs/sprints/3.0F1.5.6/SPRINT_3_0F1_5_6.md").exists()
