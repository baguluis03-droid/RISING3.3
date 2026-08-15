from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def test_space_profile_route_forwards_initial_profile():
    src = (ROOT / "frontend/components/social/apps/SpaceApp.tsx").read_text(encoding="utf-8")
    assert "initialProfileId={initialProfileId}" in src
    assert "onOpenProfile={() => openProfile" in src

def test_space_feed_has_recency_decay_and_festival_cap():
    src = (ROOT / "backend/space_module.py").read_text(encoding="utf-8")
    assert "space_recency_decay_diversity_v1" in src
    assert "festival_count >= 2" in src
    assert "is_festival = False" in src
    assert "festival_profiles.find_one" in src

def test_playlist_search_artwork_accepts_cover_authority_fields():
    src = (ROOT / "frontend/app/social/streamify.tsx").read_text(encoding="utf-8")
    assert "cover_artist_avatar_url" in src
    assert "cover_artist_bio_image_url" in src

def test_festival_brand_fallback_and_detail_audience():
    visual = (ROOT / "frontend/src/festivalVisuals.ts").read_text(encoding="utf-8")
    detail = (ROOT / "frontend/app/festival-detail.tsx").read_text(encoding="utf-8")
    assert "raw.includes(id)" in visual
    assert "formatAudience" in detail
    assert "PÚBLICO" in detail
