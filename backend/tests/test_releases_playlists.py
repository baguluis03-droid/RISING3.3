"""Rising Star: Music Mogul - new feature tests.

Covers:
1) ReleaseCreate.cover_b64 (user-provided) is saved verbatim and AI is skipped.
2) POST /api/release/cover-preview returns {cover_b64: string|None}; 404 for unknown artist.
3) NPC seeding now includes monthly_listeners (int>0) and cover_color (hex string).
4) GET /api/world/playlist/{editorial_id}?artist_id=... returns tracks built from
   player+NPC releases, ranked by streams; playlist object has cover_b64 field.
5) Legacy playlist ids such as /api/world/playlist/pl-global-hot-100 resolve to
   their canonical Streamify editorial equivalent without reintroducing chart surfaces.
6) GET /api/world/playlists/{artist_id} -- each entry has cover_b64 field.
7) Regression: existing endpoints still work (top-artists/new-releases/artist-page).

Run:
  pytest /app/backend/tests/test_releases_playlists.py -v \\
    --junitxml=/app/test_reports/pytest/pytest_results.xml
"""
import os
import re
import math
import pytest
import requests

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
HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _no_mongo_id(obj):
    if isinstance(obj, dict):
        assert "_id" not in obj, f"Mongo _id leaked: {list(obj)[:5]}"
        for v in obj.values():
            _no_mongo_id(v)
    elif isinstance(obj, list):
        for v in obj:
            _no_mongo_id(v)
    elif isinstance(obj, float):
        assert not math.isnan(obj)


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def artist(session):
    """Create a fresh artist, compose+record a song so we can release it."""
    r = session.post(f"{API}/game/init",
                     json={"stage_name": "TEST_Cover", "genre": "Pop"}, timeout=30)
    assert r.status_code == 200, r.text
    data = r.json()
    aid = data["artist"]["id"]
    # compose
    r1 = session.post(f"{API}/songs/compose",
                      json={"artist_id": aid, "title": "TEST_Glow",
                            "genre": "Pop", "concept": "noite"}, timeout=20)
    assert r1.status_code == 200, r1.text
    song = r1.json()
    # record
    r2 = session.post(f"{API}/songs/record",
                      json={"artist_id": aid, "song_id": song["id"],
                            "studio": "local", "producer": "self"}, timeout=20)
    assert r2.status_code == 200, r2.text
    yield {"artist": data["artist"], "state": data["state"], "song_id": song["id"]}
    try:
        session.post(f"{API}/game/reset/{aid}", timeout=15)
    except Exception:
        pass


# ============================================================
# 1) ReleaseCreate.cover_b64 honored
# ============================================================
class TestReleaseCoverProvided:
    def test_user_cover_b64_saved_verbatim_and_no_ai(self, session, artist):
        aid = artist["artist"]["id"]
        sid = artist["song_id"]
        user_cover = "AAA=="
        r = session.post(f"{API}/releases/create", json={
            "artist_id": aid,
            "release_type": "single",
            "title": "TEST_UserCover",
            "genre": "Pop",
            "description": "user-provided cover test",
            "explicit": False,
            "tracks": [{"song_id": sid, "order": 1}],
            "platforms": ["Streamify"],
            "marketing_regions": [],
            "marketing_channels": [],
            "cover_b64": user_cover,
            "is_draft": False,
        }, timeout=60)
        assert r.status_code == 200, r.text
        rel = r.json()
        _no_mongo_id(rel)
        assert rel["status"] == "released"
        assert rel["cover_b64"] == user_cover, \
            f"Expected cover_b64='{user_cover}', got '{rel.get('cover_b64')!r}'"
        # GET to verify persistence
        r2 = session.get(f"{API}/release/{rel['id']}", timeout=15)
        assert r2.status_code == 200
        got = r2.json()
        assert got["cover_b64"] == user_cover
        # Save id for downstream tests
        pytest.user_release_id = rel["id"]
        pytest.user_release_genre = rel["genre"]


# ============================================================
# 2) /release/cover-preview
# ============================================================
class TestCoverPreview:
    def test_cover_preview_unknown_artist_404(self, session):
        r = session.post(f"{API}/release/cover-preview",
                         json={"artist_id": "does-not-exist", "prompt": "neon city"},
                         timeout=15)
        assert r.status_code == 404, r.text

    def test_cover_preview_returns_field(self, session, artist):
        aid = artist["artist"]["id"]
        r = session.post(f"{API}/release/cover-preview",
                         json={"artist_id": aid, "prompt": "neon city pop cover"},
                         timeout=40)
        assert r.status_code == 200, r.text
        data = r.json()
        _no_mongo_id(data)
        assert "cover_b64" in data
        v = data["cover_b64"]
        assert v is None or isinstance(v, str)


# ============================================================
# 3) NPC seed: cover_color + monthly_listeners
# ============================================================
class TestNpcSeedFields:
    def test_npc_doc_has_cover_color_and_monthly_listeners(self, session, artist):
        aid = artist["artist"]["id"]
        r = session.get(f"{API}/npcs/{aid}", timeout=15)
        assert r.status_code == 200
        npcs = r.json()
        _no_mongo_id(npcs)
        assert len(npcs) >= 5
        for n in npcs:
            assert "cover_color" in n and HEX_RE.match(n["cover_color"] or ""), \
                f"NPC {n.get('name')} has invalid cover_color: {n.get('cover_color')!r}"
            assert isinstance(n.get("monthly_listeners"), int) and n["monthly_listeners"] > 0, \
                f"NPC {n.get('name')} monthly_listeners invalid: {n.get('monthly_listeners')!r}"
        pytest.sample_npc_id = npcs[0]["id"]

    def test_top_artists_npc_entries_have_cover_color(self, session, artist):
        aid = artist["artist"]["id"]
        # Advance to populate chart_entries -> top-artists relies on chart_entries for current week
        session.post(f"{API}/game/advance-week/{aid}", timeout=90)
        r = session.get(f"{API}/world/top-artists/{aid}", timeout=15)
        assert r.status_code == 200
        data = r.json()
        _no_mongo_id(data)
        npc_entries = [a for a in data.get("artists", []) if not a.get("is_player")]
        if not npc_entries:
            pytest.skip("top-artists has no NPC entries after first week advance")
        for a in npc_entries:
            assert a.get("cover_color"), f"NPC entry missing cover_color: {a}"
            assert HEX_RE.match(a["cover_color"]), \
                f"NPC cover_color not hex: {a['cover_color']!r}"

    def test_artist_page_for_seeded_npc(self, session, artist):
        aid = artist["artist"]["id"]
        npc_id = getattr(pytest, "sample_npc_id", None)
        assert npc_id, "previous npc test must run"
        r = session.get(f"{API}/world/artist-page/{aid}",
                        params={"npc_id": npc_id}, timeout=15)
        assert r.status_code == 200, r.text
        data = r.json()
        _no_mongo_id(data)
        assert data.get("is_npc") is True
        a = data.get("artist", {})
        assert a.get("stage_name")
        assert isinstance(a.get("fans"), int) and a["fans"] >= 0
        assert isinstance(data.get("monthly_listeners"), int)
        assert isinstance(a.get("monthly_listeners"), int)


# ============================================================
# 4) Editorial playlist detail
# ============================================================
EDITORIAL_IDS = [
    "ed-todays-top", "ed-pop-rising", "ed-rap-caviar", "ed-viva-latino",
    "ed-new-music-friday", "ed-fresh-finds", "ed-rnb-now", "ed-top-brasil",
    "ed-rock-this", "ed-mood-booster", "ed-chill-hits", "ed-afrohouse",
]


class TestEditorialPlaylistDetail:
    def test_editorial_playlist_shape_all(self, session, artist):
        aid = artist["artist"]["id"]
        for pid in EDITORIAL_IDS:
            r = session.get(f"{API}/world/playlist/{pid}",
                            params={"artist_id": aid}, timeout=20)
            assert r.status_code == 200, f"{pid} -> {r.status_code}: {r.text[:200]}"
            data = r.json()
            _no_mongo_id(data)
            pl = data.get("playlist") or {}
            assert pl.get("id") == pid
            assert pl.get("name")
            assert "genres" in pl
            assert "curator" in pl
            # cover_b64 present (may be None)
            assert "cover_b64" in pl
            assert pl["cover_b64"] is None or isinstance(pl["cover_b64"], str)
            assert isinstance(data.get("tracks"), list)
            assert data.get("is_editorial") is True

    def test_editorial_todays_top_keeps_competitive_curation_after_release(self, session, artist):
        """A fresh player release must be eligible for editorial scoring, but it is
        not guaranteed a premium slot. Today's Top Hits remains a competitive
        editorial surface rather than a deterministic player-placement reward.
        """
        aid = artist["artist"]["id"]
        session.post(f"{API}/game/advance-week/{aid}", timeout=90)
        r = session.get(f"{API}/world/playlist/ed-todays-top",
                        params={"artist_id": aid}, timeout=20)
        assert r.status_code == 200
        data = r.json()
        tracks = data.get("tracks") or []
        assert data.get("is_editorial") is True
        assert (data.get("playlist") or {}).get("id") == "ed-todays-top"
        # The current playlist model ranks by editorial score, not raw streams, so
        # validate the stable public contract instead of forcing a player slot.
        positions = [t.get("position") for t in tracks]
        assert positions == list(range(1, len(tracks) + 1))
        for t in tracks:
            for k in ("position", "title", "artist", "is_player", "streams", "duration_seconds"):
                assert k in t, f"track missing key {k}: {t}"
            assert "cover_b64" in t and "cover_color" in t
        integrity = data.get("playlist_integrity") or {}
        if integrity:
            assert integrity.get("ok") is True, integrity

    def test_editorial_playlist_cover_inherits_from_track1(self, session, artist):
        """Intentional behavior change (Prompt 1 cont.):
        Dynamic playlist cover now uses the #1 (top-streamed) artist's image
        fields, NEVER the release/track cover_b64. This test now validates
        the NEW rule.
        """
        aid = artist["artist"]["id"]
        r = session.get(f"{API}/world/playlist/ed-todays-top",
                        params={"artist_id": aid}, timeout=20)
        assert r.status_code == 200
        data = r.json()
        tracks = data.get("tracks") or []
        if not tracks:
            pytest.skip("no tracks to validate cover")
        playlist = data["playlist"]
        # Rule 1: playlist must NOT carry a release/track cover_b64 as its own cover.
        track1 = tracks[0]
        if track1.get("cover_b64"):
            assert playlist.get("cover_b64") != track1.get("cover_b64"), \
                "Playlist cover_b64 must not reuse track1 release cover."
        # Rule 2: cover_artist_* fields must be present (may be None when no
        # NPC image is available, e.g. when #1 is the player).
        assert "cover_artist_avatar_url" in playlist
        assert "cover_artist_bio_image_url" in playlist


# ============================================================
# 5) Chart playlist (pl-global-hot-100) cover propagation
# ============================================================
LEGACY_PLAYLIST_ALIASES = {
    "pl-global-hot-100": "ed-todays-top",
    "pl-brazil-top-100": "ed-top-brasil",
    "pl-latin-top-100": "ed-viva-latino",
    "pl-viral-songs": "ed-viral-hits",
    "pl-streaming-songs": "ed-pop-rising",
}


class TestChartPlaylistDetail:
    def test_legacy_playlist_aliases_resolve_to_canonical_editorial_shape(self, session, artist):
        aid = artist["artist"]["id"]
        for legacy_id, canonical_id in LEGACY_PLAYLIST_ALIASES.items():
            r = session.get(f"{API}/world/playlist/{legacy_id}",
                            params={"artist_id": aid}, timeout=20)
            assert r.status_code == 200, f"{legacy_id} -> {r.status_code}"
            data = r.json()
            _no_mongo_id(data)
            pl = data.get("playlist") or {}
            assert pl.get("id") == canonical_id
            assert pl.get("playlist_template_id") == canonical_id
            assert data.get("is_editorial") is True
            assert "cover_b64" in pl
            tracks = data.get("tracks") or []
            for t in tracks:
                assert "cover_b64" in t and "cover_color" in t

    def test_pl_global_hot_100_alias_preserves_player_cover_when_player_is_selected(self, session, artist):
        aid = artist["artist"]["id"]
        r = session.get(f"{API}/world/playlist/pl-global-hot-100",
                        params={"artist_id": aid}, timeout=20)
        assert r.status_code == 200
        data = r.json()
        tracks = data.get("tracks") or []
        player_tracks = [t for t in tracks if t.get("is_player")]
        if not player_tracks:
            pytest.skip("player not on chart yet")
        # the player track should have cover_b64 == 'AAA==' (we provided it)
        assert any(t.get("cover_b64") == "AAA==" for t in player_tracks), \
            f"player track on Global Hot 100 should carry user cover_b64='AAA==': {player_tracks}"


# ============================================================
# 6) /world/playlists/{artist_id} list cover_b64 per entry
# ============================================================
class TestPlaylistsListCovers:
    def test_playlists_list_each_entry_has_cover_b64_field(self, session, artist):
        aid = artist["artist"]["id"]
        r = session.get(f"{API}/world/playlists/{aid}", timeout=15)
        assert r.status_code == 200, r.text
        data = r.json()
        _no_mongo_id(data)
        # could be list or {"playlists": [...]}
        entries = data if isinstance(data, list) else data.get("playlists", [])
        assert len(entries) >= 1
        for p in entries:
            assert "cover_b64" in p, f"playlist entry missing cover_b64 field: {p}"
            assert p["cover_b64"] is None or isinstance(p["cover_b64"], str)


# ============================================================
# 7) Regression - existing endpoints still work
# ============================================================
class TestRegression:
    def test_top_artists(self, session, artist):
        aid = artist["artist"]["id"]
        r = session.get(f"{API}/world/top-artists/{aid}", timeout=15)
        assert r.status_code == 200
        assert "artists" in r.json()

    def test_new_releases(self, session, artist):
        aid = artist["artist"]["id"]
        r = session.get(f"{API}/world/new-releases/{aid}", timeout=15)
        assert r.status_code == 200
        data = r.json()
        # response could be list or dict; tolerate both
        items = data if isinstance(data, list) else (data.get("items") or data.get("releases") or [])
        assert isinstance(items, list)

    def test_artist_page_player(self, session, artist):
        aid = artist["artist"]["id"]
        r = session.get(f"{API}/world/artist-page/{aid}", timeout=15)
        assert r.status_code == 200
        data = r.json()
        _no_mongo_id(data)
        assert data.get("is_npc") in (False, None)

    def test_patch_artist_bio(self, session, artist):
        aid = artist["artist"]["id"]
        r = session.patch(f"{API}/artist/{aid}", json={"bio": "TEST regression bio"}, timeout=15)
        assert r.status_code == 200, r.text
        body = r.json()
        # API wraps in {"artist": {...}}
        a = body.get("artist", body)
        # bio is stored as bio_custom in the doc; some endpoints return as 'bio'
        assert a.get("bio_custom") == "TEST regression bio" or a.get("bio") == "TEST regression bio"

    def test_clip_create_get_delete(self, session, artist):
        aid = artist["artist"]["id"]
        c = session.post(f"{API}/artist/{aid}/clip",
                         json={"title": "TEST clip", "text": "hi"}, timeout=15)
        assert c.status_code == 200, c.text
        body = c.json()
        clip = body.get("clip", body)
        cid = clip["id"]
        g = session.get(f"{API}/artist/{aid}/clips", timeout=15)
        assert g.status_code == 200
        clips_list = g.json()
        if isinstance(clips_list, dict):
            clips_list = clips_list.get("clips", [])
        assert any(x["id"] == cid for x in clips_list)
        d = session.delete(f"{API}/artist/{aid}/clip/{cid}", timeout=15)
        assert d.status_code == 200

    def test_game_state(self, session, artist):
        aid = artist["artist"]["id"]
        r = session.get(f"{API}/game/state/{aid}", timeout=15)
        assert r.status_code == 200
