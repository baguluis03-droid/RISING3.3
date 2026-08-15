from pathlib import Path
import festival_contract_intelligence as intel
import festival_performance_runtime as perf

ROOT = Path(__file__).resolve().parents[2]

def event():
    return {"guarantee": 5_000_000, "original_offer_guarantee": 5_000_000, "market_fee_value": 7_000_000, "billing": "Headliner", "event_week": 15, "production_cost": 200_000, "contract_terms_snapshot": {"guarantee": 5_000_000, "billing": "Headliner", "deposit_percent": 25, "settlement_weeks": 2, "merchandise_share_percent": 60}}

def test_money_pressure_is_directionally_correct():
    base = intel.analyze(event(), {}, {"deposit_percent": 25, "settlement_weeks": 4, "merchandise_share_percent": 60})
    hard = intel.analyze(event(), {}, {"deposit_percent": 75, "settlement_weeks": 0, "merchandise_share_percent": 100})
    assert hard["risk_breakdown"]["money"]["score"] > base["risk_breakdown"]["money"]["score"]

def test_rights_separate_acceptance_from_player_risk():
    narrow = intel.analyze(event(), {}, {"image_rights_scope": "edition_only", "livestream_allowed": False, "replay_days": 0})
    broad = intel.analyze(event(), {}, {"image_rights_scope": "perpetual", "livestream_allowed": True, "replay_days": 365, "paid_advertising_use": True})
    assert broad["risk_breakdown"]["rights"]["score"] < narrow["risk_breakdown"]["rights"]["score"]
    assert broad["player_risk_breakdown"]["career_image"]["score"] > narrow["player_risk_breakdown"]["career_image"]["score"]

def test_runtime_keeps_d3_authority_and_time_fallback():
    assert perf.FESTIVAL_PERFORMANCE_RUNTIME_VERSION.startswith("3.0D3")
    ctx = perf.build_stage_context({"capacity": 10000, "billing": "Headliner", "start_time": "22:30"})
    assert ctx["start_time"]

def test_frontend_helper_text_is_visible_and_exclusivity_stacks():
    src=(ROOT/"frontend/app/festival-contract.tsx").read_text(encoding="utf-8")
    assert "s.guidedFieldExplanation" in src
    assert "exclusivityStack" in src
    assert "Valor contratual estimado" in src
