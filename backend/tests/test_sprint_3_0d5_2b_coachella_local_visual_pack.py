from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[2]
ASSET_DIR = ROOT / "frontend" / "assets" / "festivals" / "coachella"
VISUALS = ROOT / "frontend" / "src" / "festivalVisuals.ts"
EVENTS = ROOT / "frontend" / "app" / "events.tsx"
DETAIL = ROOT / "frontend" / "app" / "festival-detail.tsx"

EXPECTED = {
    "coachella-featured-hero.jpg": (1600, 800),
    "coachella-card-thumbnail.jpg": (1200, 1200),
    "coachella-detail-hero.jpg": (1600, 800),
    "coachella-highlight-atmosphere.jpg": (800, 800),
    "coachella-highlight-production.jpg": (800, 800),
    "coachella-highlight-global-audience.jpg": (800, 800),
    "coachella-highlight-full-experience.jpg": (800, 800),
    "coachella-history-cover.jpg": (1200, 800),
    "coachella-rewards-side-art.jpg": (1200, 900),
}


def jpeg_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    assert data[:2] == b"\xff\xd8"
    offset = 2
    while offset < len(data):
        if data[offset] != 0xFF:
            offset += 1
            continue
        while offset < len(data) and data[offset] == 0xFF:
            offset += 1
        marker = data[offset]
        offset += 1
        if marker in {0xD8, 0xD9}:
            continue
        length = struct.unpack(">H", data[offset:offset + 2])[0]
        if marker in {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}:
            height, width = struct.unpack(">HH", data[offset + 3:offset + 7])
            return width, height
        offset += length
    raise AssertionError(f"JPEG dimensions not found: {path}")


def test_all_nine_coachella_assets_exist_at_exact_production_dimensions():
    for filename, expected_size in EXPECTED.items():
        path = ASSET_DIR / filename
        assert path.exists(), filename
        assert path.stat().st_size > 100_000, filename
        assert jpeg_size(path) == expected_size, filename


def test_registry_exposes_each_coachella_surface_as_a_static_local_require():
    source = VISUALS.read_text(encoding="utf-8")
    for filename in EXPECTED:
        assert f'coachella/{filename}' in source
    for symbol in (
        "FESTIVAL_FEATURED_HERO_ASSETS",
        "FESTIVAL_CARD_THUMBNAIL_ASSETS",
        "FESTIVAL_HIGHLIGHT_ASSETS",
        "FESTIVAL_HISTORY_ASSETS",
        "FESTIVAL_REWARDS_ASSETS",
    ):
        assert symbol in source


def test_events_uses_dedicated_local_featured_and_compact_assets():
    source = EVENTS.read_text(encoding="utf-8")
    assert "festivalFeaturedHeroAsset(event)" in source
    assert "festivalCardThumbnailAsset(event)" in source
    assert 'resizeMode="cover"' in source
    assert "featuredHeroCoachella" not in source
    assert "useExactCoachellaFit" not in source


def test_detail_uses_canonical_two_to_one_cover_and_dedicated_surface_assets():
    source = DETAIL.read_text(encoding="utf-8")
    assert "const heroAspectRatio = 2;" in source
    assert '<Image source={heroAsset} resizeMode="cover"' in source
    assert "festivalHighlightAssets(event)" in source
    assert "festivalHistoryAsset(event)" in source
    assert "festivalRewardsAsset(event)" in source
    assert "highlightAsset={highlightAssets?.[index]}" in source
    assert '<Image source={rewardAsset} resizeMode="cover"' in source
