from __future__ import annotations

import re
from pathlib import Path

import background_artists
import npc_tracklist_v1
import title_bank_v2_3c as tb
import title_registry_v2_3d as registry
from system_agents import title_agent


def test_banks_stay_750_each_and_are_coherence_hardened():
    assert len(tb.SONG_TITLE_BANK) == 750
    assert len(tb.RELEASE_TITLE_BANK) == 750
    assert tb.bank_summary()["coherence_hardened"] is True
    forbidden = {
        "after room",
        "after lobby",
        "afterglow geography",
        "almost garden",
        "midnight nights",
        "summer summer",
        "static static",
    }
    assert not (forbidden & {t.casefold() for t in tb.ALL_TITLE_BANK})
    for title in tb.ALL_TITLE_BANK:
        words = [re.sub(r"s$", "", w.casefold()) for w in title.split()]
        assert len(words) < 2 or words[0] != words[1]


def test_title_family_key_collapses_common_editions():
    family = title_agent.title_family_key("Golden Hour")
    assert title_agent.title_family_key("Golden Hour (Remix)") == family
    assert title_agent.title_family_key("Golden Hour II") == family
    assert title_agent.title_family_key("Golden Hour Reprise") == family
    assert title_agent.title_family_key("Golden Hour Vol. 1") == family


def test_agent_avoids_exact_and_family_collisions():
    recent = ["Golden Hour", "Blue Lights (Remix)", "The Long Goodbye Deluxe"]
    generated = []
    for i in range(180):
        title = title_agent.generate_title(
            "album" if i % 5 == 0 else "single",
            title_kind="release" if i % 5 == 0 else "song",
            recent_titles=recent + generated,
            deterministic_seed=f"family-{i}",
        )
        generated.append(title)
    audit = registry.title_audit(recent + generated)
    assert audit["exact_duplicate_count"] == 0
    assert audit["family_duplicate_count"] == 0
    assert audit["version_marker_rate"] <= 0.08


def test_background_listener_floor_does_not_generate_virtual_track_titles():
    rows = background_artists.top_global_barrier_rows("qa-world")
    assert len(rows) == 920
    assert len({row["id"] for row in rows}) == 920
    assert len({row["name"] for row in rows}) == 920
    assert not hasattr(background_artists, "discovery_track_title")


def test_npc_tracklists_have_unique_families_and_rare_structural_suffixes():
    tracks = npc_tracklist_v1.build_tracklist(
        release_id="qa-album-2-3d",
        release_type="album",
        release_title="The Velvet Theory",
        genre="Pop",
        total_streams=1_000_000,
    )
    titles = [row["title"] for row in tracks]
    audit = registry.title_audit(titles)
    structural = [t for t in titles if t.endswith("(Interlude)") or t.endswith("(Outro)")]
    assert 8 <= len(tracks) <= 22
    assert audit["exact_duplicate_count"] == 0
    assert audit["family_duplicate_count"] == 0
    assert len(structural) <= 1
    assert not any("feat. Ghost" in t or "(Reprise)" in t or re.search(r"\sIII$", t) for t in titles)


def test_legacy_runtime_generators_are_removed_from_world_sources():
    backend = Path(__file__).resolve().parents[1]
    sources = {
        name: (backend / name).read_text(encoding="utf-8")
        for name in ["world_engine.py", "world_engine_sim.py", "streamify_world_v1.py"]
    }
    forbidden = ["npc_titles = [", "NPC_TITLE_SUFFIX", "random.choice(npc_suffix)"]
    for name, source in sources.items():
        assert not [token for token in forbidden if token in source], name


def test_registry_audit_reports_duplicates_and_modifier_pressure():
    audit = registry.title_audit([
        "Golden Hour",
        "Golden Hour (Remix)",
        "Blue Lights",
        "Blue Lights",
    ])
    assert audit["exact_duplicate_count"] == 1
    assert audit["family_duplicate_count"] == 2
    assert audit["version_marker_count"] == 1
