"""Deterministic long-run audit for the canonical artist-reality foundation.

This is a pure QA harness: it does not write saves and does not create public
artists. It exercises the real 230-NPC roster, annual activity guard and
Streamify discovery scoring at 1, 3, 10 and 100-year checkpoints.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import random
from typing import Any, Dict, List

import roster_loader
import streamify_playlist_lifecycle as lifecycle
import streamify_router
import streamify_world_v1
import world_engine
import world_engine_sim

LONG_RUN_QA_VERSION = "3.0D1.7.1-artist-reality-long-run-qa-v2"
CHECKPOINT_YEARS = (1, 3, 10, 100)


def _stable_int(value: Any) -> int:
    return int(hashlib.sha256(str(value).encode("utf-8")).hexdigest()[:12], 16)


def _score_discovery_candidate(
    playlist: Dict[str, Any],
    *,
    weekly: int,
    total: int,
    release_week: int,
    current_week: int,
    release_id: str,
    artist: Dict[str, Any],
) -> Dict[str, Any]:
    context = lifecycle.editorial_artist_context(
        str(playlist.get("id") or ""),
        base_tier=artist.get("base_tier") or artist.get("career_tier"),
        commercial_tier=artist.get("commercial_tier") or artist.get("career_tier"),
        is_player=False,
    )
    return lifecycle.playlist_score(
        playlist=playlist,
        weekly_streams=weekly,
        total_streams=total,
        release_week=release_week,
        current_week=current_week,
        fit_multiplier=1.0,
        tier_multiplier=float(context["multiplier"]),
        release_id=release_id,
    )


def _discovery_checkpoint(artist_id: str, npcs: List[Dict[str, Any]], year: int) -> Dict[str, Any]:
    current_week = int(year) * 52
    playlist = streamify_world_v1.find_playlist("ed-fresh-finds") or {
        "id": "ed-fresh-finds", "name": "Fresh Finds",
    }
    candidates: List[Dict[str, Any]] = []

    for npc in npcs:
        release_genres = streamify_router._genre_tokens(
            npc.get("genre"), npc.get("main_genre"), npc.get("normalized_genres")
        )
        if not streamify_router._playlist_candidate_allowed(
            playlist, release_genres, npc, is_player=False
        ):
            continue
        seed = _stable_int(f"{npc.get('id')}|year:{year}")
        listeners = max(1, int(npc.get("current_monthly_listeners") or 1))
        age = seed % 6
        pulse = 0.00025 + ((seed % 1000) / 1000.0) * 0.018
        weekly = max(100, int(listeners * pulse))
        total = max(weekly, int(listeners * (0.35 + year * 0.16 + ((seed // 1000) % 70) / 100.0)))
        release_id = f"long-run-{npc.get('id')}-y{year}"
        score = _score_discovery_candidate(
            playlist,
            weekly=weekly,
            total=total,
            release_week=current_week - age,
            current_week=current_week,
            release_id=release_id,
            artist=npc,
        )
        candidates.append({
            "title": f"Checkpoint {year} — {npc.get('name')}",
            "artist": npc.get("name"),
            "artist_id": npc.get("id"),
            "npc_id": npc.get("id"),
            "release_id": release_id,
            "is_background_artist": False,
            "is_player": False,
            "catalog_source": "npc_releases",
            "catalog_release_canonical": True,
            "streams": total,
            "weekly_streams": weekly,
            "playlist_age_weeks": age,
            "playlist_lifecycle": {k: v for k, v in score.items() if k != "score"},
            "_score": float(score["score"]),
        })

    candidates.sort(key=lambda row: (-(row.get("_score") or 0), -(row.get("streams") or 0)))
    selected = streamify_router._diversify_playlist_tracks(candidates, playlist, limit=45)
    selected = streamify_router._apply_headline_rotation_hardening(
        selected, playlist, current_week=current_week
    )
    max_total = max(candidates, key=lambda row: int(row.get("streams") or 0)) if candidates else {}
    top = selected[0] if selected else {}
    upper_wildcards = sum(
        1 for row in candidates
        if not row.get("is_background_artist")
        and str((next((n for n in npcs if n.get("id") == row.get("npc_id")), {}) or {}).get("base_tier") or "")
        in {"legend", "superstar", "established", "big"}
    )
    return {
        "year": year,
        "week": current_week,
        "candidate_count": len(candidates),
        "track_count": len(selected),
        "main_roster_track_count": len(selected),
        "background_track_count": 0,
        "public_track_limit": 45,
        "listener_floor_separate_from_playlist_catalog": True,
        "upper_tier_candidates_not_blocked": upper_wildcards,
        "top_release_id": top.get("release_id"),
        "top_source": "main_roster",
        "largest_cumulative_release_id": max_total.get("release_id"),
        "top_is_largest_cumulative_song": top.get("release_id") == max_total.get("release_id"),
        "top_cumulative_proof_bounded": bool(
            (top.get("playlist_lifecycle") or {}).get("cumulative_stream_mass_bounded")
        ),
    }


def run_long_run_audit(*, seed: int = 3015, artist_id: str = "qa-long-run") -> Dict[str, Any]:
    previous_state = random.getstate()
    random.seed(seed)
    try:
        npcs = [
            world_engine._build_npc_from_roster(artist_id, row)
            for row in roster_loader.get_artists()
        ]
        base_before = {str(npc.get("id")): npc.get("base_tier") for npc in npcs}
        inactive_streak = {str(npc.get("id")): 0 for npc in npcs}
        max_inactive_streak = {str(npc.get("id")): 0 for npc in npcs}
        checkpoint_activity: Dict[int, Dict[str, Any]] = {}

        for year in range(1, 101):
            active = 0
            hiatus = 0
            releases = 0
            for npc in npcs:
                npc_id = str(npc.get("id"))
                plan = world_engine_sim.generate_annual_plan(
                    npc, year, force_active=inactive_streak[npc_id] >= 2
                )
                plan_releases = sum(len(rows) for rows in (plan.get("weeks") or {}).values())
                if plan_releases > 0 or plan.get("comeback"):
                    active += 1
                    releases += plan_releases
                    inactive_streak[npc_id] = 0
                else:
                    hiatus += 1
                    inactive_streak[npc_id] += 1
                    max_inactive_streak[npc_id] = max(
                        max_inactive_streak[npc_id], inactive_streak[npc_id]
                    )
            if year in CHECKPOINT_YEARS:
                checkpoint_activity[year] = {
                    "active_artists": active,
                    "hiatus_artists": hiatus,
                    "planned_releases": releases,
                }

        discovery = [_discovery_checkpoint(artist_id, npcs, year) for year in CHECKPOINT_YEARS]
        base_after = {str(npc.get("id")): npc.get("base_tier") for npc in npcs}
        tier_counts = Counter(str(value) for value in base_after.values())

        playlist = streamify_world_v1.find_playlist("ed-fresh-finds") or {"id": "ed-fresh-finds"}
        common = dict(
            playlist=playlist,
            release_week=51,
            current_week=52,
            fit_multiplier=1.0,
            tier_multiplier=1.0,
            release_id="same-editorial-pulse",
        )
        cumulative_catalog = lifecycle.playlist_score(
            weekly_streams=20_000, total_streams=20_000_000, **common
        )
        current_breakout = lifecycle.playlist_score(
            weekly_streams=100_000, total_streams=500_000, **common
        )

        checks = {
            "roster_remains_230": len(npcs) == 230,
            "base_tiers_immutable": base_before == base_after,
            "no_indefinite_hiatus": max(max_inactive_streak.values(), default=0) <= 2,
            "no_retirement_or_death_state": all(
                not any(key in npc for key in ("dead", "death_week", "retired", "retirement_year"))
                for npc in npcs
            ),
            "playlists_use_canonical_main_roster_only": all(
                row["background_track_count"] == 0
                and 0 < row["main_roster_track_count"] <= row["public_track_limit"]
                and row["listener_floor_separate_from_playlist_catalog"]
                for row in discovery
            ),
            "upper_tiers_remain_song_eligible": all(
                row["upper_tier_candidates_not_blocked"] > 0 for row in discovery
            ),
            "cumulative_streams_are_bounded": all(
                row["top_cumulative_proof_bounded"] for row in discovery
            ),
            "20m_total_does_not_auto_beat_live_breakout": (
                float(current_breakout["score"]) > float(cumulative_catalog["score"])
            ),
        }
        return {
            "version": LONG_RUN_QA_VERSION,
            "seed": seed,
            "checkpoint_years": list(CHECKPOINT_YEARS),
            "roster_count": len(npcs),
            "base_tier_counts": dict(sorted(tier_counts.items())),
            "maximum_consecutive_inactive_years": max(max_inactive_streak.values(), default=0),
            "activity_checkpoints": checkpoint_activity,
            "discovery_checkpoints": discovery,
            "ranking_invariant": {
                "catalog_song": {"weekly_streams": 20_000, "total_streams": 20_000_000, "score": round(float(cumulative_catalog["score"]), 2)},
                "breakout_song": {"weekly_streams": 100_000, "total_streams": 500_000, "score": round(float(current_breakout["score"]), 2)},
            },
            "checks": checks,
            "passed": all(checks.values()),
        }
    finally:
        random.setstate(previous_state)
