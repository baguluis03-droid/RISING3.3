from pathlib import Path
import json
import struct

ROOT = Path(__file__).resolve().parents[2]


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_preview_asset_is_real_transparent_project_png():
    p = ROOT / "frontend/assets/avatar2d/reference/female_home_preview.png"
    assert p.exists()
    raw = p.read_bytes()
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    # PNG IHDR begins at byte 8: length(4), type(4), then width/height/bit depth/color type.
    assert raw[12:16] == b"IHDR"
    width, height, bit_depth, color_type = struct.unpack(">IIBB", raw[16:26])
    assert (width, height) == (1024, 1536)
    assert bit_depth == 8
    assert color_type == 6  # RGBA, preserving the supplied transparent background.
    assert p.stat().st_size > 500_000


def test_preview_is_hidden_tab_and_old_home_is_not_destroyed_yet():
    layout = read("frontend/app/(tabs)/_layout.tsx")
    preview = read("frontend/app/(tabs)/home-preview.tsx")
    legacy_home = read("frontend/app/(tabs)/home.tsx")
    settings = read("frontend/app/settings.tsx")

    assert '<Tabs.Screen name="home-preview" options={{ href: null }} />' in layout
    assert 'testID="settings-home-preview"' in settings
    assert 'router.push("/(tabs)/home-preview")' in settings
    assert 'testID="home-preview-screen"' in preview
    # F6D2.5 is an approval shell: the current Home remains recoverable until visual sign-off.
    assert 'Ações rápidas' in legacy_home
    assert 'Centro da carreira' in legacy_home


def test_new_home_shell_uses_approved_information_hierarchy():
    preview = read("frontend/app/(tabs)/home-preview.tsx")
    for marker in (
        'home-preview-avatar',
        'home-preview-money',
        'home-preview-energy',
        'home-preview-inspiration',
        'home-preview-hype',
        'home-preview-featured-project',
        'home-preview-next-focus',
        'home-preview-advance-week',
        'home-preview-notifications',
        'home-preview-settings',
    ):
        assert f'testID="{marker}"' in preview

    assert 'PROJETO EM DESTAQUE' in preview
    assert 'PRÓXIMO FOCO' in preview
    assert 'AGORA NA CARREIRA' in preview
    assert 'SEMANA {week}' in preview
    assert 'AVATAR_PREVIEW' in preview


def test_featured_project_and_focus_use_existing_truth_not_fake_quest_progress():
    preview = read("frontend/app/(tabs)/home-preview.tsx")
    assert 'api.listReleases(id)' in preview
    assert 'chooseFeaturedRelease' in preview
    assert 'projectStatus' in preview
    assert 'focusFor' in preview
    assert 'Math.random' not in preview
    assert '68%' not in preview
    assert 'OBJETIVO DA SEMANA' not in preview
    assert 'Lançar 2 músicas' not in preview


def test_preview_keeps_week_advance_and_weekly_summary_canonical():
    preview = read("frontend/app/(tabs)/home-preview.tsx")
    assert 'api.advanceWeek(data.artist.id)' in preview
    assert 'AdvanceLoadingModal' in preview
    assert 'WeeklySummaryModal' in preview
    assert 'inFlight.current' in preview


def test_preview_avatar_does_not_reuse_public_profile_image_fields():
    preview = read("frontend/app/(tabs)/home-preview.tsx")
    reference_readme = read("frontend/assets/avatar2d/reference/README.md")
    for forbidden in ("profile_image_b64", "space_avatar_b64", "banner_image_b64", "bio_image_b64"):
        assert forbidden not in preview
    assert "composited preview asset" in reference_readme
    assert "Avatar2DRenderer" in reference_readme


def test_f6d25_version_alignment():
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
