import festival_contract_runtime as contracts


def _event(**extra):
    row = {
        "id": "evt-coachella-2027",
        "name": "Coachella",
        "status": "invited",
        "tier": 5,
        "guarantee": 220000,
        "billing": "Headliner",
        "event_week": 15,
        "application_deadline_week": 6,
        "festival": {"brand_id": "coachella", "edition_year": 2027},
        "festival_brand_id": "coachella",
        "participation_contract_version": contracts.FESTIVAL_CONTRACT_VERSION,
        "contract_status": "pending_review",
        "contract_type": "negotiable",
    }
    row.update(extra)
    return row


def test_headliner_fee_is_premium_and_brand_specific():
    fee = contracts.intelligent_offer_guarantee(_event(), {"legacy_score_seed": 95, "current_heat": 90})
    assert fee >= 7_000_000


def test_non_headliner_does_not_receive_headliner_floor():
    fee = contracts.intelligent_offer_guarantee(_event(billing="Opening Slot"), {"legacy_score_seed": 10, "current_heat": 20})
    assert 120_000 <= fee < 1_000_000


def test_contract_read_model_has_three_rounds_and_document_metadata():
    event = _event(negotiation_round=1)
    view = contracts.build_contract_view(event, current_week=3)
    assert view["can_negotiate"] is True
    assert view["negotiation"]["max_rounds"] == 3
    assert view["negotiation"]["rounds_remaining"] == 2
    assert view["document"]["title"] == "CONTRATO DE PARTICIPAÇÃO ARTÍSTICA"
    assert view["document"]["archive_after_event"] is True


def test_third_round_is_last_available_round():
    assert contracts.build_contract_view(_event(negotiation_round=2), current_week=3)["can_negotiate"] is True
    assert contracts.build_contract_view(_event(negotiation_round=3), current_week=3)["can_negotiate"] is False


def test_frontend_contract_design_and_version_are_present():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    detail = (root / "frontend/app/festival-detail.tsx").read_text(encoding="utf-8")
    contract_screen = (root / "frontend/app/festival-contract.tsx").read_text(encoding="utf-8")
    version = (root / "frontend/src/version.ts").read_text(encoding="utf-8")
    assert "festival-contract-open-full" in detail
    assert "CONTRATO DE" in contract_screen and "PARTICIPAÇÃO ARTÍSTICA" in contract_screen
    assert "NEGOCIAR TERMOS" in contract_screen
    assert "{roundsRemaining} rodadas restantes" in contract_screen
    assert 'APP_VERSION = "3.0E1"' in version
