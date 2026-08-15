from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = (ROOT / "frontend" / "app" / "festival-detail.tsx").read_text(encoding="utf-8")


def test_information_aaa_core_sections_exist():
    for marker in (
        "INFORMAÇÕES GERAIS",
        "EXPERIÊNCIA",
        "CLIMA EM",
        "COMO CHEGAR",
        "EDIÇÕES ANTERIORES",
        "infoTopGridAAA",
        "pastEditionsPanelAAA",
    ):
        assert marker in SOURCE


def test_information_aaa_uses_reusable_brand_profiles():
    assert "FESTIVAL_INFO_PROFILES" in SOURCE
    assert "DEFAULT_INFO_PROFILE" in SOURCE
    for brand in ("coachella", "tomorrowland", "rock-in-rio", "glastonbury", "primavera-sound", "lollapalooza"):
        assert brand in SOURCE


def test_information_aaa_preserves_approved_hero_lineup_and_cta():
    assert "<FestivalHero" in SOURCE
    assert "<LineupTab" in SOURCE
    assert "<StickyCTA" in SOURCE
    assert "HEADLINER PRINCIPAL" in SOURCE


def test_information_aaa_has_no_live_weather_dependency():
    assert "api.weather" not in SOURCE
    assert "fetchWeather" not in SOURCE
    assert "climate:" in SOURCE
