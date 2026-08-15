"""
Billbowl Charts V1 + Streamify Final Cleanup + Advance Week UX
Backend integration tests using external HTTPS URL.
"""
import pytest
import requests

BASE_URL = "https://github-rising.preview.emergentagent.com/api"

MOVEMENT_VALUES = {"new", "re", "up", "down", "same"}
CHART_KEYS = ["hot100", "billbowl200", "artist100", "global200"]


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def artist_id(session):
    r = session.post(f"{BASE_URL}/game/init", json={
        "stage_name": "TEST_BB2",
        "genre": "Pop",
        "home_market": "USA",
        "is_test": True,
    }, timeout=60)
    assert r.status_code == 200, r.text
    data = r.json()
    aid = data.get("artist", {}).get("id") or data.get("id")
    assert aid, f"No artist id in {data}"
    return aid


# --- Advance week & core payloads ---
class TestAdvanceWeek:
    def test_advance_multiple_weeks(self, session, artist_id):
        for i in range(3):
            r = session.post(f"{BASE_URL}/game/advance-week/{artist_id}", timeout=90)
            assert r.status_code == 200, f"advance-week {i} failed: {r.text[:400]}"
            d = r.json()
            for key in ["week", "weekly_streams", "revenue", "streaming_summary", "weekly_summary", "billbowl"]:
                assert key in d, f"missing key {key} in advance-week response: {list(d.keys())}"
            ws = d["weekly_summary"]
            for key in ["streaming", "listener_change", "hype_change", "fans_gained", "billbowl_highlights"]:
                assert key in ws, f"weekly_summary missing {key}: {list(ws.keys())}"
            assert isinstance(ws["billbowl_highlights"], list)
            assert "main_market" in ws
            bb = d["billbowl"]
            assert "chart_totals" in bb
            for k in CHART_KEYS:
                assert k in bb["chart_totals"], f"chart_totals missing {k}"
            assert "player_highlights" in bb and isinstance(bb["player_highlights"], list)

    def test_main_market_streams_are_int(self, session, artist_id):
        r = session.post(f"{BASE_URL}/game/advance-week/{artist_id}", timeout=90)
        assert r.status_code == 200
        mm = r.json()["weekly_summary"].get("main_market")
        if mm:
            # streams field must be an int, not a money string
            streams = mm.get("streams") or mm.get("stream_count") or mm.get("weekly_streams")
            assert streams is not None, f"main_market has no streams field: {mm}"
            assert isinstance(streams, (int, float)), f"main_market streams not numeric: {mm}"


# --- Billbowl Home / Charts / Articles ---
class TestBillbowlEndpoints:
    def test_home(self, session, artist_id):
        r = session.get(f"{BASE_URL}/billbowl/{artist_id}/home", timeout=30)
        assert r.status_code == 200, r.text[:400]
        d = r.json()
        assert "week" in d
        assert isinstance(d.get("articles"), list)
        hl = d.get("highlights", {})
        for k in CHART_KEYS:
            assert k in hl, f"highlights missing {k}"
            entries = hl[k] if isinstance(hl[k], list) else hl[k].get("entries")
            assert isinstance(entries, list), f"highlights[{k}] has no entries: {hl[k]}"
        assert isinstance(d.get("charts_meta"), list) and len(d["charts_meta"]) == 4

    def test_charts_index(self, session, artist_id):
        r = session.get(f"{BASE_URL}/billbowl/{artist_id}/charts", timeout=30)
        assert r.status_code == 200
        d = r.json()
        assert "week" in d
        charts = d.get("charts")
        assert isinstance(charts, list) and len(charts) == 4
        for c in charts:
            assert "chart" in c and "top" in c
            assert len(c["top"]) <= 10

    @pytest.mark.parametrize("chart_id,max_len", [
        ("hot100", 100),
        ("billbowl200", 200),
        ("artist100", 100),
        ("global200", 200),
    ])
    def test_chart_by_id_shape(self, session, artist_id, chart_id, max_len):
        r = session.get(f"{BASE_URL}/billbowl/{artist_id}/charts/{chart_id}", timeout=30)
        assert r.status_code == 200, r.text[:400]
        d = r.json()
        assert "chart" in d and "entries" in d
        entries = d["entries"]
        assert len(entries) <= max_len
        ranks = [e["rank"] for e in entries]
        assert ranks == sorted(ranks), "entries not sorted by rank asc"
        for e in entries[:20]:  # spot check first 20
            for key in ["rank", "previous_rank", "delta", "movement", "peak_position",
                        "weeks_on_chart", "artist_name", "title", "points"]:
                assert key in e, f"{chart_id} entry missing {key}: {list(e.keys())}"
            assert e["movement"] in MOVEMENT_VALUES, f"bad movement {e['movement']}"
            pts = e["points"]
            assert pts is not None and pts >= 0 and pts == pts, f"invalid points {pts}"
            # cover payload
            has_cover = e.get("cover_image_url") or e.get("cover_color") or e.get("cover_b64") or e.get("cover_asset_id")
            assert has_cover, f"entry missing cover payload: {e}"

    def test_chart_invalid_id_404(self, session, artist_id):
        r = session.get(f"{BASE_URL}/billbowl/{artist_id}/charts/invalid_id", timeout=30)
        assert r.status_code == 404

    def test_articles_list_and_detail(self, session, artist_id):
        r = session.get(f"{BASE_URL}/billbowl/{artist_id}/articles", timeout=30)
        assert r.status_code == 200
        articles = r.json()
        # may be list or {"articles": [...]}
        if isinstance(articles, dict):
            articles = articles.get("articles", [])
        assert isinstance(articles, list)
        if articles:
            a = articles[0]
            for k in ["id", "title", "subtitle", "body", "category", "week"]:
                assert k in a, f"article missing {k}: {list(a.keys())}"
            r2 = session.get(f"{BASE_URL}/billbowl/{artist_id}/articles/{a['id']}", timeout=30)
            assert r2.status_code == 200
        r3 = session.get(f"{BASE_URL}/billbowl/{artist_id}/articles/does-not-exist", timeout=30)
        assert r3.status_code == 404


# --- Chart movement / persistence across weeks ---
class TestChartMovement:
    def test_movement_and_peak_persistence(self, session, artist_id):
        r1 = session.get(f"{BASE_URL}/billbowl/{artist_id}/charts/hot100", timeout=30)
        assert r1.status_code == 200
        before = {e["title"] + "|" + e["artist_name"]: e for e in r1.json()["entries"]}

        # advance one more week
        adv = session.post(f"{BASE_URL}/game/advance-week/{artist_id}", timeout=90)
        assert adv.status_code == 200

        r2 = session.get(f"{BASE_URL}/billbowl/{artist_id}/charts/hot100", timeout=30)
        assert r2.status_code == 200
        after = r2.json()["entries"]

        stayed = [e for e in after if (e["title"] + "|" + e["artist_name"]) in before]
        assert len(stayed) > 0, "No entries persisted; movement cannot be validated"

        movements = {e["movement"] for e in stayed}
        assert movements & {"same", "up", "down"}, f"expected movement other than 'new', got {movements}"

        for e in stayed:
            assert e["previous_rank"] is not None, f"stayed entry has null previous_rank: {e['title']}"
            assert isinstance(e["previous_rank"], int)
            assert e["delta"] is not None
            assert e["weeks_on_chart"] >= 2, f"weeks_on_chart not incremented: {e['weeks_on_chart']}"
            assert e["peak_position"] <= e["rank"], f"peak_position>rank: {e}"


# --- Streamify public vs analytics ---
class TestStreamifyRouting:
    def test_public_release_hides_financials(self, session, artist_id):
        r = session.get(f"{BASE_URL}/billbowl/{artist_id}/charts/hot100", timeout=30)
        entries = r.json()["entries"]
        release_id = None
        for e in entries:
            if e.get("release_id"):
                release_id = e["release_id"]
                break
        if not release_id:
            pytest.skip("No release_id in Hot 100 entries")
        r2 = session.get(f"{BASE_URL}/streamify/release/{release_id}", timeout=30)
        assert r2.status_code == 200, r2.text[:400]
        d = r2.json()
        forbidden = ["revenue", "revenue_by_market", "replay_value", "chart_eligible", "net_revenue_estimate"]
        for k in forbidden:
            assert k not in d, f"public release leaks {k}"
        for k in ["title", "artist_name", "tracks", "total_streams", "release_week", "is_player", "release_type", "genre"]:
            assert k in d, f"public release missing {k}: {list(d.keys())}"
        assert d.get("cover_image_url") or d.get("cover_color") or d.get("cover_b64") or d.get("cover_asset_id")

    def test_analytics_release_preserves_financials(self, session, artist_id):
        r = session.get(f"{BASE_URL}/billbowl/{artist_id}/charts/hot100", timeout=30)
        entries = r.json()["entries"]
        release_id = next((e["release_id"] for e in entries if e.get("release_id")), None)
        if not release_id:
            pytest.skip("No release_id")
        r2 = session.get(f"{BASE_URL}/world/release-detail/{release_id}", timeout=30)
        assert r2.status_code == 200, r2.text[:400]
        d = r2.json()
        for k in ["revenue", "revenue_by_market", "chart_eligible"]:
            assert k in d, f"analytics endpoint missing {k}"

    def test_public_release_404(self, session):
        r = session.get(f"{BASE_URL}/streamify/release/does-not-exist-id", timeout=30)
        assert r.status_code == 404


# --- NPC Cover Asset Pool ---
class TestNPCCovers:
    def test_asset_endpoint_returns_jpeg(self, session):
        r = session.get(f"{BASE_URL}/assets/npc-covers/npc_cover_001.jpg", timeout=30)
        assert r.status_code == 200, r.text[:200]
        ct = r.headers.get("content-type", "")
        assert "jpeg" in ct or "jpg" in ct, f"unexpected content-type: {ct}"

    def test_npc_entries_have_cover_urls(self, session, artist_id):
        r = session.get(f"{BASE_URL}/billbowl/{artist_id}/charts/hot100", timeout=30)
        entries = r.json()["entries"]
        npc = [e for e in entries if e.get("is_player") is False]
        assert npc, "no NPC entries in hot100"
        missing = []
        for e in npc[:30]:
            url = e.get("cover_image_url") or ""
            aid = e.get("cover_asset_id") or ""
            ok = url.startswith("/api/assets/npc-covers/") or aid.startswith("npc_cover_") or e.get("cover_color")
            if not ok:
                missing.append({"title": e.get("title"), "cover_image_url": url, "cover_asset_id": aid})
        assert not missing, f"NPC entries missing cover pool url: {missing[:5]}"


# --- New player zero-state ---
class TestZeroState:
    def test_fresh_save_no_player_in_hot100(self, session):
        r = session.post(f"{BASE_URL}/game/init", json={
            "stage_name": "TEST_BB2_ZERO",
            "genre": "Pop",
            "home_market": "USA",
            "is_test": True,
        }, timeout=60)
        assert r.status_code == 200
        aid = r.json().get("artist", {}).get("id") or r.json().get("id")
        assert aid
        # BEFORE any advance-week
        r2 = session.get(f"{BASE_URL}/billbowl/{aid}/charts/hot100", timeout=30)
        assert r2.status_code == 200
        entries = r2.json()["entries"]
        players_on = [e for e in entries if e.get("is_player")]
        assert not players_on, f"fresh player appears in hot100 with zero streams: {players_on}"

    def test_state_zero_hype_listeners(self, session):
        r = session.post(f"{BASE_URL}/game/init", json={
            "stage_name": "TEST_BB2_STATE",
            "genre": "Pop",
            "home_market": "USA",
            "is_test": True,
        }, timeout=60)
        aid = r.json().get("artist", {}).get("id") or r.json().get("id")
        r2 = session.get(f"{BASE_URL}/game/state/{aid}", timeout=30)
        assert r2.status_code == 200
        d = r2.json()
        artist = d.get("artist", d)
        assert artist.get("hype", 0) == 0
        assert artist.get("monthly_listeners", 0) == 0


# --- Regression checks ---
class TestRegressions:
    def test_top_artists_sorted_by_listeners(self, session, artist_id):
        r = session.get(f"{BASE_URL}/world/top-artists/{artist_id}", timeout=30)
        assert r.status_code == 200
        d = r.json()
        items = d if isinstance(d, list) else d.get("artists") or d.get("items") or []
        listeners = [a.get("monthly_listeners", 0) for a in items]
        assert listeners == sorted(listeners, reverse=True), "top-artists not sorted desc"

    def test_playlist_library(self, session, artist_id):
        r = session.get(f"{BASE_URL}/world/playlist-library/{artist_id}", timeout=30)
        assert r.status_code == 200
        d = r.json()
        playlists = d.get("playlists") or d.get("items") or (d if isinstance(d, list) else [])
        total = d.get("total") if isinstance(d, dict) else None
        count = total if total is not None else len(playlists)
        assert count >= 30, f"expected ~37 playlists, got {count}"


# --- cleanup ---
def test_zzz_cleanup(session):
    r = session.delete(f"{BASE_URL}/saves/test-cleanup", timeout=30)
    assert r.status_code in (200, 204), r.text[:200]
