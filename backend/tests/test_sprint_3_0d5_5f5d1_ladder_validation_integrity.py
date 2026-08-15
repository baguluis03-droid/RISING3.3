from __future__ import annotations

import json
import sys
from pathlib import Path

from core_reality_engine import calculate_artist_stage

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "dev_tools" / "local_qa" / "scripts" / "local_economy_runtime_qa.py"


def _runtime_module():
    scripts = str(ROOT / "dev_tools" / "local_qa" / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import local_economy_runtime_qa
    return local_economy_runtime_qa


def test_f5d1_synthetic_audience_uses_canonical_player_listener_fields():
    runtime = _runtime_module()
    profile = runtime.LADDER_SEED_PROFILES["stage_superstar"]
    seeded = runtime._canonical_player_listener_seed(profile, week=1)
    assert seeded["current_monthly_listeners"] == 28_000_000
    assert seeded["immutable_real_listener_base"] == 0
    assert len(seeded["listener_cohorts_4w"]) == 4
    assert sum(row["active_unique"] for row in seeded["listener_cohorts_4w"]) == 28_000_000
    assert seeded["earned_loyal_listeners"] >= 15_000_000
    assert seeded["loyal_monthly_listeners"] == seeded["protected_listener_floor"]


def test_f5d1_loyal_floor_keeps_late_stage_core_seed_valid_after_cohort_expiry():
    runtime = _runtime_module()
    for key in ("stage_mainstream", "stage_superstar", "stage_legend"):
        profile = runtime.LADDER_SEED_PROFILES[key]
        listener = runtime._canonical_player_listener_seed(profile, week=1)
        floor = listener["earned_loyal_listeners"]
        artist = {
            "fans": profile["fans"],
            "current_monthly_listeners": floor,
            "monthly_listeners": floor,
            "loyal_monthly_listeners": floor,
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
        stage, _, _ = calculate_artist_stage(artist, {
            "weekly_streams": profile["weekly_streams"],
            "total_streams": profile["total_streams"],
            "current_week": 600 if profile["stage"] == "legend" else 100,
        })
        assert stage.value == profile["stage"], key


def test_f5d1_seed_catalog_has_canonical_song_identity_for_f3_truth():
    source = SCRIPT.read_text(encoding="utf-8")
    assert 'song_id = f"qa-economy-seed-song-{artist_id}"' in source
    assert 'db.songs.update_one(' in source
    assert '"song_id": song_id' in source
    assert '"lead_track_id": song_id' in source
    assert '"focus_track_ids": [song_id]' in source


def test_f5d1_playlist_pitch_upsert_has_no_mongo_operator_path_conflict():
    source = (ROOT / "backend" / "streamify_router.py").read_text(encoding="utf-8")
    assert 'if key != "economy_transaction_id"' in source
    assert '"$setOnInsert": pitch_insert' in source
    assert '"$set": {"economy_transaction_id": tx.get("id")}' in source
    assert '"$setOnInsert": pitch.copy(), "$set": {"economy_transaction_id"' not in source


def test_f5d1_festival_qa_prefers_representative_tier_not_first_mongo_row():
    runtime = _runtime_module()
    superstar = runtime.ALL_SCENARIOS["ladder_superstar"]
    low = {"tier": 1, "guarantee": 1_000, "prestige": 10}
    top = {"tier": 5, "guarantee": 300_000, "prestige": 95}
    assert runtime._festival_candidate_score(top, superstar) > runtime._festival_candidate_score(low, superstar)
    breakthrough = runtime.ALL_SCENARIOS["ladder_breakthrough"]
    natural = {"tier": 4, "guarantee": 150_000, "prestige": 80}
    premature = {"tier": 5, "guarantee": 500_000, "prestige": 99}
    assert runtime._festival_candidate_score(natural, breakthrough) > runtime._festival_candidate_score(premature, breakthrough)


def test_f5d1_listener_warning_detects_collapse_not_normal_flat_mature_audience():
    source = SCRIPT.read_text(encoding="utf-8")
    assert 'final_listeners < initial_listeners * 0.50' in source
    assert 'Streams cresceram sem crescimento de current_monthly_listeners' not in source


def test_f5d1_application_build_is_56_and_economy_calibration_remains_f5c():
    app = json.loads((ROOT / "frontend" / "app.json").read_text(encoding="utf-8"))["expo"]
    pkg = json.loads((ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
    catalog = json.loads((ROOT / "backend" / "data" / "economy_catalog_v1.json").read_text(encoding="utf-8"))
    backend_version = (ROOT / "backend" / "app_version.py").read_text(encoding="utf-8")
    assert app["version"] == pkg["version"] == "3.0.67"
    assert app["android"]["versionCode"] == 67
    assert app["ios"]["buildNumber"] == "67"
    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in backend_version
    # F5D.1 fixes validation/runtime integrity; it intentionally does not retune prices.
    assert catalog["version"] == "3.0D5.5F5C-economy-catalog-v4"
