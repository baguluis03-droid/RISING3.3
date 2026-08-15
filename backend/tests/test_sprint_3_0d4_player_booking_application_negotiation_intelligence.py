from __future__ import annotations

import json
from pathlib import Path

import festival_application_intelligence as d4
from system_agents import events_agent

ROOT = Path(__file__).resolve().parents[2]


def _artist(**overrides):
    row = {
        "id": "player-d4",
        "stage_name": "D4 Player",
        "home_market": "USA",
        "regional_popularity": {"USA": 72},
        "fame": 75,
        "hype": 76,
        "reputation": 82,
        "core_reality_stage": "star",
        "core_reality_stage_score": 82,
        "current_monthly_listeners": 7_500_000,
        "festival_relationships": {
            "coachella": {
                "score": 40,
                "completed_count": 2,
                "late_withdrawals": 0,
                "no_shows": 0,
            }
        },
    }
    row.update(overrides)
    return row


def _event(**overrides):
    row = {
        "id": "event-d4",
        "name": "Coachella 2026",
        "tier": 5,
        "market": "USA",
        "event_week": 15,
        "application_deadline_week": 12,
        "guarantee": 100_000,
        "billing": "Main Stage",
        "set_duration_minutes": 60,
        "festival": {"brand_id": "coachella", "genres": ["Pop", "Dance"]},
        "eligibility": {"score": 85},
    }
    row.update(overrides)
    return row


def _rivals(count: int = 6):
    return [
        {
            "candidate_id": f"npc-{index}",
            "candidate_name": f"Rival {index}",
            "candidate_type": "npc",
            "score": 92 - index * 5,
            "available": True,
            "target_billing": "Main Stage",
        }
        for index in range(count)
    ]


def test_application_is_ranked_against_real_candidates_and_available_slots():
    relationship = d4.relationship_snapshot(_artist(), "coachella", week=8)
    snapshot = d4.build_competition_snapshot(
        artist_id="player-d4",
        player_score=86,
        event=_event(application_slots={"Main Stage": 2}),
        billing="Main Stage",
        week=8,
        npc_candidates=_rivals(),
        relationship=relationship,
    )
    assert snapshot["model"] == d4.APPLICATION_COMPETITION_MODEL
    assert snapshot["snapshot_locked"] is True
    assert snapshot["candidate_count"] == 7
    assert snapshot["available_slots"] == 2
    assert snapshot["player_rank"] <= 2
    assert snapshot["selected"] is True
    assert snapshot["candidate_digest"]
    assert any("corte real" in reason for reason in snapshot["reasons"])


def test_below_cutoff_application_is_rejected_with_explainable_gap():
    snapshot = d4.build_competition_snapshot(
        artist_id="player-d4",
        player_score=44,
        event=_event(application_slots={"Main Stage": 1}),
        billing="Main Stage",
        week=8,
        npc_candidates=_rivals(),
        relationship=d4.relationship_snapshot(_artist(festival_relationships={}), "coachella", week=8),
    )
    assert snapshot["selected"] is False
    assert snapshot["player_rank"] > snapshot["available_slots"]
    assert snapshot["score_gap"] < 0
    result = events_agent.resolve_application(
        _artist(), {**_event(), "application_competition": snapshot}, week=9,
    )
    assert result["accepted"] is False
    assert result["reason"] == "ranked_below_curatorial_cutoff"
    assert result["events_agent_version"].startswith("3.0D4")
    assert "roll" not in result


def test_relationship_history_helps_but_no_show_penalty_is_real():
    trusted = d4.relationship_snapshot(_artist(), "coachella", week=8)
    damaged_artist = _artist(festival_relationships={"coachella": {"score": -30, "no_shows": 1, "late_withdrawals": 1}})
    damaged = d4.relationship_snapshot(damaged_artist, "coachella", week=8)
    good = d4.build_competition_snapshot(
        artist_id="player-d4", player_score=70, event=_event(), billing="Main Stage",
        week=8, npc_candidates=_rivals(3), relationship=trusted,
    )
    bad = d4.build_competition_snapshot(
        artist_id="player-d4", player_score=70, event=_event(), billing="Main Stage",
        week=8, npc_candidates=_rivals(3), relationship=damaged,
    )
    assert good["player_score"] > bad["player_score"]
    assert d4.relationship_delta("completed", grade="iconic") > 0
    assert d4.relationship_delta("no_show") <= -30
    assert d4.relationship_delta("withdrawal", weeks_until_event=1) < d4.relationship_delta("withdrawal", weeks_until_event=6)


def test_manual_counter_offer_can_accept_counter_or_reject():
    artist = _artist()
    event = _event()
    relationship = d4.relationship_snapshot(artist, "coachella", week=8)
    accepted = d4.evaluate_counter_offer(
        artist, event,
        {"guarantee": 105_000, "billing": "Main Stage", "duration_minutes": 60},
        week=8, relationship=relationship,
    )
    compromise = d4.evaluate_counter_offer(
        artist, event,
        {
            "guarantee": 120_000,
            "billing": "Headliner",
            "duration_minutes": 75,
            "production_support": True,
            "travel_support": True,
            "priority": "featured_promotion",
        },
        week=8, relationship=relationship,
    )
    rejected = d4.evaluate_counter_offer(
        artist, event,
        {"guarantee": 200_000, "billing": "Headliner", "duration_minutes": 100},
        week=8, relationship=relationship,
    )
    assert accepted["status"] == "accepted"
    assert compromise["status"] == "institution_counter"
    assert compromise["institution_offer"]
    assert rejected["status"] == "rejected"
    assert rejected["blockers"]
    assert all(row["model"] == d4.NEGOTIATION_MODEL for row in (accepted, compromise, rejected))


def test_events_agent_v3_exposes_relationship_and_manual_negotiation():
    artist = _artist()
    event = {**_event(), "relationship_snapshot": d4.relationship_snapshot(artist, "coachella", week=8)}
    evaluation = events_agent.evaluate_opportunity(artist, event, week=8)
    counter = events_agent.evaluate_counter_offer(
        artist, event,
        {"guarantee": 105_000, "billing": "Main Stage", "duration_minutes": 60},
        week=8,
    )
    assert evaluation["events_agent_version"].startswith("3.0D4")
    assert evaluation["relationship"]["festival_id"] == "coachella"
    assert "relationship_score" in evaluation["signals"]
    assert counter["events_agent_version"].startswith("3.0D4")
    assert counter["decision"]["debug"]["authority"] == "core_required"


def test_routes_frontend_and_withdrawal_contract_are_integrated_without_manager():
    router = (ROOT / "backend/events_router.py").read_text(encoding="utf-8")
    system = (ROOT / "backend/events_system.py").read_text(encoding="utf-8")
    api = (ROOT / "frontend/src/api.ts").read_text(encoding="utf-8")
    detail = (ROOT / "frontend/app/festival-detail.tsx").read_text(encoding="utf-8")
    assert '/counter")' in router
    assert '/accept-counter")' in router
    assert '/withdraw")' in router
    assert "counter_event_offer" in system
    assert "application_competition" in system
    assert "festival_booking_engine.booking_constraints" in system
    assert "availability_source" in system
    assert "festival_relationships" in system
    assert "no_show" in system
    assert "eventCounter" in api and "eventWithdraw" in api
    assert "/festival-contract" in detail
    assert "festival-negotiation-modal" not in detail
    assert "festival-competition-explanation" in detail
    assert "manager_system_active" in system
    assert '"manager_system_active": False' in system


def test_streamify_home_is_prewarmed_without_hiding_the_performance_gate():
    backend = (ROOT / "backend/streamify_router.py").read_text(encoding="utf-8")
    api = (ROOT / "frontend/src/api.ts").read_text(encoding="utf-8")
    home = (ROOT / "frontend/app/(tabs)/home.tsx").read_text(encoding="utf-8")
    visual_qa = (ROOT / "dev_tools/local_qa/scripts/local_visual_qa.py").read_text(encoding="utf-8")
    assert "ttl_seconds=45.0" in backend
    assert "ttlMs: 45000" in api
    assert "void api.worldStreamifyHome(id)" in home
    assert '"[api slow]"' in visual_qa


def test_versions_docs_qa_and_manager_boundary_are_current():
    backend_version = (ROOT / "backend/app_version.py").read_text(encoding="utf-8")
    frontend_version = (ROOT / "frontend/src/version.ts").read_text(encoding="utf-8")
    package = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))
    app_json = json.loads((ROOT / "frontend/app.json").read_text(encoding="utf-8"))
    package_lock = json.loads((ROOT / "frontend/package-lock.json").read_text(encoding="utf-8"))
    qa = (ROOT / "dev_tools/local_qa/scripts/local_backend_qa.py").read_text(encoding="utf-8")
    assert 'APP_VERSION = "3.0D4"' in backend_version
    assert 'APP_VERSION = "3.0D4"' in frontend_version
    assert tuple(int(part) for part in package["version"].split(".")) >= (3, 0, 22)
    assert tuple(int(part) for part in app_json["expo"]["version"].split(".")) >= (3, 0, 22)
    assert tuple(int(part) for part in package_lock["version"].split(".")) >= (3, 0, 22)
    assert tuple(int(part) for part in package_lock["packages"][""]["version"].split(".")) >= (3, 0, 22)
    assert "Festival Intelligence D4" in qa
    assert (ROOT / "docs/SPRINT_3_0D4_PLAYER_BOOKING_INVITATION_APPLICATION_NEGOTIATION_INTELLIGENCE.md").exists()
