from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import cover_resolver  # noqa: E402


def fake_template(seed, **kwargs):
    return {"id": seed, "primary": "#ABCDEF", "title": kwargs.get("title")}


def test_album_track_uses_parent_project_cover_by_default():
    album = {
        "id": "alb-1",
        "release_type": "album",
        "cover_asset": "/assets/album.jpg",
        "cover_color": "#111111",
    }
    track = {"song_id": "song-1", "title": "Deep Cut"}

    payload = cover_resolver.resolve_cover_payload(album, track=track, build_template=fake_template)

    assert payload["cover_asset"] == "/assets/album.jpg"
    assert payload["cover_rule"] == "parent_project_cover"
    assert payload["cover_owner"] == "release"


def test_extracted_single_track_can_override_parent_cover_when_explicit():
    album = {
        "id": "alb-1",
        "release_type": "album",
        "cover_asset": "/assets/album.jpg",
        "cover_color": "#111111",
    }
    track = {
        "song_id": "song-2",
        "title": "Radio Single",
        "track_is_single": True,
        "single_cover_asset": "/assets/single.jpg",
        "single_cover_color": "#222222",
    }

    payload = cover_resolver.resolve_cover_payload(album, track=track, build_template=fake_template)

    assert payload["cover_asset"] == "/assets/single.jpg"
    assert payload["cover_color"] == "#222222"
    assert payload["cover_rule"] == "track_single_cover"
    assert payload["cover_owner"] == "track_single"


def test_single_release_cover_wins_even_when_track_exists():
    single = {
        "id": "sg-1",
        "release_type": "single",
        "cover_b64": "release-cover",
        "cover_color": "#00FF00",
    }
    track = {"song_id": "song-1", "title": "Single", "cover_b64": "track-cover"}

    payload = cover_resolver.resolve_cover_payload(single, track=track, build_template=fake_template)

    assert payload["cover_b64"] == "release-cover"
    assert payload["cover_rule"] == "single_release_cover"


def test_missing_template_gets_deterministic_fallback_without_changing_rule():
    album = {"id": "alb-2", "release_type": "album", "title": "Project", "genre": "Pop"}
    payload = cover_resolver.resolve_cover_payload(album, build_template=fake_template)

    assert payload["cover_template"]["id"] == "alb-2"
    assert payload["cover_color"] == "#ABCDEF"
    assert payload["cover_rule"] == "release_cover"
