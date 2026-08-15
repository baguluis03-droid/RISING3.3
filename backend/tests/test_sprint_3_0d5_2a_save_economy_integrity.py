from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional

import pytest

import events_system
import game_core
import festival_identity
import festival_truth_contract
import save_scope_registry


_MISSING = object()


def _get_path(doc: Dict[str, Any], path: str, default: Any = None) -> Any:
    value: Any = doc
    for part in path.split("."):
        if not isinstance(value, dict) or part not in value:
            return default
        value = value[part]
    return value


def _set_path(doc: Dict[str, Any], path: str, value: Any) -> None:
    target = doc
    parts = path.split(".")
    for part in parts[:-1]:
        child = target.get(part)
        if not isinstance(child, dict):
            child = {}
            target[part] = child
        target = child
    target[parts[-1]] = copy.deepcopy(value)


def _match_value(actual: Any, expected: Any) -> bool:
    if not isinstance(expected, dict) or not any(str(key).startswith("$") for key in expected):
        return actual == expected
    for operator, value in expected.items():
        if operator == "$lte" and not (actual is not _MISSING and actual <= value):
            return False
        if operator == "$lt" and not (actual is not _MISSING and actual < value):
            return False
        if operator == "$gte" and not (actual is not _MISSING and actual >= value):
            return False
        if operator == "$in":
            if isinstance(actual, list):
                if not any(item in value for item in actual):
                    return False
            elif actual not in value:
                return False
        if operator == "$ne":
            if isinstance(actual, list):
                if value in actual:
                    return False
            elif actual is not _MISSING and actual == value:
                return False
        if operator == "$exists" and bool(actual is not _MISSING) != bool(value):
            return False
    return True


def _matches(doc: Dict[str, Any], query: Dict[str, Any]) -> bool:
    for key, expected in query.items():
        if key == "$or":
            if not any(_matches(doc, branch) for branch in expected):
                return False
            continue
        if key == "$and":
            if not all(_matches(doc, branch) for branch in expected):
                return False
            continue
        actual = _get_path(doc, key, _MISSING)
        if not _match_value(actual, expected):
            return False
    return True


@dataclass
class _Result:
    matched_count: int = 0
    modified_count: int = 0
    deleted_count: int = 0


class _Cursor:
    def __init__(self, rows: Iterable[Dict[str, Any]]):
        self.rows = [copy.deepcopy(row) for row in rows]

    def sort(self, key: Any, direction: Optional[int] = None):
        specs = key if isinstance(key, list) else [(key, direction or 1)]
        for field, order in reversed(specs):
            self.rows.sort(
                key=lambda row: (_get_path(row, field, None) is None, _get_path(row, field, None)),
                reverse=int(order or 1) < 0,
            )
        return self

    def limit(self, value: int):
        self.rows = self.rows[: int(value)]
        return self

    async def to_list(self, length: int):
        return [copy.deepcopy(row) for row in self.rows[: int(length)]]


class _Collection:
    def __init__(self, rows: Optional[Iterable[Dict[str, Any]]] = None):
        self.rows = [copy.deepcopy(row) for row in (rows or [])]
        self.indexes: List[Any] = []

    def find(self, query: Optional[Dict[str, Any]] = None, projection: Optional[Dict[str, Any]] = None):
        query = query or {}
        return _Cursor(row for row in self.rows if _matches(row, query))

    async def find_one(self, query: Dict[str, Any], projection: Optional[Dict[str, Any]] = None):
        for row in self.rows:
            if _matches(row, query):
                return copy.deepcopy(row)
        return None

    async def insert_one(self, row: Dict[str, Any]):
        self.rows.append(copy.deepcopy(row))
        return _Result(matched_count=1, modified_count=1)

    async def update_one(self, query: Dict[str, Any], update: Dict[str, Any], upsert: bool = False):
        target = next((row for row in self.rows if _matches(row, query)), None)
        inserted = False
        if target is None and upsert:
            target = {}
            for key, value in query.items():
                if key.startswith("$") or isinstance(value, dict):
                    continue
                _set_path(target, key, value)
            self.rows.append(target)
            inserted = True
        if target is None:
            return _Result()
        before = copy.deepcopy(target)
        if inserted:
            for path, value in (update.get("$setOnInsert") or {}).items():
                _set_path(target, path, value)
        for path, value in (update.get("$set") or {}).items():
            _set_path(target, path, value)
        for path, value in (update.get("$inc") or {}).items():
            current = _get_path(target, path, 0)
            _set_path(target, path, (0 if current is _MISSING or current is None else current) + value)
        for path, value in (update.get("$addToSet") or {}).items():
            current = _get_path(target, path, [])
            current = list(current if isinstance(current, list) else [])
            if value not in current:
                current.append(copy.deepcopy(value))
            _set_path(target, path, current)
        changed = before != target
        return _Result(matched_count=1, modified_count=1 if changed else 0)

    async def update_many(self, query: Dict[str, Any], update: Dict[str, Any]):
        matched = modified = 0
        for row in list(self.rows):
            if _matches(row, query):
                matched += 1
                result = await self.update_one({"__identity": id(row)}, update)
                modified += result.modified_count
        return _Result(matched_count=matched, modified_count=modified)

    async def delete_many(self, query: Dict[str, Any]):
        before = len(self.rows)
        self.rows = [row for row in self.rows if not _matches(row, query)]
        return _Result(deleted_count=before - len(self.rows))

    async def create_index(self, *args, **kwargs):
        self.indexes.append((args, kwargs))
        return "fake-index"


class _DB:
    def __init__(self, initial: Optional[Dict[str, Iterable[Dict[str, Any]]]] = None):
        self.collections: Dict[str, _Collection] = {
            name: _Collection(rows) for name, rows in (initial or {}).items()
        }

    def __getattr__(self, name: str) -> _Collection:
        if name.startswith("_"):
            raise AttributeError(name)
        return self.collections.setdefault(name, _Collection())

    def __getitem__(self, name: str) -> _Collection:
        return self.collections.setdefault(name, _Collection())


def _event_and_db() -> tuple[Dict[str, Any], _DB]:
    artist_id = "player-d52a"
    brand = festival_identity.brand_by_id("coachella")
    lineup = {
        "headliner": [{
            "artist_id": artist_id,
            "artist_name": "D52A Player",
            "artist_type": "player",
            "is_player": True,
            "slot": "headliner",
        }]
    }
    schedule = festival_truth_contract.build_schedule(brand, lineup, year=2026, event_week=15)
    event = {
        "id": "event-d52a",
        "artist_id": artist_id,
        "name": "Coachella",
        "festival_edition_id": "festival-edition:coachella:2026",
        "annual_festival": True,
        "festival": {"brand_id": "coachella", "display_name": "Coachella", "schedule": schedule},
        "schedule": schedule,
        "billing": "Headliner",
        "market": "USA",
        "tier": 5,
        "capacity": brand["capacity"],
        "guarantee": 50_000,
        "accepted_contract_terms": {"guarantee": 50_000},
        "energy_cost": 35,
        "accepted_week": 5,
        "event_week": 15,
        "status": "scheduled",
    }
    artist = {
        "id": artist_id,
        "stage_name": "D52A Player",
        "home_market": "USA",
        "regional_popularity": {"USA": 72.0},
        "fans": 1_500_000,
        "current_monthly_listeners": 7_500_000,
        "monthly_listeners": 7_500_000,
        "temporary_release_audience": 100_000,
        "weekly_streams": 1_100_000,
        "total_streams": 42_000_000,
        "hype": 78.0,
        "reputation": 82.0,
        "skills": {"performance": 86, "vocals": 81, "charisma": 79, "business": 55},
    }
    release = {
        "id": "release-d52a",
        "artist_id": artist_id,
        "title": "Fault Proof",
        "status": "released",
        "release_type": "album",
        "tracks": [{} for _ in range(12)],
        "avg_quality": 84,
        "release_week": 8,
        "weekly_streams": 1_200_000,
        "total_streams": 42_000_000,
        "global_streams": 42_000_000,
        "market_weekly_streams": {"USA": 1_200_000},
        "market_total_streams": {"USA": 42_000_000},
    }
    edition = {
        "id": event["festival_edition_id"],
        "artist_id": artist_id,
        "brand": brand,
        "lineup": lineup,
        "schedule": schedule,
        "status": "announced",
        "year": 2026,
        "event_week": 15,
    }
    db = _DB({
        "artists": [artist],
        "game_states": [{"artist_id": artist_id, "week": 15, "money": 10_000.0, "energy": 100}],
        "career_events": [event],
        "releases": [release],
        "festival_editions": [edition],
    })
    return event, db


async def _noop(*args, **kwargs):
    return {}


FAULT_STAGES = [
    "after_plan",
    "after_streams",
    "after_state",
    "after_finance",
    "after_artist",
    "after_relationship",
    "after_edition",
    "after_world_reactions",
    "after_execution_completed",
]


@pytest.mark.asyncio
@pytest.mark.parametrize("fault_stage", FAULT_STAGES)
async def test_performance_retry_never_duplicates_any_economic_effect(monkeypatch, fault_stage: str):
    event, db = _event_and_db()
    artist_id = event["artist_id"]
    monkeypatch.setattr(events_system, "_record_event_log", _noop)
    monkeypatch.setattr(events_system, "_ensure_festival_profile_and_media", _noop)
    monkeypatch.setattr(events_system, "_festival_space_post", _noop)
    monkeypatch.setattr(events_system, "_write_billbowl_festival_article", _noop)
    monkeypatch.setattr(events_system.notifications_service, "create_notification", _noop)

    initial_state = copy.deepcopy(db.game_states.rows[0])
    initial_artist = copy.deepcopy(db.artists.rows[0])
    initial_release = copy.deepcopy(db.releases.rows[0])

    def fail_once(stage: str):
        if stage == fault_stage:
            raise RuntimeError(f"injected:{stage}")

    with pytest.raises(RuntimeError, match="injected"):
        await events_system.process_scheduled_events(
            db, artist_id, week=15, fault_injector=fail_once,
        )

    recovered = await events_system.process_scheduled_events(db, artist_id, week=15)
    assert recovered["completed"] or recovered["idempotent_reuse"] == 1

    execution = await db.festival_performance_executions.find_one({
        "artist_id": artist_id,
        "execution_key": f"performance:{artist_id}:{event['id']}",
    })
    assert execution["status"] == "completed"
    assert execution["effects_applied"] is True
    assert execution["saga_version"] == events_system.FESTIVAL_EXECUTION_SAGA_VERSION
    outcome = execution["outcome"]

    state = db.game_states.rows[0]
    assert state["money"] == initial_state["money"] + outcome["total_payout"]
    assert state["energy"] == max(0, initial_state["energy"] - outcome["energy_cost"])

    release = db.releases.rows[0]
    planned_streams = execution["effect_plan"]["stream_plan"]["total"]
    assert release["weekly_streams"] == initial_release["weekly_streams"] + planned_streams
    assert release["total_streams"] == initial_release["total_streams"] + planned_streams

    artist = db.artists.rows[0]
    assert artist["fans"] == initial_artist["fans"] + outcome["fans_gained"]
    assert artist["festival_performance_count"] == 1
    assert artist["temporary_release_audience"] == initial_artist["temporary_release_audience"] + outcome["temporary_listener_gain"]
    relationship = artist["festival_relationships"]["coachella"]
    assert relationship["completed_count"] == 1

    assert len(db.finance_transactions.rows) == 1
    assert db.finance_transactions.rows[0]["amount"] == outcome["total_payout"]
    assert db.career_events.rows[0]["status"] == "completed"

    # A third call has no scheduled work and changes no persisted total.
    snapshot = copy.deepcopy({
        "state": db.game_states.rows,
        "artist": db.artists.rows,
        "release": db.releases.rows,
        "finance": db.finance_transactions.rows,
    })
    await events_system.process_scheduled_events(db, artist_id, week=15)
    assert snapshot == {
        "state": db.game_states.rows,
        "artist": db.artists.rows,
        "release": db.releases.rows,
        "finance": db.finance_transactions.rows,
    }


@pytest.mark.asyncio
async def test_legacy_processing_without_frozen_plan_is_quarantined(monkeypatch):
    event, db = _event_and_db()
    artist_id = event["artist_id"]
    db.festival_performance_executions.rows.append({
        "artist_id": artist_id,
        "execution_key": f"performance:{artist_id}:{event['id']}",
        "event_id": event["id"],
        "status": "processing",
    })
    result = await events_system.process_scheduled_events(db, artist_id, week=15)
    assert len(result["reconciliation_required"]) == 1
    execution = db.festival_performance_executions.rows[0]
    assert execution["status"] == "reconciliation_required"
    assert db.game_states.rows[0]["money"] == 10_000.0
    assert not db.finance_transactions.rows

    # Repeated weekly processing must keep the ambiguous legacy execution
    # quarantined instead of silently replaying it on the next attempt.
    again = await events_system.process_scheduled_events(db, artist_id, week=16)
    assert len(again["reconciliation_required"]) == 1
    assert db.game_states.rows[0]["money"] == 10_000.0
    assert not db.finance_transactions.rows


@pytest.mark.asyncio
async def test_canonical_save_registry_deletes_every_save_scoped_collection_and_is_retry_safe():
    artist_id = "save-to-delete"
    initial = {
        name: [{"artist_id": artist_id, "payload": name}]
        for name in save_scope_registry.SAVE_SCOPED_COLLECTIONS
    }
    initial["artists"] = [{"id": artist_id, "stage_name": "Delete Me"}]
    initial["world_bootstrap_meta"] = [{"id": "global-bootstrap", "status": "ready"}]
    db = _DB(initial)

    first = await save_scope_registry.delete_save_scoped_data(db, [artist_id])
    assert set(first["deleted_by_collection"]) == set(save_scope_registry.SAVE_SCOPED_COLLECTIONS) | {"artists"}
    assert all(not db[name].rows for name in save_scope_registry.SAVE_SCOPED_COLLECTIONS)
    assert not db.artists.rows
    assert db.world_bootstrap_meta.rows == [{"id": "global-bootstrap", "status": "ready"}]

    second = await save_scope_registry.delete_save_scoped_data(db, [artist_id])
    assert all(value == 0 for value in second["deleted_by_collection"].values())


def test_save_registry_contains_every_collection_missing_from_d5_1_reset():
    required = {
        "press_opportunities",
        "festival_edition_history",
        "festival_performance_executions",
        "billbowl_chart_history",
        "npc_feat_projects",
        "notifications",
    }
    assert required.issubset(set(save_scope_registry.SAVE_SCOPED_COLLECTIONS))


@pytest.mark.asyncio
async def test_game_core_finance_writer_is_idempotent_with_same_key():
    db = _DB({
        "game_states": [{"artist_id": "finance-player", "money": 12345.0}],
    })
    previous = game_core._db
    game_core.bind_db(db)
    try:
        first = await game_core.add_finance(
            "finance-player", 9, "income", 5000, "Festival payout",
            category="event_performance",
            idempotency_key="performance:finance-player:event-1:finance:payout",
        )
        second = await game_core.add_finance(
            "finance-player", 9, "income", 5000, "Festival payout",
            category="event_performance",
            idempotency_key="performance:finance-player:event-1:finance:payout",
        )
    finally:
        game_core._db = previous
    assert first["id"] == second["id"]
    assert len(db.finance_transactions.rows) == 1


def test_failed_bootstrap_rollback_uses_same_canonical_registry():
    from pathlib import Path

    source = (Path(__file__).resolve().parents[1] / "world_bootstrap.py").read_text(encoding="utf-8")
    assert "save_scope_registry.delete_save_scoped_data" in source


def test_d5_2a_versions_and_documentation_are_current():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    backend_version = (root / "backend/app_version.py").read_text(encoding="utf-8")
    frontend_version = (root / "frontend/src/version.ts").read_text(encoding="utf-8")
    history = (root / "docs/VERSION_HISTORY.md").read_text(encoding="utf-8")
    assert 'APP_VERSION = "3.0D5.2A"' in backend_version
    assert 'APP_VERSION = "3.0D5.2A"' in frontend_version
    assert "3.0D5.2A — Save & Economy Integrity Closure" in history
    assert (root / "docs/SPRINT_3_0D5_2A_SAVE_ECONOMY_INTEGRITY_CLOSURE.md").exists()


def test_save_registry_covers_every_literal_non_global_mongo_collection():
    import re
    from pathlib import Path

    backend = Path(__file__).resolve().parents[1]
    referenced: set[str] = set()
    for source_path in backend.glob("*.py"):
        source = source_path.read_text(encoding="utf-8")
        referenced.update(re.findall(r"\b(?:db|_db)\.([A-Za-z_][A-Za-z0-9_]*)\b", source))
        referenced.update(re.findall(r"\b(?:db|_db)\[\s*[\"']([^\"']+)[\"']\s*\]", source))

    global_collections = {
        "world_bootstrap_meta",
        "world_template_event_logs",
        "world_template_npc_annual_plans",
        "world_template_npc_artists",
        "world_template_npc_releases",
        "world_template_space_posts",
        "world_template_space_trends",
    }
    covered = set(save_scope_registry.SAVE_SCOPED_COLLECTIONS) | {"artists"} | global_collections
    assert referenced - covered == set()
