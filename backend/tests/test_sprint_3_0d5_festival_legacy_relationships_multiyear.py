from __future__ import annotations

import asyncio
import copy
import json
from pathlib import Path

import events_system
import festival_legacy_runtime as legacy
import streamify_router

from backend.tests.version_test_utils import assert_current_release_alignment

ROOT = Path(__file__).resolve().parents[2]


def _event(*, year: int = 2026, billing: str = "Opening Slot") -> dict:
    return {
        "id": f"event-coachella-{year}",
        "template_id": "festival-brand:coachella",
        "festival_edition_id": f"festival-edition:coachella:{year}",
        "festival": {"brand_id": "coachella", "edition_year": year},
        "event_week": 15 + (year - 2026) * 52,
        "billing": billing,
    }


def _outcome(*, score: float = 88, attendance: int = 40_000, billing: str = "Opening Slot") -> dict:
    return {
        "grade": "strong" if score >= 80 else ("rough" if score < 44 else "solid"),
        "quality_score": score,
        "attendance": attendance,
        "capacity": 50_000,
        "occupancy_rate": attendance / 50_000,
        "billing": billing,
        "festival_prestige_points": 18.5,
        "fans_gained": 2_200,
        "stream_boost": 81_000,
        "market_popularity_gain": 1.4,
        "stage_context": {"stage_name": "COACHELLA STAGE"},
        "festival_performance_runtime_version": "3.0D3-runtime-test",
    }


def _history(year: int, artist_id: str, slot: str = "headliner", *, attendance: int = 100_000, score: float = 80) -> dict:
    lineup = {
        slot: [{
            "npc_id": artist_id,
            "artist_name": artist_id.title(),
            "slot": slot,
            "is_player": False,
        }]
    }
    return {
        "id": f"festival-edition:coachella:{year}",
        "brand_id": "coachella",
        "year": year,
        "event_week": 15 + (year - 2026) * 52,
        "lineup": lineup,
        "edition_result": {
            "year": year,
            "final_lineup": lineup,
            "total_attendance": attendance,
            "highlights": [{
                "artist_id": artist_id,
                "npc_id": artist_id,
                "artist_name": artist_id.title(),
                "slot": slot,
                "score": score,
                "is_player": False,
            }],
        },
    }


def test_relationship_memory_is_idempotent_and_keeps_best_worst_and_attendance() -> None:
    first = legacy.merge_relationship_memory(
        {"festival_id": "coachella", "score": 30},
        event=_event(year=2026),
        outcome=_outcome(score=91, attendance=42_000),
        week=15,
        action="completed",
    )
    repeated = legacy.merge_relationship_memory(
        first,
        event=_event(year=2026),
        outcome=_outcome(score=91, attendance=42_000),
        week=16,
        action="completed",
    )
    second = legacy.merge_relationship_memory(
        repeated,
        event=_event(year=2027, billing="Rising Stage"),
        outcome=_outcome(score=38, attendance=18_000, billing="Rising Stage"),
        week=67,
        action="completed",
    )

    assert first["performance_history_count"] == 1
    assert repeated["performance_history_count"] == 1
    assert first["memory_digest"] == repeated["memory_digest"]
    assert second["performance_history_count"] == 2
    assert second["best_performance"]["performance_score"] == 91
    assert second["worst_performance"]["performance_score"] == 38
    assert second["highest_attendance_performance"]["attendance"] == 42_000
    assert second["billing_trajectory"]["trend"] == "rising"
    assert second["poor_performances"] == 1


def test_billing_progression_can_rise_or_fall_but_never_teleports() -> None:
    rising = legacy.billing_progression(
        relationship={
            "average_performance_score": 88,
            "performance_history_count": 2,
            "score": 45,
            "last_billing_rank": 0,
            "iconic_performances": 0,
        },
        base_billing="Opening Slot",
        eligibility_score=76,
        event_tier=5,
    )
    falling = legacy.billing_progression(
        relationship={
            "average_performance_score": 70,
            "performance_history_count": 2,
            "score": 18,
            "last_billing_rank": 2,
            "no_shows": 1,
        },
        base_billing="Main Stage",
        eligibility_score=82,
        event_tier=5,
    )
    gated = legacy.billing_progression(
        relationship={
            "average_performance_score": 89,
            "performance_history_count": 2,
            "score": 50,
            "last_billing_rank": 0,
            "iconic_performances": 0,
        },
        base_billing="Headliner",
        eligibility_score=90,
        event_tier=5,
    )

    assert rising["recommended_slot"] == "featured"
    assert rising["recommended_rank"] == 1
    assert falling["recommended_rank"] == 1
    assert falling["recommended_slot"] == "featured"
    assert gated["recommended_rank"] == 1
    assert gated["recommended_slot"] == "featured"


def test_lineup_memory_penalizes_repetition_blocks_fourth_straight_headliner_and_rewards_comeback() -> None:
    recent = [_history(2027, "npc-a"), _history(2028, "npc-a"), _history(2029, "npc-a")]
    memory = legacy.build_lineup_memory(recent, current_year=2030)
    adjustment = legacy.lineup_memory_adjustment(
        "npc-a", slot="headliner", memory=memory, current_year=2030,
    )
    assert adjustment["blocked"] is True
    assert adjustment["score_delta"] < 0
    assert memory["artists"]["npc-a"]["consecutive_headliners"] == 3

    old = [_history(2026, "npc-b", slot="subheadliner")]
    comeback_memory = legacy.build_lineup_memory(old, current_year=2030)
    comeback = legacy.lineup_memory_adjustment(
        "npc-b", slot="subheadliner", memory=comeback_memory, current_year=2030,
    )
    assert comeback["blocked"] is False
    assert comeback["score_delta"] > 0
    assert any("comeback" in reason.lower() for reason in comeback["reasons"])


def test_lineup_variety_snapshot_detects_copying_and_healthy_rotation() -> None:
    previous = {
        "headliner": [{"npc_id": "a"}, {"npc_id": "b"}],
        "featured": [{"npc_id": "c"}, {"npc_id": "d"}],
    }
    copied = legacy.lineup_variety_snapshot(previous, previous)
    fresh = legacy.lineup_variety_snapshot(
        {
            "headliner": [{"npc_id": "x"}, {"npc_id": "y"}],
            "featured": [{"npc_id": "z"}, {"npc_id": "d"}],
        },
        previous,
    )
    assert copied["healthy"] is False
    assert copied["variety_score"] == 0
    assert fresh["healthy"] is True
    assert fresh["variety_score"] > copied["variety_score"]


def test_edition_cultural_memory_is_deterministic_and_records_causal_facts() -> None:
    edition = {
        "id": "festival-edition:coachella:2028",
        "year": 2028,
        "event_week": 119,
        "brand": {"id": "coachella", "name": "Coachella"},
        "lineup": {
            "headliner": [{"npc_id": "npc-main", "artist_name": "Main", "slot": "headliner"}],
            "discovery": [{"npc_id": "npc-new", "artist_name": "New", "slot": "discovery"}],
        },
    }
    base = {
        "edition_id": edition["id"],
        "year": 2028,
        "final_lineup": edition["lineup"],
        "headliners": ["Main"],
        "artist_count": 2,
        "total_attendance": 310_000,
        "average_daily_attendance": 103_333,
        "highlights": [
            {"artist_id": "npc-new", "artist_name": "New", "slot": "discovery", "score": 93},
            {"artist_id": "npc-main", "artist_name": "Main", "slot": "headliner", "score": 48},
        ],
        "player_result": {},
        "immutable_history": True,
    }
    previous = [_history(2027, "npc-old", attendance=250_000, score=85)]
    frozen = legacy.finalize_edition_memory(edition, base, previous_history=previous, closed_week=119)
    repeated = legacy.finalize_edition_memory(edition, base, previous_history=previous, closed_week=119)

    cultural = frozen["cultural_memory"]
    assert cultural["immutable"] is True
    assert cultural["best_performance"]["artist_name"] == "New"
    assert cultural["surprise"]["artist_name"] == "New"
    assert cultural["disappointment"]["artist_name"] == "Main"
    assert {row["type"] for row in cultural["record_breaks"]} == {
        "festival_attendance_record", "festival_performance_record"
    }
    assert cultural["memory_digest"] == repeated["cultural_memory"]["memory_digest"]
    assert frozen["final_lineup"] == base["final_lineup"]


def test_read_model_preserves_manager_boundary_and_exposes_memory() -> None:
    relationship = legacy.merge_relationship_memory(
        {"festival_id": "coachella", "score": 25},
        event=_event(), outcome=_outcome(), week=15, action="completed",
    )
    edition = {
        "edition_result": legacy.finalize_edition_memory(
            {"id": "festival-edition:coachella:2026", "year": 2026, "brand": {"id": "coachella"}, "lineup": {}},
            {"final_lineup": {}, "total_attendance": 1000, "highlights": [], "player_result": {}},
            previous_history=[], closed_week=15,
        )
    }
    read_model = legacy.legacy_read_model(relationship, [edition])
    assert read_model["manager_system_active"] is False
    assert read_model["performance_history_count"] == 1
    assert read_model["relationship_memory_model"] == legacy.FESTIVAL_RELATIONSHIP_MEMORY_MODEL
    assert read_model["latest_cultural_memory"]["immutable"] is True


class _FakeCursor:
    def __init__(self, rows):
        self.rows = [copy.deepcopy(row) for row in rows]

    def sort(self, *_args, **_kwargs):
        key = _args[0] if _args else "event_week"
        direction = _args[1] if len(_args) > 1 else 1
        self.rows.sort(key=lambda row: row.get(key, 0), reverse=direction < 0)
        return self

    async def to_list(self, _limit):
        return [copy.deepcopy(row) for row in self.rows]


class _FakeUpdateResult:
    modified_count = 0


class _FakeCollection:
    def __init__(self, rows=None):
        self.rows = [copy.deepcopy(row) for row in (rows or [])]

    def find(self, *_args, **_kwargs):
        return _FakeCursor(self.rows)

    async def update_one(self, query, update, upsert=False):
        target = next((row for row in self.rows if all(row.get(key) == value for key, value in query.items())), None)
        inserted = target is None
        if target is None and upsert:
            target = dict(query)
            self.rows.append(target)
        if target is None:
            return _FakeUpdateResult()
        if inserted:
            target.update(copy.deepcopy(update.get("$setOnInsert") or {}))
        target.update(copy.deepcopy(update.get("$set") or {}))
        return _FakeUpdateResult()

    async def update_many(self, *_args, **_kwargs):
        return _FakeUpdateResult()


class _FakeLifecycleDb:
    def __init__(self, editions, history):
        self.festival_editions = _FakeCollection(editions)
        self.festival_edition_history = _FakeCollection(history)
        self.career_events = _FakeCollection([])


def test_old_d3_history_is_upgraded_silently_without_recalculating_frozen_truth() -> None:
    edition_lineup = {"headliner": [{"npc_id": "edition-copy", "artist_name": "Edition Copy"}]}
    history_lineup = {"headliner": [{"npc_id": "history-truth", "artist_name": "History Truth"}]}
    edition = {
        "artist_id": "player-d5",
        "id": "festival-edition:coachella:2026",
        "year": 2026,
        "event_week": 15,
        "status": "archived",
        "is_active": False,
        "brand": {"id": "coachella", "name": "Coachella", "capacity": 100_000},
        "profile": {},
        "lineup": edition_lineup,
        "schedule": {},
        "edition_result": {
            "edition_id": "festival-edition:coachella:2026",
            "year": 2026,
            "final_lineup": edition_lineup,
            "total_attendance": 222_222,
            "highlights": [],
            "player_result": {},
            "immutable_history": True,
        },
    }
    history = {
        "artist_id": "player-d5",
        "id": edition["id"],
        "brand_id": "coachella",
        "year": 2026,
        "event_week": 15,
        "lineup": history_lineup,
        "edition_result": {
            "edition_id": edition["id"],
            "year": 2026,
            "final_lineup": history_lineup,
            "total_attendance": 111_111,
            "highlights": [],
            "player_result": {},
            "immutable_history": True,
        },
        "immutable_history": True,
    }
    db = _FakeLifecycleDb([edition], [history])
    report = asyncio.run(events_system.advance_festival_annual_lifecycle(db, "player-d5", week=200))
    persisted = db.festival_edition_history.rows[0]

    assert report["legacy_upgraded"] == 1
    assert report["world_reaction_count"] == 0
    assert persisted["edition_result"]["total_attendance"] == 111_111
    assert persisted["edition_result"]["final_lineup"] == history_lineup
    assert persisted["edition_result"]["legacy_version"] == legacy.FESTIVAL_LEGACY_VERSION
    assert persisted["cultural_memory"]["immutable"] is True
    assert persisted["world_reaction_ids"] == []


def test_streamify_home_trending_reuses_loaded_surfaces_without_losing_sections() -> None:
    payload = streamify_router._home_trending_from_loaded_surfaces(
        top_artists={"artists": [{"name": "Artist A", "position": 1, "monthly_listeners": 9_000_000}]},
        top_songs={"songs": [{"title": "Song A", "artist": "Artist A", "position": 1, "streams": 800_000}]},
        new_releases={"albums": [
            {"title": "Album B", "artist": "Artist B", "total_streams": 100_000},
            {"title": "Album A", "artist": "Artist A", "total_streams": 900_000},
        ]},
        week=52,
    )
    assert payload["rising_artists"][0]["name"] == "Artist A"
    assert payload["rising_songs"][0]["title"] == "Song A"
    assert payload["rising_albums"][0]["title"] == "Album A"
    assert payload["rising_albums"][0]["position"] == 1
    assert payload["week"] == 52
    assert payload["build_mode"] == "reused_home_surfaces"


def test_d5_is_integrated_without_replacing_existing_runtime_or_visual_contracts() -> None:
    events = (ROOT / "backend/events_system.py").read_text(encoding="utf-8")
    identity = (ROOT / "backend/festival_identity.py").read_text(encoding="utf-8")
    agent = (ROOT / "backend/system_agents/events_agent.py").read_text(encoding="utf-8")
    contract = (ROOT / "frontend/app/festival-contract.tsx").read_text(encoding="utf-8")
    streamify = (ROOT / "backend/streamify_router.py").read_text(encoding="utf-8")

    assert "merge_relationship_memory" in events
    assert "finalize_edition_memory" in events
    assert "_write_festival_legacy_world_reactions" in events
    assert "festival_legacy_milestone" in events
    assert "derived_from_immutable_festival_edition_memory" in events
    assert "build_lineup_memory" in identity
    assert "lineup_memory_adjustment" in identity
    assert "billing_progression" in agent
    assert 'manager_system_active": False' in events or '"manager_system_active": False' in events
    assert 'advancedContentStack: { width: "100%", gap: 20 }' in contract
    assert "_home_trending_from_loaded_surfaces" in streamify
    home_block = streamify.split('@router.get("/world/home/{artist_id}")', 1)[1].split('@router.get("/world/playlist/{playlist_id}")', 1)[0]
    assert "world_trending_this_week(artist_id)" not in home_block
    assert '"duplicate_trending_reads": 0' in home_block


def test_versions_docs_and_package_are_current() -> None:
    backend_version = (ROOT / "backend/app_version.py").read_text(encoding="utf-8")
    frontend_version = (ROOT / "frontend/src/version.ts").read_text(encoding="utf-8")
    package = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))
    app = json.loads((ROOT / "frontend/app.json").read_text(encoding="utf-8"))
    lock = json.loads((ROOT / "frontend/package-lock.json").read_text(encoding="utf-8"))

    assert 'APP_VERSION = "3.0D5"' in backend_version
    assert 'APP_VERSION = "3.0D5"' in frontend_version
    assert_current_release_alignment(ROOT)
    assert (ROOT / "docs/SPRINT_3_0D5_FESTIVAL_LEGACY_RELATIONSHIPS_MULTI_YEAR_HARDENING.md").exists()
    assert (ROOT / "docs/sprints/3.0D5/SPRINT_3_0D5.md").exists()
    assert (ROOT / "docs/qa/QA_3_0D5_CLOSURE.py").exists()
