from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[2]


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_hero_no_longer_looks_like_a_giant_card_and_background_is_full_bleed():
    preview = read("frontend/app/(tabs)/home-preview.tsx")
    assert 'homeCanvas: { position: "relative", width: "100%", overflow: "visible"' in preview
    assert 'hero: { position: "relative", overflow: "visible", backgroundColor: "transparent"' in preview
    assert 'freeBackgroundLayer: { position: "absolute"' in preview
    assert 'testID="home-layout-gesture-background"' in preview
    assert 'testID="home-preview-premium-background"' in preview
    assert 'HOME_ROOT_BG' in preview
    assert 'heroBackgroundImage' not in preview


def test_real_glass_uses_shared_neon_liquid_glass_material():
    preview = read("frontend/app/(tabs)/home-preview.tsx")
    glass = read("frontend/components/ui/HomeLiquidGlass.tsx")
    assert 'HomeLiquidGlassBackdrop' in preview
    assert 'import { BlurView } from "expo-blur";' in glass
    assert 'intensity={82}' in preview
    assert preview.count('intensity={78}') >= 2
    assert 'topSpecular' in glass
    assert 'bottomRefraction' in glass


def test_identity_is_compacted_and_avatar_stage_moved_lower_without_changing_resource_geometry():
    preview = read("frontend/app/(tabs)/home-preview.tsx")
    assert 'fontSize: compact ? 31 : 38' in preview
    assert 'weekBlock: { marginTop: 10 }' in preview
    assert 'const avatarTop = compact ? 126 : 128' in preview
    assert 'railTop = compact ? 164 : 170' in preview
    assert 'resourceCardOuter: { minHeight: 68' in preview
    assert 'railWidth = compact ? 100 : Math.min(124, width * 0.31)' in preview


def test_lower_cards_are_compact_so_advance_week_can_stay_visible():
    preview = read("frontend/app/(tabs)/home-preview.tsx")
    assert 'lowerCardOuter: { minHeight: 108' in preview
    assert 'projectCover: { width: 48, height: 48' in preview
    assert 'advanceButton: { minHeight: 58' in preview
    assert 'lowerGrid: { flexDirection: "row", gap: 10, marginTop: 5, zIndex: 24, position: "relative" }' in preview


def test_bottom_tabs_are_floating_glass_dock():
    layout = read("frontend/app/(tabs)/_layout.tsx")
    assert 'left: 22' in layout and 'right: 22' in layout
    assert 'borderRadius: 28' in layout
    assert 'HomeLiquidGlassBackdrop' in layout
    assert 'variant="dock"' in layout
    assert 'dockStyles.shell' in layout
    glass = read("frontend/components/ui/HomeLiquidGlass.tsx")
    assert 'outerRim' in glass and 'innerRim' in glass
    assert 'route.name === "home" && previewIsHome' in layout


def test_f6d27_version_alignment():
    backend_version = read("backend/app_version.py")
    frontend_version = read("frontend/src/version.ts")
    package = json.loads(read("frontend/package.json"))
    lock = json.loads(read("frontend/package-lock.json"))
    expo = json.loads(read("frontend/app.json"))["expo"]

    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in backend_version
    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in frontend_version
    assert package["version"] == lock["version"] == lock["packages"][""]["version"] == "3.0.67"
    assert expo["version"] == "3.0.67"
    assert expo["ios"]["buildNumber"] == "67"
    assert expo["android"]["versionCode"] == 67
