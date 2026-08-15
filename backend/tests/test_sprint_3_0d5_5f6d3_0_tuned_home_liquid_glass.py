from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[2]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_tuned_layout_matches_exported_reference():
    src = read("frontend/src/homeLayoutTuner.ts")
    assert 'HOME_LAYOUT_REFERENCE_VIEWPORT = { width: 430, height: 932 }' in src
    expected = {
        "background": (0, -140, 0.95),
        "identity": (-26, -10, 0.8),
        "avatar": (24.7, -88.2, 1.25),
        "resources": (0.7, -35.6, 0.95),
        "lower_cards": (0, 16, 0.948),
        "advance": (0, 10, 1),
    }
    for key, (x, y, scale) in expected.items():
        pattern = rf'{key}: \{{ x: {re.escape(str(x))}, y: {re.escape(str(y))}, scale: {re.escape(str(scale))}, locked: false \}}'
        assert re.search(pattern, src), key
    assert 'risingstars:f6:home-layout-tuner:v2' in src
    assert 'responsiveHomeLayout' in src


def test_vignette_is_top_only_and_not_bound_to_background_edges():
    src = read("frontend/app/(tabs)/home-preview.tsx")
    assert 'testID="home-preview-top-vignette"' in src
    assert 'topOnlyVignette' in src
    assert 'height: insets.top + 190' in src
    assert 'top: -(insets.top + 8)' in src
    # Old four-edge image-bound fades must be gone.
    assert 'locations={[0, 0.12, 0.50, 0.88, 1]}' not in src
    assert 'locations={[0, 0.09, 0.50, 0.91, 1]}' not in src


def test_home_surfaces_use_shared_neon_liquid_glass_material():
    home = read("frontend/app/(tabs)/home-preview.tsx")
    tabs = read("frontend/app/(tabs)/_layout.tsx")
    glass = read("frontend/components/ui/HomeLiquidGlass.tsx")
    assert 'HomeLiquidGlassBackdrop' in home
    assert home.count('HomeLiquidGlassBackdrop') >= 7
    assert 'HomeLiquidGlassBackdrop' in tabs
    assert 'variant="dock"' in tabs
    assert 'BlurView' in glass
    assert 'topSpecular' in glass
    assert 'bottomRefraction' in glass
    assert 'caustic' in glass
    assert 'innerRim' in glass
    assert 'GlassView' in glass
    assert 'fallbackFill' in glass
    assert 'backgroundColor: fallbackFill' in glass


def test_version_and_mobile_build_advanced():
    backend = read("backend/app_version.py")
    frontend = read("frontend/src/version.ts")
    package = json.loads(read("frontend/package.json"))
    app = json.loads(read("frontend/app.json"))["expo"]
    lock = json.loads(read("frontend/package-lock.json"))
    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in backend
    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in frontend
    assert package["version"] == app["version"] == lock["version"] == lock["packages"][""]["version"] == "3.0.67"
    assert app["ios"]["buildNumber"] == "67"
    assert app["android"]["versionCode"] == 67
