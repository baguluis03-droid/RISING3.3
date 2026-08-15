from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import npc_world_consistency  # noqa: E402
import roster_loader  # noqa: E402


def test_bbb_tiers_no_longer_collapse_to_generic_mid():
    assert roster_loader.career_tier_for("BBB+++") == "established"
    assert roster_loader.career_tier_for("BBB++") == "big"
    assert roster_loader.career_tier_for("BBB+") == "big"
    assert roster_loader.tier_weight_for("BBB+++") > roster_loader.tier_weight_for("BBB++")
    assert roster_loader.tier_weight_for("BBB++") == roster_loader.tier_weight_for("BBB+")


def test_composite_genres_expand_for_playlist_fit():
    assert {"hip-hop", "rap"}.issubset(npc_world_consistency.expand_genre_tokens("Hip-Hop/Rap"))
    assert {"latin", "reggaeton"}.issubset(npc_world_consistency.expand_genre_tokens("Latin Urban"))
    assert {"electronic", "dance"}.issubset(npc_world_consistency.expand_genre_tokens("Electronic/Dance"))
    assert {"brasil", "brazil", "funk"}.issubset(npc_world_consistency.expand_genre_tokens("Funk Brasileiro"))
    assert {"k-pop", "j-pop"}.issubset(npc_world_consistency.expand_genre_tokens("J-Pop/K-Pop"))


def test_roster_profiles_keep_real_artist_identity_but_add_derived_fields():
    rihanna = next(a for a in roster_loader.get_artists() if a["display_name"] == "Rihanna")
    derived = npc_world_consistency.real_artist_profile_fields(rihanna)

    assert rihanna["display_name"] == "Rihanna"
    assert derived["career_tier"] in {"legend", "superstar"}
    assert derived["tier_weight"] >= 80
    assert "pop" in derived["normalized_genres"] or "r&b" in derived["normalized_genres"]


def test_full_roster_has_no_mid_fallback_for_bbb_tiers():
    bbb_artists = [a for a in roster_loader.get_artists() if str(a.get("tier", "")).startswith("BBB")]
    assert bbb_artists, "expected BBB roster artists in dev roster"
    mapped = {a["tier"]: roster_loader.career_tier_for(a["tier"]) for a in bbb_artists}
    assert mapped["BBB+++"] == "established"
    assert mapped["BBB++"] == "big"
    assert mapped["BBB+"] == "big"
