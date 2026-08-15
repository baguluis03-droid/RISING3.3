from __future__ import annotations

import asyncio
import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import world_engine
import world_engine_sim


class _Result:
    def __init__(self, modified_count=0, deleted_count=0):
        self.modified_count = modified_count
        self.deleted_count = deleted_count


def _match_value(value, condition):
    if isinstance(condition, dict):
        if "$in" in condition and value not in condition["$in"]:
            return False
        if "$gte" in condition and not (value is not None and value >= condition["$gte"]):
            return False
        if "$lte" in condition and not (value is not None and value <= condition["$lte"]):
            return False
        return True
    return value == condition


def _matches(doc, query):
    for key, condition in (query or {}).items():
        if key == "$or":
            if not any(_matches(doc, branch) for branch in condition):
                return False
            continue
        if not _match_value(doc.get(key), condition):
            return False
    return True


class _Cursor:
    def __init__(self, rows):
        self.rows = [copy.deepcopy(row) for row in rows]

    def sort(self, key, direction):
        self.rows.sort(key=lambda row: row.get(key) or 0, reverse=direction < 0)
        return self

    def limit(self, value):
        self.rows = self.rows[:value]
        return self

    async def to_list(self, value):
        return self.rows[:value]


class _Collection:
    def __init__(self, rows=None):
        self.rows = [copy.deepcopy(row) for row in (rows or [])]

    async def count_documents(self, query):
        return sum(1 for row in self.rows if _matches(row, query))

    def find(self, query, projection=None):
        return _Cursor([row for row in self.rows if _matches(row, query)])

    async def find_one(self, query, projection=None):
        for row in self.rows:
            if _matches(row, query):
                return copy.deepcopy(row)
        return None

    async def update_many(self, query, update):
        modified = 0
        for row in self.rows:
            if _matches(row, query):
                row.update(copy.deepcopy((update or {}).get("$set") or {}))
                modified += 1
        return _Result(modified_count=modified)

    async def update_one(self, query, update):
        for row in self.rows:
            if _matches(row, query):
                row.update(copy.deepcopy((update or {}).get("$set") or {}))
                return _Result(modified_count=1)
        return _Result()

    async def insert_one(self, row):
        self.rows.append(copy.deepcopy(row))
        return _Result(modified_count=1)


class _DB:
    def __init__(self, releases):
        self.npc_releases = _Collection(releases)
        self.npc_artists = _Collection([{"artist_id": "save", "id": "npc-1"}])


def _patch_release_dependencies(monkeypatch):
    monkeypatch.setattr(
        world_engine_sim,
        "_next_release_title_decision",
        lambda *args, **kwargs: {"payload": {"title": "New Era", "title_family": "new era", "bank_version": "test"}},
    )
    monkeypatch.setattr(world_engine_sim, "expected_release_streams", lambda *args, **kwargs: 100_000)
    monkeypatch.setattr(world_engine_sim.market_engine, "distribute_npc_release_streams", lambda *args, **kwargs: {"USA": 100_000})
    monkeypatch.setattr(world_engine_sim.market_engine, "top_markets", lambda *args, **kwargs: [{"market": "USA", "streams": 100_000}])
    monkeypatch.setattr(
        world_engine_sim.streamify_world_v1,
        "build_template_cover",
        lambda *args, **kwargs: {"primary": "#000000"},
    )
    monkeypatch.setattr(
        world_engine_sim.streamify_world_v1,
        "ensure_npc_cover_asset_fields",
        lambda *args, **kwargs: {},
    )


def test_new_major_release_archives_previous_current_era(monkeypatch):
    _patch_release_dependencies(monkeypatch)
    db = _DB([
        {
            "id": "old-album",
            "artist_id": "save",
            "npc_id": "npc-1",
            "release_type": "album",
            "release_week": 1,
            "release_year": 1,
            "is_current_release": True,
            "era_id": "old-era",
            "cover_asset_id": "cover-old",
        },
        {
            "id": "old-single",
            "artist_id": "save",
            "npc_id": "npc-1",
            "release_type": "single",
            "release_week": 2,
            "is_current_release": True,
            "era_id": "old-era",
        },
    ])
    npc = {"id": "npc-1", "name": "NPC", "main_genre": "Pop", "fanbase": 1_000_000}
    created = asyncio.run(
        world_engine_sim._create_npc_release(db, "save", npc, 10, "album", set(), 0)
    )
    assert created is not None
    old = next(row for row in db.npc_releases.rows if row["id"] == "old-album")
    old_single = next(row for row in db.npc_releases.rows if row["id"] == "old-single")
    assert old["is_current_release"] is False
    assert old["timeline_status"] == "catalog"
    assert old_single["is_current_release"] is False
    current_majors = [
        row for row in db.npc_releases.rows
        if row.get("release_type") in {"album", "ep"} and row.get("is_current_release")
    ]
    assert len(current_majors) == 1
    assert current_majors[0]["id"] == created["id"]


def test_major_release_inside_cooldown_is_blocked(monkeypatch):
    _patch_release_dependencies(monkeypatch)
    db = _DB([
        {
            "id": "recent-album",
            "artist_id": "save",
            "npc_id": "npc-1",
            "release_type": "album",
            "release_week": 4,
            "release_year": 1,
            "is_current_release": True,
            "era_id": "current-era",
        }
    ])
    npc = {"id": "npc-1", "name": "NPC", "main_genre": "Pop", "fanbase": 1_000_000}
    created = asyncio.run(
        world_engine_sim._create_npc_release(db, "save", npc, 8, "ep", set(), 0)
    )
    assert created is None
    assert len(db.npc_releases.rows) == 1
    assert db.npc_releases.rows[0]["is_current_release"] is True


def test_existing_save_reconciliation_keeps_only_newest_major():
    db = _DB([
        {"id": "a", "artist_id": "save", "npc_id": "npc-1", "release_type": "album", "release_week": 1, "is_current_release": True, "era_id": "era-a"},
        {"id": "b", "artist_id": "save", "npc_id": "npc-1", "release_type": "ep", "release_week": 12, "is_current_release": True, "era_id": "era-b"},
        {"id": "s", "artist_id": "save", "npc_id": "npc-1", "release_type": "single", "release_week": 2, "is_current_release": True, "era_id": "era-a"},
    ])
    result = asyncio.run(world_engine._reconcile_current_major_projects(db, "save"))
    assert result["repaired_npcs"] == 1
    assert result["archived_releases"] == 2
    current = [row for row in db.npc_releases.rows if row.get("is_current_release")]
    assert [row["id"] for row in current] == ["b"]
