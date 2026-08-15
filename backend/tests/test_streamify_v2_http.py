"""HTTP-level regression tests against the live preview backend.

Mirrors test_streamify_v2_propagation.py but goes through the public
EXPO_PUBLIC_BACKEND_URL so we exercise the deployed FastAPI service and
Kubernetes ingress, not the in-process TestClient.
"""
from __future__ import annotations

import os
import pathlib
import pytest
import requests

BASE_URL = (
    os.environ.get("EXPO_PUBLIC_BACKEND_URL")
    or os.environ.get("EXPO_BACKEND_URL")
)
if not BASE_URL:
    # Fallback: parse /app/frontend/.env
    env_path = pathlib.Path("/app/frontend/.env")
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            if line.startswith("EXPO_PUBLIC_BACKEND_URL="):
                BASE_URL = line.split("=", 1)[1].strip().strip('"').strip("'")
                break

if not BASE_URL:
    pytest.skip("requires EXPO_PUBLIC_BACKEND_URL", allow_module_level=True)
BASE_URL = BASE_URL.rstrip("/")
API = f"{BASE_URL}/api"

TIMEOUT = 30


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture
def fresh_artist(session):
    r = session.post(f"{API}/game/init", json={"stage_name": "TEST_HTTP_V2", "genre": "Pop"}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    aid = r.json()["artist"]["id"]
    yield aid
    try:
        session.post(f"{API}/game/reset/{aid}", timeout=TIMEOUT)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# PART 1 — advance-week does not 500 (fresh + repeated)
# ---------------------------------------------------------------------------
def test_init_returns_artist_and_state(session):
    r = session.post(f"{API}/game/init", json={"stage_name": "TEST_INIT", "genre": "Pop"}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    data = r.json()
    assert "artist" in data and "id" in data["artist"]
    assert "state" in data
    aid = data["artist"]["id"]
    session.post(f"{API}/game/reset/{aid}", timeout=TIMEOUT)


def test_advance_week_fresh_no_500(session, fresh_artist):
    r = session.post(f"{API}/game/advance-week/{fresh_artist}", timeout=TIMEOUT)
    assert r.status_code == 200, f"advance-week returned {r.status_code}: {r.text[:500]}"
    body = r.json()
    assert "week" in body


def test_advance_week_repeatable_3_weeks(session, fresh_artist):
    last_week = None
    for i in range(3):
        r = session.post(f"{API}/game/advance-week/{fresh_artist}", timeout=TIMEOUT)
        assert r.status_code == 200, f"week {i+1} failed: {r.status_code} {r.text[:400]}"
        wk = r.json().get("week")
        assert wk is not None
        if last_week is not None:
            assert wk > last_week
        last_week = wk


# ---------------------------------------------------------------------------
# PART 3 — Two-world NPC isolation
# ---------------------------------------------------------------------------
def test_two_world_npc_isolation(session):
    a1 = session.post(f"{API}/game/init", json={"stage_name": "TEST_WorldA", "genre": "Pop"}, timeout=TIMEOUT).json()["artist"]["id"]
    a2 = session.post(f"{API}/game/init", json={"stage_name": "TEST_WorldB", "genre": "Pop"}, timeout=TIMEOUT).json()["artist"]["id"]
    try:
        before = session.get(f"{API}/npcs/{a2}", timeout=TIMEOUT).json()
        hype_before = {n["id"]: n.get("hype") for n in before if n.get("id")}
        assert hype_before, "world B has no NPCs"

        for _ in range(2):
            r = session.post(f"{API}/game/advance-week/{a1}", timeout=TIMEOUT)
            assert r.status_code == 200, r.text

        after = session.get(f"{API}/npcs/{a2}", timeout=TIMEOUT).json()
        hype_after = {n["id"]: n.get("hype") for n in after if n.get("id")}
        changed = [k for k in hype_before if hype_after.get(k) != hype_before.get(k)]
        assert not changed, f"World B NPCs modified by World A: {changed[:5]}"
    finally:
        session.post(f"{API}/game/reset/{a1}", timeout=TIMEOUT)
        session.post(f"{API}/game/reset/{a2}", timeout=TIMEOUT)


# ---------------------------------------------------------------------------
# PART 4 — /world/top-artists exposes avatar_external_url
# ---------------------------------------------------------------------------
def test_top_artists_has_avatar_external_url(session, fresh_artist):
    session.post(f"{API}/game/advance-week/{fresh_artist}", timeout=TIMEOUT)
    r = session.get(f"{API}/world/top-artists/{fresh_artist}", params={"limit": 20}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    artists = r.json().get("artists", [])
    npcs = [a for a in artists if not a.get("is_player")]
    assert npcs, "No NPC entries in top-artists"
    # Key must be present on every NPC entry
    missing = [a.get("name") for a in npcs if "avatar_external_url" not in a]
    assert not missing, f"NPCs missing avatar_external_url key: {missing[:5]}"
    # And most should be non-null (6 known gap artists allowed)
    non_null = [a for a in npcs if a.get("avatar_external_url")]
    assert len(non_null) >= max(1, len(npcs) - 10), \
        f"Too few NPC avatars: {len(non_null)}/{len(npcs)}"


# ---------------------------------------------------------------------------
# PART 5 — Playlist endpoints expose cover_artist_* keys
# ---------------------------------------------------------------------------
COVER_KEYS = (
    "cover_artist_id",
    "cover_artist_name",
    "cover_artist_avatar_url",
    "cover_artist_bio_image_url",
    "cover_artist_banner_url",
    "playlist_template_id",
    "playlist_display_name",
)


def test_playlists_listing_has_cover_artist_keys(session, fresh_artist):
    session.post(f"{API}/game/advance-week/{fresh_artist}", timeout=TIMEOUT)
    r = session.get(f"{API}/world/playlists/{fresh_artist}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    pls = r.json().get("playlists", [])
    assert pls, "No playlists returned"
    keyed = [p for p in pls if "cover_artist_id" in p]
    assert keyed, "No playlist has cover_artist_id key"
    for key in COVER_KEYS:
        assert key in keyed[0], f"Missing key {key} in playlist payload"


def test_playlist_detail_global_hot_100_has_cover_artist_keys(session, fresh_artist):
    session.post(f"{API}/game/advance-week/{fresh_artist}", timeout=TIMEOUT)
    r = session.get(
        f"{API}/world/playlist/pl-global-hot-100",
        params={"artist_id": fresh_artist},
        timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    p = r.json().get("playlist") or {}
    for key in COVER_KEYS:
        assert key in p, f"Missing key {key} in playlist detail"


# ---------------------------------------------------------------------------
# PART 8 — Notifications badge driven by career_messages
# ---------------------------------------------------------------------------
def test_notifications_messages_counts_welcome_and_decrements(session, fresh_artist):
    n1 = session.get(f"{API}/world/notifications/{fresh_artist}", timeout=TIMEOUT).json()
    assert n1.get("messages") == 1, f"Expected 1 welcome, got {n1.get('messages')}: {n1}"

    inbox = session.get(f"{API}/messages/career/{fresh_artist}", timeout=TIMEOUT).json()
    threads = inbox.get("threads") or []
    assert threads, "Career inbox empty after init"
    tid = threads[0]["thread_id"]

    # Open the thread
    r = session.get(f"{API}/messages/career/{fresh_artist}/thread/{tid}", timeout=TIMEOUT)
    assert r.status_code == 200

    n2 = session.get(f"{API}/world/notifications/{fresh_artist}", timeout=TIMEOUT).json()
    assert n2.get("messages") == 0, f"Badge still {n2.get('messages')} after opening only thread"
