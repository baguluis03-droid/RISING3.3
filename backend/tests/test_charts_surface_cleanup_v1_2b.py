from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_career_no_longer_surfaces_legacy_charts():
    src = read("frontend/app/(tabs)/career.tsx")
    assert "getCharts" not in src
    assert "CHARTS" not in src
    assert "Charts Billbowl" not in src
    assert "Global Hot 100" not in src
    assert "Global Albums 200" not in src
    assert "Artist 100" not in src


def test_streamify_public_surfaces_do_not_read_legacy_chart_rows():
    src = read("backend/streamify_router.py")
    assert "db.chart_entries" not in src
    assert "Global Hot 100" not in src
    assert "Global Albums 200" not in src
    assert "Viral Songs" not in src
    assert "Streaming Songs" not in src
    assert "Radio Songs" not in src


def test_streamify_frontend_uses_streaming_language_not_chart_language():
    src = read("frontend/app/social/streamify.tsx")
    assert "Top Global Músicas" not in src
    assert "Sem charts ainda" not in src
    assert "Posições atuais nos charts" not in src
    assert "Pico no chart" not in src
    assert "pico #" not in src
    assert "Mais tocadas agora" in src
    assert "100 mais tocadas" in src


def test_frontend_api_does_not_export_legacy_chart_client_surface():
    src = read("frontend/src/api.ts")
    assert "getCharts" not in src
    assert "export const CHARTS" not in src
    assert "/charts/${id}" not in src
    assert "billbowlChartDetail" in src
