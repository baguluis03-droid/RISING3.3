"""Space Reactions V1 regression tests.

Space should react to real game events only, keep player events prioritized, and
filter background NPC events so the feed does not become spam.
"""
from pathlib import Path
import sys
import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import space_module  # noqa: E402


class _FakeCollection:
    def __init__(self, docs=None):
        self.docs = list(docs or [])

    async def find_one(self, query, projection=None):
        for doc in self.docs:
            if _matches(doc, query):
                out = dict(doc)
                if projection:
                    if projection.get("_id") == 0:
                        out.pop("_id", None)
                    include = {k for k, v in projection.items() if v == 1 and k != "_id"}
                    if include:
                        out = {k: out.get(k) for k in include if k in out}
                return out
        return None

    async def insert_one(self, doc):
        self.docs.append(dict(doc))
        return type("InsertResult", (), {"inserted_id": "fake"})()


def _matches(doc, query):
    for key, expected in query.items():
        actual = doc.get(key)
        if isinstance(expected, dict):
            if "$ne" in expected and actual == expected["$ne"]:
                return False
            continue
        if actual != expected:
            return False
    return True


class _FakeDb:
    def __init__(self):
        self.event_logs = _FakeCollection()
        self.npc_artists = _FakeCollection([
            {"artist_id": "player-1", "id": "npc-small", "career_tier": "emerging"},
            {"artist_id": "player-1", "id": "npc-star", "career_tier": "superstar"},
        ])


@pytest.mark.asyncio
async def test_player_release_event_is_logged_once():
    db = _FakeDb()
    release = {
        "id": "rel-1",
        "title": "First Light",
        "release_type": "single",
        "tracks": [{"song_id": "song-1", "title": "First Light"}],
    }
    first = await space_module.log_player_release_event_once(
        db, artist_id="player-1", release=release, week=3,
    )
    second = await space_module.log_player_release_event_once(
        db, artist_id="player-1", release=release, week=3,
    )
    assert first is not None
    assert second is None
    assert len(db.event_logs.docs) == 1
    assert db.event_logs.docs[0]["kind"] == "player_release_single"
    assert db.event_logs.docs[0]["related_release_id"] == "rel-1"


@pytest.mark.asyncio
async def test_npc_relevance_filters_small_release_but_keeps_superstar_release():
    db = _FakeDb()
    small = await space_module._event_relevance_score(
        db,
        artist_id="player-1",
        event={"kind": "npc_release_single", "npc_id": "npc-small", "hype_impact": 2},
    )
    star = await space_module._event_relevance_score(
        db,
        artist_id="player-1",
        event={"kind": "npc_release_single", "npc_id": "npc-star", "hype_impact": 2},
    )
    assert small == 0
    assert star > 0


@pytest.mark.asyncio
async def test_billbowl_highlight_logs_chart_event_once():
    db = _FakeDb()
    created = await space_module.log_billbowl_highlights(
        db,
        artist_id="player-1",
        week=4,
        highlights=[{
            "kind": "chart_debut",
            "chart_id": "hot100",
            "chart_name": "Hot 100",
            "rank": 12,
            "title": "First Light",
        }],
    )
    created_again = await space_module.log_billbowl_highlights(
        db,
        artist_id="player-1",
        week=4,
        highlights=[{
            "kind": "chart_debut",
            "chart_id": "hot100",
            "chart_name": "Hot 100",
            "rank": 12,
            "title": "First Light",
        }],
    )
    assert created == 1
    assert created_again == 0
    assert db.event_logs.docs[0]["kind"] == "chart_debut"
    assert db.event_logs.docs[0]["source_system"] == "billbowl"
