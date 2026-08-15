"""Messages Reality Pass regression tests.

Messages must not invent manager/label/tour/awards systems before those gameplay
systems exist. Festival/event messages became active in Sprint 3.0 because the
owning Events Agent and persistence system now exist.
"""
from pathlib import Path
import sys
import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import career_messages  # noqa: E402
import message_types as MT  # noqa: E402


class _FakeCollection:
    def __init__(self):
        self.inserted = []

    async def insert_one(self, doc):
        self.inserted.append(doc)
        return type("InsertResult", (), {"inserted_id": "fake"})()


class _FakeDb:
    def __init__(self):
        self.career_messages = _FakeCollection()


def test_welcome_is_system_guide_not_fake_manager():
    src = (BACKEND_DIR / "game_core_router.py").read_text(encoding="utf-8")
    assert 'sender_type="system"' in src
    assert 'sender_name="Rising Star Guide"' in src
    assert 'sender_type="manager"' not in src
    assert 'sender_name="Empresário"' not in src


def test_random_fake_industry_outreach_is_disabled():
    src = (BACKEND_DIR / "game_loop_router.py").read_text(encoding="utf-8")
    assert "generate_random_message" not in src
    assert "industry_outreach" not in src
    assert "Gravadora Aurora" not in src
    assert "Festival Sol" not in src
    assert "Produtor X" not in src
    assert "Empresário" not in src


@pytest.mark.asyncio
async def test_events_message_types_are_active_after_sprint_3_0():
    db = _FakeDb()
    result = await career_messages.create_career_message(
        db,
        artist_id="artist-1",
        message_type=MT.FESTIVAL_INVITE,
        sender_name="Festival Booking",
        sender_type="industry",
        body="A real Events Agent invitation.",
        created_week=2,
        metadata={"source_system": "events_agent", "event_id": "event-1"},
    )
    assert result.get("suppressed") is not True
    assert len(db.career_messages.inserted) == 1
    assert db.career_messages.inserted[0]["message_type"] == MT.FESTIVAL_INVITE


@pytest.mark.asyncio
async def test_existing_real_sources_can_still_create_messages():
    db = _FakeDb()
    result = await career_messages.create_career_message(
        db,
        artist_id="artist-1",
        message_type=MT.SYSTEM_WELCOME,
        sender_name="Rising Star Guide",
        sender_type="system",
        body="Welcome.",
        created_week=1,
    )
    assert result.get("suppressed") is not True
    assert len(db.career_messages.inserted) == 1
    assert db.career_messages.inserted[0]["sender_name"] == "Rising Star Guide"
