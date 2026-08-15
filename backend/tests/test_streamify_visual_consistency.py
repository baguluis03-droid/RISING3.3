"""Streamify Visual Consistency Hotfix tests.

Verifies cover_template identity across endpoints + weekly market format
+ duplicate api helper removal + Release Detail unification.
"""
from __future__ import annotations

import os
import uuid

import pytest
import requests

BASE = (os.environ.get("HOTFIX_BACKEND_URL") or "http://localhost:8001").rstrip("/")


def _create_player(name: str = None) -> dict:
    stage = name or f"TEST_VC_{uuid.uuid4().hex[:6]}"
    r = requests.post(f"{BASE}/api/game/init", json={
        "stage_name": stage, "genre": "Pop", "home_market": "USA", "is_test": True,
    }, timeout=30)
    r.raise_for_status()
    return r.json()


def _advance(aid: str) -> dict:
    r = requests.post(f"{BASE}/api/game/advance-week/{aid}", timeout=60)
    r.raise_for_status()
    return r.json()


# ---------------------------------------------------------------------------
# PART 1 — Canonical cover identity across endpoints
# ---------------------------------------------------------------------------
def test_artist_page_npc_popular_songs_have_cover_template():
    """An NPC artist's popular_songs must carry cover_template (was missing
    before this hotfix → ArtistPage fell back to letter cards)."""
    data = _create_player()
    aid = data["artist"]["id"]
    _advance(aid)
    # Get any NPC id
    top = requests.get(f"{BASE}/api/world/top-artists/{aid}?limit=5", timeout=15).json()
    npc = next((a for a in top["artists"] if a.get("npc_id")), None)
    assert npc, "no NPC in top-artists"
    page = requests.get(
        f"{BASE}/api/world/artist-page/{aid}?npc_id={npc['npc_id']}", timeout=20
    ).json()
    songs = page.get("popular_songs") or []
    if not songs:
        pytest.skip("NPC has no popular songs yet")
    for s in songs:
        assert s.get("cover_template"), f"song missing cover_template: {s.get('title')}"
        assert s["cover_template"].get("primary")
        assert s["cover_template"].get("secondary")


def test_npc_song_cover_consistent_between_artist_page_and_release_detail():
    """The same NPC song must produce the same cover_template payload from
    the artist page AND release detail (single canonical identity)."""
    data = _create_player()
    aid = data["artist"]["id"]
    _advance(aid)
    top = requests.get(f"{BASE}/api/world/top-artists/{aid}?limit=5", timeout=15).json()
    npc = next((a for a in top["artists"] if a.get("npc_id")), None)
    if not npc:
        pytest.skip("no NPC")
    page = requests.get(
        f"{BASE}/api/world/artist-page/{aid}?npc_id={npc['npc_id']}", timeout=20
    ).json()
    songs = page.get("popular_songs") or []
    if not songs:
        pytest.skip("no popular_songs")
    s = songs[0]
    rid = s.get("release_id")
    detail = requests.get(f"{BASE}/api/world/release-detail/{rid}", timeout=15).json()
    # Both must point to the same primary/secondary palette (same release_id)
    assert detail["cover_template"]["primary"] == s["cover_template"]["primary"]
    assert detail["cover_template"]["secondary"] == s["cover_template"]["secondary"]
    assert detail["cover_template"]["style"] == s["cover_template"]["style"]


def test_new_releases_and_release_detail_share_cover_template():
    """A new release's cover_template returned by /world/new-releases must
    match the one served by /world/release-detail/{id} for the same id."""
    data = _create_player()
    aid = data["artist"]["id"]
    _advance(aid)
    nr = requests.get(f"{BASE}/api/world/new-releases/{aid}", timeout=15).json()
    items = nr.get("items") or []
    npc_items = [i for i in items if not i.get("is_player") and i.get("cover_template")]
    if not npc_items:
        pytest.skip("no NPC releases with template")
    it = npc_items[0]
    detail = requests.get(f"{BASE}/api/world/release-detail/{it['id']}", timeout=15).json()
    assert detail["cover_template"]["primary"] == it["cover_template"]["primary"]
    assert detail["cover_template"]["style"] == it["cover_template"]["style"]


def test_playlist_detail_track_rows_have_cover_template():
    data = _create_player()
    aid = data["artist"]["id"]
    _advance(aid)
    body = requests.get(f"{BASE}/api/world/playlist/ed-todays-top?artist_id={aid}", timeout=15).json()
    tracks = body.get("tracks") or []
    if tracks:
        missing = [t for t in tracks if not (t.get("cover_template") or t.get("cover_b64"))]
        assert not missing, f"{len(missing)} tracks without cover"


def test_top_songs_carry_cover_template_and_genre():
    data = _create_player()
    aid = data["artist"]["id"]
    _advance(aid)
    body = requests.get(f"{BASE}/api/world/top-songs/{aid}?limit=15", timeout=15).json()
    songs = body.get("songs") or []
    if songs:
        # at least one must have cover_template
        assert any(s.get("cover_template") for s in songs)


# ---------------------------------------------------------------------------
# PART 2 — API duplicate removal
# ---------------------------------------------------------------------------
def test_api_ts_no_duplicate_world_release_detail():
    with open("/app/frontend/src/api.ts") as f:
        src = f.read()
    count = src.count("worldReleaseDetail")
    # 1 declaration + at least 1 usage elsewhere → at minimum 1, but never 2 in api.ts
    # since the helper is declared once. Allow at most 1 occurrence here.
    assert count == 1, f"worldReleaseDetail appears {count}× in api.ts"


# ---------------------------------------------------------------------------
# PART 3 — Release Detail V1 unification (frontend uses /release-detail route)
# ---------------------------------------------------------------------------
def test_release_detail_uses_image_for_b64():
    with open("/app/frontend/app/release-detail.tsx") as f:
        src = f.read()
    # Must import Image and use it for cover_b64
    assert "Image" in src.split("from \"react-native\"")[0]
    assert "<Image" in src
    assert "base64" in src or "data:image" in src


def test_streamify_routes_release_taps_to_release_detail_page():
    with open("/app/frontend/app/social/streamify.tsx") as f:
        src = f.read()
    # The new ReleaseRedirect points expo-router at /release-detail
    assert "ReleaseRedirect" in src
    assert "/release-detail" in src or "pathname: \"/release-detail\"" in src


# ---------------------------------------------------------------------------
# PART 4 — Weekly summary market format
# ---------------------------------------------------------------------------
def test_home_market_label_uses_streams_not_money():
    with open("/app/frontend/app/(tabs)/home.tsx") as f:
        src = f.read()
    # The new format uses 'streams' suffix and never fmt.money for the
    # streams count itself.
    assert "streams" in src
    # Must be the V1 hotfix block (no `fmt.money(top[1]` legacy pattern).
    assert "fmt.money(top[1] as number)" not in src
    assert "Mercado principal:" in src


# ---------------------------------------------------------------------------
# PART 5 — Library + Promote source parity (regression)
# ---------------------------------------------------------------------------
def test_promote_library_share_catalog():
    data = _create_player()
    aid = data["artist"]["id"]
    lib = requests.get(f"{BASE}/api/world/playlist-library/{aid}", timeout=15).json()
    prom = requests.get(f"{BASE}/api/world/promote-info/{aid}", timeout=15).json()
    assert {p["id"] for p in lib["playlists"]} == {p["id"] for p in prom["playlists"]}


# ---------------------------------------------------------------------------
# PART 6 — Regressions
# ---------------------------------------------------------------------------
def test_top_artists_still_sorted_desc():
    data = _create_player()
    aid = data["artist"]["id"]
    r = requests.get(f"{BASE}/api/world/top-artists/{aid}?limit=10", timeout=15).json()
    mls = [int(a.get("monthly_listeners", 0)) for a in r["artists"]]
    assert mls == sorted(mls, reverse=True)


def test_new_player_zero_state_still_holds():
    data = _create_player()
    a = data["artist"]
    assert int(a.get("monthly_listeners", 0)) == 0
    assert int(a.get("hype", 0)) == 0
    sk = a.get("skills") or {}
    assert all(int(sk.get(k, 0)) == 0 for k in
               ("songwriting", "vocals", "production", "performance", "charisma", "business"))


def test_artist_page_payload_has_no_nan():
    data = _create_player()
    aid = data["artist"]["id"]
    _advance(aid)
    top = requests.get(f"{BASE}/api/world/top-artists/{aid}?limit=3", timeout=15).json()
    npc = next((a for a in top["artists"] if a.get("npc_id")), None)
    if not npc:
        pytest.skip("no NPC")
    page = requests.get(
        f"{BASE}/api/world/artist-page/{aid}?npc_id={npc['npc_id']}", timeout=20
    ).json()
    for s in (page.get("popular_songs") or []):
        for k in ("streams", "release_id", "title", "cover_color"):
            assert s.get(k) is not None, f"missing {k} in popular_song"


if __name__ == "__main__":
    pytest.main([__file__, "-q"])
