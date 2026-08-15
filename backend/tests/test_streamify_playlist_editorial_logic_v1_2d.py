from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import streamify_router as sr  # noqa: E402


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_playlist_cover_authority_is_track_one_artist_not_random_roster_pick():
    src = read("backend/streamify_router.py")
    assert "cover_authority" in src
    assert "track_1_artist" in src
    assert "def _pick_cover_artist" not in src


def test_premium_playlist_fit_favors_correct_genre():
    rap_caviar = {"id": "ed-rap-caviar", "genres": ["Hip-Hop", "Rap", "Trap"]}
    assert sr._playlist_fit_multiplier(rap_caviar, {"rap"}) > sr._playlist_fit_multiplier(rap_caviar, {"pop"})


def test_new_music_friday_prefers_recent_releases():
    nmf = {"id": "ed-new-music-friday", "genres": ["Pop", "Hip-Hop", "Latin", "R&B"]}
    assert sr._playlist_recency_multiplier(nmf, release_week=20, current_week=20) > sr._playlist_recency_multiplier(nmf, release_week=5, current_week=20)


def test_frontend_playlist_cover_uses_artist_image_fields():
    src = read("frontend/app/social/streamify.tsx")
    assert "cover_artist_bio_image_url" in src
    assert "cover_artist_avatar_url" in src
    assert "PlaylistCoverBlock" in src
