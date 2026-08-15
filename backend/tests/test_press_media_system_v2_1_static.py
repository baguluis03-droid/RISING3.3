import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_press_module_exists_with_guardrails():
    src = read('press_media_system.py')
    tree = ast.parse(src)
    funcs = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    assert 'generate_weekly_opportunities' in funcs
    assert 'accept_opportunity' in funcs
    assert 'decline_opportunity' in funcs
    assert 'process_accepted_opportunities' in funcs
    assert 'MAX_PENDING_OPPORTUNITIES' in src
    assert 'PRESS_STATUS_PENDING' in src
    assert 'PRESS_STATUS_COMPLETED' in src
    assert 'Billbowl' not in src or 'direct chart points' in src or 'billbowl_summary' in src


def test_press_routes_live_in_existing_career_router_not_server():
    router_src = read('career_actions_router.py')
    assert 'import press_media_system' in router_src
    assert '@router.get("/press/{artist_id}")' in router_src
    assert '@router.post("/press/{artist_id}/opportunities/{opportunity_id}/accept")' in router_src
    assert '@router.post("/press/{artist_id}/opportunities/{opportunity_id}/decline")' in router_src
    server_src = read('server.py')
    assert 'press_media_system' not in server_src


def test_press_integrates_with_advance_week_safely():
    src = read('game_loop_router.py')
    assert 'import press_media_system' in src
    assert 'process_accepted_opportunities' in src
    assert 'generate_weekly_opportunities' in src
    # Completion must happen before Billbowl generation so only final streams drive charts.
    assert src.index('process_accepted_opportunities') < src.index('billbowl_v1.generate_weekly_snapshot')
    # New invitations happen after Billbowl context exists.
    assert src.index('billbowl_v1.generate_weekly_snapshot') < src.index('generate_weekly_opportunities')


def test_press_request_is_no_longer_dormant_and_messages_dispatch_real_actions():
    msg_types = read('message_types.py')
    dormant_block = msg_types.split('DORMANT_FUTURE_MESSAGE_TYPES = {', 1)[1].split('}', 1)[0]
    assert 'PRESS_REQUEST' not in dormant_block
    assert 'PRESS_REQUEST' in msg_types
    msg_src = read('career_messages.py')
    assert 'doc.get("message_type") == MT.PRESS_REQUEST' in msg_src
    assert 'press_media_system.accept_opportunity' in msg_src
    assert 'press_media_system.decline_opportunity' in msg_src


def test_career_frontend_has_press_v1_panel_and_api_methods():
    api_src = (ROOT.parents[0] / 'frontend' / 'src' / 'api.ts').read_text(encoding="utf-8")
    assert 'pressOverview' in api_src
    assert 'pressAccept' in api_src
    assert 'pressDecline' in api_src
    career_src = (ROOT.parents[0] / 'frontend' / 'app' / '(tabs)' / 'career.tsx').read_text(encoding="utf-8")
    assert 'PRESS AGENT · 2.7' in career_src
    assert 'Press Calendar & Media' in career_src
    assert 'Pedidos disponíveis' in career_src
    assert 'doPressAction' in career_src
    assert 'api.pressAccept' in career_src
