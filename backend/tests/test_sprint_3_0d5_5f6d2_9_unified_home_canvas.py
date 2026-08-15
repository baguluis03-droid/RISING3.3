from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[2]


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_home_uses_one_solid_root_background_and_free_art_layer():
    home = read("frontend/app/(tabs)/home-preview.tsx")
    assert 'const HOME_ROOT_BG = "#07060D"' in home
    assert '<View style={s.rootBackground} />' in home
    assert 'homeCanvas: { position: "relative", width: "100%", overflow: "visible"' in home
    assert 'freeBackgroundLayer: { position: "absolute"' in home
    assert 'heroBackgroundImage' not in home
    assert 'style={[s.freeBackgroundLayer, backgroundTunedGeometry]}' in home
    assert 'style={s.freeBackgroundImage}' in home
    assert 'testID="home-layout-gesture-background"' in home


def test_background_geometry_is_center_anchored_and_not_clipped_by_hero():
    home = read("frontend/app/(tabs)/home-preview.tsx")
    assert 'const backgroundBaseWidth = width * 1.06' in home
    assert 'const backgroundBaseHeight = backgroundBaseWidth * HOME_STAGE_BG_ASPECT' in home
    assert 'const backgroundScaledWidth = backgroundBaseWidth * backgroundScale' in home
    assert 'const backgroundScaledHeight = backgroundBaseHeight * backgroundScale' in home
    assert 'left: backgroundBaseLeft + layout.background.x + (backgroundBaseWidth - backgroundScaledWidth) / 2' in home
    assert 'top: backgroundBaseTop + layout.background.y + (backgroundBaseHeight - backgroundScaledHeight) / 2' in home
    assert 'hero: { position: "relative", overflow: "visible"' in home
    assert 'clipped_by_hero: false' in home


def test_background_remains_free_and_vignette_is_now_top_only():
    home = read("frontend/app/(tabs)/home-preview.tsx")
    assert 'freeBackgroundLayer' in home
    assert 'clipped_by_hero: false' in home
    assert 'testID="home-preview-top-vignette"' in home
    assert 'height: insets.top + 190' in home
    assert 'start={{ x: 0, y: 0.5 }} end={{ x: 1, y: 0.5 }}' not in home

def test_tuner_can_hide_lower_cards_without_deleting_them():
    home = read("frontend/app/(tabs)/home-preview.tsx")
    panel = read("frontend/components/dev/HomeLayoutTunerPanel.tsx")
    tuner = read("frontend/src/homeLayoutTuner.ts")
    assert 'HOME_LAYOUT_TUNER_VISIBILITY_STORAGE_KEY' in tuner
    assert 'const [lowerCardsVisible, setLowerCardsVisible] = useState(true)' in home
    assert '{lowerCardsVisible ? (' in home
    assert 'onToggleLowerCards={toggleLowerCards}' in home
    assert 'home-layout-tuner-toggle-lower-cards' in panel
    assert 'Ocultar cards' in panel and 'Mostrar cards' in panel


def test_bottom_navigation_has_more_side_air_and_remains_glass():
    layout = read("frontend/app/(tabs)/_layout.tsx")
    assert 'left: 22' in layout
    assert 'right: 22' in layout
    assert 'borderRadius: 28' in layout
    assert 'HomeLiquidGlassBackdrop' in layout
    assert 'variant="dock"' in layout
    glass = read("frontend/components/ui/HomeLiquidGlass.tsx")
    assert 'BlurView' in glass


def test_f6d29_versions_are_aligned():
    backend_version = read("backend/app_version.py")
    frontend_version = read("frontend/src/version.ts")
    package = json.loads(read("frontend/package.json"))
    lock = json.loads(read("frontend/package-lock.json"))
    expo = json.loads(read("frontend/app.json"))["expo"]
    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in backend_version
    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in frontend_version
    assert package["version"] == lock["version"] == lock["packages"][""]["version"] == expo["version"] == "3.0.67"
    assert expo["ios"]["buildNumber"] == "67"
    assert expo["android"]["versionCode"] == 67
