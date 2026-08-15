"""
Billbowl V1.1 + NPC Album Tracklist Fix + Chart UX Polish + Magazine Upgrade
Backend integration tests. Uses external preview HTTPS URL per review request.
"""
import pytest
import requests
import statistics

BASE_URL = "https://github-rising.preview.emergentagent.com/api"

CHART_KEYS = ["hot100", "billbowl200", "artist100", "global200"]
MOVEMENT_VALUES = {"new", "re", "up", "down", "same"}


# --- Shared fixtures ---
@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def artist_id(session):
    r = session.post(f"{BASE_URL}/game/init", json={
        "stage_name": "TEST_V11B",
        "genre": "Pop",
        "home_market": "USA",
        "is_test": True,
    }, timeout=60)
    assert r.status_code == 200, r.text
    data = r.json()
    aid = data.get("artist", {}).get("id") or data.get("id")
    assert aid, f"No artist id in {data}"
    # Advance 3 weeks up-front so Billbowl has data.
    for i in range(3):
        adv = session.post(f"{BASE_URL}/game/advance-week/{aid}", timeout=90)
        assert adv.status_code == 200, f"advance-week {i} failed: {adv.text[:400]}"
    return aid


# --- 1. Artist 100 must not hang / must return valid shape ---
class TestArtist100:
    def test_artist100_returns_entries(self, session, artist_id):
        r = session.get(f"{BASE_URL}/billbowl/{artist_id}/charts/artist100", timeout=15)
        assert r.status_code == 200, r.text[:400]
        d = r.json()
        assert "chart" in d and "week" in d and "entries" in d
        entries = d["entries"]
        assert isinstance(entries, list)
        assert len(entries) > 0, "Artist 100 returned empty entries — must have NPCs"

    def test_artist100_entry_fields(self, session, artist_id):
        r = session.get(f"{BASE_URL}/billbowl/{artist_id}/charts/artist100", timeout=15)
        entries = r.json()["entries"]
        for e in entries[:20]:
            for key in ["rank", "artist_name", "monthly_listeners", "weekly_streams",
                        "points", "movement", "peak_position", "weeks_on_chart", "statuses"]:
                assert key in e, f"artist100 entry missing '{key}': {list(e.keys())}"
            assert isinstance(e["monthly_listeners"], int), f"monthly_listeners not int: {e['monthly_listeners']}"
            assert isinstance(e["weekly_streams"], int), f"weekly_streams not int: {e['weekly_streams']}"
            assert e["points"] >= 0
            assert e["movement"] in MOVEMENT_VALUES
            assert isinstance(e["statuses"], list)
            # cover payload
            has_cover = e.get("cover_image_url") or e.get("cover_color") or e.get("cover_asset_id") or e.get("cover_b64")
            assert has_cover, f"artist100 entry missing cover payload: {e}"


# --- 2. Hot 100 statuses ---
class TestHot100Statuses:
    def test_hot100_statuses_field(self, session, artist_id):
        r = session.get(f"{BASE_URL}/billbowl/{artist_id}/charts/hot100", timeout=15)
        assert r.status_code == 200
        entries = r.json()["entries"]
        assert entries, "hot100 empty"
        for e in entries[:30]:
            assert "statuses" in e, f"hot100 entry missing statuses: {list(e.keys())}"
            assert isinstance(e["statuses"], list)

    def test_hot100_top10_has_status_after_2plus_weeks(self, session, artist_id):
        r = session.get(f"{BASE_URL}/billbowl/{artist_id}/charts/hot100", timeout=15)
        entries = r.json()["entries"]
        top10 = entries[:10]
        # Some top-10 entries after 2+ weeks should carry top_10 or number_one
        matches = [e for e in top10 if e.get("weeks_on_chart", 0) >= 2 and
                   ({"top_10", "number_one"} & set(e.get("statuses", [])))]
        # We advanced 3 weeks; expect at least 1 top-10 entry carrying a status badge
        assert matches, f"No top-10 entries carry top_10/number_one status after 2+ weeks; " \
                        f"top10 statuses={[e.get('statuses') for e in top10]}"


# --- 3. Billbowl 200 / Global 200 shape ---
class TestOtherCharts:
    @pytest.mark.parametrize("chart_id,max_len", [("billbowl200", 200), ("global200", 200)])
    def test_shape(self, session, artist_id, chart_id, max_len):
        r = session.get(f"{BASE_URL}/billbowl/{artist_id}/charts/{chart_id}", timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert "chart" in d and "entries" in d and "week" in d
        assert len(d["entries"]) <= max_len

    def test_invalid_chart_404(self, session, artist_id):
        r = session.get(f"{BASE_URL}/billbowl/{artist_id}/charts/invalid", timeout=15)
        assert r.status_code == 404


# --- 4. NPC album tracklist fix (CRITICAL) ---
class TestNPCTracklist:
    def _find_npc_releases_by_type(self, session, artist_id):
        """Walk Hot100 + Billbowl200 entries; classify by release_type via streamify."""
        buckets = {"album": None, "ep": None, "single": None}
        seen = set()
        for chart in ("hot100", "billbowl200"):
            r = session.get(f"{BASE_URL}/billbowl/{artist_id}/charts/{chart}", timeout=15)
            if r.status_code != 200:
                continue
            for e in r.json()["entries"]:
                if e.get("is_player"):
                    continue
                rid = e.get("release_id")
                if not rid or rid in seen:
                    continue
                seen.add(rid)
                dr = session.get(f"{BASE_URL}/streamify/release/{rid}", timeout=15)
                if dr.status_code != 200:
                    continue
                data = dr.json()
                rtype = (data.get("release_type") or "").lower()
                if rtype in buckets and buckets[rtype] is None:
                    buckets[rtype] = data
                if all(buckets.values()):
                    return buckets
        return buckets

    def test_npc_album_track_count_and_shape(self, session, artist_id):
        buckets = self._find_npc_releases_by_type(session, artist_id)
        album = buckets["album"]
        if not album:
            pytest.skip("No NPC album found in charts")
        tracks = album.get("tracks") or []
        assert 8 <= len(tracks) <= 22, f"NPC album track count out of range: {len(tracks)} for '{album.get('title')}'"
        titles = []
        for t in tracks:
            for k in ["order", "title", "duration", "streams"]:
                assert k in t, f"track missing '{k}': {t}"
            assert isinstance(t["streams"], int) and t["streams"] >= 0, f"bad streams: {t}"
            titles.append(t["title"])
        # Not all titles equal to release title
        equal = sum(1 for tt in titles if tt.strip().lower() == (album.get("title") or "").strip().lower())
        assert equal <= len(titles) // 2, \
            f"More than half NPC album tracks are titled like the album: {equal}/{len(titles)} for '{album.get('title')}'. Titles: {titles}"

    def test_npc_album_streams_distributed(self, session, artist_id):
        buckets = self._find_npc_releases_by_type(session, artist_id)
        album = buckets["album"]
        if not album:
            pytest.skip("No NPC album found")
        tracks = album.get("tracks") or []
        total = album.get("total_streams") or 0
        if total <= 0:
            pytest.skip("Album has zero total_streams; skip distribution check")
        track_sum = sum(t.get("streams", 0) for t in tracks)
        ratio = track_sum / total
        assert ratio >= 0.9, \
            f"Sum of NPC album track streams {track_sum} not ~>=90% of total_streams {total} (ratio={ratio:.2f})"

    def test_npc_ep_track_count(self, session, artist_id):
        buckets = self._find_npc_releases_by_type(session, artist_id)
        ep = buckets["ep"]
        if not ep:
            pytest.skip("No NPC EP found in charts")
        tracks = ep.get("tracks") or []
        assert 4 <= len(tracks) <= 7, f"NPC EP track count out of range: {len(tracks)}"

    def test_npc_single_track_count(self, session, artist_id):
        buckets = self._find_npc_releases_by_type(session, artist_id)
        single = buckets["single"]
        if not single:
            pytest.skip("No NPC single found")
        tracks = single.get("tracks") or []
        assert len(tracks) == 1, f"NPC single must have exactly 1 track, got {len(tracks)}"


# --- 5. Magazine upgrade ---
class TestMagazine:
    def test_articles_have_paragraphs(self, session, artist_id):
        r = session.get(f"{BASE_URL}/billbowl/{artist_id}/articles?limit=30", timeout=20)
        assert r.status_code == 200
        payload = r.json()
        articles = payload if isinstance(payload, list) else payload.get("articles", [])
        assert isinstance(articles, list) and len(articles) > 0, "no articles returned"

        # Unique IDs
        ids = [a["id"] for a in articles if "id" in a]
        assert len(ids) == len(set(ids)), f"article IDs not unique: {len(ids)} vs {len(set(ids))}"

        # paragraphs on most articles (>= 2 paragraphs for majority)
        with_para = [a for a in articles if isinstance(a.get("paragraphs"), list)]
        assert len(with_para) >= max(1, int(0.8 * len(articles))), \
            f"Only {len(with_para)}/{len(articles)} articles have paragraphs list"
        multi_para = [a for a in with_para if len(a["paragraphs"]) >= 2]
        assert len(multi_para) >= max(1, int(0.5 * len(with_para))), \
            f"Only {len(multi_para)}/{len(with_para)} articles have >=2 paragraphs"

        # body length: majority >250 chars
        bodies = [len(a.get("body") or "") for a in articles]
        long_bodies = [b for b in bodies if b > 250]
        assert len(long_bodies) > len(bodies) / 2, \
            f"Only {len(long_bodies)}/{len(bodies)} articles have body>250 chars; avg={statistics.mean(bodies):.0f}"

    def test_article_detail_paragraphs(self, session, artist_id):
        r = session.get(f"{BASE_URL}/billbowl/{artist_id}/articles?limit=5", timeout=20)
        payload = r.json()
        articles = payload if isinstance(payload, list) else payload.get("articles", [])
        assert articles
        a = articles[0]
        r2 = session.get(f"{BASE_URL}/billbowl/{artist_id}/articles/{a['id']}", timeout=20)
        assert r2.status_code == 200
        d = r2.json()
        assert isinstance(d.get("paragraphs"), list), f"article detail missing paragraphs list: {list(d.keys())}"


# --- 6. Home Rising Watch ---
class TestRisingWatch:
    def test_home_has_rising_watch(self, session, artist_id):
        r = session.get(f"{BASE_URL}/billbowl/{artist_id}/home", timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert "rising_watch" in d, f"home missing 'rising_watch': keys={list(d.keys())}"
        rw = d["rising_watch"]
        assert isinstance(rw, list)
        assert len(rw) <= 5
        for e in rw:
            rank = e.get("rank")
            is_player = e.get("is_player", False)
            assert is_player or (rank is not None and 40 <= rank <= 100), \
                f"rising_watch entry outside rank 40-100 and not player: {e}"


# --- 7. Regression checks ---
class TestRegressions:
    def test_top_artists_sorted(self, session, artist_id):
        r = session.get(f"{BASE_URL}/world/top-artists/{artist_id}", timeout=15)
        assert r.status_code == 200
        d = r.json()
        items = d if isinstance(d, list) else d.get("artists") or d.get("items") or []
        listeners = [a.get("monthly_listeners", 0) for a in items]
        assert listeners == sorted(listeners, reverse=True), "top-artists not sorted desc"

    def test_playlist_library_37(self, session, artist_id):
        r = session.get(f"{BASE_URL}/world/playlist-library/{artist_id}", timeout=15)
        assert r.status_code == 200
        d = r.json()
        playlists = d.get("playlists") or d.get("items") or (d if isinstance(d, list) else [])
        total = d.get("total") if isinstance(d, dict) else None
        count = total if total is not None else len(playlists)
        assert count >= 30, f"expected ~37 playlists got {count}"

    def test_public_release_hides_financials(self, session, artist_id):
        r = session.get(f"{BASE_URL}/billbowl/{artist_id}/charts/hot100", timeout=15)
        entries = r.json()["entries"]
        rid = next((e["release_id"] for e in entries if e.get("release_id")), None)
        if not rid:
            pytest.skip("no release_id")
        r2 = session.get(f"{BASE_URL}/streamify/release/{rid}", timeout=15)
        assert r2.status_code == 200
        d = r2.json()
        for k in ["revenue", "revenue_by_market", "chart_eligible"]:
            assert k not in d, f"public release leaks {k}"

    def test_analytics_release_exposes_financials(self, session, artist_id):
        r = session.get(f"{BASE_URL}/billbowl/{artist_id}/charts/hot100", timeout=15)
        entries = r.json()["entries"]
        rid = next((e["release_id"] for e in entries if e.get("release_id")), None)
        if not rid:
            pytest.skip("no release_id")
        r2 = session.get(f"{BASE_URL}/world/release-detail/{rid}", timeout=15)
        assert r2.status_code == 200
        d = r2.json()
        for k in ["revenue", "revenue_by_market", "chart_eligible"]:
            assert k in d, f"analytics endpoint missing {k}"


# --- cleanup ---
def test_zzz_cleanup(session):
    r = session.delete(f"{BASE_URL}/saves/test-cleanup", timeout=30)
    assert r.status_code in (200, 204), r.text[:200]
