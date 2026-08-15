from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import background_artists
import streamify_router
from system_agents import billbowl_agent
import space_module

ROOT = Path(__file__).resolve().parents[2]


def test_on_the_rise_does_not_force_background_over_stronger_main_songs() -> None:
    playlist = {"id": "ed-on-the-rise", "name": "On The Rise"}
    heads = []
    for week in (1, 4, 8, 14):
        main_roster = [
            {
                "title": f"Main Track {idx}",
                "artist": f"Main Artist {idx}",
                "release_id": f"main-{idx}",
                "playlist_age_weeks": 1,
                "_score": 100_000.0 - idx,
            }
            for idx in range(90)
        ]
        public_cut = deepcopy(main_roster[:60])
        out = streamify_router._apply_headline_rotation_hardening(
            public_cut,
            playlist,
            current_week=week,
        )
        assert out[0].get("is_background_artist") is not True
        assert out[0].get("headline_rotation_reason") != "active_discovery_cohort"
        assert out[0]["headline_rotation_model"] == "2.6A-headline-round-robin-lock-v1"
        heads.append(out[0]["release_id"])
    assert len(set(heads)) == 4


def test_exact_body_hash_ignores_shorter_template_cooldown() -> None:
    rows = [
        {"body_hash": "still-in-eight-week-window", "cooldown_until": 3},
        {"body_hash": "active-cooldown", "cooldown_until": 99},
    ]
    assert space_module._rolling_body_hashes(rows) == {
        "still-in-eight-week-window",
        "active-cooldown",
    }


def test_rising_watch_rejects_high_legacy_even_with_emerging_tier() -> None:
    ok, reasons = billbowl_agent.rising_watch_eligibility({
        "roster_tier": "BBB+",
        "career_tier": "emerging",
        "legacy_score": 91,
        "legacy_floor": 75,
        "monthly_listeners": 8_000_000,
        "movement": "new",
        "weekly_streams": 1_000_000,
    })
    assert ok is False
    assert reasons == ["historical_legacy_not_discovery"]


def test_rising_watch_still_accepts_real_low_legacy_breakout() -> None:
    ok, reasons = billbowl_agent.rising_watch_eligibility({
        "roster_tier": "BBB+",
        "career_tier": "emerging",
        "legacy_score": 48,
        "legacy_floor": 35,
        "monthly_listeners": 700_000,
        "movement": "up",
        "delta": 9,
        "weekly_streams": 500_000,
    })
    assert ok is True
    assert "current_discovery_signal" in reasons



def test_billbowl_chart_entries_preserve_legacy_fields_for_rising_watch() -> None:
    src = (ROOT / "backend/billbowl_v1.py").read_text(encoding="utf-8")
    entry_start = src.index('            entry = {')
    entry_end = src.index('            all_new_entries.append(entry)', entry_start)
    entry_block = src[entry_start:entry_end]
    assert '"legacy_score": _safe_float(row.get("legacy_score"))' in entry_block
    assert '"legacy_floor": _safe_float(row.get("legacy_floor"))' in entry_block
    assert '"current_heat": _safe_float(row.get("current_heat"))' in entry_block

def test_full_background_pool_has_unique_ids_and_names() -> None:
    pool = background_artists.generate_background_artists("unique-save", count=920)
    assert len(pool) == 920
    assert len({row["id"] for row in pool}) == 920
    assert len({row["display_name"].casefold() for row in pool}) == 920


def test_release_summary_has_no_raw_dot_jsx_node() -> None:
    src = (ROOT / "frontend/app/release-wizard.tsx").read_text(encoding="utf-8")
    assert "{i + 1}. {sg.title}" not in src
    assert "{`${i + 1}. ${sg.title}`}" in src


def test_hotfix_version_history_and_docs_exist() -> None:
    assert 'APP_VERSION = "3.0C2"' in (ROOT / "backend/app_version.py").read_text(encoding="utf-8")
    assert 'APP_VERSION = "3.0C2"' in (ROOT / "frontend/src/version.ts").read_text(encoding="utf-8")
    history = (ROOT / "docs/VERSION_HISTORY.md").read_text(encoding="utf-8")
    assert history.startswith("# Rising Star: Music Mogul — Version History")
    assert "## 3.0A" in history
    assert (ROOT / "docs/SPRINT_2_8A1_DISCOVERY_SPACE_RISING_WATCH_HOTFIX.md").exists()
