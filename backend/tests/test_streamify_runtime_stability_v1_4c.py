import streamify_playlist_lifecycle as life
import streamify_router as sr


def test_release_week_zero_is_not_treated_as_current_week():
    assert sr._release_week_value({"release_week": 0}, 14) == 0
    age = life.release_age_weeks(sr._release_week_value({"release_week": 0}, 14), 14)
    assert age == 14


def test_new_music_friday_old_seed_release_cools_fast():
    pl = {"id": "ed-new-music-friday"}
    policy = life.playlist_policy(pl)
    assert policy["total_weight"] <= 0.001
    assert life.recency_multiplier(14, policy, weekly_streams=1_000_000) < 0.3


def test_rap_caviar_blocks_pop_only_superstar():
    pl = {"id": "ed-rap-caviar", "genres": ["Hip-Hop", "Rap", "Trap"]}
    npc = {"tier": "AAA+++", "genre": "Pop/R&B", "market_reach_initial": {"USA": 1}}
    genres = sr._genre_tokens("Pop/R&B")
    assert not sr._playlist_candidate_allowed(pl, genres, npc, is_player=False)
    assert sr._playlist_candidate_allowed(pl, sr._genre_tokens("Hip-Hop/Rap"), {"tier": "BBB++"}, is_player=False)


def test_discovery_never_blocks_by_artist_status():
    pl = {"id": "ed-fresh-finds", "genres": ["Alternative", "Indie", "Pop"]}
    assert sr._playlist_candidate_allowed(pl, sr._genre_tokens("Pop"), {"tier": "AAA++"}, is_player=False)
    assert sr._playlist_candidate_allowed(pl, sr._genre_tokens("Pop"), None, is_player=True)


def test_latin_and_brazilian_identity_filters():
    viva = {"id": "ed-viva-latino", "genres": ["Latin", "Reggaeton"]}
    rap = {"id": "ed-rap-caviar", "genres": ["Hip-Hop", "Rap", "Trap"]}
    brazil = {"id": "ed-top-brasil", "genres": ["Funk", "Pop", "Hip-Hop"]}
    assert sr._playlist_candidate_allowed(viva, sr._genre_tokens("Latin Urban"), {"tier": "BBB++"}, is_player=False)
    assert not sr._playlist_candidate_allowed(viva, sr._genre_tokens("Country"), {"tier": "BBB++"}, is_player=False)
    assert sr._playlist_candidate_allowed(brazil, sr._genre_tokens("Funk Brasileiro"), {"tier": "BBB++", "market_reach_initial": {"Brazil": 0.9}}, is_player=False)
    assert not sr._playlist_candidate_allowed(rap, sr._genre_tokens("Latin Pop"), {"tier": "BBB++"}, is_player=False)
