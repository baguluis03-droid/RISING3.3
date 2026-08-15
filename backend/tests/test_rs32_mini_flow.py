"""Rising Star 3.2 — Runtime Validation Pass (mini game flow).

Runtime-only validation: init → compose → record → release → advance-week →
charts → streamify. Read-only intent; only writes to TEST_-prefixed artist
so /api/saves cleanup already ignores it.
"""
import os
import time
import pytest
import requests

BASE_URL = (
    os.environ.get("EXPO_PUBLIC_BACKEND_URL")
    or os.environ.get("EXPO_BACKEND_URL")
    or "http://localhost:8001"
).rstrip("/")
API = f"{BASE_URL}/api"


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def flow_state(session):
    """Create a fresh TEST_ artist for the whole flow and share ids."""
    ts = int(time.time())
    r = session.post(
        f"{API}/game/init",
        json={"stage_name": f"TEST_RS32MF_{ts}", "genre": "Pop", "home_market": "Brazil"},
        timeout=30,
    )
    assert r.status_code == 200, f"init failed: {r.status_code} {r.text[:400]}"
    body = r.json()
    aid = (body.get("artist") or {}).get("id") or body.get("artist_id")
    assert aid, f"No artist id in init response: {body}"
    return {"artist_id": aid, "song_id": None, "release_id": None}


# ---------- compose ----------
class TestCompose:
    def test_compose_song(self, session, flow_state):
        payload = {
            "artist_id": flow_state["artist_id"],
            "title": "Runtime Anthem",
            "genre": "Pop",
            "concept": "A test song for runtime validation.",
        }
        r = session.post(f"{API}/songs/compose", json=payload, timeout=30)
        assert r.status_code == 200, r.text[:400]
        song = r.json()
        assert song.get("id"), f"No song id: {song}"
        assert song.get("stage") == "composed"
        flow_state["song_id"] = song["id"]


# ---------- record ----------
class TestRecord:
    def test_record_song(self, session, flow_state):
        assert flow_state["song_id"], "compose must run first"
        payload = {
            "artist_id": flow_state["artist_id"],
            "song_id": flow_state["song_id"],
            "studio": "home",       # cost 0
            "producer": "self",     # cost 0
        }
        r = session.post(f"{API}/songs/record", json=payload, timeout=30)
        assert r.status_code == 200, r.text[:400]
        song = r.json()
        assert song.get("stage") == "recorded", song


# ---------- release ----------
class TestRelease:
    def test_create_single(self, session, flow_state):
        assert flow_state["song_id"], "record must run first"
        payload = {
            "artist_id": flow_state["artist_id"],
            "release_type": "single",
            "title": "Runtime Anthem (Single)",
            "genre": "Pop",
            "description": "runtime test single",
            "explicit": False,
            "tracks": [{"song_id": flow_state["song_id"], "order": 1}],
            "platforms": ["Streamify"],
            "marketing_regions": ["Brazil"],
            "marketing_channels": [],
        }
        r = session.post(f"{API}/releases/create", json=payload, timeout=60)
        assert r.status_code == 200, r.text[:400]
        rel = r.json()
        rid = rel.get("id") or (rel.get("release") or {}).get("id")
        assert rid, f"No release id: {rel}"
        flow_state["release_id"] = rid


# ---------- advance week + charts ----------
class TestAdvanceAndCharts:
    def test_advance_week(self, session, flow_state):
        r = session.post(
            f"{API}/game/advance-week/{flow_state['artist_id']}", timeout=60
        )
        assert r.status_code == 200, r.text[:400]

    def test_charts_ok(self, session, flow_state):
        r = session.get(f"{API}/charts/{flow_state['artist_id']}", timeout=25)
        assert r.status_code == 200, r.text[:400]


# ---------- streamify + world artist page ----------
class TestStreamify:
    def test_streamify_release(self, session, flow_state):
        assert flow_state["release_id"], "release must run first"
        r = session.get(
            f"{API}/streamify/release/{flow_state['release_id']}", timeout=25
        )
        assert r.status_code == 200, r.text[:400]

    def test_world_artist_page(self, session, flow_state):
        r = session.get(
            f"{API}/world/artist-page/{flow_state['artist_id']}", timeout=25
        )
        assert r.status_code == 200, r.text[:400]


# ---------- billbowl home stays healthy ----------
class TestBillbowlHome:
    def test_billbowl_home(self, session, flow_state):
        r = session.get(
            f"{API}/billbowl/{flow_state['artist_id']}/home", timeout=25
        )
        assert r.status_code == 200, r.text[:400]
