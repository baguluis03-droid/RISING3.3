"""Focused re-test: NPC album stream distribution fix (Billbowl V1.1)."""
import statistics
import pytest
import requests

BASE_URL = "https://github-rising.preview.emergentagent.com/api"


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def aid(session):
    r = session.post(f"{BASE_URL}/game/init", json={
        "stage_name": "TEST_FIX",
        "genre": "Pop",
        "home_market": "USA",
        "is_test": True,
    }, timeout=60)
    assert r.status_code == 200, r.text[:400]
    data = r.json()
    _aid = data.get("artist", {}).get("id") or data.get("id")
    assert _aid, f"No artist id in {list(data.keys())}"
    for i in range(3):
        adv = session.post(f"{BASE_URL}/game/advance-week/{_aid}", timeout=90)
        assert adv.status_code == 200, f"advance-week {i} failed: {adv.text[:400]}"
    yield _aid
    try:
        session.delete(f"{BASE_URL}/saves/test-cleanup", timeout=30)
    except Exception:
        pass


def _collect_npc_releases(session, aid, want_types=("album", "ep", "single"),
                         min_per_type=(10, 3, 3)):
    """Walk hot100 + billbowl200; return dict type -> list[detail]."""
    seen = set()
    out = {t: [] for t in want_types}
    for chart in ("hot100", "billbowl200", "global200"):
        r = session.get(f"{BASE_URL}/billbowl/{aid}/charts/{chart}", timeout=20)
        if r.status_code != 200:
            continue
        for e in r.json().get("entries", []):
            if e.get("is_player"):
                continue
            rid = e.get("release_id")
            if not rid or rid in seen:
                continue
            seen.add(rid)
            dr = session.get(f"{BASE_URL}/streamify/release/{rid}", timeout=15)
            if dr.status_code != 200:
                continue
            d = dr.json()
            rtype = (d.get("release_type") or "").lower()
            if rtype in out:
                out[rtype].append(d)
        # Check if we have enough of each requested type
        need = {t: n for t, n in zip(want_types, min_per_type)}
        if all(len(out[t]) >= need[t] for t in want_types):
            break
    return out


class TestNPCAlbumStreamFix:
    def test_album_stream_distribution(self, session, aid):
        buckets = _collect_npc_releases(session, aid)
        albums = buckets["album"]
        print(f"\nCollected {len(albums)} NPC albums")

        # If not enough, advance more weeks
        extra = 0
        while len(albums) < 10 and extra < 5:
            adv = session.post(f"{BASE_URL}/game/advance-week/{aid}", timeout=90)
            if adv.status_code != 200:
                break
            extra += 1
            buckets = _collect_npc_releases(session, aid)
            albums = buckets["album"]
            print(f"  after extra advance {extra}: albums={len(albums)}")

        assert len(albums) >= 10, f"Need >=10 NPC albums, got {len(albums)}"

        ratios = []
        track_counts = []
        for a in albums[:15]:
            tracks = a.get("tracks") or []
            total = a.get("total_streams") or 0
            assert total > 0, f"total_streams=0 for release {a.get('id')}"
            s = sum(int(t.get("streams", 0)) for t in tracks)
            ratio = s / total
            ratios.append(ratio)
            track_counts.append(len(tracks))
            print(f"  album {a.get('id','')[:10]} tracks={len(tracks)} "
                  f"total={total} sum_tracks={s} ratio={ratio:.4f}")

        mn, mx = min(ratios), max(ratios)
        avg = statistics.mean(ratios)
        print(f"\n=== ALBUM STREAM RATIO STATS (n={len(ratios)}) ===")
        print(f"min={mn:.4f}  max={mx:.4f}  avg={avg:.4f}")
        print(f"track counts: {sorted(track_counts)}")

        assert mn >= 0.90, f"min ratio {mn:.4f} < 0.90"
        assert avg >= 0.95, f"avg ratio {avg:.4f} < 0.95"
        for tc in track_counts:
            assert 8 <= tc <= 22, f"album track count {tc} out of 8-22"

    def test_ep_track_counts(self, session, aid):
        buckets = _collect_npc_releases(session, aid)
        eps = buckets["ep"]
        if not eps:
            pytest.skip("no NPC EPs found in charts")
        for ep in eps[:10]:
            n = len(ep.get("tracks") or [])
            print(f"EP {ep.get('id','')[:10]} tracks={n}")
            assert 4 <= n <= 7, f"EP has {n} tracks (need 4-7)"

    def test_single_track_counts(self, session, aid):
        buckets = _collect_npc_releases(session, aid)
        singles = buckets["single"]
        if not singles:
            pytest.skip("no NPC singles found in charts")
        for sg in singles[:10]:
            n = len(sg.get("tracks") or [])
            print(f"Single {sg.get('id','')[:10]} tracks={n}")
            assert n == 1, f"Single has {n} tracks (need exactly 1)"


class TestRegressions:
    def test_artist100_has_statuses(self, session, aid):
        r = session.get(f"{BASE_URL}/billbowl/{aid}/charts/artist100", timeout=20)
        assert r.status_code == 200, r.text[:400]
        entries = r.json().get("entries") or []
        assert entries, "artist100 empty"
        first = entries[0]
        assert "statuses" in first, f"first entry keys: {list(first.keys())}"
        assert isinstance(first["statuses"], list)
        print(f"artist100 first statuses={first['statuses']} rank={first.get('rank')}")

    def test_magazine_article_has_paragraphs(self, session, aid):
        r = session.get(f"{BASE_URL}/billbowl/{aid}/articles", timeout=20)
        assert r.status_code == 200, r.text[:400]
        data = r.json()
        articles = data.get("articles") if isinstance(data, dict) else data
        assert isinstance(articles, list) and articles, "no articles"
        first = articles[0]
        paragraphs = first.get("paragraphs")
        assert isinstance(paragraphs, list), f"paragraphs missing: keys={list(first.keys())}"
        assert len(paragraphs) >= 2, f"paragraphs count {len(paragraphs)} < 2"
        print(f"first article paragraphs: {len(paragraphs)}  title={first.get('title')!r}")
