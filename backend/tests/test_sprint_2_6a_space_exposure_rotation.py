from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import space_module
import streamify_router
from system_agents import space_agent


def _tracks() -> list[dict]:
    return [
        {
            "release_id": f"rel_{idx}",
            "title": f"Rising Track {idx}",
            "artist": f"Artist {idx}",
            "_score": 1000.0 - idx * 35.0,
            "playlist_age_weeks": 2 + (idx % 3),
        }
        for idx in range(10)
    ]


def test_npc_billbowl_world_highlight_is_not_player_facing() -> None:
    event = {
        "kind": "chart_number_one",
        "npc_id": "npc_008",
        "target_artist_id": "npc_008",
        "source_system": "billbowl_agent_v2",
    }
    assert not space_module._event_is_player_facing(
        "chart_number_one", event=event, artist_id="player_1"
    )


def test_real_player_chart_highlight_remains_player_facing() -> None:
    event = {
        "kind": "chart_new_peak",
        "target_artist_id": "player_1",
        "source_system": "billbowl",
    }
    assert space_module._event_is_player_facing(
        "chart_new_peak", event=event, artist_id="player_1"
    )


def test_feat_with_npc_remains_player_facing() -> None:
    event = {"kind": "feat_recorded", "npc_id": "npc_010"}
    assert space_module._event_is_player_facing(
        "feat_recorded", event=event, artist_id="player_1"
    )


def test_local_player_has_bounded_reaction_budget() -> None:
    assert space_agent.player_reaction_budget("local") == 10
    assert space_agent.player_event_selection_cap("local") == 2
    assert space_agent.player_reaction_budget("superstar") > space_agent.player_reaction_budget("local")


def test_on_the_rise_headline_round_robin_changes_across_checkpoints() -> None:
    playlist = {"id": "ed-on-the-rise", "name": "On The Rise"}
    heads = []
    for week in (1, 4, 8, 14):
        ranked = streamify_router._apply_headline_rotation_hardening(
            deepcopy(_tracks()), playlist, current_week=week
        )
        heads.append(ranked[0]["release_id"])
    assert len(set(heads)) >= 3, heads


def test_on_the_rise_headline_is_stable_within_same_week() -> None:
    playlist = {"id": "ed-on-the-rise", "name": "On The Rise"}
    first = streamify_router._apply_headline_rotation_hardening(
        deepcopy(_tracks()), playlist, current_week=8
    )[0]["release_id"]
    second = streamify_router._apply_headline_rotation_hardening(
        deepcopy(_tracks()), playlist, current_week=8
    )[0]["release_id"]
    assert first == second


def test_space_reaction_memory_tracks_rendered_body_hash() -> None:
    source = Path(space_module.__file__).read_text(encoding="utf-8")
    assert '"body_hash": body_hash' in source
    assert "Exact copy is worse than silence" in source
    assert "misattributed_player_posts" in source


class _NoDb:
    pass


import pytest


@pytest.mark.asyncio
async def test_npc_billbowl_highlight_keeps_world_relevance() -> None:
    score = await space_module._event_relevance_score(
        _NoDb(),
        artist_id="player_1",
        event={
            "kind": "chart_number_one",
            "npc_id": "npc_008",
            "target_artist_id": "npc_008",
            "rank": 1,
            "source_system": "billbowl_agent_v2",
        },
        npc_cache={},
    )
    assert score >= 90


def test_related_npc_target_context_stays_npc_facing() -> None:
    import space_social_logic

    ctx = space_social_logic.target_context(
        event={
            "kind": "chart_climb",
            "related_npc_id": "npc_010",
            "artist_name": "SZA",
            "title": "Chart Song",
        },
        player_name="Player",
        npc_name="SZA",
        player_event=False,
    )
    assert ctx["target_is_player"] is False
    assert ctx["target_name"] == "SZA"


def test_local_qa_hard_fails_on_the_rise_freeze_and_target_leaks() -> None:
    qa = Path("dev_tools/local_qa/scripts/local_backend_qa.py").read_text(encoding="utf-8")
    assert 'add_check(checks, "On The Rise rotation", "fail"' in qa
    assert 'add_check(checks, "Space Agent — target attribution", "fail"' in qa
    assert '"Space Agent — rolling exact diversity"' in qa
    assert '"fail"' in qa


def test_version_keeps_2_6a_features_in_2_7_build() -> None:
    version = Path("backend/app_version.py").read_text(encoding="utf-8")
    frontend = Path("frontend/src/version.ts").read_text(encoding="utf-8")
    assert 'APP_VERSION = "3.0C2"' in version
    assert 'APP_VERSION = "3.0C2"' in frontend
