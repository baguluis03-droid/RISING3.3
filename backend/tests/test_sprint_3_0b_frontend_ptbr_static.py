from pathlib import Path


def test_events_screen_is_ptbr_primary_with_industry_terms():
    catalog = Path("frontend/app/events.tsx").read_text(encoding="utf-8")
    detail = Path("frontend/app/festival-detail.tsx").read_text(encoding="utf-8")
    required_catalog = [
        "Festivais",
        "Todos os festivais",
        "Candidaturas",
        "Agenda",
        "Histórico",
        "VER DETALHES",
        "Minha carreira ao vivo",
        "Eventos Especiais",
    ]
    for token in required_catalog:
        assert token in catalog
    for term in ["lineup", "Headliners", "booking", "Space"]:
        assert term in detail


def test_festival_poster_component_is_rendered_from_saved_event_data():
    source = Path("frontend/app/festival-detail.tsx").read_text(encoding="utf-8")
    assert "Lineup oficial" in source
    assert "poster.headliners" in source
    assert "poster.subheadliners" in source
    assert "festival-detail-ready" in source
