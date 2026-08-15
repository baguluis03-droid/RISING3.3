"""Minimal smoke tests for Streamify & World Realism V1.

Per Prompt 2 PART 13: keep the suite tiny. The user will manually test
gameplay; these tests just protect the V1 invariants.

Run from /app/backend with: `pytest -q tests/test_streamify_world_v1.py`
"""
from __future__ import annotations

import random

import pytest

import streamify_world_v1 as sw


# ---------------------------------------------------------------------------
# 1) MONTHLY LISTENER REALISM
# ---------------------------------------------------------------------------
def _seed_npc(tier="superstar", monthly=90_000_000, hype=70, replay=1.0):
    return {
        "career_tier": tier,
        "monthly_listeners": monthly,
        "loyal_monthly_listeners": int(monthly * 0.75),
        "temporary_release_audience": int(monthly * 0.20),
        "listener_momentum": 30.0,
        "hype": hype,
        "followers": 60_000_000,
        "fanbase": 60_000_000,
        "replay_value": replay,
    }


def test_listener_decay_without_release():
    """Listeners drift toward loyal base over weeks of no release."""
    npc = _seed_npc(monthly=180_000_000)
    visible = []
    for _ in range(10):
        out = sw.apply_listener_realism(
            npc, weekly_streams=300_000, has_release_this_week=False,
            quality_hint={"avg_quality": 70}, hype=npc["hype"],
            followers=npc["followers"],
        )
        visible.append(out["current_monthly_listeners"])
        # carry state forward
        npc.update({
            "loyal_monthly_listeners": out["loyal_monthly_listeners"],
            "temporary_release_audience": out["temporary_release_audience"],
            "listener_momentum": out["listener_momentum"],
            "monthly_listeners": out["current_monthly_listeners"],
        })
    assert visible[0] >= visible[-1], "should drift downward without releases"
    assert visible[-1] >= npc["loyal_monthly_listeners"] - 5, "should not crash below loyal"
    assert all(v >= 0 for v in visible)


def test_listener_boost_on_hit_release():
    """A hit release pushes current well above loyal and converts to loyal."""
    npc = _seed_npc(tier="big", monthly=10_000_000, hype=80)
    loyal_before = npc["loyal_monthly_listeners"]
    out = sw.apply_listener_realism(
        npc, weekly_streams=4_500_000, has_release_this_week=True,
        quality_hint={"avg_quality": 92}, hype=80, followers=8_000_000,
    )
    assert out["current_monthly_listeners"] > loyal_before, "hit should lift visible"
    # Loyal converts upward
    assert out["loyal_monthly_listeners"] >= loyal_before


def test_no_hard_150m_cap_across_population():
    """Apply many weeks to a population — no two artists land at identical
    rounded monthly_listeners and nobody is stuck at 150M cap.
    """
    pop = [_seed_npc(monthly=random.randint(80_000_000, 200_000_000),
                     hype=random.randint(45, 90))
           for _ in range(30)]
    # one mega artist that used to clip the cap
    pop[0]["monthly_listeners"] = 220_000_000
    pop[0]["loyal_monthly_listeners"] = 170_000_000

    visibles = {}
    for i, n in enumerate(pop):
        for _ in range(6):
            out = sw.apply_listener_realism(
                n, weekly_streams=random.randint(20_000, 800_000),
                has_release_this_week=(random.random() < 0.2),
                quality_hint={"avg_quality": random.randint(55, 90)},
                hype=n["hype"], followers=n["followers"],
            )
            n.update({
                "loyal_monthly_listeners": out["loyal_monthly_listeners"],
                "temporary_release_audience": out["temporary_release_audience"],
                "listener_momentum": out["listener_momentum"],
                "monthly_listeners": out["current_monthly_listeners"],
            })
        visibles[f"npc-{i}"] = n["monthly_listeners"]

    # no negatives / NaN
    assert all(v >= 0 for v in visibles.values())
    # nobody stuck at exactly 150_000_000
    assert sum(1 for v in visibles.values() if v == 150_000_000) == 0
    # Jitter helper deduplicates ties
    jittered = sw.jitter_listeners_unique(visibles)
    assert len(set(jittered.values())) >= len(set(visibles.values()))


def test_top100_smoothing_inertia():
    """Superstars move slower than emerging artists week-over-week."""
    new_super = sw.apply_top100_smoothing(100_000_000, 130_000_000, "superstar")
    new_emerg = sw.apply_top100_smoothing(100_000_000, 130_000_000, "emerging")
    # both moved up, but superstar moved less
    assert new_super > 100_000_000
    assert new_emerg > new_super, "emerging should react faster than superstar"


# ---------------------------------------------------------------------------
# 2) STREAMING REVENUE V1
# ---------------------------------------------------------------------------
def test_streaming_revenue_per_market():
    """Per-market rates apply; net is positive and reasonable."""
    streams = {"USA": 1_000_000, "Brazil": 1_000_000, "Africa": 500_000}
    net, gross = sw.compute_streaming_revenue(streams)
    # net > 0 and < gross
    assert net > 0
    total_gross = sum(gross.values())
    assert net < total_gross
    # USA pays more per stream than Brazil
    assert gross["USA"] > gross["Brazil"]


def test_revenue_safe_on_empty():
    net, gross = sw.compute_streaming_revenue({})
    assert net == 0.0
    assert gross == {}


# ---------------------------------------------------------------------------
# 3) PLAYLIST PITCHING V1
# ---------------------------------------------------------------------------
def test_pitch_accept_reject_scenarios():
    """A weak release on a top playlist gets low chance; a hit release on
    a niche playlist gets high chance.
    """
    weak = {"avg_quality": 45, "genre": "Pop", "weekly_streams": 800}
    strong = {"avg_quality": 92, "genre": "Hip-Hop", "weekly_streams": 250_000,
              "listener_momentum": 70}
    new_player = {"hype": 30, "fame": 5, "primary_genre": "Pop",
                  "loyal_monthly_listeners": 2_000}
    star = {"hype": 85, "fame": 78, "primary_genre": "Hip-Hop",
            "loyal_monthly_listeners": 35_000_000,
            "listener_momentum": 70}
    top_playlist = sw.find_playlist("ed-todays-top")
    niche = sw.find_playlist("ed-fresh-finds")
    rap_caviar = sw.find_playlist("ed-rap-caviar")

    weak_top = sw.compute_pitch_acceptance(release=weak, artist=new_player,
                                            playlist=top_playlist,
                                            npc_competition_score=0.6)
    strong_niche = sw.compute_pitch_acceptance(release=strong, artist=star,
                                                playlist=niche,
                                                npc_competition_score=0.1)
    strong_rap = sw.compute_pitch_acceptance(release=strong, artist=star,
                                              playlist=rap_caviar,
                                              npc_competition_score=0.3)
    assert weak_top["chance"] < 0.30, f"weak on Today's Top got {weak_top['chance']}"
    assert strong_niche["chance"] > weak_top["chance"]
    assert strong_rap["chance"] >= strong_niche["chance"] * 0.5
    assert "difficulty" in weak_top


def test_pitch_difficulty_labels():
    assert sw.pitch_difficulty_label(0.05) == "Lendária"
    assert sw.pitch_difficulty_label(0.20) == "Difícil"
    assert sw.pitch_difficulty_label(0.75) == "Acessível"


def test_pitch_chance_clamped():
    # Even a terrible release on a niche playlist gets at least 6% (niche floor).
    weak = {"avg_quality": 30, "genre": "Country"}
    nobody = {"hype": 5, "fame": 0, "primary_genre": "Country"}
    niche = sw.find_playlist("ed-fresh-finds")
    s = sw.compute_pitch_acceptance(release=weak, artist=nobody,
                                     playlist=niche, npc_competition_score=0.0)
    assert 0.05 <= s["chance"] <= 0.92


# ---------------------------------------------------------------------------
# 4) TITLE BANK V1
# ---------------------------------------------------------------------------
def test_title_generator_avoids_duplicates_in_small_sample():
    used: set = set()
    titles = []
    for _ in range(25):
        t = sw.generate_npc_title("pop", "single", used)
        titles.append(t)
        used.add(t.lower())
    # At least 80% unique in a 25-sample (sane bound).
    unique = len(set(t.lower() for t in titles))
    assert unique >= 20, f"only {unique}/25 unique titles: {titles}"


def test_title_generator_genre_variants_exist():
    random.seed(7)
    hip = {sw.generate_npc_title("hip-hop", "album", set()) for _ in range(15)}
    latin = {sw.generate_npc_title("latin", "single", set()) for _ in range(15)}
    # Genre-flavored titles should differ across genres at least somewhat.
    overlap = hip & latin
    assert len(overlap) < min(len(hip), len(latin))


# ---------------------------------------------------------------------------
# 5) COVER ART TEMPLATE V1
# ---------------------------------------------------------------------------
def test_cover_template_stable_for_same_id():
    a = sw.build_template_cover("rel-abc", title="Test", artist_name="A", genre="Pop")
    b = sw.build_template_cover("rel-abc", title="Test", artist_name="A", genre="Pop")
    assert a == b, "template must be deterministic for the same id"


def test_cover_template_varies_across_genres():
    pops = {sw.build_template_cover(f"id-{i}", genre="Pop")["primary"]
            for i in range(10)}
    raps = {sw.build_template_cover(f"id-{i}", genre="Hip-Hop")["primary"]
            for i in range(10)}
    # Pop & Hip-Hop palettes differ -> primary colors should not be identical sets
    assert pops != raps


def test_cover_template_required_fields():
    t = sw.build_template_cover("xyz", title="Hello", artist_name="A",
                                  genre="K-pop", release_type="album")
    for key in ("template", "style", "primary", "secondary", "angle",
                "pattern", "genre_key", "release_type"):
        assert key in t


# ---------------------------------------------------------------------------
# 6) EDITORIAL PLAYLIST CATALOG
# ---------------------------------------------------------------------------
def test_playlist_catalog_size_and_fields():
    pls = sw.EDITORIAL_PLAYLISTS_V1
    assert 22 <= len(pls) <= 45, f"catalog should be 22-45, got {len(pls)}"
    # No duplicate ids
    ids = [p["id"] for p in pls]
    assert len(ids) == len(set(ids))
    # Each playlist exposes the V1 fields
    for p in pls:
        for k in ("id", "name", "reach", "color", "genres", "selectivity",
                  "influence", "difficulty"):
            assert k in p, f"missing {k} in {p['id']}"


if __name__ == "__main__":  # manual: python -m tests.test_streamify_world_v1
    pytest.main([__file__, "-q"])
