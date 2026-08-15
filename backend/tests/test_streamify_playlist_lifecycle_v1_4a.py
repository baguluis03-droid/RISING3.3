import streamify_playlist_lifecycle as life
import streamify_world_v1 as sw


def test_new_music_friday_rotates_fast():
    pl = {"id": "ed-new-music-friday", "reach": 11_500_000, "genres": ["Pop"], "selectivity": 0.65}
    fresh = life.playlist_score(
        playlist=pl,
        weekly_streams=100_000,
        total_streams=200_000,
        release_week=10,
        current_week=11,
        fit_multiplier=1.0,
        tier_multiplier=1.0,
    )
    old = life.playlist_score(
        playlist=pl,
        weekly_streams=100_000,
        total_streams=4_000_000,
        release_week=1,
        current_week=11,
        fit_multiplier=1.0,
        tier_multiplier=1.0,
    )
    assert fresh["score"] > old["score"]
    assert old["stage"] == "cooling"


def test_todays_top_hits_allows_stronger_staying_power_than_nmf():
    nmf = {"id": "ed-new-music-friday", "reach": 11_500_000, "genres": ["Pop"], "selectivity": 0.65}
    tth = {"id": "ed-todays-top", "reach": 30_000_000, "genres": ["Pop"], "selectivity": 0.85}
    args = dict(
        weekly_streams=250_000,
        total_streams=8_000_000,
        release_week=1,
        current_week=10,
        fit_multiplier=1.0,
        tier_multiplier=1.0,
    )
    assert life.playlist_score(playlist=tth, **args)["score"] > life.playlist_score(playlist=nmf, **args)["score"]


def test_accepted_pitch_adds_temporary_playlist_window():
    pitch = {
        "id": "pitch-1",
        "status": "accepted",
        "playlist_id": "ed-pop-hits",
        "release_id": "rel-1",
        "result_week": 20,
        "multiplier_gain": 0.20,
    }
    active = life.build_accepted_pitch_map([pitch], current_week=22)
    mult, doc = life.pitch_multiplier("ed-pop-hits", "rel-1", active)
    assert doc and doc["id"] == "pitch-1"
    assert mult > 1.0
    inactive = life.build_accepted_pitch_map([pitch], current_week=40)
    mult2, doc2 = life.pitch_multiplier("ed-pop-hits", "rel-1", inactive)
    assert doc2 is None
    assert mult2 == 1.0


def test_pitch_acceptance_penalizes_old_new_music_friday_submissions():
    pl = {"id": "ed-new-music-friday", "reach": 11_500_000, "genres": ["Pop"], "selectivity": 0.65}
    artist = {"hype": 70, "fame": 45, "monthly_listeners": 2_000_000, "primary_genre": "Pop"}
    fresh = {"quality": 80, "weekly_streams": 75_000, "release_week": 10, "genre": "Pop"}
    old = {"quality": 80, "weekly_streams": 75_000, "release_week": 1, "genre": "Pop"}
    fresh_score = sw.compute_pitch_acceptance(release=fresh, artist=artist, playlist=pl, current_week=11, npc_competition_score=0.4)
    old_score = sw.compute_pitch_acceptance(release=old, artist=artist, playlist=pl, current_week=11, npc_competition_score=0.4)
    assert fresh_score["chance"] > old_score["chance"]
    assert any("New Music Friday" in r for r in old_score["reasons"])


def test_discovery_playlist_penalizes_superstars_and_supports_player():
    assert life.tier_playlist_multiplier("ed-fresh-finds", "superstar") < 1.0
    assert life.tier_playlist_multiplier("ed-fresh-finds", "mid", is_player=True) > 1.0
