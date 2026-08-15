"""Rising Star: Music Mogul - Backend Regression Suite.

Validates the full game loop end-to-end against the public API endpoint.
Each test class targets a specific subsystem (game state, composition,
recording, releases, advance-week, charts, social, finances, etc.).

Run:
    pytest /app/backend/tests/test_rising_star_backend.py -v \
        --junitxml=/app/test_reports/pytest/pytest_results.xml
"""
import os
import math
import time
import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    # fallback: read from frontend/.env if env var not exported
    try:
        with open("/app/frontend/.env") as f:
            for line in f:
                if line.startswith("EXPO_PUBLIC_BACKEND_URL"):
                    BASE_URL = line.split("=", 1)[1].strip().strip('"').rstrip("/")
                    break
    except Exception:
        pass

API = f"{BASE_URL}/api"


# ---------- helpers ----------
def _no_mongo_id(obj):
    """Recursively confirm no '_id' key and no NaN floats are present."""
    if isinstance(obj, dict):
        assert "_id" not in obj, f"Mongo _id leaked: {list(obj)[:5]}"
        for v in obj.values():
            _no_mongo_id(v)
    elif isinstance(obj, list):
        for v in obj:
            _no_mongo_id(v)
    elif isinstance(obj, float):
        assert not math.isnan(obj), "NaN value in payload"


@pytest.fixture(scope="session")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="session")
def artist(session):
    """Create a fresh artist used across the entire suite."""
    payload = {"stage_name": "TEST_Star", "genre": "Pop"}
    r = session.post(f"{API}/game/init", json=payload, timeout=30)
    assert r.status_code == 200, r.text
    data = r.json()
    assert "artist" in data and "state" in data
    _no_mongo_id(data)
    yield data
    # teardown: reset
    try:
        session.post(f"{API}/game/reset/{data['artist']['id']}", timeout=15)
    except Exception:
        pass


# ============================================================
# 1) GAME INIT + STATE
# ============================================================
class TestGameInit:
    def test_init_creates_artist_and_state(self, artist):
        a, s = artist["artist"], artist["state"]
        assert a["stage_name"] == "TEST_Star"
        assert a["primary_genre"] == "Pop"
        assert s["week"] == 1
        assert s["money"] == 5000
        assert 0 <= s["energy"] <= 100
        assert 0 <= s["inspiration"] <= 100

    def test_init_seeds_npcs(self, session, artist):
        r = session.get(f"{API}/npcs/{artist['artist']['id']}", timeout=15)
        assert r.status_code == 200
        npcs = r.json()
        _no_mongo_id(npcs)
        assert len(npcs) >= 5, f"Expected NPC seed >=5, got {len(npcs)}"

    def test_init_creates_welcome_message(self, session, artist):
        r = session.get(f"{API}/messages/{artist['artist']['id']}", timeout=15)
        assert r.status_code == 200
        msgs = r.json()
        _no_mongo_id(msgs)
        assert any("Bem-vindo" in m.get("content", "") for m in msgs)

    def test_init_creates_initial_news(self, session, artist):
        r = session.get(f"{API}/news/{artist['artist']['id']}", timeout=15)
        assert r.status_code == 200
        news = r.json()
        _no_mongo_id(news)
        assert len(news) >= 1

    def test_game_state_endpoint(self, session, artist):
        r = session.get(f"{API}/game/state/{artist['artist']['id']}", timeout=15)
        assert r.status_code == 200
        data = r.json()
        _no_mongo_id(data)
        for k in ("money", "energy", "inspiration"):
            assert isinstance(data["state"][k], (int, float))

    def test_game_state_404(self, session):
        r = session.get(f"{API}/game/state/non-existent-id", timeout=10)
        assert r.status_code == 404


# ============================================================
# 2) COMPOSE
# ============================================================
class TestCompose:
    def test_title_suggest(self, session):
        r = session.get(f"{API}/songs/title-suggest", params={"genre": "Pop"}, timeout=40)
        assert r.status_code == 200
        title = r.json().get("title", "")
        assert title and len(title) <= 40

    def test_compose_song(self, session, artist):
        aid = artist["artist"]["id"]
        # Pre-check energy
        before = session.get(f"{API}/game/state/{aid}").json()["state"]
        r = session.post(f"{API}/songs/compose", json={
            "artist_id": aid, "title": "TEST_Echoes", "genre": "Pop", "concept": "noite"
        }, timeout=20)
        assert r.status_code == 200, r.text
        song = r.json()
        _no_mongo_id(song)
        assert song["stage"] == "composed"
        assert song["composition_quality"] >= 5
        assert song["title"] == "TEST_Echoes"
        # Energy/inspiration decreased
        after = session.get(f"{API}/game/state/{aid}").json()["state"]
        assert after["energy"] <= before["energy"] - 10 + 0.01
        assert after["inspiration"] <= before["inspiration"] - 8 + 0.01
        # Save id for downstream
        pytest.composed_song_id = song["id"]


# ============================================================
# 3) RECORD
# ============================================================
class TestRecord:
    def test_record_song(self, session, artist):
        sid = getattr(pytest, "composed_song_id", None)
        assert sid, "Compose test must run first"
        aid = artist["artist"]["id"]
        before_state = session.get(f"{API}/game/state/{aid}").json()["state"]
        r = session.post(f"{API}/songs/record", json={
            "artist_id": aid, "song_id": sid, "studio": "local", "producer": "self"
        }, timeout=20)
        assert r.status_code == 200, r.text
        song = r.json()
        _no_mongo_id(song)
        assert song["stage"] == "recorded"
        assert song["recording_quality"] > 0
        assert song["production_quality"] > 0
        assert song["final_quality"] > 0

        # Cost deducted (studio local=500 + self=0 = 500)
        after_state = session.get(f"{API}/game/state/{aid}").json()["state"]
        assert before_state["money"] - after_state["money"] == pytest.approx(500, abs=1)

        # Expense transaction created
        fin = session.get(f"{API}/finances/{aid}").json()
        assert any(t["type"] == "expense" and "Gravação" in t["reason"] for t in fin["transactions"])

    def test_record_already_recorded_rejected(self, session, artist):
        sid = pytest.composed_song_id
        aid = artist["artist"]["id"]
        r = session.post(f"{API}/songs/record", json={
            "artist_id": aid, "song_id": sid, "studio": "local", "producer": "self"
        }, timeout=15)
        assert r.status_code == 400


# ============================================================
# 4) RELEASES
# ============================================================
class TestReleases:
    def test_release_validation_single_needs_one_track(self, session, artist):
        aid = artist["artist"]["id"]
        r = session.post(f"{API}/releases/create", json={
            "artist_id": aid, "release_type": "single", "title": "TEST_S",
            "genre": "Pop", "tracks": [], "platforms": ["Streamify"], "is_draft": True,
        }, timeout=15)
        assert r.status_code == 400

    def test_release_validation_ep_track_range(self, session, artist):
        aid = artist["artist"]["id"]
        r = session.post(f"{API}/releases/create", json={
            "artist_id": aid, "release_type": "ep", "title": "TEST_EP",
            "genre": "Pop", "tracks": [{"song_id": "x", "order": 1}],
            "platforms": ["Streamify"], "is_draft": True,
        }, timeout=15)
        assert r.status_code == 400

    def test_release_create_single(self, session, artist):
        aid = artist["artist"]["id"]
        sid = pytest.composed_song_id
        r = session.post(f"{API}/releases/create", json={
            "artist_id": aid,
            "release_type": "single",
            "title": "TEST_Debut",
            "genre": "Pop",
            "description": "first single",
            "explicit": False,
            "tracks": [{"song_id": sid, "order": 1}],
            "platforms": ["Streamify", "Apple Sound"],
            "marketing_regions": [],
            "marketing_channels": [],
            "is_draft": False,
        }, timeout=60)
        assert r.status_code == 200, r.text
        rel = r.json()
        _no_mongo_id(rel)
        assert rel["status"] == "released"
        assert rel["release_type"] == "single"
        assert len(rel["tracks"]) == 1
        pytest.release_id = rel["id"]

    def test_release_single_cant_repeat(self, session, artist):
        """Same song cannot be released as single again."""
        aid = artist["artist"]["id"]
        sid = pytest.composed_song_id
        r = session.post(f"{API}/releases/create", json={
            "artist_id": aid, "release_type": "single", "title": "TEST_Repeat",
            "genre": "Pop", "tracks": [{"song_id": sid, "order": 1}],
            "platforms": ["Streamify"], "is_draft": True,
        }, timeout=15)
        assert r.status_code == 400

    def test_release_duplicate_tracks_rejected(self, session, artist):
        aid = artist["artist"]["id"]
        sid = pytest.composed_song_id
        r = session.post(f"{API}/releases/create", json={
            "artist_id": aid, "release_type": "ep", "title": "TEST_Dup",
            "genre": "Pop",
            "tracks": [{"song_id": sid, "order": 1}, {"song_id": sid, "order": 2}],
            "platforms": ["Streamify"], "is_draft": True,
        }, timeout=15)
        assert r.status_code == 400

    def test_get_release_by_id(self, session):
        rid = pytest.release_id
        r = session.get(f"{API}/release/{rid}", timeout=15)
        assert r.status_code == 200
        data = r.json()
        _no_mongo_id(data)
        assert data["id"] == rid

    def test_list_releases(self, session, artist):
        r = session.get(f"{API}/releases/{artist['artist']['id']}", timeout=15)
        assert r.status_code == 200
        arr = r.json()
        _no_mongo_id(arr)
        assert any(rel["id"] == pytest.release_id for rel in arr)


# ============================================================
# 5) ADVANCE WEEK
# ============================================================
class TestAdvanceWeek:
    def test_advance_week(self, session, artist):
        aid = artist["artist"]["id"]
        before = session.get(f"{API}/game/state/{aid}").json()["state"]
        r = session.post(f"{API}/game/advance-week/{aid}", timeout=90)
        assert r.status_code == 200, r.text
        data = r.json()
        _no_mongo_id(data)
        assert data["week"] == before["week"] + 1
        assert data["weekly_streams"] >= 0
        # Energy/inspiration replenished but capped
        after = session.get(f"{API}/game/state/{aid}").json()["state"]
        assert after["week"] == before["week"] + 1
        assert 0 <= after["energy"] <= 100
        assert 0 <= after["inspiration"] <= 100

    def test_weekly_report_created(self, session, artist):
        r = session.get(f"{API}/weekly-reports/{artist['artist']['id']}", timeout=15)
        assert r.status_code == 200
        reports = r.json()
        _no_mongo_id(reports)
        assert len(reports) >= 1

    def test_charts_populated_global_hot_100(self, session, artist):
        r = session.get(f"{API}/charts/{artist['artist']['id']}",
                        params={"chart": "Global Hot 100"}, timeout=15)
        assert r.status_code == 200
        data = r.json()
        _no_mongo_id(data)
        assert data["week"] >= 1
        # ensure sorted
        positions = [e["position"] for e in data["entries"]]
        assert positions == sorted(positions)

    def test_charts_artist_100(self, session, artist):
        r = session.get(f"{API}/charts/{artist['artist']['id']}",
                        params={"chart": "Artist 100"}, timeout=15)
        assert r.status_code == 200
        data = r.json()
        assert len(data["entries"]) >= 1


# ============================================================
# 6) SOCIAL
# ============================================================
class TestSocial:
    def test_social_post_create(self, session, artist):
        aid = artist["artist"]["id"]
        r = session.post(f"{API}/social/post", json={
            "artist_id": aid, "platform": "pulse",
            "content": "TEST_post hello fans", "post_type": "text"
        }, timeout=15)
        assert r.status_code == 200, r.text
        post = r.json()
        _no_mongo_id(post)
        assert post["platform"] == "pulse"
        assert post["likes"] >= 0

    def test_social_feed(self, session, artist):
        # wait briefly for async AI replies
        time.sleep(8)
        r = session.get(f"{API}/social/feed/{artist['artist']['id']}",
                        params={"platform": "pulse"}, timeout=15)
        assert r.status_code == 200
        data = r.json()
        _no_mongo_id(data)
        assert "posts" in data and "comments" in data
        assert len(data["posts"]) >= 1


# ============================================================
# 7) ANALYTICS / FINANCES / NPCs / NEWS / MESSAGES
# ============================================================
class TestReadEndpoints:
    def test_analytics(self, session, artist):
        r = session.get(f"{API}/analytics/{artist['artist']['id']}", timeout=15)
        assert r.status_code == 200
        data = r.json()
        _no_mongo_id(data)
        for k in ("total_streams", "weekly_streams", "monthly_listeners",
                  "fans", "top_songs", "platform_breakdown",
                  "region_breakdown", "releases_count"):
            assert k in data

    def test_finances(self, session, artist):
        r = session.get(f"{API}/finances/{artist['artist']['id']}", timeout=15)
        assert r.status_code == 200
        data = r.json()
        _no_mongo_id(data)
        for k in ("balance", "total_income", "total_expense",
                  "weekly_income", "weekly_expense", "profit", "transactions"):
            assert k in data
        # Must include initial 5000 bonus + expense
        assert data["total_income"] >= 5000

    def test_news_after_advance(self, session, artist):
        r = session.get(f"{API}/news/{artist['artist']['id']}", timeout=15)
        assert r.status_code == 200
        news = r.json()
        _no_mongo_id(news)
        assert len(news) >= 1

    def test_messages(self, session, artist):
        r = session.get(f"{API}/messages/{artist['artist']['id']}", timeout=15)
        assert r.status_code == 200
        msgs = r.json()
        _no_mongo_id(msgs)
        assert len(msgs) >= 1

    def test_npcs(self, session, artist):
        r = session.get(f"{API}/npcs/{artist['artist']['id']}", timeout=15)
        assert r.status_code == 200
        npcs = r.json()
        _no_mongo_id(npcs)
        assert len(npcs) >= 5


# ============================================================
# 8) RESET
# ============================================================
class TestReset:
    def test_reset_clears_all(self, session, artist):
        aid = artist["artist"]["id"]
        r = session.post(f"{API}/game/reset/{aid}", timeout=15)
        assert r.status_code == 200 and r.json().get("ok") is True
        # state should now 404
        r2 = session.get(f"{API}/game/state/{aid}", timeout=10)
        assert r2.status_code == 404
        # npcs/messages empty
        for ep in ("npcs", "messages", "news", "weekly-reports"):
            rr = session.get(f"{API}/{ep}/{aid}", timeout=10)
            if rr.status_code == 200:
                assert rr.json() == [] or rr.json() == {} or len(rr.json()) == 0
