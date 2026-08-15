from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_visual_theme_contract_and_assets():
    visuals = (ROOT / "frontend/src/festivalVisuals.ts").read_text(encoding="utf-8")
    events = (ROOT / "frontend/app/events.tsx").read_text(encoding="utf-8")
    detail = (ROOT / "frontend/app/festival-detail.tsx").read_text(encoding="utf-8")
    for festival in ["coachella", "tomorrowland", "rock-in-rio", "glastonbury", "primavera-sound", "lollapalooza", "rolling-loud", "summer-sonic"]:
        assert festival in visuals
    assert "aspectRatio: 1154 / 572" in events
    assert "formatAudience" in events
    assert "festivalTheme(featuredFestival)" in events
    assert "festivalTheme(event)" in detail
    assert "festivalHeroAsset(event)" in detail


def test_featured_rotation_and_compact_card_boundary():
    events = (ROOT / "frontend/app/events.tsx").read_text(encoding="utf-8")
    assert "Math.floor(Math.max(1, Number(data?.week || 1)) / 4)" in events
    compact = events.split("function CompactFestivalCard", 1)[1].split("function Meta", 1)[0]
    assert "festivalHeroAsset" not in compact
    assert "visual.hero_url" in compact


def test_space_media_calendar_contract():
    system = (ROOT / "backend/events_system.py").read_text(encoding="utf-8")
    identity = (ROOT / "backend/festival_identity.py").read_text(encoding="utf-8")
    assert 'phase="countdown_4_weeks"' in system
    assert 'phase="festival_week"' in system
    assert '"festival_media": festival_media' in system
    assert "3.0C2-festival-worlds-identity-v1" in identity
    assert "3.0C2-festival-living-media-calendar-v2" in identity


def test_no_new_frontend_dependency_for_visual_polish():
    package = (ROOT / "frontend/package.json").read_text(encoding="utf-8")
    assert '"expo-av"' not in package
    assert '"expo-video"' not in package
