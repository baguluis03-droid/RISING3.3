from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STREAMIFY_ROUTER = ROOT / "backend" / "streamify_router.py"
STREAMIFY_TSX = ROOT / "frontend" / "app" / "social" / "streamify.tsx"
CAREER_TSX = ROOT / "frontend" / "app" / "(tabs)" / "career.tsx"


def test_new_releases_route_no_undefined_playlist_alias_regression():
    src = STREAMIFY_ROUTER.read_text(encoding="utf-8")
    start = src.index('async def world_new_releases')
    end = src.index('@router.get("/world/trending-this-week', start)
    block = src[start:end]
    assert 'STREAMIFY_PLAYLIST_ID_ALIASES.get(playlist_id' not in block
    assert '"items": legacy_items[:18]' in block
    assert '"albums": albums' in block
    assert '"singles": singles' in block
    assert '"week": week' in block
    assert '_NEW_RELEASES_CACHE.set(cache_key, payload)' in block
    assert 'return payload' in block


def test_search_discovery_surfaces_are_resilient_and_streamify_owned():
    src = STREAMIFY_TSX.read_text(encoding="utf-8")
    assert 'Promise.allSettled' in src
    assert 'Streamify search new releases load failed' in src
    assert 'Artistas mais ouvidos' in src
    assert 'Músicas mais tocadas' in src
    assert 'Álbuns em alta' in src
    assert 'Playlists em alta' in src
    assert 'Top 10 Global Artistas' in src
    assert 'api.worldTopArtists(aid, 100)' in src
    assert 'api.worldTopSongs(aid, 100)' in src


def test_career_stays_free_of_public_chart_surface():
    src = CAREER_TSX.read_text(encoding="utf-8")
    assert 'api.charts' not in src
    assert 'Global Hot 100' not in src
    assert 'Artist 100' not in src
    assert 'Charts Billbowl' not in src
