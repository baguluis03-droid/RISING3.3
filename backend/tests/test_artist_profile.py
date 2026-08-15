"""Backend tests for the NEW artist profile editing endpoints:
- PATCH /api/artist/{artist_id}
- POST  /api/artist/{artist_id}/clip
- GET   /api/artist/{artist_id}/clips
- DELETE /api/artist/{artist_id}/clip/{clip_id}
- GET   /api/world/artist-page/{artist_id}  (new fields for the PLAYER branch)
- GET   /api/world/top-artists/{artist_id}  (profile_b64 added)

Also re-verifies critical regression on existing endpoints.

Run:
    pytest /app/backend/tests/test_artist_profile.py -v \
        --junitxml=/app/test_reports/pytest/pytest_results.xml
"""
import os
import uuid

import pytest
import requests

# Resolve base URL from frontend/.env (single source of truth)
BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    try:
        with open("/app/frontend/.env") as f:
            for line in f:
                if line.startswith("EXPO_PUBLIC_BACKEND_URL"):
                    BASE_URL = line.split("=", 1)[1].strip().strip('"').rstrip("/")
                    break
    except Exception:
        pass

API = f"{BASE_URL}/api"

# Tiny 1x1 PNG (transparent) base64 - safe payload for image fields
TINY_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)


# ---------- helpers ----------
def _no_mongo_id(obj):
    if isinstance(obj, dict):
        assert "_id" not in obj, f"Mongo _id leaked: keys={list(obj)[:6]}"
        for v in obj.values():
            _no_mongo_id(v)
    elif isinstance(obj, list):
        for v in obj:
            _no_mongo_id(v)


@pytest.fixture(scope="module")
def api():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def artist_id(api):
    """Create a fresh test artist used by all tests in this module."""
    payload = {"stage_name": f"TEST_{uuid.uuid4().hex[:6]}", "genre": "Pop"}
    r = api.post(f"{API}/game/init", json=payload, timeout=30)
    assert r.status_code == 200, r.text
    data = r.json()
    aid = data["artist"]["id"]
    yield aid
    # cleanup
    try:
        api.post(f"{API}/game/reset/{aid}", timeout=15)
    except Exception:
        pass


@pytest.fixture(scope="module")
def released_release_id(api, artist_id):
    """Compose a song, record it and create a single release so artist_pick tests can resolve a release."""
    # compose
    r = api.post(f"{API}/songs/compose", json={
        "artist_id": artist_id, "title": "TEST Song", "genre": "Pop", "concept": "test"
    }, timeout=20)
    assert r.status_code == 200, r.text
    song = r.json()
    sid = song["id"]

    # record (home/self -> $0)
    r = api.post(f"{API}/songs/record", json={
        "artist_id": artist_id, "song_id": sid, "studio": "home", "producer": "self"
    }, timeout=30)
    assert r.status_code == 200, r.text

    # release a single (no marketing -> $0); cover gen is allowed to fail (timeout-protected by backend)
    r = api.post(f"{API}/releases/create", json={
        "artist_id": artist_id,
        "release_type": "single",
        "title": "TEST Single",
        "genre": "Pop",
        "description": "test single",
        "explicit": False,
        "tracks": [{"song_id": sid, "order": 1}],
        "platforms": ["Streamify"],
        "schedule_week": None,
        "marketing_regions": [],
        "marketing_channels": [],
        "cover_prompt": "",
        "is_draft": False,
    }, timeout=60)
    assert r.status_code == 200, r.text
    rel = r.json()
    assert rel["status"] == "released"
    return rel["id"]


# =============================================================
# PATCH /api/artist/{id}
# =============================================================
class TestArtistProfilePatch:
    def test_patch_updates_bio_and_images(self, api, artist_id):
        body = {
            "bio": "Bio personalizada do TEST artist.",
            "profile_image_b64": TINY_PNG_B64,
            "banner_image_b64": TINY_PNG_B64,
            "bio_image_b64": TINY_PNG_B64,
        }
        r = api.patch(f"{API}/artist/{artist_id}", json=body, timeout=15)
        assert r.status_code == 200, r.text
        artist = r.json()["artist"]
        _no_mongo_id(artist)
        assert artist["bio_custom"] == body["bio"]
        assert artist["profile_image_b64"] == TINY_PNG_B64
        assert artist["banner_image_b64"] == TINY_PNG_B64
        assert artist["bio_image_b64"] == TINY_PNG_B64

    def test_patch_filters_social_links_whitelist(self, api, artist_id):
        body = {
            "social_links": {
                "instagram": "https://instagram.com/test",
                "tiktok": "https://tiktok.com/@test",
                "twitter": "https://x.com/test",
                "youtube": "https://youtube.com/@test",
                "website": "https://test.example",
                "facebook": "https://facebook.com/should-be-ignored",
                "spotify": "https://spotify.com/should-be-ignored",
            }
        }
        r = api.patch(f"{API}/artist/{artist_id}", json=body, timeout=15)
        assert r.status_code == 200, r.text
        sl = r.json()["artist"]["social_links"]
        # Allowed keys persisted
        for k in ("instagram", "tiktok", "twitter", "youtube", "website"):
            assert k in sl and sl[k].startswith("http"), f"missing {k}"
        # Unknown keys dropped
        assert "facebook" not in sl
        assert "spotify" not in sl

    def test_patch_bio_truncated_to_500(self, api, artist_id):
        long_bio = "A" * 800
        r = api.patch(f"{API}/artist/{artist_id}", json={"bio": long_bio}, timeout=15)
        assert r.status_code == 200, r.text
        assert len(r.json()["artist"]["bio_custom"]) == 500

    def test_patch_bio_null_keeps_existing(self, api, artist_id):
        # Establish a known bio
        api.patch(f"{API}/artist/{artist_id}", json={"bio": "preserved-bio"}, timeout=15)
        # Now patch with bio=None and only update profile_image -> existing bio_custom must stay
        r = api.patch(f"{API}/artist/{artist_id}", json={
            "bio": None, "profile_image_b64": TINY_PNG_B64,
        }, timeout=15)
        assert r.status_code == 200, r.text
        assert r.json()["artist"]["bio_custom"] == "preserved-bio"

    def test_patch_artist_pick_set_and_clear(self, api, artist_id, released_release_id):
        # set artist_pick to released_release_id
        r = api.patch(f"{API}/artist/{artist_id}", json={
            "artist_pick_release_id": released_release_id
        }, timeout=15)
        assert r.status_code == 200, r.text
        assert r.json()["artist"]["artist_pick_release_id"] == released_release_id

        # Verify it propagates into world/artist-page
        r = api.get(f"{API}/world/artist-page/{artist_id}", timeout=15)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["artist_pick"] is not None
        assert body["artist_pick"]["id"] == released_release_id

        # clear with empty string -> falls back to latest_release
        r = api.patch(f"{API}/artist/{artist_id}", json={
            "artist_pick_release_id": ""
        }, timeout=15)
        assert r.status_code == 200, r.text
        assert r.json()["artist"].get("artist_pick_release_id") in (None, "")

        r = api.get(f"{API}/world/artist-page/{artist_id}", timeout=15)
        body = r.json()
        # artist_pick must still resolve, defaulting to latest_release (same id, since it's our only release)
        assert body["artist_pick"] is not None
        assert body["latest_release"] is not None
        assert body["artist_pick"]["id"] == body["latest_release"]["id"]

    def test_patch_404_on_unknown_artist(self, api):
        r = api.patch(f"{API}/artist/does-not-exist", json={"bio": "x"}, timeout=10)
        assert r.status_code == 404


# =============================================================
# Clips: POST / GET / DELETE
# =============================================================
class TestArtistClips:
    def test_create_list_delete_clip(self, api, artist_id):
        # Create
        r = api.post(f"{API}/artist/{artist_id}/clip", json={
            "title": "My First Clip",
            "text": "Olá fãs!",
            "image_b64": TINY_PNG_B64,
        }, timeout=15)
        assert r.status_code == 200, r.text
        clip = r.json()["clip"]
        _no_mongo_id(clip)
        assert clip["title"] == "My First Clip"
        assert clip["text"] == "Olá fãs!"
        assert clip["image_b64"] == TINY_PNG_B64
        assert clip["artist_id"] == artist_id
        clip_id = clip["id"]

        # List
        r = api.get(f"{API}/artist/{artist_id}/clips", timeout=15)
        assert r.status_code == 200, r.text
        clips = r.json()["clips"]
        assert any(c["id"] == clip_id for c in clips)

        # Verify clips appear in world/artist-page
        r = api.get(f"{API}/world/artist-page/{artist_id}", timeout=15)
        assert r.status_code == 200
        page_clips = r.json().get("clips") or []
        assert any(c["id"] == clip_id for c in page_clips)

        # Delete
        r = api.delete(f"{API}/artist/{artist_id}/clip/{clip_id}", timeout=15)
        assert r.status_code == 200, r.text
        assert r.json().get("ok") is True

        # Confirm gone
        r = api.get(f"{API}/artist/{artist_id}/clips", timeout=15)
        clips = r.json()["clips"]
        assert all(c["id"] != clip_id for c in clips)

    def test_delete_unknown_clip_returns_404(self, api, artist_id):
        r = api.delete(f"{API}/artist/{artist_id}/clip/does-not-exist", timeout=10)
        assert r.status_code == 404

    def test_create_clip_unknown_artist(self, api):
        r = api.post(f"{API}/artist/does-not-exist/clip", json={"title": "x"}, timeout=10)
        assert r.status_code == 404


# =============================================================
# GET /api/world/artist-page/{artist_id} - new fields
# =============================================================
class TestArtistPagePlayerFields:
    def test_player_page_has_new_fields(self, api, artist_id, released_release_id):
        # Ensure data exists (profile + social already patched in previous tests but make idempotent)
        api.patch(f"{API}/artist/{artist_id}", json={
            "bio": "Bio teste",
            "profile_image_b64": TINY_PNG_B64,
            "banner_image_b64": TINY_PNG_B64,
            "bio_image_b64": TINY_PNG_B64,
            "social_links": {"instagram": "https://instagram.com/test"},
        }, timeout=15)

        r = api.get(f"{API}/world/artist-page/{artist_id}", timeout=20)
        assert r.status_code == 200, r.text
        body = r.json()
        _no_mongo_id(body)

        # New fields
        for k in ("profile_image_b64", "banner_image_b64", "bio_image_b64",
                  "social_links", "artist_pick", "clips", "world_rank", "bio"):
            assert k in body, f"missing key {k}"
        assert body["profile_image_b64"] == TINY_PNG_B64
        assert body["banner_image_b64"] == TINY_PNG_B64
        assert body["bio_image_b64"] == TINY_PNG_B64
        assert body["social_links"].get("instagram", "").startswith("http")
        assert body["bio"] == "Bio teste"
        assert isinstance(body["clips"], list)

        # Existing keys preserved (no regression)
        for k in ("popular_songs", "albums", "singles_eps", "similar_artists",
                  "achievements", "awards", "latest_release", "verified",
                  "country_rank", "movement", "label", "debut_year", "country",
                  "appears_on", "featuring", "is_npc", "artist", "monthly_listeners",
                  "total_streams", "peak_position"):
            assert k in body, f"existing key missing: {k}"

    def test_player_page_bio_defaults_when_no_custom(self, api):
        # Create a brand new artist without patching bio
        r = api.post(f"{API}/game/init",
                     json={"stage_name": f"TEST_{uuid.uuid4().hex[:6]}", "genre": "Rock"},
                     timeout=30)
        assert r.status_code == 200, r.text
        aid = r.json()["artist"]["id"]
        try:
            r = api.get(f"{API}/world/artist-page/{aid}", timeout=20)
            assert r.status_code == 200, r.text
            body = r.json()
            # bio should be auto-generated, non-empty
            assert isinstance(body["bio"], str) and len(body["bio"]) > 10
            # No images set -> None
            assert body["profile_image_b64"] is None
            assert body["banner_image_b64"] is None
            assert body["bio_image_b64"] is None
            # social_links defaults to {}
            assert body["social_links"] == {}
            # clips empty list
            assert body["clips"] == []
        finally:
            api.post(f"{API}/game/reset/{aid}", timeout=15)


# =============================================================
# GET /api/world/top-artists/{artist_id} - profile_b64 added
# =============================================================
class TestTopArtistsProfileB64:
    def test_top_artists_player_profile_b64_propagation(self, api, artist_id):
        # Advance a week so charts get populated (player entry exists in Artist 100)
        r = api.post(f"{API}/game/advance-week/{artist_id}", timeout=120)
        assert r.status_code == 200, r.text

        # Clear profile image first
        api.patch(f"{API}/artist/{artist_id}", json={"profile_image_b64": ""}, timeout=15)

        r = api.get(f"{API}/world/top-artists/{artist_id}?limit=100", timeout=20)
        assert r.status_code == 200, r.text
        arr = r.json()["artists"]
        assert isinstance(arr, list) and len(arr) > 0

        # Every entry must have profile_b64 key. NPCs => None. Player => None before patch.
        for e in arr:
            assert "profile_b64" in e, f"profile_b64 missing in {e}"
        player_entries = [e for e in arr if e.get("is_player")]
        assert len(player_entries) >= 1
        for e in player_entries:
            assert e["profile_b64"] in (None, "")
        # NPCs always None
        for e in arr:
            if not e.get("is_player"):
                assert e["profile_b64"] is None

        # Now PATCH profile image
        r = api.patch(f"{API}/artist/{artist_id}",
                      json={"profile_image_b64": TINY_PNG_B64}, timeout=15)
        assert r.status_code == 200

        r = api.get(f"{API}/world/top-artists/{artist_id}?limit=100", timeout=20)
        arr = r.json()["artists"]
        player_entries = [e for e in arr if e.get("is_player")]
        for e in player_entries:
            assert e["profile_b64"] == TINY_PNG_B64, "Player profile_b64 should propagate"


# =============================================================
# Regression checks for existing endpoints
# =============================================================
class TestRegressionExistingEndpoints:
    def test_game_init_state(self, api):
        r = api.post(f"{API}/game/init",
                     json={"stage_name": f"TEST_{uuid.uuid4().hex[:6]}", "genre": "Pop"},
                     timeout=30)
        assert r.status_code == 200
        aid = r.json()["artist"]["id"]
        try:
            r = api.get(f"{API}/game/state/{aid}", timeout=15)
            assert r.status_code == 200, r.text
            data = r.json()
            assert data["artist"]["id"] == aid
            assert "week" in data["state"]
            _no_mongo_id(data)
        finally:
            api.post(f"{API}/game/reset/{aid}", timeout=15)

    def test_world_artist_page_for_npc(self, api, artist_id):
        # Get any NPC for this artist
        r = api.get(f"{API}/npcs/{artist_id}", timeout=15)
        assert r.status_code == 200, r.text
        npcs = r.json()
        assert isinstance(npcs, list) and len(npcs) > 0
        npc_id = npcs[0]["id"]

        r = api.get(f"{API}/world/artist-page/{artist_id}?npc_id={npc_id}", timeout=15)
        assert r.status_code == 200, r.text
        body = r.json()
        _no_mongo_id(body)
        assert body["is_npc"] is True
        assert body["artist"]["stage_name"] == npcs[0]["name"]
        # Sanity keys for NPC branch
        for k in ("popular_songs", "albums", "singles_eps", "similar_artists", "world_rank"):
            assert k in body
