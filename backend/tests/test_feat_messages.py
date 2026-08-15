"""Backend tests for Messages Foundation + Feat Contract System V1.

Covers /api/negotiations/feat/* and /api/messages/career/*
plus regressions on /api/game/init, /api/songs/compose, /api/game/advance-week,
/api/world/event-log, /api/world/release-detail, /api/songs/{aid}.
"""
import os
import uuid
import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL") or os.environ.get("EXPO_BACKEND_URL")
if not BASE_URL:
    pytest.skip("requires EXPO_PUBLIC_BACKEND_URL", allow_module_level=True)
BASE_URL = BASE_URL.rstrip("/")

API = f"{BASE_URL}/api"


@pytest.fixture(scope="module")
def api():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


# ---------------------------------------------------------------------------
# Setup helpers / fixtures
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def artist(api):
    """Create a fresh artist + tear down."""
    payload = {"stage_name": f"TEST_feat_{uuid.uuid4().hex[:6]}", "genre": "Pop"}
    r = api.post(f"{API}/game/init", json=payload, timeout=90)
    assert r.status_code == 200, r.text
    data = r.json()
    aid = data["artist"]["id"]
    yield aid
    api.post(f"{API}/game/reset/{aid}", timeout=30)


def _compose(api, aid, title=None):
    body = {
        "artist_id": aid,
        "title": title or f"TEST song {uuid.uuid4().hex[:5]}",
        "genre": "Pop",
        "concept": "feat-test",
    }
    r = api.post(f"{API}/songs/compose", json=body, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------------------
# Module: regression on basic flow
# ---------------------------------------------------------------------------
class TestBasics:
    def test_game_init_persisted(self, api, artist):
        r = api.get(f"{API}/game/state/{artist}", timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert d["state"]["week"] == 1
        assert d["artist"]["id"] == artist

    def test_compose_returns_composed(self, api, artist):
        s = _compose(api, artist)
        assert s["stage"] == "composed"
        assert s["artist_id"] == artist
        assert "_id" not in s


# ---------------------------------------------------------------------------
# Module: eligible-songs / eligible-npcs
# ---------------------------------------------------------------------------
class TestEligibility:
    def test_eligible_songs_only_composed(self, api, artist):
        _compose(api, artist, title="TEST_elig_one")
        r = api.get(f"{API}/negotiations/feat/{artist}/eligible-songs", timeout=15)
        assert r.status_code == 200, r.text
        songs = r.json()
        assert isinstance(songs, list)
        assert len(songs) >= 1
        for s in songs:
            assert s["stage"] == "composed"
            assert "collaboration_status" in s
            assert "featured_artists" in s

    def test_eligible_npcs_buckets(self, api, artist):
        r = api.get(f"{API}/negotiations/feat/{artist}/eligible-npcs", timeout=20)
        assert r.status_code == 200, r.text
        d = r.json()
        assert set(d.keys()) >= {"available", "difficult", "unavailable"}
        for bucket in ("available", "difficult", "unavailable"):
            assert isinstance(d[bucket], list)
        # combined non-empty (we just seeded 230 NPCs)
        total = len(d["available"]) + len(d["difficult"]) + len(d["unavailable"])
        assert total > 0
        # field shape on at least one
        sample = (d["available"] or d["difficult"] or d["unavailable"])[0]
        for k in ("npc_id", "name", "asking_price", "compatibility_score",
                  "estimated_chance_pct", "status"):
            assert k in sample, f"missing key {k}"


# ---------------------------------------------------------------------------
# Module: full pipeline create → advance → resolve → confirm
# ---------------------------------------------------------------------------
class TestFeatPipeline:
    @pytest.fixture(scope="class")
    def negotiation_ctx(self, api, artist):
        """Create a song + start a premium feat negotiation with an available NPC."""
        song = _compose(api, artist, title="TEST_pipeline_song")
        # Pick available NPC with highest chance
        r = api.get(f"{API}/negotiations/feat/{artist}/eligible-npcs", timeout=20)
        d = r.json()
        pool = d["available"] or d["difficult"]
        assert pool, "no eligible NPCs"
        npc = pool[0]
        body = {
            "artist_id": artist,
            "song_id": song["id"],
            "npc_id": npc["npc_id"],
            "offer_tier": "premium",
        }
        cr = api.post(f"{API}/negotiations/feat/create", json=body, timeout=20)
        assert cr.status_code == 200, cr.text
        neg = cr.json()
        return {"song": song, "npc": npc, "neg": neg}

    def test_create_negotiation_shape(self, negotiation_ctx):
        neg = negotiation_ctx["neg"]
        assert neg["status"] == "pending"
        assert neg["related_song_id"] == negotiation_ctx["song"]["id"]
        assert neg["target_npc_id"] == negotiation_ctx["npc"]["npc_id"]
        assert neg["offered_fee"] > 0
        assert neg["thread_id"]

    def test_list_negotiations(self, api, artist, negotiation_ctx):
        r = api.get(f"{API}/negotiations/{artist}", timeout=15)
        assert r.status_code == 200
        lst = r.json()
        assert any(n["id"] == negotiation_ctx["neg"]["id"] for n in lst)

    def test_detail_negotiation(self, api, negotiation_ctx):
        nid = negotiation_ctx["neg"]["id"]
        r = api.get(f"{API}/negotiations/detail/{nid}", timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert d["id"] == nid
        assert d["status"] in ("pending", "accepted", "declined", "countered")

    def test_messages_inbox_has_thread(self, api, artist, negotiation_ctx):
        r = api.get(f"{API}/messages/career/{artist}", timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert "threads" in d and "unread_total" in d
        tid = negotiation_ctx["neg"]["thread_id"]
        assert any(t["thread_id"] == tid for t in d["threads"])

    def test_thread_detail_has_messages(self, api, artist, negotiation_ctx):
        tid = negotiation_ctx["neg"]["thread_id"]
        r = api.get(f"{API}/messages/career/{artist}/thread/{tid}", timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert d["thread_id"] == tid
        assert isinstance(d["messages"], list)
        assert len(d["messages"]) >= 1
        assert d["negotiation"] is not None

    def test_advance_week_resolves_negotiation(self, api, artist, negotiation_ctx):
        """After advance-week, status should not be 'pending' anymore."""
        nid = negotiation_ctx["neg"]["id"]
        # Try up to 4 advance-weeks (counter can leave status=countered)
        final_status = "pending"
        for _ in range(4):
            r = api.post(f"{API}/game/advance-week/{artist}", timeout=60)
            assert r.status_code == 200, r.text
            d = api.get(f"{API}/negotiations/detail/{nid}", timeout=15).json()
            final_status = d["status"]
            if final_status in ("accepted", "declined", "confirmed"):
                break
            if final_status == "countered":
                # In countered state, additional advances should not resolve to
                # accepted/declined without player input. Stop here.
                break
        assert final_status in ("accepted", "declined", "countered"), final_status
        negotiation_ctx["final_status"] = final_status

    def test_event_log_emits_feat_kinds(self, api, artist, negotiation_ctx):
        r = api.get(f"{API}/world/event-log/{artist}", timeout=15)
        assert r.status_code == 200
        events = r.json().get("events", r.json())
        if isinstance(events, dict):
            events = events.get("events", [])
        kinds = {e.get("kind") for e in events}
        assert "feat_request_sent" in kinds
        # Resolution event must exist
        assert kinds & {"feat_request_accepted", "feat_request_declined", "feat_counter_offer"}

    def test_confirm_or_validate(self, api, artist, negotiation_ctx):
        """If accepted, confirm and validate persistence. If declined/countered, skip confirm."""
        nid = negotiation_ctx["neg"]["id"]
        detail = api.get(f"{API}/negotiations/detail/{nid}", timeout=15).json()
        status = detail["status"]
        if status != "accepted":
            pytest.skip(f"Negotiation resolved as {status}; confirm path not applicable")

        # Confirm: should debit money and attach feat
        state_before = api.get(f"{API}/game/state/{artist}", timeout=15).json()["state"]
        money_before = state_before["money"]
        fee = int(detail["final_fee"] or detail["offered_fee"])
        # If money is insufficient (premium > $5000), validate the 400 response and stop.
        if money_before < fee:
            r = api.post(f"{API}/negotiations/{nid}/confirm",
                         params={"artist_id": artist}, timeout=15)
            assert r.status_code == 400, r.text
            assert "saldo" in r.text.lower() or "insufic" in r.text.lower()
            negotiation_ctx["confirmed"] = False
            return

        r = api.post(f"{API}/negotiations/{nid}/confirm",
                     params={"artist_id": artist}, timeout=20)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["ok"] is True
        assert body["fee"] == fee

        # Money debited
        state_after = api.get(f"{API}/game/state/{artist}", timeout=15).json()["state"]
        assert state_after["money"] == pytest.approx(money_before - fee, abs=1.0)

        # Song mutated
        songs = api.get(f"{API}/songs/{artist}", timeout=15).json()
        song = next(s for s in songs if s["id"] == negotiation_ctx["song"]["id"])
        assert song.get("collaboration_status") == "confirmed"
        assert len(song.get("featured_artists") or []) >= 1
        assert song.get("feature_cost", 0) >= fee
        assert song.get("feature_hype_bonus", 0) >= 0

        # event_log has confirmed
        events = api.get(f"{API}/world/event-log/{artist}", timeout=15).json().get("events", [])
        assert any(e.get("kind") == "feat_deal_confirmed" for e in events)
        negotiation_ctx["confirmed"] = True


# ---------------------------------------------------------------------------
# Module: insufficient balance scenario (uses isolated artist)
# ---------------------------------------------------------------------------
class TestInsufficientBalance:
    @pytest.fixture(scope="class")
    def small_artist(self, api):
        payload = {"stage_name": f"TEST_poor_{uuid.uuid4().hex[:5]}", "genre": "Pop"}
        r = api.post(f"{API}/game/init", json=payload, timeout=90)
        assert r.status_code == 200
        aid = r.json()["artist"]["id"]
        yield aid
        api.post(f"{API}/game/reset/{aid}", timeout=30)

    def test_confirm_insufficient_returns_400(self, api, small_artist):
        # Compose song
        song = _compose(api, small_artist, title="TEST_poor_song")
        # Find a high-tier expensive NPC (look in 'difficult' or any with high asking_price)
        npcs = api.get(f"{API}/negotiations/feat/{small_artist}/eligible-npcs", timeout=20).json()
        pool = npcs["available"] + npcs["difficult"]
        if not pool:
            pytest.skip("no NPCs to test against")
        # pick the most expensive one
        target = max(pool, key=lambda n: n["asking_price"])
        # Force fee > $5000 — premium tier on an expensive NPC
        body = {
            "artist_id": small_artist,
            "song_id": song["id"],
            "npc_id": target["npc_id"],
            "offer_tier": "custom",
            "custom_fee": 1_000_000,  # absurdly large to guarantee insufficient
        }
        cr = api.post(f"{API}/negotiations/feat/create", json=body, timeout=20)
        assert cr.status_code == 200, cr.text
        nid = cr.json()["id"]
        # Advance up to 6 weeks looking for accepted
        for _ in range(6):
            api.post(f"{API}/game/advance-week/{small_artist}", timeout=60)
            d = api.get(f"{API}/negotiations/detail/{nid}", timeout=15).json()
            if d["status"] == "accepted":
                break
        d = api.get(f"{API}/negotiations/detail/{nid}", timeout=15).json()
        if d["status"] != "accepted":
            # Confirm path requires accepted; test confirm rejects non-accepted
            r = api.post(f"{API}/negotiations/{nid}/confirm",
                         params={"artist_id": small_artist}, timeout=15)
            assert r.status_code == 400
            return
        # Insufficient balance path
        r = api.post(f"{API}/negotiations/{nid}/confirm",
                     params={"artist_id": small_artist}, timeout=15)
        assert r.status_code == 400, r.text
        msg = r.text.lower()
        assert "saldo" in msg or "insufic" in msg


# ---------------------------------------------------------------------------
# Module: cancel negotiation
# ---------------------------------------------------------------------------
class TestCancel:
    def test_cancel_pending(self, api, artist):
        # Need a clean pending negotiation
        song = _compose(api, artist, title="TEST_cancel_song")
        npcs = api.get(f"{API}/negotiations/feat/{artist}/eligible-npcs", timeout=20).json()
        pool = npcs["available"] or npcs["difficult"]
        if not pool:
            pytest.skip("no NPCs")
        npc = pool[0]
        body = {
            "artist_id": artist,
            "song_id": song["id"],
            "npc_id": npc["npc_id"],
            "offer_tier": "fair",
        }
        cr = api.post(f"{API}/negotiations/feat/create", json=body, timeout=20)
        assert cr.status_code == 200, cr.text
        nid = cr.json()["id"]
        r = api.post(f"{API}/negotiations/{nid}/cancel",
                     params={"artist_id": artist}, timeout=15)
        assert r.status_code == 200
        # status now cancelled
        d = api.get(f"{API}/negotiations/detail/{nid}", timeout=15).json()
        assert d["status"] == "cancelled"


# ---------------------------------------------------------------------------
# Module: release with confirmed feat
# ---------------------------------------------------------------------------
class TestReleaseFeatDisplay:
    @pytest.fixture(scope="class")
    def fresh_artist(self, api):
        payload = {"stage_name": f"TEST_rel_{uuid.uuid4().hex[:5]}", "genre": "Pop"}
        r = api.post(f"{API}/game/init", json=payload, timeout=90)
        assert r.status_code == 200
        aid = r.json()["artist"]["id"]
        yield aid
        api.post(f"{API}/game/reset/{aid}", timeout=30)

    def test_release_detail_with_feat_song(self, api, fresh_artist):
        """End-to-end: feat → accepted → confirmed → record → release → display_title."""
        aid = fresh_artist
        # 1. compose song
        song = _compose(api, aid, title="TEST_release_feat")

        # 2. pick a cheap available NPC (asking price within $5000 budget)
        npcs = api.get(f"{API}/negotiations/feat/{aid}/eligible-npcs", timeout=20).json()
        pool = (npcs["available"] or []) + (npcs["difficult"] or [])
        cheap = [n for n in pool if n["asking_price"] <= 2500]
        if not cheap:
            pytest.skip("no affordable NPCs available")
        cheap.sort(key=lambda n: -n["estimated_chance_pct"])
        npc = cheap[0]

        # 3. create with premium tier (higher acceptance bias)
        body = {
            "artist_id": aid,
            "song_id": song["id"],
            "npc_id": npc["npc_id"],
            "offer_tier": "premium",
        }
        cr = api.post(f"{API}/negotiations/feat/create", json=body, timeout=20)
        assert cr.status_code == 200, cr.text
        nid = cr.json()["id"]
        # Advance until accepted/declined (up to 6 weeks)
        final = None
        for _ in range(6):
            api.post(f"{API}/game/advance-week/{artist}", timeout=60)
            d = api.get(f"{API}/negotiations/detail/{nid}", timeout=15).json()
            if d["status"] in ("accepted", "declined"):
                final = d["status"]
                break
        if final != "accepted":
            pytest.skip(f"NPC did not accept (got {final}); release test needs accepted")

        # 4. confirm
        r = api.post(f"{API}/negotiations/{nid}/confirm",
                     params={"artist_id": artist}, timeout=20)
        assert r.status_code == 200, r.text

        # 5. record song so it's eligible for release
        rec = api.post(f"{API}/songs/record", json={
            "artist_id": artist,
            "song_id": song["id"],
            "studio": "home",
            "producer": "self",
        }, timeout=30)
        assert rec.status_code == 200, rec.text

        # 6. create single release
        rel = api.post(f"{API}/releases/create", json={
            "artist_id": artist,
            "release_type": "single",
            "title": "TEST_single_feat",
            "genre": "Pop",
            "description": "",
            "explicit": False,
            "tracks": [{"song_id": song["id"], "order": 1}],
            "platforms": ["streamify"],
            "marketing_regions": [],
            "marketing_channels": [],
        }, timeout=30)
        assert rel.status_code == 200, rel.text
        release_id = rel.json().get("release", rel.json()).get("id") or rel.json().get("id")
        assert release_id

        # 7. release-detail should expose feat
        rd = api.get(f"{API}/world/release-detail/{release_id}", timeout=15)
        assert rd.status_code == 200
        data = rd.json()
        tracks = data["tracks"]
        assert len(tracks) == 1
        t = tracks[0]
        assert isinstance(t.get("featured_artists"), list)
        assert len(t["featured_artists"]) >= 1
        assert "feat." in t["display_title"].lower()
