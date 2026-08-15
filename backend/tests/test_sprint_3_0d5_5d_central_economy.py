from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import economy_service
from economy_catalog import get_economy_catalog
from system_agents.economy_agent import assess_transaction


def test_catalog_and_authority_are_versioned_and_advisory():
    catalog = get_economy_catalog()
    assert catalog["version"] == "3.0D5.5F5C-economy-catalog-v4"
    assert economy_service.ECONOMY_SYSTEM_VERSION == "3.0D5.5F5C-central-economy-v2"
    principles = catalog.get("principles") or {}
    assert principles.get("player_can_take_affordable_financial_risks") is True
    assert principles.get("economy_agent_is_advisory_not_paternalistic") is True
    assessment = assess_transaction(
        balance=100_000,
        amount=90_000,
        category="marketing_campaign",
        income=False,
    )
    assert assessment["affordable"] is True
    assert assessment["risk"] == "critical"
    assert any("continua permitida" in reason for reason in assessment["reasons"])


def test_economy_context_consumes_core_reality_snapshot():
    artist = {
        "id": "artist-economy",
        "fans": 10_000,
        "current_monthly_listeners": 100_000,
        "total_streams": 2_000_000,
        "fame": 30,
        "hype": 25,
        "reputation": 60,
        "skills": {"business": 25, "performance": 30},
    }
    state = {"week": 10, "money": 50_000}
    context = economy_service.build_economy_context(
        artist,
        state,
        domain="recording",
        action="record_song",
    )
    assert context["core_version"]
    assert context["stage"]
    assert context["listeners"] == 100_000
    assert context["balance"] == 50_000
    assert context["domain"] == "recording"


def test_migrated_domains_no_longer_mutate_money_directly():
    migrated = (
        "backend/releases_router.py",
        "backend/streamify_router.py",
        "backend/space_module.py",
        "backend/career_actions_router.py",
        "backend/game_loop_router.py",
        "backend/feat_system.py",
    )
    for relative in migrated:
        text = (ROOT / relative).read_text(encoding="utf-8")
        assert '"$inc": {"money"' not in text, relative
        assert "economy_service.apply_transaction" in text, relative


def test_festival_saga_remains_special_but_ledger_is_canonical():
    text = (ROOT / "backend/events_system.py").read_text(encoding="utf-8")
    assert "FESTIVAL_EXECUTION_SAGA_VERSION" in text
    assert "economy_service.apply_transaction" in text
    assert "game_core.add_finance" not in text  # dependency is injected; canonical helper remains external
    assert 'category="event_performance"' in text


def test_finances_separate_opening_capital_from_earned_income():
    text = (ROOT / "backend/profile_router.py").read_text(encoding="utf-8")
    for field in (
        "opening_capital",
        "external_capital",
        "earned_income",
        "operating_expense",
        "operating_profit",
        "economy_version",
    ):
        assert f'"{field}"' in text
    init = (ROOT / "backend/game_core_router.py").read_text(encoding="utf-8")
    assert '"capital_class": "opening_capital"' in init
    assert 'idempotency_key=f"opening-capital:{artist_id}"' in init


def test_runtime_qa_reads_current_listener_truth_and_warns_on_incomplete_scenarios():
    text = (ROOT / "dev_tools/local_qa/scripts/local_economy_runtime_qa.py").read_text(encoding="utf-8")
    assert "3.0D5.5F2-economy-runtime-qa-v4" in text
    assert 'artist.get("current_monthly_listeners")' in text
    assert 'api.get(f"/economy/context/{artist_id}?domain=qa&action=snapshot")' in text
    assert "if total_promo_spend > 0 and listeners_gained > 0" in text
    assert 'case_status = "FAIL" if structural_fail else ("WARN" if warnings else "PASS")' in text
    assert "Cenário incompleto" in text
    assert "campaign_direct_roi" in text
    assert "opening_capital" in text


def test_public_economy_catalog_is_consumed_by_studio_ui():
    router = (ROOT / "backend/economy_router.py").read_text(encoding="utf-8")
    api = (ROOT / "frontend/src/api.ts").read_text(encoding="utf-8")
    studio = (ROOT / "frontend/app/(tabs)/studio.tsx").read_text(encoding="utf-8")
    assert '@router.get("/catalog")' in router
    assert 'economyCatalog: () => req<EconomyCatalogResponse>("/economy/catalog"' in api
    assert "api.economyCatalog()" in studio
    assert "studioOptions" in studio and "producerOptions" in studio


def test_release_metadata_is_aligned_to_d5_5d():
    package = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))
    lock = json.loads((ROOT / "frontend/package-lock.json").read_text(encoding="utf-8"))
    expo = json.loads((ROOT / "frontend/app.json").read_text(encoding="utf-8"))["expo"]
    assert package["version"] == lock["version"] == lock["packages"][""]["version"] == "3.0.67"
    assert expo["version"] == "3.0.67"
    assert expo["ios"]["buildNumber"] == "67"
    assert expo["android"]["versionCode"] == 67
