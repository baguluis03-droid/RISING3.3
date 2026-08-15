from pathlib import Path
import json
import struct

ROOT = Path(__file__).resolve().parents[2]


def png_size(path: Path):
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert data[12:16] == b"IHDR"
    return struct.unpack(">II", data[16:24])


def test_avatar_visual_bounds_asset_is_trimmed_and_used_by_home():
    original = ROOT / "frontend" / "assets" / "avatar2d" / "reference" / "female_home_preview.png"
    visual = ROOT / "frontend" / "assets" / "avatar2d" / "reference" / "female_home_preview_visual_bounds.png"
    assert original.exists() and visual.exists()
    assert png_size(original) == (1024, 1536)
    assert png_size(visual) == (455, 1474)

    home = (ROOT / "frontend" / "app" / "(tabs)" / "home-preview.tsx").read_text(encoding="utf-8")
    assert 'female_home_preview_visual_bounds.png' in home
    assert 'const AVATAR_VISUAL_WIDTH = 455' in home
    assert 'const AVATAR_VISUAL_HEIGHT = 1474' in home
    assert 'const avatarWidth = avatarHeight * AVATAR_VISUAL_ASPECT' in home


def test_avatar_png_frame_hitbox_and_gestures_share_same_wrapper():
    home = (ROOT / "frontend" / "app" / "(tabs)" / "home-preview.tsx").read_text(encoding="utf-8")
    assert 'style={[s.avatarTunerWrap, avatarTunedGeometry]}' in home
    assert 'testID="home-layout-gesture-avatar"' in home
    assert 'style={s.avatarVisualImage}' in home
    assert 'resizeMode="stretch"' in home
    assert '<TunerSelectionFrame active={tunerOpen && selectedTarget === "avatar"} label="AVATAR" />' in home
    assert 'avatarTunerWrap: { position: "absolute", zIndex: 4, overflow: "hidden" }' in home
    assert 'avatarVisualImage: { width: "100%", height: "100%" }' in home
    assert 'transformStyle(layout.avatar)' not in home


def test_avatar_base_center_is_preserved_while_visual_frame_becomes_tight():
    home = (ROOT / "frontend" / "app" / "(tabs)" / "home-preview.tsx").read_text(encoding="utf-8")
    assert 'const legacyAvatarWidth =' in home
    assert 'const legacyAvatarLeft =' in home
    assert 'const avatarBaseCenterX = legacyAvatarLeft + legacyAvatarWidth / 2' in home
    assert 'const avatarLeft = avatarBaseCenterX - avatarWidth / 2' in home
    assert 'left: avatarLeft + layout.avatar.x + (avatarWidth - avatarScaledWidth) / 2' in home
    assert 'top: avatarTop + layout.avatar.y + (avatarHeight - avatarScaledHeight) / 2' in home


def test_f6d282_versions_are_aligned():
    backend_version = (ROOT / "backend" / "app_version.py").read_text(encoding="utf-8")
    frontend_version = (ROOT / "frontend" / "src" / "version.ts").read_text(encoding="utf-8")
    package = json.loads((ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((ROOT / "frontend" / "package-lock.json").read_text(encoding="utf-8"))
    expo = json.loads((ROOT / "frontend" / "app.json").read_text(encoding="utf-8"))["expo"]
    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in backend_version
    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in frontend_version
    assert package["version"] == lock["version"] == lock["packages"][""]["version"] == expo["version"] == "3.0.67"
    assert expo["ios"]["buildNumber"] == "67"
    assert expo["android"]["versionCode"] == 67
