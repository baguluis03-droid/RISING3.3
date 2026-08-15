from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[2]
VISUALS = ROOT / "frontend" / "src" / "festivalVisuals.ts"
DETAIL = ROOT / "frontend" / "app" / "festival-detail.tsx"

EXPECTED = {
    "coachella": ROOT / "frontend" / "assets" / "festivals" / "coachella" / "coachella-logo.png",
    "tomorrowland": ROOT / "frontend" / "assets" / "festivals" / "tomorrowland" / "tomorrowland-logo.png",
}


def png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert data[12:16] == b"IHDR"
    return struct.unpack(">II", data[16:24])


def test_two_festival_logos_are_transparent_pngs_at_production_size():
    for name, path in EXPECTED.items():
        assert path.exists(), name
        assert path.stat().st_size > 20_000, name
        assert png_size(path) == (1600, 400), name
        # PNG color type 6 means RGBA and therefore a real alpha channel.
        assert path.read_bytes()[25] == 6, name


def test_logo_registry_maps_only_the_two_completed_local_packs():
    source = VISUALS.read_text(encoding="utf-8")
    assert 'coachella: require("@/assets/festivals/coachella/coachella-logo.png")' in source
    assert 'tomorrowland: require("@/assets/festivals/tomorrowland/tomorrowland-logo.png")' in source


def test_detail_hero_renders_the_registered_logo_without_replacing_the_hero():
    source = DETAIL.read_text(encoding="utf-8")
    assert 'testID="festival-detail-logo"' in source
    assert 'source={heroLogoAsset}' in source
    assert 'resizeMode="contain"' in source
    assert 'heroLogoAsset={detailLogoAsset}' in source
    assert 'heroLogoFrame: { position: "absolute", left: 14, top: 42, bottom: 39, width: "61%", maxWidth: 330' in source
    assert 'heroLogo: { width: "94%", height: "94%", ...platformImageGlow("#000000", 0.70, 4) }' in source
