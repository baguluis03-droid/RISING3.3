from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DETAIL = ROOT / "frontend" / "app" / "festival-detail.tsx"
ASSET = ROOT / "frontend" / "assets" / "festivals" / "rewards" / "coachella-vip-rewards-v1.jpg"


def source() -> str:
    return DETAIL.read_text(encoding="utf-8")


def test_rewards_tab_uses_aaa_tiers_and_extra_bonuses():
    text = source()
    assert 'label: "RECOMPENSAS"' in text
    assert 'title: "HEADLINER"' in text
    assert 'title: "ATRAÇÃO PRINCIPAL"' in text
    assert 'title: "ATRAÇÃO SECUNDÁRIA"' in text
    assert 'title: "ARTISTA EMERGENTE"' in text
    assert 'title="MEET & GREET"' in text
    assert 'title="COBERTURA MÍDIA"' in text
    assert 'title="EXPANSÃO GLOBAL"' in text


def test_rewards_art_is_local_and_rendered_without_crop():
    text = source()
    assert ASSET.exists()
    assert ASSET.stat().st_size > 100_000
    assert 'COACHELLA_REWARD_ART' in text
    assert 'resizeMode="contain"' in text


def test_existing_approved_tabs_remain_present():
    text = source()
    for label in ("VISÃO GERAL", "LINE-UP", "INFORMAÇÕES", "HISTÓRICO", "RECOMPENSAS"):
        assert label in text
