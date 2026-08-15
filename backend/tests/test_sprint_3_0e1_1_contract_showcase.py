from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_contract_showcase_is_dev_only_complete_and_outside_festival_catalog():
    events = (ROOT / "frontend/app/events.tsx").read_text(encoding="utf-8")
    work = (ROOT / "frontend/app/work.tsx").read_text(encoding="utf-8")
    qa_screen = (ROOT / "frontend/app/qa-contract-showcase.tsx").read_text(encoding="utf-8")
    detail = (ROOT / "frontend/app/festival-detail.tsx").read_text(encoding="utf-8")

    assert "festival-contract-showcase" not in events
    assert "Palcos em ascensão" not in events
    assert 'testID="open-contract-showcase-qa"' in work
    assert "__DEV__ ? (" in work
    assert 'testID="contract-showcase-qa-ready"' in qa_screen

    for brand in ["coachella", "tomorrowland", "rock-in-rio", "lollapalooza", "glastonbury", "primavera-sound", "rolling-loud", "summer-sonic", "basic"]:
        assert brand in qa_screen
        assert brand in detail
    assert "qa_showcase: true" in detail
    assert "Nenhum save foi alterado" in detail


def test_contract_showcase_uses_three_rounds_and_opens_contract():
    detail = (ROOT / "frontend/app/festival-detail.tsx").read_text(encoding="utf-8")
    assert "max_rounds: 3" in detail
    assert "rounds_remaining: 3" in detail
    assert 'openContract === "1" || qaShowcase' in detail
