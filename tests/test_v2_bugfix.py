"""V2 — Critical Bugfix + Streamify Visual Propagation tests."""
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

import roster_loader  # noqa: E402
import world_engine  # noqa: E402
import world_engine_sim  # noqa: E402


# ---------------------------------------------------------------------------
# PART 1 — release_behavior normalization
# ---------------------------------------------------------------------------
def test_roster_uses_only_canonical_release_behaviors():
    bad = []
    for a in roster_loader.get_artists():
        if a["release_behavior"] not in roster_loader.CANONICAL_RELEASE_BEHAVIORS:
            bad.append((a["slug"], a["release_behavior"]))
    assert not bad, f"non-canonical release_behavior values left in roster: {bad[:5]}"


def test_legacy_descriptive_values_are_normalized_by_loader():
    # Spot-check the documented map
    samples = {
        "mainstream_pop_cycle": "album_focused",
        "single_heavy_fast_cycle": "single_machine",
        "viral_streaming_and_regional_expansion": "viral_artist",
        "catalog_and_touring_driven": "legacy_act",
        "high_frequency_global_fandom": "kpop_campaign",
        "album_quality_and_fan_loyalty": "album_focused",
        "single_and_collab_driven": "single_machine",
        "album_touring_and_catalog": "album_focused",
    }
    for src, dst in samples.items():
        assert roster_loader.normalize_release_behavior(src) == dst, (src, dst)


def test_unknown_release_behavior_falls_back_to_album_focused():
    assert roster_loader.normalize_release_behavior("totally_bogus_value") == "album_focused"


def test_normalizer_returns_none_for_empty():
    assert roster_loader.normalize_release_behavior(None) is None
    assert roster_loader.normalize_release_behavior("") is None


def test_every_roster_npc_can_generate_annual_plan():
    npcs = world_engine.build_world_npcs("save_plan_check", "")
    for n in npcs:
        plan = world_engine_sim.generate_annual_plan(n, 2026)
        assert plan["npc_id"] == n["id"]
        assert isinstance(plan["weeks"], dict)


def test_generate_annual_plan_handles_legacy_descriptive_value():
    npc = {"id": "test", "release_behavior": "mainstream_pop_cycle",
           "career_tier": "superstar", "hype": 60, "main_genre": "Pop",
           "label": "Republic"}
    plan = world_engine_sim.generate_annual_plan(npc, 2026)
    assert "weeks" in plan


def test_generate_annual_plan_handles_unknown_value():
    npc = {"id": "test2", "release_behavior": "future_unknown_xyz",
           "career_tier": "mid", "hype": 50, "main_genre": "Pop", "label": "Indie"}
    plan = world_engine_sim.generate_annual_plan(npc, 2026)
    assert "weeks" in plan


# ---------------------------------------------------------------------------
# PART 2 — Empty platforms list
# ---------------------------------------------------------------------------
def test_empty_platforms_list_does_not_crash():
    # Simulate the inline pattern from server.advance_week.
    PLATFORMS = ["Streamify", "Apple Sound", "VideoTube Music", "TokTok Sounds",
                 "Radio", "Digital Stores"]
    r = {"platforms": []}
    platforms = r.get("platforms") or PLATFORMS
    if not platforms:
        platforms = PLATFORMS
    plat_share = {p: 0 for p in PLATFORMS}
    for p in platforms:
        plat_share[p] = int(1000 * (1.0 / len(platforms)))
    assert all(v >= 0 for v in plat_share.values())


# ---------------------------------------------------------------------------
# PART 3 — server.py & world_engine_sim.py source-level scoping check
# ---------------------------------------------------------------------------
def test_npc_updates_are_scoped_by_artist_id():
    """Static check: no NPC update can target only {"id": ...} now that
    npc ids are reused across saves."""
    for fname in ("world_engine_sim.py", "server.py"):
        src = (BACKEND_DIR / fname).read_text(encoding="utf-8")
        # Disallow the unsafe shape `npc_artists.update_*({"id": ...})`.
        bad = []
        for line_no, line in enumerate(src.split("\n"), 1):
            if "npc_artists.update" in line and "{\"id\":" in line and "artist_id" not in line:
                bad.append((fname, line_no, line.strip()))
            if "UpdateOne({\"id\":" in line and "artist_id" not in line:
                bad.append((fname, line_no, line.strip()))
        assert not bad, f"unscoped NPC update found: {bad}"


# ---------------------------------------------------------------------------
# PART 4 — Visual fields cover more endpoints (source check)
# ---------------------------------------------------------------------------
def test_world_top_artists_returns_avatar_external_url():
    src = (BACKEND_DIR / "streamify_router.py").read_text(encoding="utf-8")
    idx = src.index("@router.get(\"/world/top-artists/{artist_id}\")")
    block = src[idx:idx + 6000]
    assert "avatar_external_url" in block
    assert "bio_image_external_url" in block


def test_world_playlists_returns_cover_artist_fields():
    src = (BACKEND_DIR / "streamify_router.py").read_text(encoding="utf-8")
    idx = src.index("@router.get(\"/world/playlists/{artist_id}\")")
    block = src[idx:idx + 6000]
    for field in ("cover_artist_id", "cover_artist_name",
                  "cover_artist_avatar_url", "cover_artist_bio_image_url"):
        assert field in block, f"playlists endpoint missing {field}"
