from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from system_agents.space_agent import (  # noqa: E402
    SPACE_AGENT_VERSION,
    evaluate_world_reaction,
    event_fingerprint,
    reaction_family_for_author,
)


def _local_artist(**overrides):
    base = {
        "id": "player-1",
        "core_reality_stage": "local",
        "core_hype_cap": 30,
        "core_reality_stage_score": 12,
        "hype": 5,
        "fans": 0,
        "current_monthly_listeners": 0,
    }
    base.update(overrides)
    return base


def test_unknown_player_release_gets_small_realistic_reaction():
    event = {
        "id": "ev-release",
        "kind": "player_release_single",
        "week": 2,
        "title": "Neon Silence",
        "related_release_id": "rel-1",
        "weekly_streams": 4,
        "source_system": "release_system",
    }
    plan = evaluate_world_reaction(
        artist_id="player-1",
        event=event,
        artist=_local_artist(),
        current_week=2,
        relevance_score=40,
        player_event=True,
        target_artist_id="player-1",
        player_fanbase_allowed=False,
    )
    assert plan["space_agent_version"] == SPACE_AGENT_VERSION
    assert plan["allowed"] is True
    assert plan["reaction_scale"] in {"local", "niche"}
    assert plan["post_count"] <= 2
    assert "fanbase" not in plan["author_pool"]
    assert plan["space_agent_decision"]["debug"]["authority"] == "core_derived"
    assert not plan["space_agent_warnings"]


def test_chart_number_one_creates_large_but_bounded_reaction():
    event = {
        "id": "ev-number-one",
        "kind": "chart_number_one",
        "week": 20,
        "title": "Electric Halo",
        "rank": 1,
        "chart_id": "hot100",
        "related_release_id": "rel-2",
        "source_system": "billbowl",
    }
    plan = evaluate_world_reaction(
        artist_id="player-1",
        event=event,
        artist=_local_artist(core_reality_stage="national", current_monthly_listeners=2_000_000),
        current_week=20,
        relevance_score=98,
        player_event=True,
        target_artist_id="player-1",
        player_fanbase_allowed=True,
    )
    assert plan["reaction_scale"] in {"global", "cultural"}
    assert 1 <= plan["post_count"] <= 4
    assert "chart_account" in plan["author_pool"]
    assert plan["source_signals"]["rank"] == 1


def test_background_artist_is_never_public_space_personality():
    event = {
        "id": "ev-background",
        "kind": "npc_release_single",
        "week": 3,
        "title": "Faded River",
        "background_artist_id": "bg-42",
        "source_system": "background_artist_pool",
    }
    plan = evaluate_world_reaction(
        artist_id="player-1",
        event=event,
        artist=_local_artist(),
        npc={"id": "bg-42", "name": "Faded Room", "background_only": True},
        current_week=3,
        relevance_score=80,
        player_event=False,
        target_artist_id="bg-42",
    )
    assert plan["allowed"] is False
    assert plan["post_count"] == 0
    assert plan["space_agent_decision"]["decision"] == "suppress_public_reaction"


def test_playlist_reach_controls_reaction_scale():
    small = evaluate_world_reaction(
        artist_id="player-1",
        event={"id": "small", "kind": "playlist_placement", "week": 4, "playlist_reach": 250_000, "source_system": "streamify"},
        artist=_local_artist(),
        current_week=4,
        relevance_score=55,
        player_event=True,
        target_artist_id="player-1",
    )
    huge = evaluate_world_reaction(
        artist_id="player-1",
        event={"id": "huge", "kind": "playlist_placement", "week": 4, "playlist_reach": 25_000_000, "source_system": "streamify"},
        artist=_local_artist(core_reality_stage="emerging"),
        current_week=4,
        relevance_score=90,
        player_event=True,
        target_artist_id="player-1",
        player_fanbase_allowed=True,
    )
    order = ["micro", "local", "niche", "emerging", "national", "global", "cultural"]
    assert order.index(huge["reaction_scale"]) > order.index(small["reaction_scale"])
    assert huge["post_count"] >= small["post_count"]


def test_fingerprint_is_stable_and_context_sensitive():
    event = {"kind": "chart_debut", "week": 8, "rank": 67, "title": "Past Lives", "chart_id": "hot100"}
    a = event_fingerprint(artist_id="player-1", event=event, target_artist_id="player-1")
    b = event_fingerprint(artist_id="player-1", event=dict(event), target_artist_id="player-1")
    c = event_fingerprint(artist_id="player-1", event={**event, "rank": 22}, target_artist_id="player-1")
    assert a == b
    assert a != c
    assert len(a) == 24


def test_reaction_families_match_account_and_event_context():
    assert reaction_family_for_author("chart_account", "player_release_single") == "chart_watch"
    assert reaction_family_for_author("fan", "playlist_placement") == "playlist_impact"
    assert reaction_family_for_author("critic", "player_release_album") == "critical_reaction"
