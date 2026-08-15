"""Living Messages V1 regression tests.

Covers persisted quick replies and once-only real-system notices. These tests
avoid Mongo by using a tiny async fake collection with the subset of methods
career_messages needs.
"""
from pathlib import Path
import sys
import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import career_messages  # noqa: E402
import message_types as MT  # noqa: E402


class _UpdateResult:
    def __init__(self, matched_count=1):
        self.matched_count = matched_count


class _FakeCareerMessages:
    def __init__(self):
        self.docs = []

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

    async def update_one(self, query, update):
        for doc in self.docs:
            if _matches(doc, query):
                if "$set" in update:
                    for k, v in update["$set"].items():
                        _set_path(doc, k, v)
                return _UpdateResult(1)
        return _UpdateResult(0)

    async def count_documents(self, query):
        return sum(1 for doc in self.docs if _matches(doc, query))


def _get_path(doc, path):
    cur = doc
    for part in path.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


def _set_path(doc, path, value):
    parts = path.split(".")
    cur = doc
    for part in parts[:-1]:
        cur = cur.setdefault(part, {})
    cur[parts[-1]] = value


def _matches(doc, query):
    for k, v in query.items():
        if _get_path(doc, k) != v:
            return False
    return True


class _FakeDb:
    def __init__(self):
        self.career_messages = _FakeCareerMessages()


@pytest.mark.asyncio
async def test_quick_reply_is_persisted_with_system_auto_reply():
    db = _FakeDb()
    msg = await career_messages.create_career_message(
        db,
        artist_id="artist-1",
        message_type=MT.SYSTEM_WELCOME,
        sender_name="Rising Star Guide",
        sender_type="system",
        body="Bem-vindo.",
        created_week=1,
    )
    result = await career_messages.dispatch_message_action(
        db,
        "artist-1",
        msg["id"],
        MT.ACTION_READ,
        {"quick_reply_text": "Me explica o proximo passo."},
    )
    turns = result["message"]["metadata"]["thread_messages"]
    assert turns[0]["sender"] == "player"
    assert "Me explica" in turns[0]["body"]
    assert turns[1]["sender"] == "system"
    assert "componha uma música" in turns[1]["body"]
    assert result["message"]["read"] is True


@pytest.mark.asyncio
async def test_system_notice_once_suppresses_duplicate_event_key():
    db = _FakeDb()
    first = await career_messages.create_system_notice_once(
        db,
        artist_id="artist-1",
        event_key="weekly_results:2",
        body="Semana 2 processada.",
        created_week=2,
        metadata={"source_system": "weekly_report"},
    )
    second = await career_messages.create_system_notice_once(
        db,
        artist_id="artist-1",
        event_key="weekly_results:2",
        body="Semana 2 processada outra vez.",
        created_week=2,
        metadata={"source_system": "weekly_report"},
    )
    assert first.get("suppressed") is not True
    assert second["suppressed"] is True
    assert second["reason"] == "duplicate_event_key"
    assert len(db.career_messages.docs) == 1
