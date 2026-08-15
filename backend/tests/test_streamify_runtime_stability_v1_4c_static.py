from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STREAMIFY = ROOT / "frontend" / "app" / "social" / "streamify.tsx"
SEARCH_ROUTE = ROOT / "frontend" / "app" / "social" / "streamify-search.tsx"


def test_streamify_search_route_exists_and_points_to_streamify():
    assert SEARCH_ROUTE.exists()
    text = SEARCH_ROUTE.read_text(encoding="utf-8")
    assert 'export { default } from "./streamify"' in text
    main = STREAMIFY.read_text(encoding="utf-8")
    assert 'usePathname' in main
    assert 'streamify-search' in main


def test_playlist_detail_has_pitch_cta_and_track_count_uses_backend_field():
    text = STREAMIFY.read_text(encoding="utf-8")
    assert 'testID="smf-playlist-pitch-cta"' in text
    assert 'Enviar pitch para esta playlist' in text
    assert 'item.track_count ?? item.tracks?.length ?? 0' in text
    assert 'p.track_count ?? p.tracks?.length ?? 0' in text
