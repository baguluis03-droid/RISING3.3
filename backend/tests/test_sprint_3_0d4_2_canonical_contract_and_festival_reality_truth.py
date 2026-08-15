from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[2]


def test_messages_event_offer_uses_single_canonical_contract_route():
    proposal = (ROOT / "frontend/components/social/messages/ProposalDetail.tsx").read_text(encoding="utf-8")
    app = (ROOT / "frontend/components/social/messages/MessagesApp.tsx").read_text(encoding="utf-8")
    assert 'open_event_contract' in proposal
    assert 'Revisar oferta' in proposal
    assert '!eventContract && !terminal' in proposal
    assert 'pathname: "/festival-detail"' in app
    assert 'openContract: "1"' in app


def test_festival_overview_has_no_global_hardcoded_metrics():
    screen = (ROOT / "frontend/app/festival-detail.tsx").read_text(encoding="utf-8")
    assert 'value="100+"' not in screen
    assert 'Math.max(6' not in screen
    assert 'event?.audience_truth' in screen
    assert 'PÚBLICO PROJETADO' in screen
    assert 'ALCANCE DE MÍDIA' in screen


def test_every_official_brand_has_truth_metrics_matching_stage_catalog():
    data = json.loads((ROOT / "backend/data/festival_brands_v1.json").read_text(encoding="utf-8"))
    assert data["brands"]
    for brand in data["brands"]:
        metrics = brand.get("overview_metrics") or {}
        assert metrics.get("edition_reach")
        assert metrics.get("international_reach")
        assert int(metrics.get("stage_count")) == len(brand.get("stages") or [])
        assert metrics.get("truth_model") == "3.0D5.1-canonical-festival-audience-truth-v1"


def test_d4_2_version_and_documentation():
    assert 'APP_VERSION = "3.0D4.2"' in (ROOT / "backend/app_version.py").read_text(encoding="utf-8")
    assert 'APP_VERSION = "3.0D4.2"' in (ROOT / "frontend/src/version.ts").read_text(encoding="utf-8")
    assert (ROOT / "docs/SPRINT_3_0D4_2_CANONICAL_FESTIVAL_CONTRACTS_AND_REALITY_TRUTH.md").exists()
