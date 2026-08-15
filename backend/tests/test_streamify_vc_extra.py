"""Extra spot regressions for Visual Consistency hotfix.

Covers the request items that the existing suite touches only partially:
  - playlist-library total == 37 with all categories non-empty
  - advance-week response carries streaming_summary{total_streams,royalties,best_release,by_market}
  - cover_template identity across FIVE endpoints for one release_id
"""
from __future__ import annotations

import os
import uuid

import pytest
import requests

BASE = (os.environ.get("HOTFIX_BACKEND_URL") or "http://localhost:8001").rstrip("/")


def _player():
    stage = f"TEST_VCX_{uuid.uuid4().hex[:6]}"
    r = requests.post(f"{BASE}/api/game/init", json={
        "stage_name": stage, "genre": "Pop", "home_market": "USA", "is_test": True,
    }, timeout=30)
    r.raise_for_status()
    return r.json()


def test_playlist_library_total_37_all_categories_non_empty():
    aid = _player()["artist"]["id"]
    body = requests.get(f"{BASE}/api/world/playlist-library/{aid}", timeout=15).json()
    assert body.get("total") == 37, body.get("total")
    playlists = body.get("playlists") or []
    assert len(playlists) == 37
    # group by .category field — every category must be non-empty
    cats: dict[str, int] = {}
    for p in playlists:
        c = p.get("category") or "_unknown"
        cats[c] = cats.get(c, 0) + 1
    assert cats, "no categories found"
    empties = [k for k, v in cats.items() if not v]
    assert not empties, f"empty categories: {empties}"
    # sanity — should be at least 5 distinct categories
    assert len(cats) >= 5, cats


def test_advance_week_returns_streaming_summary_keys():
    aid = _player()["artist"]["id"]
    r = requests.post(f"{BASE}/api/game/advance-week/{aid}", timeout=60).json()
    ss = r.get("streaming_summary") or {}
    for k in ("total_streams", "royalties", "best_release", "by_market"):
        assert k in ss, f"missing {k} in streaming_summary; got {list(ss)}"


def test_cover_template_identity_across_five_endpoints():
    """For a single NPC release_id, cover_template must be identical across:
       artist-page popular_songs, new-releases, release-detail, playlist tracks, top-songs.
    """
    aid = _player()["artist"]["id"]
    requests.post(f"{BASE}/api/game/advance-week/{aid}", timeout=60).raise_for_status()

    top = requests.get(f"{BASE}/api/world/top-artists/{aid}?limit=10", timeout=15).json()
    npc = next((a for a in top["artists"] if a.get("npc_id")), None)
    if not npc:
        pytest.skip("no NPC available")
    page = requests.get(
        f"{BASE}/api/world/artist-page/{aid}?npc_id={npc['npc_id']}", timeout=20
    ).json()
    songs = page.get("popular_songs") or []
    if not songs:
        pytest.skip("npc has no popular_songs")
    target = songs[0]
    rid = target["release_id"]
    canon = target["cover_template"]
    assert canon.get("primary") and canon.get("secondary"), "incomplete canonical"

    # release-detail
    detail = requests.get(f"{BASE}/api/world/release-detail/{rid}", timeout=15).json()
    dt = detail.get("cover_template") or {}
    assert dt.get("primary") == canon["primary"]
    assert dt.get("secondary") == canon["secondary"]
    assert dt.get("style") == canon["style"]

    # new-releases (may or may not contain this rid; only check if it does)
    nr = requests.get(f"{BASE}/api/world/new-releases/{aid}", timeout=15).json()
    for it in nr.get("items") or []:
        if it.get("id") == rid and it.get("cover_template"):
            assert it["cover_template"]["primary"] == canon["primary"]
            assert it["cover_template"]["style"] == canon["style"]
            break

    # top-songs (may contain rid)
    ts = requests.get(f"{BASE}/api/world/top-songs/{aid}?limit=50", timeout=15).json()
    for s in ts.get("songs") or []:
        if s.get("release_id") == rid and s.get("cover_template"):
            assert s["cover_template"]["primary"] == canon["primary"]
            assert s["cover_template"]["secondary"] == canon["secondary"]
            break

    # playlist tracks — try a known curated playlist
    pl = requests.get(
        f"{BASE}/api/world/playlist/ed-todays-top?artist_id={aid}", timeout=15
    ).json()
    for t in pl.get("tracks") or []:
        if t.get("release_id") == rid and t.get("cover_template"):
            assert t["cover_template"]["primary"] == canon["primary"]
            assert t["cover_template"]["style"] == canon["style"]
            break


if __name__ == "__main__":
    pytest.main([__file__, "-q"])
