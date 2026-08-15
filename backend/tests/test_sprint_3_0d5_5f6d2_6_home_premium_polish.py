from pathlib import Path
import hashlib
import json
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_user_supplied_premium_background_is_embedded_exactly():
    p = ROOT / "frontend/assets/home/home_stage_premium_v2.jpg"
    assert p.exists()
    assert hashlib.sha256(p.read_bytes()).hexdigest() == "1f47b3a1738168a877d11813093c56cf5dcdce21db20f3c89ac34dc2a3c32639"
    with Image.open(p) as im:
        assert im.size == (1056, 1872)
        assert im.mode == "RGB"


def test_home_preview_uses_real_background_and_removes_fake_stage_decoration():
    preview = read("frontend/app/(tabs)/home-preview.tsx")
    assert 'HOME_STAGE_BG = require("@/assets/home/home_stage_premium_v2.jpg")' in preview
    assert 'testID="home-preview-premium-background"' in preview
    assert "heroStar" not in preview
    assert "platformGlow" not in preview
    assert "platformRing" not in preview
    assert "sparkOne" not in preview


def test_premium_glass_polish_is_present_without_fake_gameplay_values():
    preview = read("frontend/app/(tabs)/home-preview.tsx")
    # Legacy hand-built glass layers were superseded by the shared F6D3.0 material.
    assert 'HomeLiquidGlassBackdrop' in preview
    assert 'advanceGloss' in preview
    glass = read("frontend/components/ui/HomeLiquidGlass.tsx")
    for marker in ("topSpecular", "bottomRefraction", "innerRim", "caustic"):
        assert marker in glass
    assert "68%" not in preview
    assert "OBJETIVO DA SEMANA" not in preview
    assert "Math.random" not in preview


def test_preview_dev_caption_is_removed_and_advance_no_longer_overlays_cards():
    preview = read("frontend/app/(tabs)/home-preview.tsx")
    assert "Prévia visual F6D.2.5" not in preview
    assert "previewNote" not in preview
    assert "stickyWrap" not in preview
    assert "advanceWrap" in preview
    lower_grid = preview.index("home-preview-next-focus")
    advance = preview.index("home-preview-advance-week")
    assert lower_grid < advance


def test_next_focus_copy_is_short_enough_for_narrow_card():
    preview = read("frontend/app/(tabs)/home-preview.tsx")
    assert 'title: "Lançamento no ar"' in preview
    assert 'title: "Projeto em produção"' in preview
    assert 'title: delta === 0 ? "Semana de lançamento" : "Lançamento próximo"' in preview
    assert "sem criar uma missão artificial" not in preview


def test_home_tab_is_visually_active_while_preview_route_is_open():
    layout = read("frontend/app/(tabs)/_layout.tsx")
    assert "usePathname" in layout
    assert 'pathname.includes("home-preview")' in layout
    assert 'route.name === "home" && previewIsHome' in layout
    assert "effectiveFocused" in layout


def test_f6d26_version_alignment():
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
