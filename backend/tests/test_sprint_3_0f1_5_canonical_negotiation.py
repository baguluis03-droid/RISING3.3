from festival_contract_intelligence import analyze, normalize_terms, normalize_billing, billing_rank

EVENT={"guarantee":7_000_000,"billing":"HEADLINER PRINCIPAL","original_contract_offer":{"billing":"HEADLINER PRINCIPAL","deposit_percent":25,"settlement_weeks":2,"merchandise_share_percent":70,"performance_minutes":90,"travel_plan":"festival_standard"},"event_week":15,"production_cost":100_000}
ARTIST={"current_monthly_listeners":80_000_000,"hype":80,"reputation":90,"core_reality_stage":"legend"}

def test_billing_aliases_are_canonical():
    assert normalize_billing("PYRAMID STAGE HEADLINER") == "Headliner"
    assert normalize_billing("MAIN SUPPORT") == "Main Stage"
    assert billing_rank("HEADLINER PRINCIPAL") > billing_rank("MAIN SUPPORT")

def test_percentages_are_bounded():
    t=normalize_terms(EVENT,{"deposit_percent":500,"merchandise_share_percent":-10})
    assert t["deposit_percent"] == 100
    assert t["merchandise_share_percent"] == 0

def test_travel_standard_has_distinct_cost():
    eco=analyze(EVENT,ARTIST,{"travel_plan":"artist_economy","guarantee":7_000_000})
    std=analyze(EVENT,ARTIST,{"travel_plan":"artist_standard","guarantee":7_000_000})
    pre=analyze(EVENT,ARTIST,{"travel_plan":"artist_premium","guarantee":7_000_000})
    assert eco["estimated_player_cost"] < std["estimated_player_cost"] < pre["estimated_player_cost"]

def test_original_offer_is_neutral_baseline():
    a=analyze(EVENT,ARTIST,EVENT["original_contract_offer"] | {"guarantee":7_000_000})
    harder=analyze(EVENT,ARTIST,EVENT["original_contract_offer"] | {"guarantee":7_000_000,"deposit_percent":75,"settlement_weeks":0})
    assert harder["risk_breakdown"]["money"]["score"] > a["risk_breakdown"]["money"]["score"]
