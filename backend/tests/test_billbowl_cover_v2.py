"""Billbowl Cover Story V2 — 8-week cycle + Magazine Cover + Player Test Flow.

Coverage:
- Backend cadence math: _cycle_index, _week_in_cycle, _is_cover_active_week
  for weeks 1..17.
- POST /api/billbowl/{aid}/regenerate creates a cover only during weeks 1–4
  of a cycle; NOT during weeks 5–8; and is idempotent within the same cycle.
- GET /api/billbowl/{aid}/home exposes active_cover_story only during weeks
  1–4 and returns cover_active/cover_cycle/week_in_cycle/... fields.
- Home 'articles' list never contains the active cover_story (dedup), and
  contains no cover_story during cooldown weeks either.
- POST /api/billbowl/{aid}/dev/player-cover creates a permanent player cover
  with magazine_cover fields populated; calling it twice does NOT duplicate.
- Retention: NPC cover from prior cycles (permanent=false) is deleted when a
  new cycle snapshot runs; player covers (permanent=true) are preserved.
"""
import os
import sys
import time
import pytest
import requests
pymongo = pytest.importorskip("pymongo", reason="requires MongoDB integration dependencies")
MongoClient = pymongo.MongoClient

# Import cycle math directly from backend module for pure-math tests.
sys.path.insert(0, "/app/backend")
from billbowl_v1 import (  # noqa: E402
    _cycle_index,
    _week_in_cycle,
    _is_cover_active_week,
    _cover_active_range,
)

BASE_URL = (os.environ.get("EXPO_PUBLIC_BACKEND_URL") or "").rstrip("/")
if not BASE_URL:
    pytest.skip("requires EXPO_PUBLIC_BACKEND_URL", allow_module_level=True)

MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
DB_NAME = os.environ.get("DB_NAME", "test_database")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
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
        "stage_name": f"TEST_BBCOVERV2_{int(time.time())}",
        "genre": "Pop",
        "home_market": "USA",
        "is_test": True,
    }
    r = api.post(f"{BASE_URL}/api/game/init", json=payload, timeout=60)
    assert r.status_code == 200, f"init failed: {r.status_code} {r.text[:300]}"
    aid = r.json()["artist"]["id"]
    yield aid
    # Cleanup after all tests
    try:
        api.delete(f"{BASE_URL}/api/saves/test-cleanup", timeout=30)
    except Exception:
        pass


def set_week(mongo, aid, week: int):
    mongo.game_states.update_one({"artist_id": aid}, {"$set": {"week": int(week)}})


def clear_billbowl(mongo, aid):
    mongo.billbowl_articles.delete_many({"artist_id": aid})
    mongo.billbowl_chart_entries.delete_many({"artist_id": aid})
    mongo.billbowl_chart_history.delete_many({"artist_id": aid})


# ---------------------------------------------------------------------------
# 1. Cycle math (pure)
# ---------------------------------------------------------------------------
class TestCycleMath:
    def test_cycle_index_progression(self):
        # weeks 1..8 -> cycle 1; 9..16 -> cycle 2; 17 -> cycle 3
        for w in range(1, 9):
            assert _cycle_index(w) == 1, f"week {w} should be cycle 1"
        for w in range(9, 17):
            assert _cycle_index(w) == 2, f"week {w} should be cycle 2"
        assert _cycle_index(17) == 3

    def test_week_in_cycle(self):
        # week 1 -> 1, week 8 -> 8, week 9 -> 1, week 17 -> 1
        assert _week_in_cycle(1) == 1
        assert _week_in_cycle(4) == 4
        assert _week_in_cycle(5) == 5
        assert _week_in_cycle(8) == 8
        assert _week_in_cycle(9) == 1
        assert _week_in_cycle(16) == 8
        assert _week_in_cycle(17) == 1

    def test_is_cover_active_weeks(self):
        active_weeks = [1, 2, 3, 4, 9, 10, 11, 12, 17]
        cooldown_weeks = [5, 6, 7, 8, 13, 14, 15, 16]
        for w in active_weeks:
            assert _is_cover_active_week(w) is True, f"week {w} should be active"
        for w in cooldown_weeks:
            assert _is_cover_active_week(w) is False, f"week {w} should be cooldown"

    def test_cover_active_range(self):
        assert _cover_active_range(1) == (1, 4)
        assert _cover_active_range(4) == (1, 4)
        assert _cover_active_range(9) == (9, 12)
        assert _cover_active_range(17) == (17, 20)


# ---------------------------------------------------------------------------
# 2. Home + regenerate behavior across cycle weeks
# ---------------------------------------------------------------------------
class TestCoverCadence:
    def test_active_week_creates_cover(self, api, mongo, artist_id):
        # Fresh state at week 2 (in active window of cycle 1).
        clear_billbowl(mongo, artist_id)
        set_week(mongo, artist_id, 2)
        r = api.post(f"{BASE_URL}/api/billbowl/{artist_id}/regenerate", timeout=60)
        assert r.status_code == 200, r.text[:300]
        # Now fetch home
        h = api.get(f"{BASE_URL}/api/billbowl/{artist_id}/home", timeout=30).json()
        assert h["cover_active"] is True
        assert h["cover_cycle"] == 1
        assert h["week_in_cycle"] == 2
        assert h["cover_active_from_week"] == 1
        assert h["cover_active_until_week"] == 4
        assert h["active_cover_story"] is not None, (
            "Cover should exist in active week"
        )
        cover = h["active_cover_story"]
        assert cover.get("category") == "cover_story"
        assert cover.get("cover_cycle") == 1
        assert "magazine_cover" in cover and cover["magazine_cover"]
        # Articles list must NOT contain the cover_story (deduped)
        for a in h.get("articles", []):
            assert a.get("id") != cover.get("id"), "cover leaked into articles list"
            assert a.get("category") != "cover_story", (
                "cover_story leaked into articles list"
            )

    def test_regenerate_idempotent_same_cycle(self, api, mongo, artist_id):
        # Already have a cover from previous test; call regenerate again at week 3
        set_week(mongo, artist_id, 3)
        r = api.post(f"{BASE_URL}/api/billbowl/{artist_id}/regenerate", timeout=60)
        assert r.status_code == 200
        count = mongo.billbowl_articles.count_documents(
            {"artist_id": artist_id, "category": "cover_story", "cover_cycle": 1}
        )
        assert count == 1, f"expected 1 cover in cycle 1, got {count}"

    def test_cooldown_week_no_cover(self, api, mongo, artist_id):
        # Move to week 6 (cooldown of cycle 1)
        # First delete any existing cover in cycle 1 so retention logic doesn't
        # keep it (we want fresh snapshot at week 6).
        clear_billbowl(mongo, artist_id)
        set_week(mongo, artist_id, 6)
        r = api.post(f"{BASE_URL}/api/billbowl/{artist_id}/regenerate", timeout=60)
        assert r.status_code == 200
        # Home should report cover_active False and no active_cover_story
        h = api.get(f"{BASE_URL}/api/billbowl/{artist_id}/home", timeout=30).json()
        assert h["cover_active"] is False
        assert h["week_in_cycle"] == 6
        assert h["cover_cycle"] == 1
        assert h.get("active_cover_story") in (None, {}), (
            f"active_cover_story leaked in cooldown: {h.get('active_cover_story')}"
        )
        # No cover_story should have been created for cycle 1 during cooldown.
        # (Only ensure no cover was inserted THIS cycle by _maybe_generate.)
        # More critical: articles list must not contain any cover_story either.
        for a in h.get("articles", []):
            assert a.get("category") != "cover_story", (
                "cover_story present in cooldown articles"
            )

    def test_new_cycle_creates_new_cover(self, api, mongo, artist_id):
        # Move to week 9 (cycle 2, active). This should be able to generate a
        # fresh cover_story for cycle 2, independent of cycle 1.
        clear_billbowl(mongo, artist_id)
        set_week(mongo, artist_id, 9)
        r = api.post(f"{BASE_URL}/api/billbowl/{artist_id}/regenerate", timeout=60)
        assert r.status_code == 200
        h = api.get(f"{BASE_URL}/api/billbowl/{artist_id}/home", timeout=30).json()
        assert h["cover_cycle"] == 2
        assert h["week_in_cycle"] == 1
        assert h["cover_active"] is True
        assert h["cover_active_from_week"] == 9
        assert h["cover_active_until_week"] == 12
        # Cover may or may not be generated depending on candidate availability
        # (fresh save has no player charts). Fallback candidate should kick in.
        assert h.get("active_cover_story") is not None, (
            "Cycle 2 active window should have a cover (fallback candidate)"
        )
        assert h["active_cover_story"]["cover_cycle"] == 2


# ---------------------------------------------------------------------------
# 3. Dev endpoint: player cover
# ---------------------------------------------------------------------------
class TestDevPlayerCover:
    def test_dev_creates_permanent_player_cover(self, api, mongo, artist_id):
        # Reset to week 2 (cycle 1 active window)
        clear_billbowl(mongo, artist_id)
        set_week(mongo, artist_id, 2)
        r = api.post(
            f"{BASE_URL}/api/billbowl/{artist_id}/dev/player-cover", timeout=60
        )
        assert r.status_code == 200, r.text[:300]
        body = r.json()
        assert body.get("ok") is True
        art = body.get("article")
        assert art is not None
        assert art.get("category") == "cover_story"
        assert art.get("is_player_cover") is True
        assert art.get("permanent") is True
        assert art.get("cover_cycle") == 1
        mc = art.get("magazine_cover")
        assert mc, "magazine_cover missing"
        assert mc.get("main_headline"), "main_headline missing"
        assert mc.get("issue_label"), "issue_label missing"
        assert isinstance(mc.get("cover_lines"), list) and len(mc["cover_lines"]) >= 1
        assert mc.get("cycle_index") == 1
        assert mc.get("active_from_week") == 1
        assert mc.get("active_until_week") == 4

    def test_dev_double_call_no_duplicate(self, api, mongo, artist_id):
        # After the previous test we already have 1 player cover in cycle 1.
        r = api.post(
            f"{BASE_URL}/api/billbowl/{artist_id}/dev/player-cover", timeout=60
        )
        assert r.status_code == 200
        count = mongo.billbowl_articles.count_documents(
            {
                "artist_id": artist_id,
                "category": "cover_story",
                "cover_cycle": 1,
            }
        )
        assert count == 1, f"expected exactly 1 cover after 2 dev calls, got {count}"

    def test_home_shows_dev_cover(self, api, artist_id):
        h = api.get(f"{BASE_URL}/api/billbowl/{artist_id}/home", timeout=30).json()
        assert h["active_cover_story"] is not None
        assert h["active_cover_story"]["is_player_cover"] is True
        assert h["active_cover_story"]["permanent"] is True


# ---------------------------------------------------------------------------
# 4. Retention: NPC covers rotate out, player covers preserved
# ---------------------------------------------------------------------------
class TestRetention:
    def test_npc_cover_from_prior_cycle_removed(self, api, mongo, artist_id):
        clear_billbowl(mongo, artist_id)
        # Insert a fake NPC cover from cycle 1
        mongo.billbowl_articles.insert_one(
            {
                "id": "fake-npc-cover-c1",
                "artist_id": artist_id,
                "category": "cover_story",
                "cover_cycle": 1,
                "week": 3,
                "permanent": False,
                "is_player_cover": False,
                "title": "Fake NPC Cover",
            }
        )
        # Move to week 9 (cycle 2 active) and regenerate — retention should drop
        # the cycle 1 NPC cover.
        set_week(mongo, artist_id, 9)
        r = api.post(f"{BASE_URL}/api/billbowl/{artist_id}/regenerate", timeout=60)
        assert r.status_code == 200
        remaining = mongo.billbowl_articles.count_documents(
            {"artist_id": artist_id, "id": "fake-npc-cover-c1"}
        )
        assert remaining == 0, "prior-cycle NPC cover was NOT removed"

    def test_player_cover_from_prior_cycle_preserved(self, api, mongo, artist_id):
        clear_billbowl(mongo, artist_id)
        # Insert a fake PLAYER cover from cycle 1 (permanent=True)
        mongo.billbowl_articles.insert_one(
            {
                "id": "fake-player-cover-c1",
                "artist_id": artist_id,
                "category": "cover_story",
                "cover_cycle": 1,
                "week": 3,
                "permanent": True,
                "is_player_cover": True,
                "title": "Fake Player Cover",
            }
        )
        # Move to week 9 (cycle 2 active) and regenerate
        set_week(mongo, artist_id, 9)
        r = api.post(f"{BASE_URL}/api/billbowl/{artist_id}/regenerate", timeout=60)
        assert r.status_code == 200
        remaining = mongo.billbowl_articles.count_documents(
            {"artist_id": artist_id, "id": "fake-player-cover-c1"}
        )
        assert remaining == 1, "player permanent cover was incorrectly removed"
