from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[2]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_official_2d_background_is_exact_uploaded_asset():
    path = ROOT / "frontend/assets/home/home_stage_premium_v2.jpg"
    assert path.exists()
    raw = path.read_bytes()
    assert raw[:3] == b"\xff\xd8\xff"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == "1f47b3a1738168a877d11813093c56cf5dcdce21db20f3c89ac34dc2a3c32639"
    home = read("frontend/app/(tabs)/home-preview.tsx")
    assert "const HOME_STAGE_BG_ASPECT = 1872 / 1056;" in home
    assert "home_stage_premium_v2.jpg" in home


def test_glass_reflection_softens_through_full_height():
    glass = read("frontend/components/ui/HomeLiquidGlass.tsx")
    assert "fullHeightReflection" in glass
    assert "...StyleSheet.absoluteFillObject" in glass
    assert 'locations={[0, 0.24, 0.58, 1]}' in glass
    assert '"rgba(255,255,255,0)"' in glass
    assert 'height: "58%"' not in glass
    assert "upperReflection" not in glass


def test_all_home_glass_surfaces_share_corrected_material():
    home = read("frontend/app/(tabs)/home-preview.tsx")
    tabs = read("frontend/app/(tabs)/_layout.tsx")
    assert home.count("HomeLiquidGlassBackdrop") >= 7
    assert 'variant="control"' in home
    assert 'variant="dock"' in tabs
    assert "HomeLiquidGlassBackdrop" in tabs


def test_top_vignette_remains_top_only():
    home = read("frontend/app/(tabs)/home-preview.tsx")
    assert 'testID="home-preview-top-vignette"' in home
    assert "height: insets.top + 190" in home
    assert "top: -(insets.top + 8)" in home
    assert "topOnlyVignette" in home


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
