from __future__ import annotations

import json
from pathlib import Path

import events_system
import festival_contract_runtime as contracts
import festival_identity
import festival_legacy_runtime as legacy
import festival_performance_runtime as performance
import festival_truth_contract as truth

ROOT = Path(__file__).resolve().parents[2]


def _artist() -> dict:
    return {
        "id": "artist-player",
        "skills": {"performance": 88, "vocals": 84, "charisma": 90},
        "current_energy": 100,
        "current_monthly_listeners": 100_000_000,
        "fans": 20_000_000,
        "weekly_streams": 30_000_000,
        "hype": 96,
        "reputation": 95,
        "home_market": "USA",
        "regional_popularity": {"USA": 100},
    }


def _event(billing: str, guarantee: int = 7_000_000) -> dict:
    return {
        "id": f"festival-test-{billing.lower().replace(' ', '-')}",
        "artist_id": "artist-player",
        "festival_brand_id": "coachella",
        "festival": {"brand_id": "coachella"},
        "billing": billing,
        "tier": 5,
        "capacity": 125_000,
        "guarantee": guarantee,
        "energy_cost": 35,
        "market": "USA",
        "schedule": {
            "stages": [{"id": "main-stage", "name": "COACHELLA STAGE"}],
            "entries": [{
                "artist_id": "artist-player",
                "artist_type": "player",
                "is_player": True,
                "stage_id": "main-stage",
                "stage_name": "COACHELLA STAGE",
                "start_minutes": 22 * 60,
                "start_time": "22:00",
                "duration_minutes": 90,
            }],
        },
    }


def _preparation() -> dict:
    return {
        "score": 90,
        "repertoire": {"strength": 88, "songs": [{"id": "song-1"}]},
    }


def test_every_billing_tier_pays_the_exact_signed_guarantee() -> None:
    signed = 7_000_000
    for billing in ("Opening Slot", "Rising Stage", "Main Stage", "Headliner"):
        outcome = performance.calculate_festival_performance(
            _artist(), _event(billing, signed), week=15, preparation=_preparation(),
        )
        assert outcome["guarantee"] == signed
        assert outcome["contract_guarantee"] == signed
        assert outcome["guarantee_paid"] == signed
        assert outcome["contract_guarantee_paid_in_full"] is True
        assert outcome["total_payout"] == signed + outcome["merch_bonus"]


def test_accepted_negotiated_terms_override_stale_event_guarantee() -> None:
    event = _event("Headliner", 4_000_000)
    event["accepted_contract_terms"] = {"guarantee": 8_250_000}
    outcome = performance.calculate_festival_performance(
        _artist(), event, week=15, preparation=_preparation(),
    )
    assert outcome["contract_guarantee"] == 8_250_000
    assert outcome["guarantee_paid"] == 8_250_000
    assert outcome["total_payout"] == 8_250_000 + outcome["merch_bonus"]


def test_exceptional_global_superstar_can_debut_as_headliner() -> None:
    result = legacy.billing_progression(
        relationship={"performance_history_count": 0, "score": 0, "no_shows": 0},
        base_billing="Headliner",
        eligibility_score=100,
        event_tier=5,
    )
    assert result["recommended_slot"] == "headliner"
    assert result["recommended_rank"] == 3
    assert result["signals"]["exceptional_debut_headliner"] is True


def test_existing_history_can_still_downgrade_headliner_when_earned() -> None:
    result = legacy.billing_progression(
        relationship={
            "performance_history_count": 2,
            "average_performance_score": 45,
            "score": 10,
            "last_billing_rank": 3,
            "poor_performances": 2,
            "no_shows": 0,
        },
        base_billing="Headliner",
        eligibility_score=90,
        event_tier=5,
    )
    assert result["recommended_rank"] < 3
    assert result["recommended_slot"] != "headliner"


def test_every_official_brand_has_one_coherent_audience_contract() -> None:
    data = json.loads((ROOT / "backend/data/festival_brands_v1.json").read_text(encoding="utf-8"))
    assert data["version"].startswith("3.0D5.1")
    for brand in data["brands"]:
        audience = truth.audience_contract(brand)
        assert audience["daily_capacity"] > 0
        assert audience["projected_attendance"] <= audience["edition_capacity"]
        assert audience["media_reach"] >= audience["projected_attendance"]
        assert audience["labels"]["projected_attendance"] == "PÚBLICO PROJETADO"
        assert audience["labels"]["media_reach"] == "ALCANCE DE MÍDIA"
        assert audience["frontend_may_derive_schedule"] is False
        for stage in brand.get("stages") or []:
            assert str(stage.get("id") or "") == str(stage.get("id") or "").strip()
        history = brand.get("institutional_history") or {}
        assert history.get("total_attendance") not in {"DADO INSTITUCIONAL", "GLOBAL", ""}
        assert history.get("countries") not in {"DADO INSTITUCIONAL", "GLOBAL", ""}


def test_coachella_canonical_audience_values_are_explicit() -> None:
    data = json.loads((ROOT / "backend/data/festival_brands_v1.json").read_text(encoding="utf-8"))
    brand = next(row for row in data["brands"] if row["id"] == "coachella")
    audience = truth.audience_contract(brand)
    assert audience["daily_capacity"] == 125_000
    assert audience["total_event_days"] == 6
    assert audience["edition_capacity"] == 750_000
    assert audience["projected_attendance"] == 650_000
    assert audience["media_reach"] == 2_000_000


def test_frontend_never_invents_schedule_or_reward_numbers() -> None:
    screen = (ROOT / "frontend/app/festival-detail.tsx").read_text(encoding="utf-8")
    event_list = (ROOT / "frontend/app/events.tsx").read_text(encoding="utf-8")
    assert "scheduleFor(" not in screen
    assert "fallbackTiers" not in screen
    assert "fallbackPayout" not in screen
    assert "PROGRAMAÇÃO PENDENTE" in screen
    assert "PALCO A CONFIRMAR" in screen
    assert "PROJEÇÃO INDISPONÍVEL" in screen
    assert "Nenhum valor é estimado pela interface" in screen
    assert "event.capacity || 0" not in event_list
    assert "PÚBLICO INDISPONÍVEL" in event_list
    for label in ("PÚBLICO PROJETADO", "CAPACIDADE DIÁRIA", "CAPACIDADE DA EDIÇÃO", "ALCANCE DE MÍDIA"):
        assert label in screen





def test_brand_truth_migration_is_additive_and_idempotent() -> None:
    canonical = festival_identity.brand_by_id("coachella")
    legacy_brand = {"id": "coachella", "name": "Coachella", "capacity": 125_000}
    first = festival_identity.festival_brand_truth_migration(legacy_brand, canonical)
    assert first["brand"]["audience_truth"]["projected_attendance"] == 650_000
    assert first["audience_truth_migrated"] is True
    assert first["audience_truth_version"] == truth.FESTIVAL_AUDIENCE_TRUTH_VERSION
    assert festival_identity.festival_brand_truth_migration(first["brand"], canonical) == {}


def test_legacy_edition_read_model_is_upgraded_additively_without_rewriting_result() -> None:
    edition = {
        "id": "festival-edition:coachella:2026",
        "year": 2026,
        "event_week": 15,
        "status": "archived",
        "brand": {"id": "coachella", "name": "Coachella", "capacity": 125_000},
        "lineup": {},
        "schedule": {},
        "edition_result": {"total_attendance": 600_000, "immutable_history": True},
    }
    event = festival_identity.edition_to_event(edition, "player", current_week=1)
    assert event["audience_truth"]["realized_attendance"] == 600_000
    assert event["audience_truth"]["projected_attendance"] == 650_000
    assert event["edition_capacity"] == 750_000
    assert edition["edition_result"] == {"total_attendance": 600_000, "immutable_history": True}


def test_canonical_audience_contract_does_not_leak_into_non_festival_events() -> None:
    public = events_system._public_event({
        "id": "concert-1",
        "event_type": "concert",
        "name": "Local venue show",
        "tier": 2,
        "capacity": 1_000,
        "event_week": 8,
    }, {"week": 1, "money": 1_000_000, "energy": 100})
    assert "audience_truth" not in public
    assert public["discovery"]["audience_reference"] == 2_000
    assert public["discovery"]["audience_label"] == "PÚBLICO"


def test_coachella_headliner_offer_respects_seven_million_floor() -> None:
    event = {
        "name": "Coachella",
        "festival_brand_id": "coachella",
        "festival": {"brand_id": "coachella"},
        "billing": "Headliner",
        "tier": 5,
        "guarantee": 500_000,
    }
    assert contracts.intelligent_offer_guarantee(event, _artist()) >= 7_000_000


def test_version_documentation_and_qa_markers() -> None:
    backend_version = (ROOT / "backend/app_version.py").read_text(encoding="utf-8")
    frontend_version = (ROOT / "frontend/src/version.ts").read_text(encoding="utf-8")
    history = (ROOT / "docs/VERSION_HISTORY.md").read_text(encoding="utf-8")
    assert 'APP_VERSION = "3.0D5.1"' in backend_version
    assert 'APP_VERSION = "3.0D5.1"' in frontend_version
    assert history.startswith("# Rising Star: Music Mogul — Version History")
    assert "3.0D5.1 — Festival Truth & Economy Audit Closure" in history
    assert (ROOT / "docs/sprints/3.0D5.1/SPRINT_3_0D5_1.md").exists()
    assert (ROOT / "docs/qa/QA_3_0D5_1_CLOSURE.py").exists()
