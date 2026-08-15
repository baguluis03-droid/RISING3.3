from __future__ import annotations

import json
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ASSET_ROOT = ROOT / "frontend" / "assets" / "festivals"
VISUALS = ROOT / "frontend" / "src" / "festivalVisuals.ts"
CATALOG = ROOT / "backend" / "data" / "events_catalog_v1.json"
BRANDS = ROOT / "backend" / "data" / "festival_brands_v1.json"

FESTIVALS = {
    "future-sound-weekender": "future-sound-weekender",
    "pulse-district": "pulse-district",
    "new-horizon-festival": "new-horizon-festival",
    "skyline-live": "skyline-live",
    # The runtime/save ID stays stable while the visible asset namespace uses the new name.
    "monument-music-festival": "monumentum-music-festival",
}

JPEG_ROLES = {
    "featured-hero": (1600, 800),
    "card-thumbnail": (1200, 1200),
    "detail-hero": (1600, 800),
    "highlight-atmosphere": (800, 800),
    "highlight-production": (800, 800),
    "highlight-global-audience": (800, 800),
    "highlight-full-experience": (800, 800),
    "history-cover": (1200, 800),
    "rewards-side-art": (1200, 900),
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


def png_metadata(path: Path) -> tuple[int, int, int]:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert data[12:16] == b"IHDR"
    width, height = struct.unpack(">II", data[16:24])
    color_type = data[25]
    return width, height, color_type


def test_five_fictitious_packs_have_all_50_assets_at_contract_dimensions():
    for _festival_id, folder in FESTIVALS.items():
        directory = ASSET_ROOT / folder
        assert directory.is_dir(), folder
        for role, expected_size in JPEG_ROLES.items():
            path = directory / f"{folder}-{role}.jpg"
            assert path.exists(), path
            assert path.stat().st_size > 80_000, path
            assert jpeg_size(path) == expected_size, path
        logo = directory / f"{folder}-logo.png"
        assert logo.exists(), logo
        assert logo.stat().st_size > 20_000, logo
        assert png_metadata(logo) == (1600, 400, 6), logo


def test_all_fictitious_assets_are_static_local_requires_in_every_registry():
    source = VISUALS.read_text(encoding="utf-8")
    for festival_id, folder in FESTIVALS.items():
        assert f'"{festival_id}": require("@/assets/festivals/{folder}/{folder}-featured-hero.jpg")' in source
        assert f'"{festival_id}": require("@/assets/festivals/{folder}/{folder}-card-thumbnail.jpg")' in source
        assert f'"{festival_id}": require("@/assets/festivals/{folder}/{folder}-detail-hero.jpg")' in source
        assert f'"{festival_id}": require("@/assets/festivals/{folder}/{folder}-history-cover.jpg")' in source
        assert f'"{festival_id}": require("@/assets/festivals/{folder}/{folder}-rewards-side-art.jpg")' in source
        assert f'"{festival_id}": require("@/assets/festivals/{folder}/{folder}-logo.png")' in source
        for role in (
            "highlight-atmosphere",
            "highlight-production",
            "highlight-global-audience",
            "highlight-full-experience",
        ):
            assert f'@/assets/festivals/{folder}/{folder}-{role}.jpg' in source


def test_monumentum_visible_name_and_visual_alias_preserve_legacy_runtime_id():
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    brands = json.loads(BRANDS.read_text(encoding="utf-8"))["brands"]
    brand = next(row for row in brands if row["id"] == "monument-music-festival")
    assert brand["name"] == "Monumentum Music Festival"
    assert brand["special_event_type"] == "monumentum"
    assert all(row["id"] != "monument-music-festival" for row in catalog["templates"])

    source = VISUALS.read_text(encoding="utf-8")
    assert '"monumentum-music-festival": "monument-music-festival"' in source
    assert 'label: "Monumentum Axis"' in source
    assert 'prestige: "ÁPICE GLOBAL"' in source
