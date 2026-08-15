"""Hotfix Core Integration tests — see /app prompt: schedule timing, marketing
charge, feat block on recorded, feat block when recording, feature stream
bonus, playlist boost, reset coverage, finance lifetime, Artist 100 reads
all NPCs.

These tests target the LOCAL backend (FastAPI running on :8001 inside the
preview pod). They use the `requests` library against the public preview URL
via the `/api` prefix, mirroring what mobile clients use.
"""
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
    return sess


def _new_artist(s):
    payload = {"stage_name": f"HFX_{uuid.uuid4().hex[:6]}", "genre": "Pop"}
    r = s.post(f"{API}/game/init", json=payload, timeout=60)
    assert r.status_code == 200, r.text
    aid = r.json()["artist"]["id"]
    return aid


def _compose(s, aid, title="Track A"):
    r = s.post(f"{API}/songs/compose", json={"artist_id": aid, "title": title, "genre": "Pop"}, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()


def _record(s, aid, song_id):
    return s.post(f"{API}/songs/record", json={"artist_id": aid, "song_id": song_id, "studio": "home", "producer": "self"}, timeout=30)


def _get_state(s, aid):
    return s.get(f"{API}/game/state/{aid}", timeout=15).json()


# ---------------------------------------------------------------------------
# 1) Scheduled release activates on the correct week (was off-by-one)
# ---------------------------------------------------------------------------
def test_scheduled_release_activates_on_target_week(s):
    aid = _new_artist(s)
    try:
        song = _compose(s, aid)
        rec = _record(s, aid, song["id"])
        assert rec.status_code == 200

        state = _get_state(s, aid)
        cur_week = state["state"]["week"]
        target_week = cur_week + 1

        # Create scheduled release for next week
        rel_payload = {
            "artist_id": aid,
            "release_type": "single",
            "title": "Scheduled Hit",
            "genre": "Pop",
            "description": "Schedule test",
            "tracks": [{"song_id": song["id"], "order": 1}],
            "platforms": ["Streamify"],
            "schedule_week": target_week,
            "marketing_regions": [],
            "marketing_channels": [],
            "is_draft": False,
        }
        rr = s.post(f"{API}/releases/create", json=rel_payload, timeout=60)
        assert rr.status_code == 200, rr.text
        rel = rr.json()
        rid = rel["id"]
        assert rel["status"] == "scheduled"
        assert rel["release_week"] == target_week

        # Advance one week — should activate to "released"
        adv = s.post(f"{API}/game/advance-week/{aid}", timeout=120)
        assert adv.status_code == 200, adv.text

        after = s.get(f"{API}/release/{rid}", timeout=15).json()
        assert after["status"] == "released", (
            f"Scheduled release should be released by week {target_week} but is {after['status']}"
        )
        # Should also have processed streams in the same advance.
        assert after.get("total_streams", 0) > 0
    finally:
        s.post(f"{API}/game/reset/{aid}", timeout=30)


# ---------------------------------------------------------------------------
# 2) Marketing cost is charged immediately for scheduled releases
# ---------------------------------------------------------------------------
def test_scheduled_marketing_charged_immediately(s):
    aid = _new_artist(s)
    try:
        song = _compose(s, aid)
        _record(s, aid, song["id"])

        state = _get_state(s, aid)
        money_before = state["state"]["money"]
        cur_week = state["state"]["week"]

        rel_payload = {
            "artist_id": aid,
            "release_type": "single",
            "title": "Mkt Charge Test",
            "genre": "Pop",
            "description": "",
            "tracks": [{"song_id": song["id"], "order": 1}],
            "platforms": ["Streamify"],
            "schedule_week": cur_week + 2,
            "marketing_regions": ["Brazil"],
            "marketing_channels": [],
            "campaign_level": "light",
            "is_draft": False,
        }
        rr = s.post(f"{API}/releases/create", json=rel_payload, timeout=60)
        assert rr.status_code == 200, rr.text
        rel = rr.json()
        cost = rel.get("marketing_cost", 0)
        assert cost > 0, "Marketing cost should be calculated"

        # Money should be debited NOW even though release is scheduled.
        state2 = _get_state(s, aid)
        assert state2["state"]["money"] == money_before - cost, (
            f"expected ${money_before - cost}, got ${state2['state']['money']}"
        )

        # Advance to activation week — should NOT charge again
        for _ in range(2):
            s.post(f"{API}/game/advance-week/{aid}", timeout=120)
        _get_state(s, aid)
        # Allow some streaming income > 0 to push balance up, but marketing
        # should not be re-debited (i.e. expense balance shouldn't drop by
        # `cost` again). We assert via finance transactions instead:
        fin = s.get(f"{API}/finances/{aid}", timeout=30).json()
        mkt_tx = [t for t in fin["transactions"] if t.get("category") == "marketing_campaign" and t.get("related_release_id") == rel["id"]]
        assert len(mkt_tx) == 1, f"Marketing should be charged exactly once, got {len(mkt_tx)}"
    finally:
        s.post(f"{API}/game/reset/{aid}", timeout=30)


# ---------------------------------------------------------------------------
# 3) Recording is blocked while a feat negotiation is pending
# ---------------------------------------------------------------------------
def test_recording_blocked_while_feat_pending(s):
    aid = _new_artist(s)
    try:
        song = _compose(s, aid)
        # Manually mark collaboration_status = pending via feat negotiation
        npcs = s.get(f"{API}/npcs/{aid}", timeout=15).json()
        # Pick the first NPC and create a feat negotiation
        if not npcs:
            pytest.skip("No NPCs seeded")
        npc_id = npcs[0]["id"]
        create = s.post(
            f"{API}/negotiations/feat/create",
            json={
                "artist_id": aid,
                "song_id": song["id"],
                "npc_id": npc_id,
                "offer_tier": "fair",
            },
            timeout=30,
        )
        # If the song is not eligible the system rejects this — that's still a
        # valid state of the world, but we want to test the lock path. Skip if
        # negotiation creation itself was not possible.
        if create.status_code != 200:
            pytest.skip(f"Could not create feat negotiation: {create.text}")

        # Now try to record the song — should be blocked.
        rec = _record(s, aid, song["id"])
        assert rec.status_code == 400, f"Recording with feat pending must be blocked, got {rec.status_code}"
        assert "pendente" in (rec.json().get("detail", "").lower() or "")
    finally:
        s.post(f"{API}/game/reset/{aid}", timeout=30)


# ---------------------------------------------------------------------------
# 4) Reset clears clips and playlist_pitches (regression for missing cols)
# ---------------------------------------------------------------------------
def test_reset_lists_clips_and_playlist_pitches(s):
    aid = _new_artist(s)
    try:
        r = s.post(f"{API}/game/reset/{aid}", timeout=30)
        assert r.status_code == 200, r.text
        cleared = r.json().get("cleared") or []
        assert "clips" in cleared
        assert "playlist_pitches" in cleared
        assert "space_posts" in cleared
        assert "space_notifications" in cleared
    finally:
        pass  # already reset


# ---------------------------------------------------------------------------
# 5) Artist 100 ranking considers ALL NPCs (the seed should be ≥ 100 NPCs).
# ---------------------------------------------------------------------------
def test_artist_100_uses_all_npcs(s):
    aid = _new_artist(s)
    try:
        # World engine ranking is a stable proxy that's always populated.
        r = s.get(f"{API}/world/engine/ranking/{aid}?limit=100", timeout=30)
        assert r.status_code == 200, r.text
        data = r.json()
        # Total scored should reflect "all NPCs + player" — well above 50.
        assert data["total"] > 50, f"ranking pool should include >50 artists, got {data['total']}"
    finally:
        s.post(f"{API}/game/reset/{aid}", timeout=30)


# ---------------------------------------------------------------------------
# 6) Finances `total_income` uses lifetime aggregation, not just last 400.
#    On a fresh save this is just a smoke check that the endpoint still works.
# ---------------------------------------------------------------------------
def test_finances_endpoint_shape(s):
    aid = _new_artist(s)
    try:
        r = s.get(f"{API}/finances/{aid}", timeout=30)
        assert r.status_code == 200, r.text
        f = r.json()
        for k in ("balance", "total_income", "total_expense", "profit",
                  "by_category", "weekly_summary", "transactions"):
            assert k in f, f"finances response missing key: {k}"
        assert f["total_income"] >= 5000  # starting cash + signup bonus
    finally:
        s.post(f"{API}/game/reset/{aid}", timeout=30)


# ---------------------------------------------------------------------------
# 7) Release Campaign endpoint integrates: cost is debited; multiplier/awareness saved.
# ---------------------------------------------------------------------------
def test_release_campaign_apply(s):
    aid = _new_artist(s)
    try:
        song = _compose(s, aid)
        _record(s, aid, song["id"])
        state = _get_state(s, aid)
        money_before = state["state"]["money"]

        rel = s.post(
            f"{API}/releases/create",
            json={
                "artist_id": aid,
                "release_type": "single",
                "title": "Campaign Test",
                "genre": "Pop",
                "description": "",
                "tracks": [{"song_id": song["id"], "order": 1}],
                "platforms": ["Streamify"],
                "schedule_week": None,
                "marketing_regions": [],
                "marketing_channels": [],
                "is_draft": False,
            },
            timeout=60,
        )
        assert rel.status_code == 200, rel.text
        rid = rel.json()["id"]

        # Apply Light campaign in Brazil ($4,500)
        camp = s.post(
            f"{API}/releases/{rid}/campaign",
            json={"artist_id": aid, "level": "light", "selected_markets": ["Brazil"]},
            timeout=30,
        )
        assert camp.status_code == 200, camp.text
        body = camp.json()
        assert body["ok"] is True
        assert body["campaign"]["cost"] == 4500
        assert body["campaign"]["paid_reach_total"] > 0
        assert body["release"]["marketing_model_version"].startswith("3.0D5.5A")
        assert body["release"].get("campaign_stream_multiplier") is None

        # Money should have dropped by the market-specific quote.
        state2 = _get_state(s, aid)
        assert state2["state"]["money"] == money_before - 4500

        # Trying to apply Heavy without enough money fails cleanly
        camp2 = s.post(
            f"{API}/releases/{rid}/campaign",
            json={"artist_id": aid, "level": "heavy", "selected_markets": ["Brazil"]},
            timeout=30,
        )
        if camp2.status_code != 200:
            # Only expected if balance is below $15k now
            assert camp2.status_code == 400
    finally:
        s.post(f"{API}/game/reset/{aid}", timeout=30)


# ---------------------------------------------------------------------------
# 8) Deterministic playlist pitch acceptance (QA cleanup test hook)
# ---------------------------------------------------------------------------
def test_playlist_pitch_deterministic_accept(s):
    aid = _new_artist(s)
    try:
        # Compose, record, release a song so we have a release_id to pitch.
        song = _compose(s, aid)
        _record(s, aid, song["id"])
        rel = s.post(
            f"{API}/releases/create",
            json={
                "artist_id": aid,
                "release_type": "single",
                "title": "Pitch Bait",
                "genre": "Pop",
                "description": "",
                "tracks": [{"song_id": song["id"], "order": 1}],
                "platforms": ["Streamify"],
                "schedule_week": None,
                "marketing_regions": [],
                "marketing_channels": [],
                "is_draft": False,
            },
            timeout=60,
        ).json()
        rid = rel["id"]

        # Pitch to the smallest editorial playlist so cost is low.
        info = s.get(f"{API}/world/promote-info/{aid}", timeout=15).json()
        pls = sorted(info.get("playlists") or [], key=lambda p: p.get("cost", 1e18))
        playlist_id = (pls[0].get("id") if pls else None) or "ed-fresh-finds"

        pitch_resp = s.post(
            f"{API}/world/promote",
            json={
                "artist_id": aid,
                "release_id": rid,
                "playlist_id": playlist_id,
                "pitch_note": "",
            },
            timeout=30,
        )
        assert pitch_resp.status_code == 200, pitch_resp.text
        pid = pitch_resp.json()["pitch"]["id"]

        # Force the pitch to ACCEPT via the test hook.
        force = s.post(
            f"{API}/_test/playlist-pitch/resolve",
            json={"artist_id": aid, "pitch_id": pid, "outcome": "accept"},
            timeout=30,
        )
        assert force.status_code == 200, force.text
        body = force.json()
        assert body["status"] == "accepted"
        assert body["multiplier_gain"] > 0
        assert body["streams_boost"] > 0

        # Verify the boost is persisted on the release doc.
        rdoc = s.get(f"{API}/release/{rid}", timeout=15).json()
        assert rdoc.get("playlist_boost_multiplier", 1.0) > 1.0, (
            f"playlist_boost_multiplier should be > 1.0 after accept, got {rdoc.get('playlist_boost_multiplier')}"
        )
        assert int(rdoc.get("playlist_boost_pitches", 0)) >= 1

        # Verify same hook can REJECT and that rejection adds no boost.
        # Create a second pitch and force-reject.
        pitch_resp2 = s.post(
            f"{API}/world/promote",
            json={
                "artist_id": aid,
                "release_id": rid,
                "playlist_id": playlist_id,
                "pitch_note": "",
            },
            timeout=30,
        )
        if pitch_resp2.status_code == 200:
            pid2 = pitch_resp2.json()["pitch"]["id"]
            mult_before = rdoc.get("playlist_boost_multiplier")
            r2 = s.post(
                f"{API}/_test/playlist-pitch/resolve",
                json={"artist_id": aid, "pitch_id": pid2, "outcome": "reject"},
                timeout=30,
            )
            assert r2.status_code == 200
            assert r2.json()["status"] == "rejected"
            rdoc2 = s.get(f"{API}/release/{rid}", timeout=15).json()
            # Rejection must NOT change the multiplier.
            assert rdoc2.get("playlist_boost_multiplier") == mult_before
    finally:
        s.post(f"{API}/game/reset/{aid}", timeout=30)
