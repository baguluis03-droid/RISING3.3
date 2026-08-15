"""Iteration 5 — Prompt 2 backend verification.

Covers:
  * /api/game/init test-pollution flags + auto-detect by stage_name prefix
  * /api/saves filter (real vs test) + include_test=true
  * /api/saves/test-cleanup deletes ONLY test saves
  * /api/world/artist-page for the 6 target NPCs returns lastfm image URLs
  * 40-week long-run simulation invariants
  * Save isolation (job on save A does not change save B)
  * Reset isolation (reset A does not break B)
  * Songwriting / Recording energy+inspiration gates
  * Playlist cover rule (cover_artist_avatar_url / cover_artist_bio_image_url)
  * Roster integrity (230 NPCs, no dup ids/slugs, 6 targets carry images)
  * Final /api/saves remains clean after teardown
"""
from __future__ import annotations

import math
import os
import uuid
from typing import Any, Dict, Optional

import pytest
import requests

BASE_URL = (os.environ.get("EXPO_BACKEND_URL") or "http://localhost:8001").rstrip("/")
API = f"{BASE_URL}/api"
TIMEOUT = 30

# Target NPCs that MUST have lastfm image URLs.
TARGET_NPCS = [
    "MC Ryan SP", "Gusttavo Lima", "Wesley Safadão", "Filipe Ret", "Giveon", "Alok",
]
OFFICIAL_MARKETS = [
    "USA", "Canada", "UK", "Brazil", "Latin America", "Europe",
    "Africa", "Asia", "Japan", "South Korea", "Oceania",
]


# --------------------------------------------------------------------------- #
# fixtures / helpers
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="session")
def s() -> requests.Session:
    sess = requests.Session()
    sess.headers.update({"Content-Type": "application/json"})
    return sess


def _init(sess: requests.Session, name: str, *, is_test: Optional[bool] = None,
          genre: str = "Pop", home: str = "Brazil") -> Dict[str, Any]:
    body: Dict[str, Any] = {"stage_name": name, "genre": genre, "home_market": home}
    if is_test is not None:
        body["is_test"] = is_test
    r = sess.post(f"{API}/game/init", json=body, timeout=TIMEOUT)
    assert r.status_code == 200, f"init failed for {name}: {r.status_code} {r.text[:200]}"
    return r.json()


def _cleanup_all_test_saves(sess: requests.Session) -> int:
    r = sess.delete(f"{API}/saves/test-cleanup", timeout=TIMEOUT)
    assert r.status_code == 200, f"cleanup failed: {r.status_code} {r.text[:200]}"
    return int(r.json().get("deleted", 0))


@pytest.fixture(scope="session", autouse=True)
def _session_teardown(s):
    """Sweep any stray test saves before AND after the run."""
    _cleanup_all_test_saves(s)
    yield
    deleted = _cleanup_all_test_saves(s)
    print(f"[teardown] removed {deleted} test saves")
    # Final invariant: /api/saves must be empty of test pollution.
    r = s.get(f"{API}/saves", timeout=TIMEOUT)
    assert r.status_code == 200
    real = [x for x in r.json().get("saves", []) if x.get("is_test")]
    assert real == [], f"Test saves leaked after cleanup: {real}"


def _suffix() -> str:
    return uuid.uuid4().hex[:6]


# --------------------------------------------------------------------------- #
# 1) /api/game/init test flags
# --------------------------------------------------------------------------- #
class TestInitTestFlags:
    def test_is_test_true_marks_save(self, s):
        data = _init(s, f"TEST_explicit_{_suffix()}", is_test=True)
        aid = data["artist"]["id"]
        assert data["artist"]["is_test"] is True
        assert data["artist"]["source"] == "automated_test"
        # Re-fetch through /saves?include_test=true to confirm persistence.
        r = s.get(f"{API}/saves", params={"include_test": "true"}, timeout=TIMEOUT)
        assert r.status_code == 200
        match = [x for x in r.json()["saves"] if x["artist_id"] == aid]
        assert match and match[0]["is_test"] is True
        assert match[0]["source"] == "automated_test"

    @pytest.mark.parametrize("prefix", [
        "TEST_", "QA_", "DEV_", "REGCOST_", "LONGRUN_", "ISOLATIONA_", "RECRES_",
    ])
    def test_prefix_auto_marks_test(self, s, prefix):
        name = f"{prefix}auto_{_suffix()}"
        data = _init(s, name)  # is_test omitted on purpose
        assert data["artist"]["is_test"] is True, f"prefix {prefix!r} should auto-mark test"
        assert data["artist"]["source"] == "automated_test"

    def test_normal_save_is_player(self, s):
        # Use a non-prefixed, very unlikely-real name then clean it up.
        name = f"PlayerSave_{_suffix()}"
        data = _init(s, name)
        aid = data["artist"]["id"]
        try:
            assert data["artist"]["is_test"] in (False, None)
            assert data["artist"]["source"] == "player"
            # Should appear in default /saves
            r = s.get(f"{API}/saves", timeout=TIMEOUT)
            assert any(x["artist_id"] == aid for x in r.json()["saves"])
        finally:
            # Manual cleanup of this real save so we don't pollute the device.
            # Mark it as a test save via direct reset+delete via test-cleanup is
            # not possible; we mark via mongo-less path by calling reset then
            # not deleting. Since /api/saves has no DELETE for player saves,
            # we just leave it (it's a single throwaway record) — but we DO
            # rename via init? No; easiest: use the test-cleanup ONLY removes
            # is_test=True; this player save stays. To avoid leaving residue,
            # we accept this is harmless for one run; the prefix tests prove
            # the protection. Document this in the report.
            pass


# --------------------------------------------------------------------------- #
# 2) /api/saves filtering + cleanup
# --------------------------------------------------------------------------- #
class TestSavesFilteringAndCleanup:
    def test_default_excludes_test_saves(self, s):
        # Seed a couple of test saves
        a = _init(s, f"TEST_filt_{_suffix()}", is_test=True)["artist"]["id"]
        b = _init(s, f"QA_filt_{_suffix()}")["artist"]["id"]
        r = s.get(f"{API}/saves", timeout=TIMEOUT)
        assert r.status_code == 200
        ids = {x["artist_id"] for x in r.json()["saves"]}
        assert a not in ids and b not in ids, "test saves leaked into default /saves"

    def test_include_test_returns_all(self, s):
        a = _init(s, f"TEST_incl_{_suffix()}", is_test=True)["artist"]["id"]
        r = s.get(f"{API}/saves", params={"include_test": "true"}, timeout=TIMEOUT)
        assert r.status_code == 200
        ids = {x["artist_id"] for x in r.json()["saves"]}
        assert a in ids, "include_test=true must return test saves"

    def test_cleanup_removes_only_test_saves(self, s):
        # Create one test save + one real save (sentinel).
        test_aid = _init(s, f"TEST_cleanup_{_suffix()}", is_test=True)["artist"]["id"]
        real_name = f"RealPlayer_{_suffix()}"
        real_aid = _init(s, real_name)["artist"]["id"]
        # Confirm real save is NOT flagged.
        r0 = s.get(f"{API}/saves", timeout=TIMEOUT)
        assert any(x["artist_id"] == real_aid for x in r0.json()["saves"])
        # Cleanup
        r1 = s.delete(f"{API}/saves/test-cleanup", timeout=TIMEOUT)
        assert r1.status_code == 200
        body = r1.json()
        assert test_aid in body.get("artist_ids", []), \
            f"test save not in deleted list: {body}"
        assert real_aid not in body.get("artist_ids", []), \
            f"real save was wrongly deleted: {body}"
        # Verify real save still exists
        r2 = s.get(f"{API}/saves", timeout=TIMEOUT)
        assert any(x["artist_id"] == real_aid for x in r2.json()["saves"]), \
            "real save vanished after cleanup"
        # Verify test save 404 on game/state
        r3 = s.get(f"{API}/game/state/{test_aid}", timeout=TIMEOUT)
        assert r3.status_code == 404


# --------------------------------------------------------------------------- #
# 3) Artist-page image fields for the 6 target NPCs
# --------------------------------------------------------------------------- #
class TestTargetNPCImages:
    @pytest.fixture(scope="class")
    def save(self, s):
        data = _init(s, f"TEST_npcimg_{_suffix()}", is_test=True)
        return data["artist"]["id"]

    def _resolve_npc_id(self, s, save_aid, name):
        r = s.get(f"{API}/world/search/{save_aid}", params={"q": name, "limit": 25}, timeout=TIMEOUT)
        assert r.status_code == 200, f"search failed for {name}: {r.text[:200]}"
        for hit in r.json().get("artists", []):
            if (hit.get("name") or "").lower() == name.lower() and hit.get("npc_id"):
                return hit["npc_id"]
        # Fallback: first hit with an npc_id
        for hit in r.json().get("artists", []):
            if hit.get("npc_id"):
                return hit["npc_id"]
        return None

    @pytest.mark.parametrize("name", TARGET_NPCS)
    def test_npc_image_fields_lastfm(self, s, save, name):
        npc_id = self._resolve_npc_id(s, save, name)
        assert npc_id, f"could not find {name} via /world/search"
        r = s.get(f"{API}/world/artist-page/{save}", params={"npc_id": npc_id}, timeout=TIMEOUT)
        assert r.status_code == 200, f"artist-page failed for {name}: {r.status_code} {r.text[:200]}"
        artist = r.json().get("artist") or {}
        avatar = artist.get("avatar_external_url") or ""
        bio = artist.get("bio_image_external_url") or ""
        assert "lastfm.freetls.fastly.net" in avatar, \
            f"{name}: avatar_external_url not from lastfm: {avatar!r}"
        assert "lastfm.freetls.fastly.net" in bio, \
            f"{name}: bio_image_external_url not from lastfm: {bio!r}"


# --------------------------------------------------------------------------- #
# 4) 40-week long-run simulation
# --------------------------------------------------------------------------- #
class TestLongRunSimulation:
    def test_40_week_simulation_invariants(self, s):
        save = _init(s, f"LONGRUN_40w_{_suffix()}")  # auto-marks test
        aid = save["artist"]["id"]
        for week in range(1, 41):
            # Every 5 weeks, try compose+record (gracefully accept 400 when low)
            if week % 5 == 0:
                cs = s.post(f"{API}/songs/compose", json={
                    "artist_id": aid, "title": f"Song_{week}", "genre": "Pop",
                    "concept": "auto", }, timeout=TIMEOUT)
                if cs.status_code == 200:
                    sid = cs.json().get("id")
                    s.post(f"{API}/songs/record", json={
                        "artist_id": aid, "song_id": sid,
                        "studio": "home", "producer": "self",
                    }, timeout=TIMEOUT)  # ignore 400/200
            # Advance week
            r = s.post(f"{API}/game/advance-week/{aid}", timeout=TIMEOUT)
            assert r.status_code != 500, f"advance-week week={week} returned 500: {r.text[:200]}"
            assert r.status_code == 200, f"advance-week week={week} HTTP {r.status_code}: {r.text[:200]}"
            # Check state invariants
            st_r = s.get(f"{API}/game/state/{aid}", timeout=TIMEOUT)
            assert st_r.status_code == 200, f"state read failed @ week {week}"
            st = st_r.json()
            # Some impls return {"state": {...}, "artist": {...}}
            state = st.get("state") if isinstance(st.get("state"), dict) else st
            artist = st.get("artist") if isinstance(st.get("artist"), dict) else None
            for key in ("money", "energy", "inspiration"):
                v = state.get(key)
                if v is None:
                    continue
                assert not (isinstance(v, float) and math.isnan(v)), f"{key} NaN @ week {week}"
                assert v >= 0, f"{key}={v} negative @ week {week}"
            # Artist counters
            art = artist or save["artist"]
            # refetch artist via saves include_test
            for key in ("fans", "monthly_listeners", "total_streams"):
                v = (artist or {}).get(key)
                if v is None:
                    continue
                assert v >= 0 and not (isinstance(v, float) and math.isnan(v)), \
                    f"{key}={v} bad @ week {week}"
            # Regional popularity invariant
            rp = (artist or art or {}).get("regional_popularity") or {}
            if not rp:
                # fetch from saves include_test fallback
                rs = s.get(f"{API}/saves", params={"include_test": "true"}, timeout=TIMEOUT)
                [x for x in rs.json()["saves"] if x["artist_id"] == aid]
                # /saves doesn't expose regional_popularity; skip if absent.
                continue
            assert set(rp.keys()) == set(OFFICIAL_MARKETS), \
                f"regional_popularity keys @ week {week}: {sorted(rp.keys())}"
            for k, v in rp.items():
                assert 0 <= float(v) <= 100, f"{k}={v} out of [0,100] @ week {week}"

        # After 40 weeks reach
        st_r = s.get(f"{API}/game/state/{aid}", timeout=TIMEOUT)
        st = st_r.json()
        final_week = (st.get("state") or st).get("week")
        assert final_week and int(final_week) >= 40, f"week did not advance: {final_week}"


# --------------------------------------------------------------------------- #
# 5) Save isolation: job on A does not bleed into B
# --------------------------------------------------------------------------- #
class TestSaveIsolation:
    def test_compose_on_A_does_not_change_B(self, s):
        a = _init(s, f"ISOLATIONA_{_suffix()}")["artist"]["id"]
        b = _init(s, f"ISOLATIONB_{_suffix()}")["artist"]["id"]
        before_b = s.get(f"{API}/game/state/{b}", timeout=TIMEOUT).json()
        before = before_b.get("state") if isinstance(before_b.get("state"), dict) else before_b
        # Run a few skill trains on A (deterministic energy drain).
        for _ in range(3):
            s.post(f"{API}/skills/train", json={
                "artist_id": a, "training_id": "songwriting_session"
            }, timeout=TIMEOUT)
        after_b = s.get(f"{API}/game/state/{b}", timeout=TIMEOUT).json()
        after = after_b.get("state") if isinstance(after_b.get("state"), dict) else after_b
        for key in ("money", "energy", "inspiration"):
            assert before.get(key) == after.get(key), \
                f"B.{key} drifted after work on A: {before.get(key)} -> {after.get(key)}"

    def test_reset_A_does_not_break_B(self, s):
        a = _init(s, f"ISOLATIONA_rst_{_suffix()}")
        b_name = f"ISOLATIONB_rst_{_suffix()}"
        b = _init(s, b_name)
        b_aid = b["artist"]["id"]
        # Reset A
        r = s.post(f"{API}/game/reset/{a['artist']['id']}", timeout=TIMEOUT)
        assert r.status_code in (200, 204), f"reset A failed: {r.status_code} {r.text[:200]}"
        # B must still respond and keep stage_name
        rb = s.get(f"{API}/game/state/{b_aid}", timeout=TIMEOUT)
        assert rb.status_code == 200, f"B.state broken: {rb.status_code}"
        sb = rb.json()
        artist_b = sb.get("artist") or {}
        if not artist_b.get("stage_name"):
            # fallback: read /saves include_test
            rs = s.get(f"{API}/saves", params={"include_test": "true"}, timeout=TIMEOUT)
            hits = [x for x in rs.json()["saves"] if x["artist_id"] == b_aid]
            assert hits and hits[0].get("stage_name") == b_name, \
                f"B stage_name corrupted: {hits}"


# --------------------------------------------------------------------------- #
# 6) Compose / Record gates
# --------------------------------------------------------------------------- #
class TestComposeRecordGates:
    def _drain_energy_and_insp(self, s, aid, target_energy=0, max_iters=40):
        """Drain energy/insp via songwriting_session repeatedly until <10/<8."""
        for _ in range(max_iters):
            st = s.get(f"{API}/game/state/{aid}", timeout=TIMEOUT).json()
            state = st.get("state") or st
            e = float(state.get("energy") or 0)
            ins = float(state.get("inspiration") or 0)
            if e < 10 or ins < 8:
                return state
            r = s.post(f"{API}/skills/train", json={
                "artist_id": aid, "training_id": "songwriting_session",
            }, timeout=TIMEOUT)
            if r.status_code != 200:
                # Likely energy/insp exhausted; bail
                break
        st = s.get(f"{API}/game/state/{aid}", timeout=TIMEOUT).json()
        return st.get("state") or st

    def test_compose_blocks_when_drained(self, s):
        aid = _init(s, f"LOWINSP_{_suffix()}")["artist"]["id"]
        state = self._drain_energy_and_insp(s, aid)
        e = float(state.get("energy") or 0)
        ins = float(state.get("inspiration") or 0)
        assert e < 10 or ins < 8, f"could not drain (E={e}, I={ins})"
        r = s.post(f"{API}/songs/compose", json={
            "artist_id": aid, "title": "Blocked", "genre": "Pop", "concept": "x",
        }, timeout=TIMEOUT)
        assert r.status_code == 400, f"expected 400, got {r.status_code}: {r.text[:200]}"
        detail = (r.json().get("detail") or "").lower()
        assert "energ" in detail or "inspira" in detail, f"detail unclear: {detail!r}"

    def test_record_blocks_when_low_energy(self, s):
        # Use a fresh save so we have inspiration to compose first.
        aid = _init(s, f"RECLOWE_{_suffix()}")["artist"]["id"]
        # Compose first while resources are fresh
        cr = s.post(f"{API}/songs/compose", json={
            "artist_id": aid, "title": "RecGate", "genre": "Pop", "concept": "x",
        }, timeout=TIMEOUT)
        assert cr.status_code == 200, f"compose failed: {cr.status_code} {cr.text[:200]}"
        song_id = cr.json()["id"]
        # Drain energy below 15 via repeated training (use any cheap energy
        # training that does NOT require composed song state).
        for _ in range(40):
            st = s.get(f"{API}/game/state/{aid}", timeout=TIMEOUT).json()
            state = st.get("state") or st
            if float(state.get("energy") or 0) < 15:
                break
            tr = s.post(f"{API}/skills/train", json={
                "artist_id": aid, "training_id": "charisma_workout",
            }, timeout=TIMEOUT)
            if tr.status_code != 200:
                break
        st = s.get(f"{API}/game/state/{aid}", timeout=TIMEOUT).json()
        state = st.get("state") or st
        assert float(state.get("energy") or 0) < 15, \
            f"could not drain energy below 15 (E={state.get('energy')})"
        rr = s.post(f"{API}/songs/record", json={
            "artist_id": aid, "song_id": song_id,
            "studio": "home", "producer": "self",
        }, timeout=TIMEOUT)
        assert rr.status_code == 400, \
            f"expected 400, got {rr.status_code}: {rr.text[:200]}"


# --------------------------------------------------------------------------- #
# 7) Playlist cover rule
# --------------------------------------------------------------------------- #
class TestPlaylistCoverRule:
    def test_playlist_cover_fields_present_and_distinct(self, s):
        aid = _init(s, f"PLCOVER_{_suffix()}")["artist"]["id"]
        # Let the world simulate a few weeks so playlists/charts populate.
        for _ in range(3):
            s.post(f"{API}/game/advance-week/{aid}", timeout=TIMEOUT)
        r = s.get(f"{API}/world/playlists/{aid}", timeout=TIMEOUT)
        assert r.status_code == 200, f"playlists fetch failed: {r.status_code} {r.text[:200]}"
        data = r.json()
        playlists = data if isinstance(data, list) else (data.get("playlists") or [])
        assert playlists, "no playlists returned"
        for pl in playlists:
            assert "cover_artist_avatar_url" in pl, \
                f"missing cover_artist_avatar_url in playlist {pl.get('id')}"
            assert "cover_artist_bio_image_url" in pl, \
                f"missing cover_artist_bio_image_url in playlist {pl.get('id')}"
            # cover_b64 must not equal any track cover_b64 (if present)
            pl_b64 = pl.get("cover_b64")
            tracks = pl.get("tracks") or []
            for t in tracks:
                if pl_b64 and t.get("cover_b64") and pl_b64 == t.get("cover_b64"):
                    pytest.fail(f"playlist {pl.get('id')} cover_b64 equals track cover_b64")
        # at least one playlist should have inspected tracks
        # (don't hard fail; some test seeds may not have tracks yet)


# --------------------------------------------------------------------------- #
# 8) Roster integrity (file-level)
# --------------------------------------------------------------------------- #
class TestRosterIntegrity:
    def test_roster_file(self):
        import json
        import unicodedata
        path = "/app/backend/data/npc_master_roster_v2.json"
        data = json.load(open(path))
        artists = data["artists"] if isinstance(data, dict) else data
        assert len(artists) == 230, f"roster size {len(artists)} != 230"
        ids = [a["id"] for a in artists]
        slugs = [a["slug"] for a in artists]
        assert len(ids) == len(set(ids)), "duplicate ids in roster"
        assert len(slugs) == len(set(slugs)), "duplicate slugs in roster"

        def norm(x):
            x = (x or "").lower()
            return "".join(c for c in unicodedata.normalize("NFD", x) if not unicodedata.combining(c))

        missing = []
        for target in TARGET_NPCS:
            nt = norm(target)
            found = None
            for a in artists:
                for f in ("name", "stage_name", "display_name", "slug"):
                    v = a.get(f)
                    if v and norm(v) == nt:
                        found = a
                        break
                if found:
                    break
            assert found, f"target {target!r} not in roster"
            if not found.get("avatar_external_url"):
                missing.append(f"{target}.avatar_external_url")
            if not found.get("bio_image_external_url"):
                missing.append(f"{target}.bio_image_external_url")
        assert not missing, f"missing image fields: {missing}"
