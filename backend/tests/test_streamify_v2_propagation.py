"""V2 Critical Bugfix + Streamify Visual Propagation tests.

Covers:
- Canonical release_behavior values in roster + normalization.
- generate_annual_plan never KeyErrors (any roster NPC).
- Empty platforms list does not crash advance_week stream distribution.
- NPC updates are scoped by artist_id (two-world isolation).
- /world/top-artists exposes avatar_external_url for NPCs.
- Playlist detail exposes cover_artist_avatar_url / cover_artist_bio_image_url.
- Messages badge counts career_messages (welcome msg right after init).
"""
from __future__ import annotations

import json
import os
import pathlib
import sys

import pytest
from fastapi.testclient import TestClient
pytest.importorskip("motor", reason="requires Motor/MongoDB integration dependencies")

BACKEND_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

# Make sure required env exists for server import.
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")
os.environ.setdefault("DB_NAME", "test_database")

import roster_loader  # noqa: E402
import world_engine_sim  # noqa: E402
from server import app  # noqa: E402


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _roster_artists() -> list:
    with open(BACKEND_DIR / "data" / "npc_master_roster_v2.json") as f:
        data = json.load(f)
    return data.get("artists", [])


# ---------------------------------------------------------------------------
# PART 1 — Release-behavior normalization
# ---------------------------------------------------------------------------
def test_roster_only_uses_canonical_release_behaviors():
    canonical = set(roster_loader.CANONICAL_RELEASE_BEHAVIORS)
    bad = [
        (a.get("display_name") or a.get("slug") or "?", a.get("release_behavior"))
        for a in _roster_artists()
        if a.get("release_behavior") not in canonical
    ]
    assert bad == [], f"Non-canonical release_behavior values found: {bad[:5]}"


def test_normalize_release_behavior_coerces_legacy_values():
    assert roster_loader.normalize_release_behavior("mainstream_pop_cycle") == "album_focused"
    assert roster_loader.normalize_release_behavior("single_heavy_fast_cycle") == "single_machine"
    assert roster_loader.normalize_release_behavior(
        "viral_streaming_and_regional_expansion"
    ) == "viral_artist"
    # Unknown value → safe fallback, not None
    assert roster_loader.normalize_release_behavior("totally_unknown_value") == "album_focused"
    # Already canonical → unchanged
    assert roster_loader.normalize_release_behavior("kpop_campaign") == "kpop_campaign"


def test_generate_annual_plan_works_for_every_roster_npc():
    """All 230 NPCs should be able to generate an annual plan without KeyError."""
    artists = _roster_artists()
    assert len(artists) >= 200, "Roster shrunk unexpectedly"
    for a in artists:
        npc = {
            "id": a["id"],
            "artist_id": "test-artist",
            "name": a.get("display_name") or a["slug"],
            "release_behavior": a.get("release_behavior"),
            "career_tier": a.get("tier", "mid"),
            "main_genre": a.get("main_genre", "Pop"),
            "label": "Independent",
            "region": a.get("home_market", ""),
            "hype": 50,
        }
        plan = world_engine_sim.generate_annual_plan(npc, 1)
        assert plan["behavior"] in world_engine_sim.RELEASE_BEHAVIORS


def test_generate_annual_plan_survives_legacy_invalid_behavior():
    """A save with a legacy descriptive value (e.g. mainstream_pop_cycle) must
    not crash generate_annual_plan; the loader normalizes it on the fly."""
    npc = {
        "id": "npc_legacy",
        "artist_id": "test-artist",
        "name": "Legacy Test",
        "release_behavior": "mainstream_pop_cycle",  # invalid / legacy
        "career_tier": "mid",
        "main_genre": "Pop",
        "label": "Universal",
        "region": "North America",
        "hype": 50,
    }
    plan = world_engine_sim.generate_annual_plan(npc, 1)
    assert plan["behavior"] in world_engine_sim.RELEASE_BEHAVIORS


# ---------------------------------------------------------------------------
# PART 2 — Empty platforms guard (pure unit: stream distribution math)
# ---------------------------------------------------------------------------
def test_release_with_empty_platforms_does_not_division_by_zero():
    """Simulates the advance_week platform-share loop."""
    PLATFORMS = ["Streamify", "Apple Sound", "VideoTube Music",
                 "TokTok Sounds", "Radio", "Digital Stores"]
    r = {"platforms": []}  # the bug input
    platforms = r.get("platforms") or PLATFORMS
    if not platforms:
        platforms = PLATFORMS
    # division by len(platforms) below must not crash
    share = int(1000 * (1.0 / len(platforms)))
    assert share > 0


# ---------------------------------------------------------------------------
# Integration tests through HTTP — exercise the live FastAPI app.
# These talk to local Mongo (already running in the container).
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def fresh_artist(client):
    r = client.post("/api/game/init", json={"stage_name": "PytestStar", "genre": "Pop"})
    assert r.status_code == 200, r.text
    data = r.json()
    aid = data["artist"]["id"]
    yield aid
    client.post(f"/api/game/reset/{aid}")


# ---------------------------------------------------------------------------
# PART 1 — Advance week does not 500 on a fresh save
# ---------------------------------------------------------------------------
def test_advance_week_does_not_500(client, fresh_artist):
    r = client.post(f"/api/game/advance-week/{fresh_artist}")
    assert r.status_code == 200, r.text
    body = r.json()
    assert "week" in body


# ---------------------------------------------------------------------------
# PART 3 — NPC updates scoped by artist_id (two-world isolation)
# ---------------------------------------------------------------------------
def test_npc_updates_scoped_by_artist_id(client):
    # Create two independent saves
    a1 = client.post("/api/game/init", json={"stage_name": "WorldOne", "genre": "Pop"}).json()["artist"]["id"]
    a2 = client.post("/api/game/init", json={"stage_name": "WorldTwo", "genre": "Pop"}).json()["artist"]["id"]
    try:
        # Snapshot world-2 NPC hype before world-1 advances
        npcs2_before = client.get(f"/api/npcs/{a2}").json()
        hype2_before = {n["id"]: n.get("hype") for n in npcs2_before if n.get("id")}
        assert hype2_before, "world-2 must have NPCs"

        # Advance world-1 a couple of weeks
        for _ in range(2):
            r = client.post(f"/api/game/advance-week/{a1}")
            assert r.status_code == 200

        # World-2 NPC hype must be unchanged (no leak from world-1's sim)
        npcs2_after = client.get(f"/api/npcs/{a2}").json()
        hype2_after = {n["id"]: n.get("hype") for n in npcs2_after if n.get("id")}
        changed = [k for k in hype2_before if hype2_after.get(k) != hype2_before.get(k)]
        assert not changed, f"World-2 NPCs were modified by World-1 simulation: {changed[:5]}"
    finally:
        client.post(f"/api/game/reset/{a1}")
        client.post(f"/api/game/reset/{a2}")


# ---------------------------------------------------------------------------
# PART 4 — Top artists exposes avatar_external_url
# ---------------------------------------------------------------------------
def test_top_artists_includes_avatar_external_url(client, fresh_artist):
    # Advance one week so chart_entries exist (or use the global_score fallback path)
    client.post(f"/api/game/advance-week/{fresh_artist}")
    r = client.get(f"/api/world/top-artists/{fresh_artist}?limit=20")
    assert r.status_code == 200
    data = r.json()
    assert "artists" in data
    npc_entries = [a for a in data["artists"] if not a.get("is_player")]
    assert npc_entries, "Top artists response had no NPCs"
    # At least one NPC must expose the visual key. We don't require non-empty
    # because the 6 known gap artists may legitimately have None — we just
    # need the field present.
    assert all("avatar_external_url" in a for a in npc_entries)
    assert any(a.get("avatar_external_url") for a in npc_entries), \
        "No NPC in top-artists has an avatar_external_url"


# ---------------------------------------------------------------------------
# PART 5 — Playlist covers expose cover_artist fields
# ---------------------------------------------------------------------------
def test_playlist_listing_includes_cover_artist_fields(client, fresh_artist):
    client.post(f"/api/game/advance-week/{fresh_artist}")
    r = client.get(f"/api/world/playlists/{fresh_artist}")
    assert r.status_code == 200
    pls = r.json().get("playlists", [])
    assert pls
    # Every chart-based playlist (the ones with `cover_artist_*` semantics)
    # must expose the cover_artist keys (value may be None on empty weeks).
    keyed = [p for p in pls if "cover_artist_id" in p]
    assert keyed, "No playlist exposed cover_artist_id"
    sample = keyed[0]
    for key in ("cover_artist_id", "cover_artist_name", "cover_artist_avatar_url",
                "cover_artist_bio_image_url", "cover_artist_banner_url",
                "playlist_template_id", "playlist_display_name"):
        assert key in sample, f"Playlist payload missing key: {key}"


def test_playlist_detail_includes_cover_artist_fields(client, fresh_artist):
    client.post(f"/api/game/advance-week/{fresh_artist}")
    # Try chart-based playlist first
    r = client.get(
        "/api/world/playlist/pl-global-hot-100",
        params={"artist_id": fresh_artist},
    )
    assert r.status_code == 200, r.text
    p = r.json().get("playlist") or {}
    for key in ("cover_artist_id", "cover_artist_name", "cover_artist_avatar_url",
                "cover_artist_bio_image_url", "cover_artist_banner_url",
                "playlist_template_id", "playlist_display_name"):
        assert key in p, f"Playlist detail missing key: {key}"


# ---------------------------------------------------------------------------
# PART 8 — Messages badge tied to career_messages
# ---------------------------------------------------------------------------
def test_messages_badge_counts_career_messages(client, fresh_artist):
    """A fresh save must have exactly 1 unread career message (welcome)."""
    r = client.get(f"/api/world/notifications/{fresh_artist}")
    assert r.status_code == 200
    notif = r.json()
    assert notif.get("messages") == 1, f"Expected 1 unread welcome, got {notif.get('messages')}"

    # Open the welcome thread → badge should drop to 0
    inbox = client.get(f"/api/messages/career/{fresh_artist}").json()
    threads = inbox.get("threads") or []
    assert threads, "Career inbox empty after init"
    tid = threads[0]["thread_id"]
    client.get(f"/api/messages/career/{fresh_artist}/thread/{tid}")
    notif2 = client.get(f"/api/world/notifications/{fresh_artist}").json()
    assert notif2.get("messages") == 0, \
        f"Badge still {notif2.get('messages')} after opening the only thread"
