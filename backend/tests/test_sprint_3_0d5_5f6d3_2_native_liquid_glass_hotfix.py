from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"


def test_native_liquid_glass_dependency_is_pinned_for_expo_sdk54():
    package = json.loads((FRONTEND / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((FRONTEND / "package-lock.json").read_text(encoding="utf-8"))
    assert package["dependencies"]["expo"] == "54.0.35"
    assert package["dependencies"]["expo-glass-effect"] == "~0.1.10"
    meta = lock["packages"]["node_modules/expo-glass-effect"]
    assert meta["version"] == "0.1.10"
    assert meta["resolved"].endswith("expo-glass-effect-0.1.10.tgz")


def test_home_glass_uses_native_apple_material_with_safe_fallback():
    source = (FRONTEND / "components/ui/HomeLiquidGlass.tsx").read_text(encoding="utf-8")
    assert 'from "expo-glass-effect"' in source
    assert "GlassView" in source
    assert "isGlassEffectAPIAvailable" in source
    assert "isLiquidGlassAvailable" in source
    assert 'glassEffectStyle={nativeStyle}' in source
    assert 'const nativeStyle: "clear" | "regular" = isControl ? "regular" : "clear";' in source
    assert "<BlurView" in source  # compatibility fallback remains
    assert 'fallbackFill' in source
    assert 'rgba(0,0,0,0.18)' not in source


def test_all_primary_home_glass_surfaces_share_the_same_material():
    preview = (FRONTEND / "app/(tabs)/home-preview.tsx").read_text(encoding="utf-8")
    tabs = (FRONTEND / "app/(tabs)/_layout.tsx").read_text(encoding="utf-8")
    tuner = (FRONTEND / "components/dev/HomeLayoutTunerPanel.tsx").read_text(encoding="utf-8")
    # Resource cards, lower cards and top controls all reference the shared material.
    assert preview.count("HomeLiquidGlassBackdrop") >= 8
    assert "HomeLiquidGlassBackdrop" in tabs
    assert "HomeLiquidGlassBackdrop" in tuner
    assert "<BlurView" not in tuner


def test_latest_user_layout_delta_moves_lower_cards_to_x_zero_only():
    source = (FRONTEND / "src/homeLayoutTuner.ts").read_text(encoding="utf-8")
    assert 'background: { x: 0, y: -140, scale: 0.95, locked: false }' in source
    assert 'identity: { x: -26, y: -10, scale: 0.8, locked: false }' in source
    assert 'avatar: { x: 24.7, y: -88.2, scale: 1.25, locked: false }' in source
    assert 'resources: { x: 0.7, y: -35.6, scale: 0.95, locked: false }' in source
    assert 'lower_cards: { x: 0, y: 16, scale: 0.948, locked: false }' in source
    assert 'advance: { x: 0, y: 10, scale: 1, locked: false }' in source


def test_top_vignette_remains_top_only():
    preview = (FRONTEND / "app/(tabs)/home-preview.tsx").read_text(encoding="utf-8")
    assert 'testID="home-preview-top-vignette"' in preview
    assert 'style={[s.topOnlyVignette' in preview
    assert 'height: insets.top + 190' in preview


def test_version_bumped_for_native_liquid_glass_hotfix():
    backend_version = (ROOT / "backend/app_version.py").read_text(encoding="utf-8")
    frontend_version = (FRONTEND / "src/version.ts").read_text(encoding="utf-8")
    package = json.loads((FRONTEND / "package.json").read_text(encoding="utf-8"))
    app = json.loads((FRONTEND / "app.json").read_text(encoding="utf-8"))["expo"]
    lock = json.loads((FRONTEND / "package-lock.json").read_text(encoding="utf-8"))
    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in backend_version
    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in frontend_version
    assert package["version"] == app["version"] == lock["version"] == lock["packages"][""]["version"] == "3.0.67"
    assert app["ios"]["buildNumber"] == "67"
    assert app["android"]["versionCode"] == 67
