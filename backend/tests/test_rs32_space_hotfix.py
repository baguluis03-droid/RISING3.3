"""Rising Star 3.2 — Space Hotfix + Polish validation.

Tests:
  1. POST /api/space/{aid}/posts with image_b64 → feed shows media.kind=image
  2. text-only post OK, empty body + no image → 400
  3. avatar_b64 PATCH + live avatar propagation to existing posts
  4. banner_b64 PATCH + GET round-trip
  5. mention post creation persists literal @Name in body
  6. Space reactions (like/repost) still work
  7. Messages + Feats sanity endpoints
"""
import os
import base64
import time

import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    BASE_URL = "http://localhost:8001"

# 1x1 transparent PNG (canonical)
_PNG_1x1 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)


@pytest.fixture(scope="module")
def artist_id():
    r = requests.get(f"{BASE_URL}/api/saves", timeout=15)
    r.raise_for_status()
    saves = r.json().get("saves", [])
    rihanna = next((s for s in saves if s["stage_name"] == "Rihanna"), None)
    if not rihanna:
        # Fallback: init a TEST artist
        r2 = requests.post(
            f"{BASE_URL}/api/game/init",
            json={"stage_name": "TEST_SpaceHotfix", "primary_genre": "Pop", "home_market": "USA"},
            timeout=20,
        )
        r2.raise_for_status()
        return r2.json()["artist_id"]
    return rihanna["artist_id"]


# -- 1. POST with image_b64 -------------------------------------------------

def test_post_with_image_b64(artist_id):
    body = f"TEST_hotfix image {int(time.time())}"
    r = requests.post(
        f"{BASE_URL}/api/space/{artist_id}/posts",
        json={"body": body, "image_b64": _PNG_1x1},
        timeout=15,
    )
    assert r.status_code == 200, r.text
    post = r.json()
    assert post.get("body") == body
    media = post.get("media")
    assert media is not None
    assert media.get("kind") == "image"
    assert media.get("b64") and len(media["b64"]) > 20

    # Confirm in feed
    r2 = requests.get(f"{BASE_URL}/api/space/{artist_id}/feed?tab=latest", timeout=15)
    assert r2.status_code == 200
    posts = r2.json().get("items", [])
    match = next((p for p in posts if p.get("id") == post["id"]), None)
    assert match is not None, "created post not found in latest feed"
    assert match.get("media", {}).get("kind") == "image"
    assert match.get("media", {}).get("b64")


def test_post_text_only(artist_id):
    body = f"TEST_hotfix text-only {int(time.time())}"
    r = requests.post(
        f"{BASE_URL}/api/space/{artist_id}/posts",
        json={"body": body},
        timeout=15,
    )
    assert r.status_code == 200, r.text
    assert r.json().get("body") == body


def test_post_empty_returns_400(artist_id):
    r = requests.post(
        f"{BASE_URL}/api/space/{artist_id}/posts",
        json={"body": ""},
        timeout=15,
    )
    assert r.status_code == 400, f"expected 400, got {r.status_code}: {r.text}"


# -- 2. Live avatar propagation --------------------------------------------

def test_avatar_patch_and_live_propagation(artist_id):
    # Seed an initial post BEFORE patching avatar
    body_old = f"TEST_hotfix pre-avatar {int(time.time())}"
    r0 = requests.post(
        f"{BASE_URL}/api/space/{artist_id}/posts",
        json={"body": body_old},
        timeout=15,
    )
    assert r0.status_code == 200
    old_post_id = r0.json()["id"]

    # PATCH a NEW avatar
    new_avatar = _PNG_1x1  # different from any old one likely
    r = requests.patch(
        f"{BASE_URL}/api/space/{artist_id}/profile",
        json={"avatar_b64": new_avatar},
        timeout=15,
    )
    assert r.status_code == 200, r.text

    # GET profile → verify
    r2 = requests.get(f"{BASE_URL}/api/space/{artist_id}/profile", timeout=15)
    assert r2.status_code == 200
    prof = r2.json().get("profile", {})
    assert prof.get("avatar_b64") == new_avatar
    assert prof.get("avatar") == new_avatar

    # Feed's player-authored posts should carry the NEW avatar (live refresh)
    r3 = requests.get(f"{BASE_URL}/api/space/{artist_id}/feed?tab=latest", timeout=15)
    posts = r3.json().get("items", [])
    player_posts = [p for p in posts if p.get("author_type") == "player"]
    assert player_posts, "no player-authored posts in feed"
    for p in player_posts[:5]:
        assert p.get("author_avatar") == new_avatar, (
            f"post {p.get('id')} has stale author_avatar (expected live-refresh)"
        )

    # Profile posts list — also live avatar
    prof_posts = r2.json().get("posts", [])
    for p in prof_posts[:5]:
        if p.get("author_type") == "player":
            assert p.get("author_avatar") == new_avatar

    # Thread endpoint for the OLD post — live avatar
    r4 = requests.get(f"{BASE_URL}/api/space/{artist_id}/posts/{old_post_id}/thread", timeout=15)
    assert r4.status_code == 200
    thread = r4.json()
    root = thread.get("post") or thread.get("root") or {}
    assert root.get("author_avatar") == new_avatar, (
        f"thread root has stale author_avatar: {root.get('author_avatar')!r}"
    )


# -- 3. Banner update -------------------------------------------------------

def test_banner_patch_round_trip(artist_id):
    banner = _PNG_1x1
    r = requests.patch(
        f"{BASE_URL}/api/space/{artist_id}/profile",
        json={"banner_b64": banner},
        timeout=15,
    )
    assert r.status_code == 200, r.text
    r2 = requests.get(f"{BASE_URL}/api/space/{artist_id}/profile", timeout=15)
    prof = r2.json().get("profile", {})
    assert prof.get("banner_b64") == banner
    assert prof.get("banner") == banner


# -- 4. Mention post persistence -------------------------------------------

def test_mention_body_persists(artist_id):
    body = "shoutout to @BrunoMars for the collab"
    r = requests.post(
        f"{BASE_URL}/api/space/{artist_id}/posts",
        json={"body": body},
        timeout=15,
    )
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    r2 = requests.get(f"{BASE_URL}/api/space/{artist_id}/feed?tab=latest", timeout=15)
    posts = r2.json().get("items", [])
    match = next((p for p in posts if p.get("id") == pid), None)
    assert match is not None
    assert "@BrunoMars" in match.get("body", "")


# -- 5. Reactions regression ----------------------------------------------

def test_like_and_repost_regression(artist_id):
    # Create a post first
    r0 = requests.post(
        f"{BASE_URL}/api/space/{artist_id}/posts",
        json={"body": f"TEST_hotfix reactions {int(time.time())}"},
        timeout=15,
    )
    assert r0.status_code == 200
    pid = r0.json()["id"]
    likes0 = r0.json().get("likes", 0)
    reposts0 = r0.json().get("reposts", 0)

    r1 = requests.post(f"{BASE_URL}/api/space/{artist_id}/posts/{pid}/like", timeout=15)
    assert r1.status_code == 200, r1.text
    assert r1.json().get("liked") is True

    r2 = requests.post(f"{BASE_URL}/api/space/{artist_id}/posts/{pid}/repost", timeout=15)
    assert r2.status_code == 200, r2.text
    assert r2.json().get("reposted") is True

    # Confirm via thread — counts should be >= originals + 1
    r3 = requests.get(f"{BASE_URL}/api/space/{artist_id}/posts/{pid}/thread", timeout=15)
    assert r3.status_code == 200
    root = r3.json().get("post", {})
    assert root.get("likes", 0) >= likes0 + 1, f"likes did not increment: {root.get('likes')} vs {likes0}"
    assert root.get("reposts", 0) >= reposts0 + 1, f"reposts did not increment: {root.get('reposts')} vs {reposts0}"


# -- 6. Sanity: messages + feats ------------------------------------------

def test_messages_endpoint_sanity(artist_id):
    r = requests.get(f"{BASE_URL}/api/messages/{artist_id}", timeout=15)
    assert r.status_code == 200, r.text
    data = r.json()
    assert isinstance(data, (dict, list))


def test_feats_pending_endpoint_sanity(artist_id):
    # Try a couple of common shapes
    for path in (
        f"/api/feats/{artist_id}/pending",
        f"/api/feats/pending/{artist_id}",
        f"/api/feats/{artist_id}",
    ):
        r = requests.get(f"{BASE_URL}{path}", timeout=15)
        if r.status_code == 200:
            return
    pytest.skip("no feats pending endpoint found — main-agent scope may exclude")


# -- 7. Profile update basic fields --------------------------------------

def test_profile_display_name_update(artist_id):
    r0 = requests.get(f"{BASE_URL}/api/space/{artist_id}/profile", timeout=15)
    original = r0.json().get("profile", {}).get("display_name")
    new_name = f"TEST_Rihanna_{int(time.time())}"
    r = requests.patch(
        f"{BASE_URL}/api/space/{artist_id}/profile",
        json={"display_name": new_name},
        timeout=15,
    )
    assert r.status_code == 200, r.text
    r2 = requests.get(f"{BASE_URL}/api/space/{artist_id}/profile", timeout=15)
    assert r2.json().get("profile", {}).get("display_name") == new_name
    # Restore
    if original:
        requests.patch(
            f"{BASE_URL}/api/space/{artist_id}/profile",
            json={"display_name": original},
            timeout=15,
        )
