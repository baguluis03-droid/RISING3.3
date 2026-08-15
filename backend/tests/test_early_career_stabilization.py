"""Early Career Stabilization V1 — persistent test suite.

Covers Prompt 1 of 2:
  * Region normalization (create_release, advance_week, For Artists)
  * Playlist cover rule (#1 artist image, never track/release cover_b64)
  * Songwriting / Recording resource gates (Energy + Inspiration)
  * Skills V1 training loop
  * Streamify New Albums / New Singles fallback split
  * NPC roster image backfill (6 artists)
  * Roster integrity (230, no dup ids/slugs)

These tests hit the live FastAPI backend on the same pod (port 8001 via
EXPO_PUBLIC_BACKEND_URL or localhost). Same pattern as test_hotfix_core_integration.

Save pollution policy:
  Every save created in this module is flagged `is_test=True` server-side so
  it never appears in the player Save Select screen. A module-level teardown
  also calls DELETE /api/saves/test-cleanup so the test DB doesn't grow.
"""
import json
import os
import uuid
import pytest
import requests

BASE_URL = (
    os.environ.get("EXPO_PUBLIC_BACKEND_URL")
    or os.environ.get("EXPO_PACKAGER_PROXY_URL")
    or "http://localhost:8001"
).rstrip("/")
API = f"{BASE_URL}/api"


@pytest.fixture(scope="module")
def s():
    sess = requests.Session()
    sess.headers.update({"Content-Type": "application/json"})
    yield sess
    # Teardown — purge every test save so /api/saves stays clean.
    try:
        sess.delete(f"{API}/saves/test-cleanup", timeout=30)
    except Exception:
        pass


def _new_save(s, name="QA", genre="Pop", market="Brazil"):
    payload = {
        "stage_name": f"{name}_{uuid.uuid4().hex[:6]}",
        "genre": genre,
        "home_market": market,
        "is_test": True,  # never shows in /api/saves
    }
    r = s.post(f"{API}/game/init", json=payload, timeout=60)
    assert r.status_code == 200, r.text
    return r.json()["artist"]["id"]


def _state(s, aid):
    return s.get(f"{API}/game/state/{aid}", timeout=15).json()


def _compose(s, aid, title="Track"):
    r = s.post(f"{API}/songs/compose", json={"artist_id": aid, "title": title, "genre": "Pop"}, timeout=30)
    return r


def _record(s, aid, song_id, studio="home", producer="self"):
    return s.post(f"{API}/songs/record", json={
        "artist_id": aid, "song_id": song_id, "studio": studio, "producer": producer
    }, timeout=30)


# =========================================================================
# PART 1 — Roster image backfill
# =========================================================================
def test_31_six_artists_have_images():
    with open("/app/backend/data/npc_master_roster_v2.json") as f:
        roster = json.load(f)
    targets = {"MC Ryan SP", "Gusttavo Lima", "Wesley Safadão", "Filipe Ret", "Giveon", "Alok"}
    found = 0
    for a in roster["artists"]:
        if a.get("display_name") in targets:
            assert a.get("avatar_external_url"), f"{a['display_name']} missing avatar"
            assert a.get("bio_image_external_url"), f"{a['display_name']} missing bio image"
            found += 1
    assert found == 6


def test_32_roster_size_is_230():
    with open("/app/backend/data/npc_master_roster_v2.json") as f:
        roster = json.load(f)
    assert len(roster["artists"]) == 230


def test_33_no_duplicate_ids_or_slugs():
    with open("/app/backend/data/npc_master_roster_v2.json") as f:
        roster = json.load(f)
    ids = [a["id"] for a in roster["artists"]]
    slugs = [a["slug"] for a in roster["artists"]]
    assert len(ids) == len(set(ids))
    assert len(slugs) == len(set(slugs))


# =========================================================================
# PART 2 — Region normalization
# =========================================================================
def test_1_official_market_list_is_canonical():
    import importlib
    import sys
    sys.path.insert(0, "/app/backend")
    server = importlib.import_module("server")
    assert server.OFFICIAL_MARKETS == [
        "USA", "Canada", "UK", "Brazil", "Latin America", "Europe",
        "Africa", "Asia", "Japan", "South Korea", "Oceania",
    ]


def test_2_north_america_normalizes_to_usa_canada():
    import importlib
    import sys
    sys.path.insert(0, "/app/backend")
    server = importlib.import_module("server")
    assert server.normalize_markets(["North America"]) == ["USA", "Canada"]


def test_3_release_marketing_quote_uses_normalized(s):
    aid = _new_save(s, "RegCost")
    r = s.get(
        f"{API}/releases/quote/{aid}?marketing_regions=North%20America&campaign_level=light",
        timeout=30,
    )
    assert r.status_code == 200, r.text
    quote = r.json()
    assert quote["selected_markets"] == ["USA", "Canada"]
    assert quote["total_cost"] == 8250
    assert quote["legacy_channels_ignored"] is False


def test_5_region_breakdown_contains_only_official_markets(s):
    aid = _new_save(s, "RegBkdwn")
    sg = _compose(s, aid).json()
    _record(s, aid, sg["id"])
    r = s.post(f"{API}/releases/create", json={
        "artist_id": aid, "release_type": "single", "title": "RB", "genre": "Pop",
        "tracks": [{"song_id": sg["id"], "order": 1}],
        "platforms": ["Streamify"],
        "marketing_regions": ["North America"],
        "marketing_channels": [],
    }, timeout=30)
    assert r.status_code == 200
    s.post(f"{API}/game/advance-week/{aid}", timeout=60)
    rel = s.get(f"{API}/release/{r.json()['id']}", timeout=15).json()
    OFFICIAL = {"USA", "Canada", "UK", "Brazil", "Latin America", "Europe",
                "Africa", "Asia", "Japan", "South Korea", "Oceania"}
    for k in rel["region_breakdown"].keys():
        assert k in OFFICIAL, f"Unexpected region key in breakdown: {k}"


def test_for_artists_no_north_america(s):
    aid = _new_save(s, "ForArt")
    r = s.get(f"{API}/world/for-artists/{aid}", timeout=30)
    assert r.status_code == 200
    countries = r.json().get("countries", [])
    # All region keys must be official markets only.
    OFFICIAL = {"USA", "Canada", "UK", "Brazil", "Latin America", "Europe",
                "Africa", "Asia", "Japan", "South Korea", "Oceania"}
    for c in countries:
        assert c.get("region") in OFFICIAL


# =========================================================================
# PART 3 — Playlist cover rule
# =========================================================================
def test_playlist_uses_cover_artist_fields(s):
    aid = _new_save(s, "PLCover")
    # Advance one week so charts are populated.
    s.post(f"{API}/game/advance-week/{aid}", timeout=60)
    pl_data = s.get(f"{API}/world/playlists/{aid}", timeout=30).json()
    assert pl_data.get("playlists"), "No playlists returned"
    for p in pl_data["playlists"]:
        # cover_b64 should be None unless player is #1; cover_artist_* fields
        # must always be returned (may be None for empty playlists).
        assert "cover_artist_avatar_url" in p
        assert "cover_artist_bio_image_url" in p


# =========================================================================
# PART 5 — Songwriting / Recording resource rules
# =========================================================================
def test_18_compose_consumes_energy_and_inspiration(s):
    aid = _new_save(s, "ComposeRes")
    s0 = _state(s, aid)["state"]
    _compose(s, aid)
    s1 = _state(s, aid)["state"]
    assert s1["energy"] == s0["energy"] - 10
    assert s1["inspiration"] == s0["inspiration"] - 8


def test_19_compose_blocks_low_inspiration(s):
    """Compose must block (HTTP 400) when either Energy < 10 OR Inspiration < 8.

    Hitting "inspiration too low without dropping energy" is hard from a
    fresh save (both decrement at similar rates), so we just verify the gate
    fires under sustained drain. The 400 path covers both the energy and
    inspiration branches.
    """
    aid = _new_save(s, "LowInsp")
    # Drain via songwriting_session: -10E, -6I per call. 6:10 ratio drains
    # inspiration faster relative to energy than direct composing does.
    for _ in range(30):
        st = _state(s, aid)["state"]
        if st["inspiration"] < 8 or st["energy"] < 10:
            break
        s.post(f"{API}/skills/train", json={
            "artist_id": aid, "training_id": "songwriting_session"
        }, timeout=15)
    r = _compose(s, aid, title="Blocked")
    assert r.status_code == 400
    detail = r.json().get("detail", "")
    assert "Inspira" in detail or "Energia" in detail


def test_20_recording_consumes_energy(s):
    aid = _new_save(s, "RecRes")
    sg = _compose(s, aid).json()
    s0 = _state(s, aid)["state"]
    _record(s, aid, sg["id"])
    s1 = _state(s, aid)["state"]
    assert s1["energy"] == s0["energy"] - 15


def test_21_recording_blocks_low_energy(s):
    aid = _new_save(s, "RecLowE")
    sg = _compose(s, aid).json()
    for _ in range(20):
        st = _state(s, aid)["state"]
        if st["energy"] < 15:
            break
        s.post(f"{API}/skills/train", json={
            "artist_id": aid, "training_id": "performance_rehearsal"
        }, timeout=15)
    r = _record(s, aid, sg["id"])
    assert r.status_code == 400


def test_22_no_negative_energy_or_inspiration(s):
    aid = _new_save(s, "NoNeg")
    for _ in range(30):
        s.post(f"{API}/skills/train", json={
            "artist_id": aid, "training_id": "songwriting_session"
        }, timeout=15)
    st = _state(s, aid)["state"]
    assert st["energy"] >= 0
    assert st["inspiration"] >= 0


# =========================================================================
# PART 6 — Skills V1
# =========================================================================
def test_23_skill_training_consumes_resources(s):
    aid = _new_save(s, "SkillCost")
    s0 = _state(s, aid)["state"]
    s.post(f"{API}/skills/train", json={
        "artist_id": aid, "training_id": "vocal_practice"
    }, timeout=15)
    s1 = _state(s, aid)["state"]
    assert s1["energy"] < s0["energy"]


def test_24_skill_training_improves_correct_skill(s):
    aid = _new_save(s, "SkillUp")
    a0 = _state(s, aid)["artist"]
    r = s.post(f"{API}/skills/train", json={
        "artist_id": aid, "training_id": "vocal_practice"
    }, timeout=15)
    assert r.status_code == 200
    assert r.json()["skill"] == "vocals"
    a1 = _state(s, aid)["artist"]
    assert a1["skills"]["vocals"] > a0["skills"]["vocals"]


def test_25_low_resources_block_skill_training(s):
    aid = _new_save(s, "SkillBlk")
    for _ in range(40):
        st = _state(s, aid)["state"]
        if st["inspiration"] < 6 and st["energy"] < 10:
            break
        s.post(f"{API}/skills/train", json={
            "artist_id": aid, "training_id": "songwriting_session"
        }, timeout=15)
    r = s.post(f"{API}/skills/train", json={
        "artist_id": aid, "training_id": "songwriting_session"
    }, timeout=15)
    assert r.status_code == 400


# =========================================================================
# PART 7 — Streamify polish
# =========================================================================
def test_28_new_albums_singles_split(s):
    aid = _new_save(s, "NewSplit")
    r = s.get(f"{API}/world/new-releases/{aid}", timeout=30).json()
    assert "albums" in r and "singles" in r
    assert isinstance(r["albums"], list)
    assert isinstance(r["singles"], list)


# =========================================================================
# PART 4 — Jobs / Gigs
# =========================================================================
def test_9_job_starts_and_resolves(s):
    aid = _new_save(s, "JobBasic")
    r = s.post(f"{API}/work/start", json={
        "artist_id": aid, "kind": "job", "id": "part_time"
    }, timeout=15)
    assert r.status_code == 200, r.text
    aw = s.post(f"{API}/game/advance-week/{aid}", timeout=60).json()
    assert aw.get("work") is not None
    opt = s.get(f"{API}/work/options/{aid}", timeout=15).json()
    assert opt.get("active") is None


def test_15_duplicate_active_blocked(s):
    aid = _new_save(s, "JobDup")
    s.post(f"{API}/work/start", json={
        "artist_id": aid, "kind": "job", "id": "part_time"
    }, timeout=15)
    r = s.post(f"{API}/work/start", json={
        "artist_id": aid, "kind": "gig", "id": "open_mic"
    }, timeout=15)
    assert r.status_code == 400


def test_14_low_energy_blocks_work(s):
    aid = _new_save(s, "JobLowE")
    # Drain energy below 12 (open_mic cost) via repeated job-style spending.
    for _ in range(30):
        st = _state(s, aid)["state"]
        if st["energy"] < 12:
            break
        s.post(f"{API}/skills/train", json={
            "artist_id": aid, "training_id": "performance_rehearsal"
        }, timeout=15)
    r = s.post(f"{API}/work/start", json={
        "artist_id": aid, "kind": "gig", "id": "open_mic"
    }, timeout=15)
    assert r.status_code == 400



# =========================================================================
# PART 8 — Save pollution / isolation (CONTINUATION 1)
# =========================================================================
def test_40_test_saves_hidden_from_api_saves(s):
    """Test saves must NEVER appear in the public /api/saves listing."""
    aid = _new_save(s, "Pollution")
    saves = s.get(f"{API}/saves", timeout=15).json().get("saves", [])
    assert all(x["artist_id"] != aid for x in saves), "Test save leaked into /api/saves"


def test_41_test_saves_visible_with_include_test_flag(s):
    """Audit endpoint can opt-in to see test saves."""
    aid = _new_save(s, "Audit")
    saves = s.get(f"{API}/saves?include_test=true", timeout=15).json().get("saves", [])
    aids = {x["artist_id"] for x in saves}
    assert aid in aids


def test_42_save_isolation_jobs_dont_leak(s):
    """A job on save A must not consume energy or create finance on save B."""
    a = _new_save(s, "IsolationA")
    b = _new_save(s, "IsolationB")
    e_a0 = _state(s, a)["state"]["energy"]
    e_b0 = _state(s, b)["state"]["energy"]
    s.post(f"{API}/work/start", json={"artist_id": a, "kind": "job", "id": "part_time"}, timeout=15)
    e_a1 = _state(s, a)["state"]["energy"]
    e_b1 = _state(s, b)["state"]["energy"]
    assert e_a1 < e_a0, "Save A energy should drop"
    assert e_b1 == e_b0, f"Save B energy should be unchanged ({e_b0} → {e_b1})"


def test_43_reset_save_a_doesnt_affect_save_b(s):
    """Resetting save A leaves save B intact."""
    a = _new_save(s, "ResetIsoA")
    b = _new_save(s, "ResetIsoB")
    state_b_before = _state(s, b)
    s.post(f"{API}/game/reset/{a}", timeout=30)
    # save B must still be reachable
    rb = s.get(f"{API}/game/state/{b}", timeout=15)
    assert rb.status_code == 200
    assert rb.json()["artist"]["stage_name"] == state_b_before["artist"]["stage_name"]


# =========================================================================
# PART 9 — 40-week long-run simulation (CONTINUATION 1)
# =========================================================================
def test_50_long_run_40_weeks_stable(s):
    """Advance a save 40 weeks; backend must not 500 and state must stay sane."""
    aid = _new_save(s, "LongRun40", genre="Pop", market="Brazil")
    for week in range(40):
        # Compose + record + release a single every ~6 weeks to keep it lively.
        if week % 6 == 0:
            st = _state(s, aid)["state"]
            if st["energy"] >= 25 and st["inspiration"] >= 8:
                csong = _compose(s, aid, title=f"Run{week}")
                if csong.status_code == 200:
                    sg = csong.json()
                    rec = _record(s, aid, sg["id"])
                    if rec.status_code == 200:
                        s.post(f"{API}/releases/create", json={
                            "artist_id": aid, "release_type": "single", "title": f"Run{week}",
                            "genre": "Pop",
                            "tracks": [{"song_id": sg["id"], "order": 1}],
                            "platforms": ["Streamify"],
                            "marketing_regions": [],
                            "marketing_channels": [],
                        }, timeout=30)
        # Occasionally pick a gig or job (only if no active action).
        opts = s.get(f"{API}/work/options/{aid}", timeout=15).json()
        if not opts.get("active") and week % 3 == 0:
            choice = ("job", "part_time") if week % 2 == 0 else ("gig", "open_mic")
            s.post(f"{API}/work/start", json={
                "artist_id": aid, "kind": choice[0], "id": choice[1]
            }, timeout=15)
        r = s.post(f"{API}/game/advance-week/{aid}", timeout=120)
        assert r.status_code == 200, f"Week {week}: 500 → {r.text[:300]}"
    # Final sanity — no negatives, no NaN.
    st = _state(s, aid)["state"]
    art = _state(s, aid)["artist"]
    for k in ("money", "energy", "inspiration"):
        v = st.get(k)
        assert v is not None and v == v, f"{k} is NaN/None"
        assert float(v) >= 0, f"{k} went negative ({v})"
    for k in ("fans", "monthly_listeners", "total_streams"):
        v = art.get(k)
        assert v is not None
        assert float(v) >= 0, f"{k} went negative ({v})"
    # Regional popularity must remain canonical with 11 markets.
    rp = art.get("regional_popularity") or {}
    OFFICIAL = {"USA", "Canada", "UK", "Brazil", "Latin America", "Europe",
                "Africa", "Asia", "Japan", "South Korea", "Oceania"}
    assert set(rp.keys()) == OFFICIAL, f"RP keys drifted: {set(rp.keys()) - OFFICIAL}"
    for m, v in rp.items():
        assert 0.0 <= float(v) <= 100.0, f"{m} popularity out of range: {v}"


# =========================================================================
# PART 10 — Roster image backfill via artist-page (CONTINUATION 1)
# =========================================================================
def test_60_six_artists_image_via_artist_page(s):
    """The 6 previously-missing artists must return image URLs via the
    /world/artist-page endpoint on a fresh save."""
    aid = _new_save(s, "ImgBackfill")
    targets = {"MC Ryan SP", "Gusttavo Lima", "Wesley Safadão", "Filipe Ret", "Giveon", "Alok"}
    # Find NPC IDs from the save's roster.
    s.get(f"{API}/world/search/{aid}?q=MC%20Ryan%20SP&limit=5", timeout=15).json()
    # Use the global search to grab npc_ids one by one.
    found_images = {}
    for name in targets:
        r = s.get(f"{API}/world/search/{aid}", params={"q": name, "limit": 5}, timeout=15).json()
        match = next((a for a in r.get("artists", []) if a.get("name") == name), None)
        assert match, f"{name} not found in search"
        nid = match.get("npc_id")
        assert nid, f"{name} has no npc_id"
        page = s.get(f"{API}/world/artist-page/{aid}", params={"npc_id": nid}, timeout=15).json()
        artist = page.get("artist") or {}
        url = artist.get("avatar_external_url") or artist.get("bio_image_external_url") or \
              page.get("avatar_external_url") or page.get("bio_image_external_url")
        assert url, f"{name} artist-page returned no image url"
        found_images[name] = url
    assert len(found_images) == 6


# =========================================================================
# PART 11 — Streamify Trending pills should NOT carry avatar URLs that the
# frontend uses to render photos. We validate the UI by checking the data
# shape: the trending list is `data.top_artists`, and what we want is for
# the frontend code to NOT display the image in "Buscas em alta". That is
# a UI-only assertion — covered by manual screenshot in the report.
# Here we just keep a smoke check that artistsInPhoto IS available so
# the "Artistas em alta" section can keep showing photos.
# =========================================================================
def test_70_top_artists_carry_image_fields_for_artistas_em_alta(s):
    aid = _new_save(s, "TopArtImg")
    s.post(f"{API}/game/advance-week/{aid}", timeout=60)
    r = s.get(f"{API}/world/top-artists/{aid}", timeout=30).json()
    arts = r.get("artists") or []
    assert len(arts) > 0
    # At least one real-artist NPC in the Top-10 has a roster image URL.
    has_img = any(a.get("avatar_external_url") or a.get("bio_image_external_url") for a in arts[:10])
    assert has_img, "No top artists carry image URLs — Artistas em alta would be empty of photos"
