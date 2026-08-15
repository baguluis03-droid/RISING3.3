"""
Rising Star 3.2 — Runtime Validation Pass
Verifies that after modularization, all core routes stay functional and DEV tools
of Billbowl remain locked by default.
"""
import os
import time
import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL") or os.environ.get("EXPO_BACKEND_URL")
if not BASE_URL:
    # fallback to local backend if env not set at test time
    BASE_URL = "http://localhost:8001"
BASE_URL = BASE_URL.rstrip("/")

API = f"{BASE_URL}/api"


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def artist_id(session):
    """Create a fresh TEST_ artist to be reused across the module."""
    ts = int(time.time())
    payload = {
        "stage_name": f"TEST_RS32_{ts}",
        "genre": "Pop",
        "country": "BR",
    }
    r = session.post(f"{API}/game/init", json=payload, timeout=30)
    assert r.status_code == 200, f"init failed: {r.status_code} {r.text[:400]}"
    body = r.json()
    aid = (body.get("artist") or {}).get("id") or body.get("artist_id")
    assert aid, f"No artist id in response: {body}"
    return aid


# ---------- system ----------
class TestSystem:
    def test_root(self, session):
        r = session.get(f"{API}/", timeout=15)
        assert r.status_code == 200

    def test_config_dev_tools_flag_shape(self, session):
        r = session.get(f"{API}/config", timeout=15)
        assert r.status_code == 200
        data = r.json()
        assert "billbowl_dev_tools_enabled" in data
        assert isinstance(data["billbowl_dev_tools_enabled"], bool)


# ---------- game core ----------
class TestGameCore:
    def test_init_creates_artist(self, artist_id):
        assert isinstance(artist_id, str)
        assert len(artist_id) > 0

    def test_state_ok(self, session, artist_id):
        r = session.get(f"{API}/game/state/{artist_id}", timeout=20)
        assert r.status_code == 200, r.text[:400]
        body = r.json()
        # should have some structure
        assert isinstance(body, dict)
        assert body  # non-empty


# ---------- career messages ----------
class TestMessages:
    def test_messages_endpoint(self, session, artist_id):
        r = session.get(f"{API}/messages/career/{artist_id}/messages", timeout=20)
        assert r.status_code == 200, r.text[:400]
        body = r.json()
        assert isinstance(body, dict)
        msgs = body.get("messages") or body.get("threads") or []
        assert isinstance(msgs, list)
        # welcome message must exist
        assert len(msgs) >= 1, f"Expected at least a welcome message, got: {body}"


# ---------- social/apps endpoints ----------
class TestSocialEndpoints:
    def test_billbowl_home(self, session, artist_id):
        r = session.get(f"{API}/billbowl/{artist_id}/home", timeout=20)
        assert r.status_code == 200, r.text[:400]

    def test_world_for_artists(self, session, artist_id):
        r = session.get(f"{API}/world/for-artists/{artist_id}", timeout=20)
        assert r.status_code == 200, r.text[:400]

    def test_space_feed(self, session, artist_id):
        r = session.get(f"{API}/space/{artist_id}/feed", timeout=20)
        assert r.status_code == 200, r.text[:400]

    def test_songs(self, session, artist_id):
        r = session.get(f"{API}/songs/{artist_id}", timeout=20)
        assert r.status_code == 200, r.text[:400]

    def test_releases(self, session, artist_id):
        r = session.get(f"{API}/releases/{artist_id}", timeout=20)
        assert r.status_code == 200, r.text[:400]

    def test_charts(self, session, artist_id):
        r = session.get(f"{API}/charts/{artist_id}", timeout=20)
        assert r.status_code == 200, r.text[:400]

    def test_social_feed(self, session, artist_id):
        r = session.get(f"{API}/social/feed/{artist_id}", timeout=20)
        assert r.status_code == 200, r.text[:400]


# ---------- advance week ----------
class TestGameLoop:
    def test_advance_week(self, session, artist_id):
        r = session.post(f"{API}/game/advance-week/{artist_id}", timeout=60)
        assert r.status_code == 200, r.text[:400]

    def test_state_still_healthy_after_advance(self, session, artist_id):
        r = session.get(f"{API}/game/state/{artist_id}", timeout=20)
        assert r.status_code == 200
        # No 500 = pass; check all critical endpoints still work
        for path in [
            f"/billbowl/{artist_id}/home",
            f"/world/for-artists/{artist_id}",
            f"/space/{artist_id}/feed",
            f"/songs/{artist_id}",
            f"/releases/{artist_id}",
            f"/charts/{artist_id}",
            f"/social/feed/{artist_id}",
            f"/messages/career/{artist_id}/messages",
        ]:
            resp = session.get(f"{API}{path}", timeout=25)
            assert resp.status_code == 200, f"After advance {path}: {resp.status_code} {resp.text[:200]}"


# ---------- SECURITY: dev tools blocked ----------
class TestSecurityDevToolsBlocked:
    def test_dev_player_cover_blocked(self, session, artist_id):
        r = session.post(f"{API}/billbowl/{artist_id}/dev/player-cover", json={}, timeout=15)
        # 404 (route not registered when disabled) or 403 (blocked) both acceptable
        assert r.status_code in (404, 403), f"Expected 404/403, got {r.status_code}: {r.text[:200]}"

    def test_dev_cover_invite_blocked(self, session, artist_id):
        r = session.post(f"{API}/billbowl/{artist_id}/dev/cover-invite", json={}, timeout=15)
        assert r.status_code in (404, 403), f"Expected 404/403, got {r.status_code}: {r.text[:200]}"


# ---------- ROUTER REGISTRATION ----------
class TestRouterRegistration:
    """Verify openapi contains all 13 routers."""

    def test_all_routers_registered(self, session):
        # openapi.json is only served on internal backend (ingress routes /api/*)
        r = session.get("http://localhost:8001/openapi.json", timeout=15)
        assert r.status_code == 200
        spec = r.json()
        paths = list(spec.get("paths", {}).keys())
        # sanity: expect various router path prefixes present under /api
        expected_prefixes = [
            "/api/config",             # system
            "/api/game/init",          # game_core
            "/api/game/advance-week",  # game_loop
            "/api/messages/career",    # messages
            "/api/billbowl",           # billbowl
            "/api/space",              # space
            "/api/songs",              # streamify (songs live here) OR maybe streamify
            "/api/releases",           # releases
            "/api/charts",             # charts
            "/api/world",              # world
            "/api/social",             # feat/social feed
        ]
        missing = [p for p in expected_prefixes if not any(x.startswith(p) for x in paths)]
        assert not missing, f"Missing router prefixes: {missing}. Paths sample: {paths[:40]}"
