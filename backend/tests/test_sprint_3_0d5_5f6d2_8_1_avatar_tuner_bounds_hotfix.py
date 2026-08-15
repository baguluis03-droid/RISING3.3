from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[2]


def test_avatar_tuner_uses_one_explicit_bounding_box():
    home = (ROOT / "frontend" / "app" / "(tabs)" / "home-preview.tsx").read_text(encoding="utf-8")
    assert "const avatarScaledWidth = avatarWidth * avatarScale" in home
    assert "const avatarScaledHeight = avatarHeight * avatarScale" in home
    assert "const avatarTunedGeometry =" in home
    assert "style={[s.avatarTunerWrap, avatarTunedGeometry]}" in home
    assert "transformStyle(layout.avatar)" not in home
    assert '<TunerSelectionFrame active={tunerOpen && selectedTarget === "avatar"} label="AVATAR" />' in home
    assert 'avatarTunerWrap: { position: "absolute", zIndex: 4, overflow: "hidden" }' in home


def test_avatar_export_contains_effective_rendered_geometry():
    home = (ROOT / "frontend" / "app" / "(tabs)" / "home-preview.tsx").read_text(encoding="utf-8")
    assert 'anchor: "center"' in home
    assert 'rendered: { left: avatarTunedGeometry.left' in home
    assert 'selection frame, visible PNG, hitbox, drag and pinch share one bounding box' in home


def test_f6d281_versions_are_aligned():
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
