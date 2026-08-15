import festival_contract_intelligence as agent
import festival_contract_runtime as runtime


def sample_event():
    return {
        "id": "fest-1", "name": "Coachella", "status": "invited", "tier": 5,
        "event_week": 20, "guarantee": 1_000_000, "billing": "Headliner",
        "production_cost": 100_000, "production_support": True, "travel_support": True,
        "festival_brand_id": "coachella", "offer_expires_week": 17,
        "participation_contract_version": runtime.FESTIVAL_CONTRACT_VERSION,
    }


def test_rich_terms_are_normalized_and_preserved():
    terms = agent.normalize_terms(sample_event(), {
        "image_rights_scope": "perpetual", "replay_days": 365,
        "regional_exclusivity_weeks_before": 8, "regional_exclusivity_weeks_after": 8,
        "mandatory_interviews": 3, "rehearsal_sessions": 4,
    })
    assert terms["image_rights_scope"] == "perpetual"
    assert terms["replay_days"] == 365
    assert terms["rehearsal_sessions"] == 4


def test_bad_terms_create_real_risk_and_obligations():
    event = sample_event()
    terms = agent.normalize_terms(event, {
        "image_rights_scope": "perpetual", "paid_advertising_use": True,
        "regional_exclusivity_weeks_before": 8, "regional_exclusivity_weeks_after": 8,
        "soundcheck_required": False, "rehearsal_sessions": 0, "duration_minutes": 90,
    })
    analysis = agent.analyze(event, {}, terms)
    assert analysis["risk_score"] >= 50
    assert analysis["binding_obligations"]
    assert analysis["image_control_score"] < 70


def test_self_application_is_not_bound_to_six_week_invite_rule():
    event = sample_event()
    update = runtime.application_submitted_update(event, week=18)
    assert update["contract_source"] == "self_application"
    assert "organic_invite_lead_weeks" not in update


def test_contract_view_exposes_intelligence_and_preparation_truth():
    event = sample_event()
    event["contract_intelligence"] = agent.analyze(event, {}, agent.normalize_terms(event))
    event["organic_invite_lead_weeks"] = 6
    view = runtime.build_contract_view(event, current_week=14)
    assert view["contract_intelligence"]["agent_version"] == agent.AGENT_VERSION
    assert view["organic_invite_lead_weeks"] == 6
    assert view["binding_obligations"]
