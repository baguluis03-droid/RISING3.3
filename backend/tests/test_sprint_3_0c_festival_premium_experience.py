from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_version_and_routes():
    assert 'APP_VERSION = "3.0C2"' in (ROOT / 'backend/app_version.py').read_text(encoding='utf-8')
    events = (ROOT / 'frontend/app/events.tsx').read_text(encoding='utf-8')
    detail = (ROOT / 'frontend/app/festival-detail.tsx').read_text(encoding='utf-8')
    assert 'festival-catalog-ready' in events
    assert 'VER DETALHES' in events
    assert 'festival-detail-ready' in detail
    assert 'Lineup oficial' in detail


def test_backend_detail_and_special_event_contract():
    source = (ROOT / 'backend/events_system.py').read_text(encoding='utf-8')
    router = (ROOT / 'backend/events_router.py').read_text(encoding='utf-8')
    assert 'get_event_detail' in source
    assert '3.0C-special-events-contract-v1' in source
    assert 'manager_system_active' in source
    assert '/detail/{event_id}' in router


def test_ptbr_and_industry_language_policy():
    events = (ROOT / 'frontend/app/events.tsx').read_text(encoding='utf-8')
    detail = (ROOT / 'frontend/app/festival-detail.tsx').read_text(encoding='utf-8')
    assert 'Todos os festivais' in events
    assert 'Minha carreira ao vivo' in events
    assert 'Fit de booking' in detail
    assert 'Headliners' in detail
