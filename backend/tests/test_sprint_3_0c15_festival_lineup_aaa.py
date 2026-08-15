from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = (ROOT / "frontend" / "app" / "festival-detail.tsx").read_text(encoding="utf-8")


def test_lineup_aaa_core_sections_exist():
    for marker in (
        "HEADLINER PRINCIPAL",
        "VER POR HORÁRIOS",
        "TODOS OS PALCOS",
        "mainHeadliner",
        "featuredCarouselContent",
        "stagesPanel",
    ):
        assert marker in SOURCE


def test_lineup_uses_saved_rows_and_real_artist_images():
    assert "lineup.headliner" in SOURCE
    assert "lineup.subheadliner" in SOURCE
    assert "lineup.featured" in SOURCE
    assert "lineup.discovery" in SOURCE
    assert "artistImageUri" in SOURCE


def test_lineup_preserves_sticky_cta_and_hero():
    assert "<StickyCTA" in SOURCE
    assert "<FestivalHero" in SOURCE
    assert "heroAsset={heroAsset}" in SOURCE
