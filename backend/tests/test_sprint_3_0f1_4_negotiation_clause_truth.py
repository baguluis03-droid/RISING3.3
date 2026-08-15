import festival_contract_intelligence as intel

def base():
    event={"guarantee":7_000_000,"original_contract_offer":{"deposit_percent":25,"settlement_weeks":2,"merchandise_share_percent":70,"performance_minutes":90},"event_week":15,"production_cost":100_000}
    artist={"current_heat":80,"legacy":70}
    terms={"guarantee":7_000_000,"deposit_percent":25,"settlement_weeks":2,"merchandise_share_percent":70,"performance_minutes":90,"rehearsal_sessions":2,"soundcheck_required":True,"travel_plan":"festival_standard","travel_payer":"festival","hotel_payer":"festival","hotel_rooms":4,"flight_class":"economy","production_support":True,"image_rights_scope":"edition_only","paid_advertising_use":False,"livestream_allowed":True,"replay_days":30,"regional_exclusivity_weeks_before":4,"regional_exclusivity_weeks_after":4,"mandatory_interviews":0,"meet_and_greet":False,"brand_activation":False}
    return event,artist,terms

def score(mut):
    e,a,t=base(); t.update(mut); return intel.analyze(e,a,t)

def test_deposit_pressure_is_monotonic_from_original_offer():
    assert score({"deposit_percent":25})["risk_breakdown"]["money"]["score"] <= score({"deposit_percent":50})["risk_breakdown"]["money"]["score"] <= score({"deposit_percent":75})["risk_breakdown"]["money"]["score"]

def test_more_settlement_time_lowers_promoter_pressure_but_raises_player_risk():
    immediate=score({"settlement_weeks":0}); late=score({"settlement_weeks":6})
    assert immediate["risk_breakdown"]["money"]["score"] > late["risk_breakdown"]["money"]["score"]
    assert late["player_risk_breakdown"]["financial"]["score"] > immediate["player_risk_breakdown"]["financial"]["score"]

def test_merchandising_share_affects_acceptance_pressure():
    assert score({"merchandise_share_percent":90})["risk_breakdown"]["money"]["score"] > score({"merchandise_share_percent":70})["risk_breakdown"]["money"]["score"]

def test_broad_rights_help_festival_but_hurt_artist_image_control():
    narrow=score({"image_rights_scope":"edition_only"}); broad=score({"image_rights_scope":"perpetual","paid_advertising_use":True})
    assert broad["risk_breakdown"]["rights"]["score"] <= narrow["risk_breakdown"]["rights"]["score"]
    assert broad["player_risk_breakdown"]["career_image"]["score"] > narrow["player_risk_breakdown"]["career_image"]["score"]
