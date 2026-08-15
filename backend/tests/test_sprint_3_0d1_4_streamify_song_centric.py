from __future__ import annotations

import asyncio
import json
from pathlib import Path

import streamify_playlist_impact as impact
import streamify_playlist_lifecycle as lifecycle
import streamify_router
import streamify_world_v1


ROOT = Path(__file__).resolve().parents[2]


def _playlist(playlist_id: str) -> dict:
    playlist = streamify_world_v1.find_playlist(playlist_id)
    assert playlist is not None
    return playlist


def _score(
    playlist_id: str,
    *,
    base_tier: str,
    commercial_tier: str,
    weekly: int,
    total: int,
) -> dict:
    playlist = _playlist(playlist_id)
    context = lifecycle.editorial_artist_context(
        playlist_id,
        base_tier=base_tier,
        commercial_tier=commercial_tier,
    )
    return lifecycle.playlist_score(
        playlist=playlist,
        weekly_streams=weekly,
        total_streams=total,
        release_week=10,
        current_week=11,
        fit_multiplier=1.0,
        tier_multiplier=context["multiplier"],
        release_id=f"{playlist_id}-{base_tier}-{weekly}-{total}",
    )


def test_discovery_candidate_gate_never_rejects_an_artist_tier() -> None:
    playlist = {"id": "ed-fresh-finds", "genres": ["Pop", "Indie"]}
    genres = streamify_router._genre_tokens("Pop")
    for tier in ("emerging", "mid", "big", "established", "superstar", "legend", "AAA+++"):
        assert streamify_router._playlist_candidate_allowed(
            playlist,
            genres,
            {"base_tier": tier, "tier": tier},
            is_player=False,
        ) is True


def test_discovery_artist_context_is_always_soft_and_non_zero() -> None:
    for playlist_id in ("ed-fresh-finds", "ed-on-the-rise", "ed-pop-rising"):
        for base in ("emerging", "mid", "big", "established", "superstar", "legend"):
            for current in ("emerging", "mid", "big", "established", "superstar", "headliner"):
                context = lifecycle.editorial_artist_context(
                    playlist_id,
                    base_tier=base,
                    commercial_tier=current,
                )
                assert context["multiplier"] >= 0.50
                assert context["hard_blocked"] is False


def test_breakout_legend_can_beat_a_weak_emerging_song_in_fresh_finds() -> None:
    legend_breakout = _score(
        "ed-fresh-finds",
        base_tier="legend",
        commercial_tier="headliner",
        weekly=250_000,
        total=1_000_000,
    )
    emerging_weak = _score(
        "ed-fresh-finds",
        base_tier="emerging",
        commercial_tier="emerging",
        weekly=5_000,
        total=500_000,
    )
    assert legend_breakout["score"] > emerging_weak["score"]
    assert legend_breakout["score"] > impact.organic_entry_threshold(_playlist("ed-fresh-finds"))


def test_fresh_finds_penalizes_song_saturation_not_artist_identity() -> None:
    developing = _score(
        "ed-fresh-finds",
        base_tier="legend",
        commercial_tier="headliner",
        weekly=250_000,
        total=1_000_000,
    )
    saturated = _score(
        "ed-fresh-finds",
        base_tier="legend",
        commercial_tier="headliner",
        weekly=250_000,
        total=100_000_000,
    )
    assert developing["song_context_multiplier"] > saturated["song_context_multiplier"]
    assert "song_heavily_saturated" in saturated["song_context_reasons"]


def test_on_the_rise_rewards_song_velocity_even_for_a_headliner() -> None:
    accelerating = _score(
        "ed-on-the-rise",
        base_tier="legend",
        commercial_tier="headliner",
        weekly=500_000,
        total=2_000_000,
    )
    flat = _score(
        "ed-on-the-rise",
        base_tier="legend",
        commercial_tier="headliner",
        weekly=20_000,
        total=20_000_000,
    )
    assert accelerating["song_context_multiplier"] > flat["song_context_multiplier"]
    assert "exceptional_current_velocity" in accelerating["song_context_reasons"]


def test_player_uses_the_same_soft_policy_without_a_discovery_bypass() -> None:
    context = streamify_router._playlist_artist_context(
        {"id": "ed-fresh-finds"},
        {"id": "player", "core_reality_stage": "legend", "core_legend_locked": True},
        is_player=True,
    )
    assert 0.50 <= context["multiplier"] < 1.0
    assert context["hard_blocked"] is False
    assert "player_uses_same_soft_editorial_policy" in context["reasons"]


def test_todays_top_hits_accepts_emerging_candidates_with_hit_evidence() -> None:
    playlist = _playlist("ed-todays-top")
    score = _score(
        "ed-todays-top",
        base_tier="emerging",
        commercial_tier="emerging",
        weekly=250_000,
        total=2_000_000,
    )
    context = lifecycle.editorial_artist_context(
        "ed-todays-top", base_tier="emerging", commercial_tier="emerging"
    )
    assert context["hard_blocked"] is False
    assert score["score"] > impact.organic_entry_threshold(playlist)


def test_strict_genre_identity_remains_a_real_gate() -> None:
    rap = {"id": "ed-rap-caviar", "genres": ["Hip-Hop", "Rap", "Trap"]}
    legend = {"base_tier": "legend", "tier": "AAA+++"}
    assert not streamify_router._playlist_candidate_allowed(
        rap, streamify_router._genre_tokens("Country"), legend, is_player=False
    )
    assert streamify_router._playlist_candidate_allowed(
        rap, streamify_router._genre_tokens("Hip-Hop/Rap"), legend, is_player=False
    )


def test_complete_discovery_build_uses_only_canonical_main_roster_releases() -> None:
    legend = {
        "id": "npc-legend",
        "name": "Legend Wildcard",
        "base_tier": "legend",
        "base_tier_locked": True,
        "legacy_score_seed": 95,
        "current_monthly_listeners": 80_000_000,
        "current_heat": 95,
        "popularity": 95,
        "listener_momentum": 90,
        "genre": "Pop",
        "main_genre": "Pop",
    }
    releases = [{
        "id": "legend-breakout",
        "npc_id": "npc-legend",
        "npc_name": "Legend Wildcard",
        "title": "Unexpected Discovery",
        "genre": "Pop",
        "release_week": 10,
        "weekly_streams": 250_000,
        "total_streams": 1_000_000,
    }]

    async def build(playlist_id: str) -> list[dict]:
        return await streamify_router._build_editorial_playlist_tracks(
            "qa-song-centric",
            _playlist(playlist_id),
            current_week=11,
            player_artist={},
            player_releases=[],
            npc_releases=releases,
            npc_by_id={"npc-legend": legend},
            active_pitch_map={},
            limit=20,
        )

    for playlist_id in ("ed-fresh-finds", "ed-on-the-rise"):
        rows = asyncio.run(build(playlist_id))
        assert any(row.get("release_id") == "legend-breakout" for row in rows)
        assert not any(row.get("is_background_artist") for row in rows)
        assert all(row.get("catalog_source") == "npc_releases" for row in rows)
        assert all(row.get("catalog_release_canonical") is True for row in rows)
        legend_row = next(row for row in rows if row.get("release_id") == "legend-breakout")
        context = legend_row["playlist_lifecycle"]["artist_editorial_context"]
        assert context["hard_blocked"] is False
        assert context["policy_version"] == lifecycle.SONG_CENTRIC_EDITORIAL_POLICY_VERSION


def test_organic_impact_exposes_song_centric_debug_metadata() -> None:
    artist = {
        "id": "npc-debug",
        "base_tier": "legend",
        "legacy_score_seed": 95,
        "current_monthly_listeners": 80_000_000,
        "current_heat": 90,
        "popularity": 90,
        "listener_momentum": 80,
    }
    release = {
        "id": "debug-release",
        "release_week": 10,
        "weekly_streams": 250_000,
        "total_streams": 1_000_000,
        "genre": "Pop",
    }
    score = impact._playlist_score_for_impact(
        playlist=_playlist("ed-fresh-finds"),
        release=release,
        artist=artist,
        current_week=11,
        base_weekly_streams=250_000,
        is_player=False,
    )
    assert score["song_centric_editorial_policy_version"] == lifecycle.SONG_CENTRIC_EDITORIAL_POLICY_VERSION
    assert score["artist_editorial_context"]["hard_blocked"] is False
    assert score["song_context_reasons"]


def test_player_pitch_uses_the_same_song_saturation_policy() -> None:
    artist = {
        "id": "player",
        "core_reality_stage": "legend",
        "core_legend_locked": True,
        "hype": 90,
        "fame": 90,
        "loyal_monthly_listeners": 10_000_000,
        "listener_momentum": 80,
        "primary_genre": "Pop",
    }

    def pitch(total: int) -> dict:
        return streamify_world_v1.compute_pitch_acceptance(
            release={
                "id": f"pitch-{total}",
                "avg_quality": 90,
                "weekly_streams": 250_000,
                "total_streams": total,
                "listener_momentum": 80,
                "release_week": 10,
                "genre": "Pop",
            },
            artist=artist,
            playlist=_playlist("ed-fresh-finds"),
            npc_competition_score=0.4,
            current_week=11,
        )

    developing = pitch(1_000_000)
    saturated = pitch(100_000_000)
    assert developing["chance"] > saturated["chance"] > 0
    assert developing["artist_editorial_context"]["hard_blocked"] is False
    assert developing["song_centric_editorial_policy_version"] == lifecycle.SONG_CENTRIC_EDITORIAL_POLICY_VERSION


def test_version_surfaces_preserve_3_0d1_4_history_without_touching_festival_contract() -> None:
    backend_version = (ROOT / "backend/app_version.py").read_text(encoding="utf-8")
    frontend_version = (ROOT / "frontend/src/version.ts").read_text(encoding="utf-8")
    app_json = json.loads((ROOT / "frontend/app.json").read_text(encoding="utf-8"))
    package = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))
    assert 'APP_VERSION = "3.0D1.4"' in backend_version
    assert 'APP_VERSION = "3.0D1.4"' in frontend_version
    assert tuple(map(int, app_json["expo"]["version"].split("."))) >= (3, 0, 14)
    assert tuple(map(int, package["version"].split("."))) >= (3, 0, 14)
    assert 'FESTIVAL_TRUTH_CONTRACT_VERSION = "3.0D1-festival-truth-contract-v1"' in backend_version
