from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
QA = ROOT / "dev_tools" / "local_qa" / "scripts"


def test_visual_qa_uses_runtime_web_url_and_no_duplicate_failure_name():
    source = (QA / "local_visual_qa.py").read_text(encoding="utf-8")
    assert 'page.goto(f"{args.web_url}/events"' in source
    assert 'page.goto(f"{WEB_URL}/events"' not in source
    assert '"Festival detail QA navigation"' in source


def test_visual_qa_groups_repeated_console_warnings():
    source = (QA / "local_visual_qa.py").read_text(encoding="utf-8")
    assert 'raw["console_warning_groups"]' in source
    assert 'agrupadas em {len(grouped_warnings)} assinatura(s)' in source
    assert 'Console warnings agrupados' in source


def test_backend_qa_accepts_a_real_festival_invitation_for_recap():
    source = (QA / "local_backend_qa.py").read_text(encoding="utf-8")
    assert 'festival_invites = [' in source
    assert 'Events Agent — festival invitation for recap QA' in source
    assert 'Events Agent — festival recap on Space' in source
    assert '"fail"' in source


def test_completion_guarantees_profile_before_official_recap():
    source = (BACKEND / "events_system.py").read_text(encoding="utf-8")
    assert 'recap_event = {**event, **update}' in source
    assert 'await _ensure_festival_profile_and_media(db, artist_id, recap_event' in source
    assert 'phase="recap"' in source


def test_patch_version_metadata():
    source = (BACKEND / "app_version.py").read_text(encoding="utf-8")
    assert 'APP_VERSION = "3.0D1.2"' in source
    assert 'Festival QA Final Closure' in source
