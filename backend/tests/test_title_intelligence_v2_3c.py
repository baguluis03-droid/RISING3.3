import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import title_bank_v2_3c as tb
import streamify_world_v1 as sw
from system_agents import title_agent

def _ascii(title: str) -> bool:
    return all(ord(ch) < 128 for ch in title)


def test_title_banks_have_expected_size_and_are_english_unique():
    assert len(tb.SONG_TITLE_BANK) == 750
    assert len(tb.RELEASE_TITLE_BANK) == 750
    assert len({t.casefold() for t in tb.SONG_TITLE_BANK}) == 750
    assert len({t.casefold() for t in tb.RELEASE_TITLE_BANK}) == 750
    assert all(_ascii(t) for t in tb.SONG_TITLE_BANK)
    assert all(_ascii(t) for t in tb.RELEASE_TITLE_BANK)
    assert all(re.search(r"[A-Za-z]", t) for t in tb.SONG_TITLE_BANK)
    assert all(re.search(r"[A-Za-z]", t) for t in tb.RELEASE_TITLE_BANK)


def test_title_agent_returns_contract_decision_and_summary():
    decision = title_agent.choose_title(
        release_type="single",
        title_kind="song",
        recent_titles=[],
        artist={"id": "qa-artist", "primary_genre": "Pop"},
        current_week=12,
        deterministic_seed="title-agent-contract",
    )
    assert decision["agent_name"] == "title_agent"
    assert decision["decision_type"] == "release_title_selection"
    assert decision["payload"]["title"]
    assert decision["payload"]["bank_version"] == tb.TITLE_BANK_VERSION
    assert decision["payload"]["universal_english_pool"] is True
    assert decision["payload"]["genre_locked"] is False
    assert title_agent.bank_summary()["song_title_count"] == 750


def test_title_agent_avoids_recent_titles_at_scale():
    recent = set(tb.SONG_TITLE_BANK[:250])
    generated = []
    for i in range(180):
        title = title_agent.generate_title(
            "single",
            title_kind="song",
            recent_titles=recent,
            deterministic_seed=f"song-scale-{i}",
        )
        assert title.casefold() not in {str(t).casefold() for t in tb.SONG_TITLE_BANK[:250]}
        generated.append(title)
        recent.add(title)
    assert len({t.casefold() for t in generated}) >= 170


def test_title_agent_deterministic_context_and_variety():
    a = title_agent.generate_title("single", deterministic_seed="same", recent_titles=[])
    b = title_agent.generate_title("single", deterministic_seed="same", recent_titles=[])
    c = title_agent.generate_title("single", deterministic_seed="other", recent_titles=[])
    assert a == b
    assert c != a


def test_streamify_legacy_generator_delegates_to_expanded_bank():
    used = set(tb.SONG_TITLE_BANK[:50])
    titles = []
    for i in range(60):
        t = sw.generate_npc_title("latin", "single", used, deterministic_seed=f"legacy-{i}")
        titles.append(t)
        used.add(t.lower())
    assert len({t.casefold() for t in titles}) >= 55
    assert all(_ascii(t) for t in titles)


def test_track_title_generator_is_song_like_and_non_genre_locked():
    first = sw.generate_track_title(deterministic_seed="track-a")
    second = sw.generate_track_title(deterministic_seed="track-b")
    assert first in tb.SONG_TITLE_BANK or first.split(" (")[0] in tb.SONG_TITLE_BANK
    assert second in tb.SONG_TITLE_BANK or second.split(" (")[0] in tb.SONG_TITLE_BANK
    assert first != second
