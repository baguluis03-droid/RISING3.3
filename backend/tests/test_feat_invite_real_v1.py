"""Feat Invite Real V1 regression tests.

NPC-initiated feat invites are now directional:

  - player → NPC (legacy/outbound): NPC participates on the player's song.
  - NPC → player (inbound): player is invited to feature on the NPC's project.

These tests ensure inbound invites do NOT mutate a player song and instead
create a real NPC-owned project/release pipeline.
"""
from pathlib import Path
import sys
import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import career_messages  # noqa: E402
import feat_system  # noqa: E402
import message_types as MT  # noqa: E402


class _FakeCursor:
    def __init__(self, docs):
        self.docs = [dict(d) for d in docs]

    def sort(self, *args, **kwargs):
        return self

    def limit(self, *args, **kwargs):
        return self

    async def to_list(self, length=None):
        return self.docs[:length or len(self.docs)]

    def __aiter__(self):
        self._i = 0
        return self

    async def __anext__(self):
        if self._i >= len(self.docs):
            raise StopAsyncIteration
        item = self.docs[self._i]
        self._i += 1
        return item


class _FakeCollection:
    def __init__(self, docs=None):
        self.docs = [dict(d) for d in (docs or [])]

    async def insert_one(self, doc):
        self.docs.append(dict(doc))
        return type("InsertResult", (), {"inserted_id": "fake"})()

    async def find_one(self, query, projection=None):
        for doc in self.docs:
            if _matches(doc, query):
                out = dict(doc)
                if projection and projection.get("_id") == 0:
                    out.pop("_id", None)
                return out
        return None

    def find(self, query=None, projection=None):
        rows = []
        for doc in self.docs:
            if _matches(doc, query or {}):
                out = dict(doc)
                if projection and projection.get("_id") == 0:
                    out.pop("_id", None)
                rows.append(out)
        return _FakeCursor(rows)

    async def update_one(self, query, update, upsert=False):
        for doc in self.docs:
            if _matches(doc, query):
                _apply_update(doc, update)
                return type("UpdateResult", (), {"matched_count": 1, "upserted_id": None})()
        if upsert:
            doc = dict(query)
            _apply_update(doc, update)
            self.docs.append(doc)
            return type("UpdateResult", (), {"matched_count": 0, "upserted_id": "fake"})()
        return type("UpdateResult", (), {"matched_count": 0, "upserted_id": None})()

    async def count_documents(self, query):
        return sum(1 for doc in self.docs if _matches(doc, query))


def _apply_update(doc, update):
    if "$set" in update:
        for k, v in update["$set"].items():
            _set_path(doc, k, v)
    if "$inc" in update:
        for k, v in update["$inc"].items():
            current = _get_path(doc, k) or 0
            _set_path(doc, k, current + v)
    if "$addToSet" in update:
        for k, v in update["$addToSet"].items():
            arr = doc.setdefault(k, [])
            if v not in arr:
                arr.append(v)
    if "$pull" in update:
        for k, v in update["$pull"].items():
            arr = doc.get(k)
            if isinstance(arr, list):
                doc[k] = [x for x in arr if x != v]


def _get_path(doc, path):
    cur = doc
    for part in str(path).split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


def _set_path(doc, path, value):
    parts = str(path).split(".")
    cur = doc
    for part in parts[:-1]:
        cur = cur.setdefault(part, {})
    cur[parts[-1]] = value


def _matches(doc, query):
    for k, expected in (query or {}).items():
        actual = _get_path(doc, k)
        if isinstance(expected, dict):
            if "$in" in expected and actual not in expected["$in"]:
                return False
            if "$gte" in expected and not (actual is not None and actual >= expected["$gte"]):
                return False
            if "$lte" in expected and not (actual is not None and actual <= expected["$lte"]):
                return False
            if "$ne" in expected and actual == expected["$ne"]:
                return False
            continue
        if actual != expected:
            return False
    return True


class _FakeDb:
    def __init__(self):
        self.artists = _FakeCollection([{
            "id": "artist-1", "stage_name": "Zahara", "primary_genre": "Pop",
            "hype": 68, "popularity": 58, "reputation": 55,
        }])
        self.game_states = _FakeCollection([{"artist_id": "artist-1", "week": 4, "money": 1000}])
        # A player song exists to ensure inbound invites do NOT mutate it.
        self.songs = _FakeCollection([{
            "id": "song-1", "artist_id": "artist-1", "title": "Neon Steps",
            "stage": "composed", "is_deleted": False, "composition_quality": 74,
            "collaboration_status": "none",
        }])
        self.npc_artists = _FakeCollection([{
            "id": "npc-1", "artist_id": "artist-1", "name": "Nova Vale",
            "career_tier": "established", "hype": 75, "legacy_score": 150,
            "fan_loyalty": 70, "career_fatigue": 15, "main_genre": "Pop",
            "secondary_genres": ["Dance"], "relationship_with_player": "friend",
            "rating": 86, "market_value": 60000,
        }])
        self.npc_annual_plans = _FakeCollection()
        self.feat_negotiations = _FakeCollection()
        self.npc_feat_projects = _FakeCollection()
        self.npc_releases = _FakeCollection()
        self.career_messages = _FakeCollection()
        self.event_logs = _FakeCollection()
        self.finance_transactions = _FakeCollection()


@pytest.mark.asyncio
async def test_feat_invite_is_no_longer_dormant_when_backed_by_system():
    assert MT.FEAT_INVITE not in MT.DORMANT_FUTURE_MESSAGE_TYPES


@pytest.mark.asyncio
async def test_generate_incoming_invite_creates_npc_owned_project_message():
    db = _FakeDb()
    created = await feat_system.generate_incoming_feat_invites(
        db, "artist-1", 4, force=True
    )
    assert created == 1
    assert len(db.feat_negotiations.docs) == 1
    neg = db.feat_negotiations.docs[0]
    assert neg["negotiation_type"] == "feat_invite"
    assert neg["direction"] == "npc_to_player"
    assert neg["status"] == "invited"
    assert neg["related_song_id"] is None
    assert neg["npc_project_title"]

    assert len(db.career_messages.docs) == 1
    msg = db.career_messages.docs[0]
    assert msg["message_type"] == MT.FEAT_INVITE
    assert msg["related_negotiation_id"] == neg["id"]
    assert msg["sender_type"] == MT.SENDER_NPC_TEAM
    assert msg["related_song_id"] is None
    assert "featured artist" in msg["body"]


@pytest.mark.asyncio
async def test_incoming_invite_requires_real_player_traction_without_force():
    db = _FakeDb()
    db.artists.docs[0]["hype"] = 20
    db.artists.docs[0]["reputation"] = 15
    db.artists.docs[0]["monthly_listeners"] = 0
    created = await feat_system.generate_incoming_feat_invites(
        db, "artist-1", 4, force=False
    )
    assert created == 0
    assert len(db.feat_negotiations.docs) == 0


@pytest.mark.asyncio
async def test_accept_incoming_invite_creates_npc_project_not_player_song_feat():
    db = _FakeDb()
    await feat_system.generate_incoming_feat_invites(db, "artist-1", 4, force=True)
    neg_id = db.feat_negotiations.docs[0]["id"]
    msg_id = db.career_messages.docs[0]["id"]

    result = await career_messages.dispatch_message_action(
        db, "artist-1", msg_id, MT.ACTION_FEAT_INVITE_ACCEPT
    )

    assert result["supported"] is True
    assert result["status"] == "accepted"
    assert db.feat_negotiations.docs[0]["status"] == "confirmed"

    # Important direction check: player song stays unchanged.
    song = db.songs.docs[0]
    assert song["collaboration_status"] == "none"
    assert not song.get("featured_artists")

    # The accepted invite creates a real NPC-owned project instead.
    assert len(db.npc_feat_projects.docs) == 1
    project = db.npc_feat_projects.docs[0]
    assert project["npc_id"] == "npc-1"
    assert project["player_artist_id"] == "artist-1"
    assert project["status"] == "accepted"
    assert project["title"] == db.feat_negotiations.docs[0]["npc_project_title"]
    assert any(e["kind"] == "feat_invite_accepted" for e in db.event_logs.docs)


@pytest.mark.asyncio
async def test_accepted_npc_project_releases_on_scheduled_week():
    db = _FakeDb()
    await feat_system.generate_incoming_feat_invites(db, "artist-1", 4, force=True)
    neg_id = db.feat_negotiations.docs[0]["id"]
    msg_id = db.career_messages.docs[0]["id"]
    await career_messages.dispatch_message_action(
        db, "artist-1", msg_id, MT.ACTION_FEAT_INVITE_ACCEPT
    )
    project = db.npc_feat_projects.docs[0]

    created = await feat_system.process_accepted_npc_feat_projects(
        db, "artist-1", project["scheduled_release_week"]
    )

    assert created == 1
    assert len(db.npc_releases.docs) == 1
    rel = db.npc_releases.docs[0]
    assert rel["featured_player"] is True
    assert rel["player_artist_id"] == "artist-1"
    assert rel["npc_name"] == "Nova Vale"
    assert rel["tracks"][0]["featured_player"] is True
    assert rel["display_title"].endswith("(feat. Zahara)")
    assert rel["tracks"][0]["display_title"].endswith("(feat. Zahara)")
    assert "Zahara" in rel["tracks"][0]["featured_artists"]
    assert db.npc_feat_projects.docs[0]["status"] == "released"
    assert db.feat_negotiations.docs[0]["status"] == "released"
