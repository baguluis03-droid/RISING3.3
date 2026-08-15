"""Billbowl Cover Story — 1-char interview + editorial congrats message.

Coverage:
- POST /api/billbowl/{aid}/cover-pending/publish SUCCEEDS with 1-char answers.
- POST publish FAILS 400 with the localized message when any answer is
  empty/whitespace-only.
- After a successful publish, career_messages has exactly ONE
  message_type='billbowl_cover_congrats' with sender_name='Billbowl Editorial',
  metadata.cover_cycle == current cycle_index, body in the 10 official
  variations (BILLBOWL_COVER_CONGRATS_MESSAGES).
- Republish on same cover_cycle does NOT duplicate the congrats.
- NPC cover path (dev_force_player_cover replaces cover_story but does NOT go
  through publish_player_cover) → confirm no billbowl_cover_congrats message
  is inserted by that path. Also directly exercise _publish_npc_cover_for_week
  and check the same.
"""
import os
import sys
import time
import pytest
import requests
pymongo = pytest.importorskip("pymongo", reason="requires MongoDB integration dependencies")
MongoClient = pymongo.MongoClient
from dotenv import load_dotenv

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")

from billbowl_v1 import (  # noqa: E402
    BILLBOWL_COVER_CONGRATS_MESSAGES,
    _cycle_index,
    _pick_cover_congrats_message,
)

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "").strip('"').rstrip("/")
if not BASE_URL:
    pytest.skip("requires EXPO_PUBLIC_BACKEND_URL", allow_module_level=True)

MONGO_URL = os.environ["MONGO_URL"].strip('"')
DB_NAME = os.environ["DB_NAME"].strip('"')


@pytest.fixture(scope="module")
def api():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def mongo():
    client = MongoClient(MONGO_URL)
    yield client[DB_NAME]
    client.close()


@pytest.fixture(scope="module")
def artist_id(api, mongo):
    payload = {
        "stage_name": f"TEST_BBCONGRATS_{int(time.time())}",
        "genre": "Pop",
        "home_market": "USA",
        "is_test": True,
    }
    r = api.post(f"{BASE_URL}/api/game/init", json=payload, timeout=60)
    assert r.status_code == 200, f"init failed: {r.status_code} {r.text[:300]}"
    aid = r.json()["artist"]["id"]
    yield aid


def _cleanup_bb(mongo, aid):
    mongo.billbowl_cover_invites.delete_many({"artist_id": aid})
    mongo.billbowl_articles.delete_many({"artist_id": aid})
    mongo.career_messages.delete_many({"artist_id": aid})


def _set_week(mongo, aid, week):
    mongo.game_states.update_one(
        {"artist_id": aid}, {"$set": {"week": int(week)}}
    )


def _bootstrap_ready_invite(api, mongo, aid, answers):
    """Fresh invite → accept → update pending with theme/template/answers."""
    _cleanup_bb(mongo, aid)
    _set_week(mongo, aid, 2)  # active week in cycle 1
    r = api.post(
        f"{BASE_URL}/api/billbowl/{aid}/dev/cover-invite", timeout=60
    )
    assert r.status_code == 200, f"dev invite failed: {r.text[:300]}"
    r = api.post(
        f"{BASE_URL}/api/billbowl/{aid}/cover-invite/respond",
        json={"accept": True}, timeout=30
    )
    assert r.status_code == 200, f"accept failed: {r.text[:300]}"
    payload = {
        "selected_theme": "classic_black_gold",
        "selected_template": "billbowl_top_logo",
        "interview_answers": answers,
    }
    r = api.post(
        f"{BASE_URL}/api/billbowl/{aid}/cover-pending",
        json=payload, timeout=30
    )
    assert r.status_code == 200, f"pending update failed: {r.text[:300]}"


# ---------------------------------------------------------------------------
# 1. Publish succeeds with 1-char (post-trim) answers
# ---------------------------------------------------------------------------
class TestPublishOneChar:
    def test_publish_succeeds_with_single_char_answers(self, api, mongo, artist_id):
        _bootstrap_ready_invite(
            api, mongo, artist_id,
            {"q1": "a", "q2": "b", "q3": "ok", "q4": "sim", "q5": "x"},
        )
        r = api.post(
            f"{BASE_URL}/api/billbowl/{artist_id}/cover-pending/publish",
            timeout=60,
        )
        assert r.status_code == 200, f"publish failed: {r.status_code} {r.text[:400]}"
        body = r.json()
        assert body.get("ok") is True
        art = body.get("article")
        assert art and art.get("category") == "cover_story"
        assert art.get("is_player_cover") is True

    def test_publish_congrats_message_created(self, api, mongo, artist_id):
        # Uses state from prior test — invite is already 'published'.
        cycle = _cycle_index(2)
        docs = list(mongo.career_messages.find(
            {"artist_id": artist_id,
             "message_type": "billbowl_cover_congrats"}
        ))
        assert len(docs) == 1, (
            f"expected exactly 1 congrats msg, got {len(docs)}"
        )
        d = docs[0]
        assert d.get("sender_name") == "Billbowl Editorial"
        assert d.get("metadata", {}).get("cover_cycle") == cycle
        assert d.get("body") in BILLBOWL_COVER_CONGRATS_MESSAGES, (
            f"body not in official variations: {d.get('body')!r}"
        )
        # Stable pick
        expected = _pick_cover_congrats_message(artist_id, cycle)
        assert d.get("body") == expected, "body not stable seed pick"

    def test_republish_does_not_duplicate_congrats(self, api, mongo, artist_id):
        # Invite status is 'published' — second call must raise 400, but the
        # important assertion is that count stays at 1.
        r = api.post(
            f"{BASE_URL}/api/billbowl/{artist_id}/cover-pending/publish",
            timeout=60,
        )
        # Either 400 (expected since invite already published) OR 200 (no-op).
        assert r.status_code in (200, 400), r.text[:300]
        count = mongo.career_messages.count_documents(
            {"artist_id": artist_id,
             "message_type": "billbowl_cover_congrats"}
        )
        assert count == 1, f"congrats duplicated: {count}"


# ---------------------------------------------------------------------------
# 2. Publish fails 400 when any answer is empty/whitespace
# ---------------------------------------------------------------------------
class TestPublishEmptyAnswerRejected:
    @pytest.mark.parametrize(
        "bad",
        [
            {"q1": "", "q2": "b", "q3": "c", "q4": "d", "q5": "e"},
            {"q1": "   ", "q2": "b", "q3": "c", "q4": "d", "q5": "e"},
            {"q1": "\t\n", "q2": "b", "q3": "c", "q4": "d", "q5": "e"},
            # completely missing key
            {"q2": "b", "q3": "c", "q4": "d", "q5": "e"},
        ],
    )
    def test_publish_rejects_blank_answer(self, api, mongo, artist_id, bad):
        _bootstrap_ready_invite(api, mongo, artist_id, bad)
        r = api.post(
            f"{BASE_URL}/api/billbowl/{artist_id}/cover-pending/publish",
            timeout=60,
        )
        assert r.status_code == 400, (
            f"expected 400 for {bad}, got {r.status_code} {r.text[:200]}"
        )
        detail = (r.json() or {}).get("detail", "")
        assert detail == "Responda todas as perguntas para publicar a capa.", (
            f"unexpected 400 detail: {detail!r}"
        )
        # No congrats should have been inserted for this failed publish attempt.
        count = mongo.career_messages.count_documents(
            {"artist_id": artist_id,
             "message_type": "billbowl_cover_congrats"}
        )
        assert count == 0, (
            f"congrats leaked on failed publish: {count}"
        )


# ---------------------------------------------------------------------------
# 3. NPC path must NOT create billbowl_cover_congrats messages
# ---------------------------------------------------------------------------
class TestNpcPathNoCongrats:
    def test_dev_force_player_cover_does_not_add_congrats(
        self, api, mongo, artist_id
    ):
        # dev_force_player_cover bypasses publish_player_cover and is
        # therefore essentially the "NPC / editorial" bypass — verify no
        # congrats message is inserted.
        _cleanup_bb(mongo, artist_id)
        _set_week(mongo, artist_id, 2)
        r = api.post(
            f"{BASE_URL}/api/billbowl/{artist_id}/dev/player-cover",
            timeout=60,
        )
        assert r.status_code == 200, r.text[:300]
        count = mongo.career_messages.count_documents(
            {"artist_id": artist_id,
             "message_type": "billbowl_cover_congrats"}
        )
        assert count == 0, (
            f"dev/player-cover (NPC bypass) leaked congrats: {count}"
        )

    def test_publish_npc_cover_for_week_direct_no_congrats(
        self, mongo, artist_id
    ):
        """Directly exercise _publish_npc_cover_for_week (async) via the
        motor driver — same DB used by the app."""
        import asyncio
        import motor.motor_asyncio
        from billbowl_v1 import _publish_npc_cover_for_week

        mongo.billbowl_cover_invites.delete_many({"artist_id": artist_id})
        mongo.billbowl_articles.delete_many({"artist_id": artist_id})
        mongo.career_messages.delete_many({"artist_id": artist_id})

        async def _run():
            client = motor.motor_asyncio.AsyncIOMotorClient(MONGO_URL)
            db = client[DB_NAME]
            try:
                await _publish_npc_cover_for_week(db, artist_id, week=2)
            finally:
                client.close()

        asyncio.run(_run())

        count = mongo.career_messages.count_documents(
            {"artist_id": artist_id,
             "message_type": "billbowl_cover_congrats"}
        )
        assert count == 0, (
            f"NPC cover path leaked congrats: {count}"
        )


# ---------------------------------------------------------------------------
# 4. Sanity — pool has 10 variations, stable pick
# ---------------------------------------------------------------------------
class TestPoolSanity:
    def test_pool_has_10_variations(self):
        assert len(BILLBOWL_COVER_CONGRATS_MESSAGES) == 10

    def test_stable_pick(self):
        a = _pick_cover_congrats_message("artist-X", 3)
        b = _pick_cover_congrats_message("artist-X", 3)
        assert a == b
        assert a in BILLBOWL_COVER_CONGRATS_MESSAGES
