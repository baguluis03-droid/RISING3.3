from __future__ import annotations

import sys
from pathlib import Path

import economy_catalog
from core_reality_engine import calculate_artist_stage

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "dev_tools" / "local_qa" / "scripts" / "local_economy_runtime_qa.py"


def _runtime_module():
    scripts = str(ROOT / "dev_tools" / "local_qa" / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import local_economy_runtime_qa
    return local_economy_runtime_qa


def _artist_from_seed(profile: dict) -> dict:
    artist = {
        "fans": profile["fans"],
        "current_monthly_listeners": profile["listeners"],
        "monthly_listeners": profile["listeners"],
        "weekly_streams": profile["weekly_streams"],
        "total_streams": profile["total_streams"],
        "fame": profile["fame"],
        "reputation": profile["reputation"],
        "regional_popularity": profile["regional"],
        "core_reality_stage": profile["stage"],
    }
    if profile.get("legend_locked"):
        artist["core_legend_locked"] = True
    if profile.get("legacy_score") is not None:
        artist["legacy_score"] = profile["legacy_score"]
    if profile.get("major_awards") is not None:
        artist["major_awards"] = profile["major_awards"]
    if profile.get("number_one_hits") is not None:
        artist["number_one_hits"] = profile["number_one_hits"]
    return artist


def test_f5d_ladder_mode_is_short_and_covers_eight_stages_plus_three_capital_checks():
    runtime = _runtime_module()
    matrix = runtime.MODE_MATRIX["ladder"]
    assert len(matrix) == 11
    assert all(horizon == 8 for _, horizon in matrix)
    expected = {
        "ladder_unknown", "ladder_local", "ladder_emerging", "ladder_rising",
        "ladder_breakthrough", "ladder_mainstream", "ladder_superstar", "ladder_legend",
        "capital_100k", "capital_1m", "capital_10m",
    }
    assert {scenario for scenario, _ in matrix} == expected


def test_f5d_stage_seeds_match_core_reality_engine_classification():
    runtime = _runtime_module()
    for key, profile in runtime.LADDER_SEED_PROFILES.items():
        artist = _artist_from_seed(profile)
        stage, _, _ = calculate_artist_stage(
            artist,
            {
                "weekly_streams": profile["weekly_streams"],
                "total_streams": profile["total_streams"],
                "current_week": 600 if profile["stage"] == "legend" else 100,
            },
        )
        assert stage.value == profile["stage"], key


def test_f5d_stage_cases_never_use_common_jobs_at_mainstream_or_above():
    runtime = _runtime_module()
    for scenario_id in ("ladder_mainstream", "ladder_superstar", "ladder_legend"):
        assert runtime.ALL_SCENARIOS[scenario_id].work_bias == "none"


def test_f5d_capital_stress_cases_are_aggressive_and_keep_game_rules_active():
    runtime = _runtime_module()
    c100 = runtime.ALL_SCENARIOS["capital_100k"]
    c1m = runtime.ALL_SCENARIOS["capital_1m"]
    c10m = runtime.ALL_SCENARIOS["capital_10m"]
    assert c100.capital_checkpoint == "100k_to_1m"
    assert c1m.capital_checkpoint == "1m_to_10m"
    assert c10m.capital_checkpoint == "10m_to_100m"
    assert c1m.campaign_level == "heavy"
    assert c10m.campaign_level == "massive"
    assert c10m.studio_preference == "legendary"
    assert c10m.producer_preference == "legendary"
    # No store-cash shortcut is introduced by QA; it only seeds starting capital.
    assert "store" not in SCRIPT.read_text(encoding="utf-8").lower().split("def _run_case", 1)[1].split("def _load_checkpoint", 1)[0]


def test_f5d_qa_strategy_uses_f5c_canonical_recording_prices_not_old_constants():
    runtime = _runtime_module()
    rec = economy_catalog.domain_pricing("recording")
    costs = {
        ("local", "local"): rec["studios"]["local"]["cost"] + rec["producers"]["local"]["cost"],
        ("premium", "hitmaker"): rec["studios"]["premium"]["cost"] + rec["producers"]["hitmaker"]["cost"],
        ("legendary", "legendary"): rec["studios"]["legendary"]["cost"] + rec["producers"]["legendary"]["cost"],
    }
    assert costs == {
        ("local", "local"): 4_000,
        ("premium", "hitmaker"): 50_000,
        ("legendary", "legendary"): 250_000,
    }
    source = SCRIPT.read_text(encoding="utf-8")
    assert '("legendary", "legendary"): 32000' not in source
    assert 'domain_pricing("recording")' in source


def test_f5d_campaign_reserve_is_derived_from_canonical_markets_and_multipliers():
    runtime = _runtime_module()
    policy = runtime.ALL_SCENARIOS["capital_1m"]
    expected = int((65_000 + 85_000) * 3.0)
    assert runtime._campaign_fallback_required(policy) == expected == 450_000


def test_f5d_preserves_paid_options_visible_at_all_stages_and_special_event_exclusion():
    catalog = economy_catalog.get_economy_catalog()
    policy = catalog["availability_policy"]
    assert policy["paid_options_visible_at_all_stages"] is True
    assert policy["stage_unlocks_paid_options"] is False
    assert policy["store_cash_bypasses_cash_shortage_only"] is True
    assert policy["store_cash_does_not_bypass_quality_fit_demand_or_booking_rules"] is True
    excluded = set(catalog["domain_pricing"]["festival"]["special_global_events_excluded"])
    assert excluded == {"todo-mundo-no-rio", "halftime-show"}


def test_f5d_wealth_windows_remain_long_term_references_not_eight_week_promises():
    milestones = economy_catalog.wealth_milestones()
    assert milestones["100k_to_1m"]["reference_weeks"] == [52, 130]
    assert milestones["1m_to_10m"]["reference_weeks"] == [104, 260]
    assert milestones["10m_to_100m"]["reference_weeks"] == [156, 520]
    assert all(min(v["reference_weeks"]) > 8 for k, v in milestones.items() if isinstance(v, dict) and "reference_weeks" in v)


def test_f5d1_hotfix_advances_logical_version_after_runtime_integrity_fix():
    backend_version = (ROOT / "backend" / "app_version.py").read_text(encoding="utf-8")
    frontend_version = (ROOT / "frontend" / "src" / "version.ts").read_text(encoding="utf-8")
    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in backend_version
    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in frontend_version
