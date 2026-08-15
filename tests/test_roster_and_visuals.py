"""Tests for NPC Master Roster runtime integration + Visual/Cover system."""
import sys
from pathlib import Path

# Ensure the backend module path is importable.
BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

import roster_loader  # noqa: E402
import cover_rules  # noqa: E402
import world_engine  # noqa: E402


# ---------------------------------------------------------------------------
# PART 1 — Roster loader
# ---------------------------------------------------------------------------
def test_roster_loads_with_230_artists():
    d = roster_loader.load_roster(force=True)
    assert isinstance(d, dict)
    assert len(d["artists"]) == 230
    assert d["total_artists"] == 230


def test_roster_source_of_truth_flag_true():
    d = roster_loader.load_roster()
    assert d["source_of_truth"] is True


def test_random_artist_generation_disabled():
    d = roster_loader.load_roster()
    assert d["random_artist_generation_allowed"] is False
    assert roster_loader.random_artist_generation_allowed() is False


def test_unique_ids_and_slugs():
    artists = roster_loader.get_artists()
    ids = [a["id"] for a in artists]
    slugs = [a["slug"] for a in artists]
    assert len(set(ids)) == 230, "non-unique artist ids"
    assert len(set(slugs)) == 230, "non-unique artist slugs"


def test_required_artist_fields_present():
    for a in roster_loader.get_artists():
        for f in roster_loader.REQUIRED_ARTIST_FIELDS:
            assert a.get(f) not in (None, ""), f"{a.get('slug')} missing {f}"


# ---------------------------------------------------------------------------
# PART 1b — World engine NPC build
# ---------------------------------------------------------------------------
def test_world_engine_builds_from_roster_no_random():
    npcs = world_engine.build_world_npcs("save_x", "Some Anonymous Player")
    assert len(npcs) == 230
    # Every NPC must come from the roster (slug present)
    for n in npcs:
        assert n["slug"], "NPC missing slug — random generation leaked in"


def test_player_identity_override_skips_npc():
    # Using a known real-artist name from the roster (taylor_swift)
    npcs = world_engine.build_world_npcs("save_y", "Taylor Swift")
    slugs = [n["slug"] for n in npcs]
    assert "taylor_swift" not in slugs
    assert len(npcs) == 229


def test_player_identity_override_accent_insensitive():
    npcs = world_engine.build_world_npcs("save_z", "Rosalia")  # roster has "Rosalía"
    slugs = [n["slug"] for n in npcs]
    assert "rosalia" not in slugs and "rosalía" not in slugs
    assert len(npcs) == 229


def test_player_start_state_starts_at_zero():
    """Game state seeded by server.init_game starts the player with 0 fans/streams.
    NPCs receive market_reach_initial — the player does not."""
    # We don't run the FastAPI app here; we simply assert that the roster's
    # player_start_rule is explicit and matches the spec.
    d = roster_loader.load_roster()
    rule = d.get("player_start_rule", {})
    assert "regional_popularity" in rule
    assert "0" in rule["regional_popularity"] or "zero" in rule["regional_popularity"].lower()


def test_npcs_use_market_reach_initial():
    npcs = world_engine.build_world_npcs("save_mri", "")
    for n in npcs:
        assert isinstance(n.get("market_reach_initial"), dict)
        assert len(n["market_reach_initial"]) >= 5  # multi-market


# ---------------------------------------------------------------------------
# PART 2 — Visual fields exposed
# ---------------------------------------------------------------------------
def test_npc_has_image_fields():
    npcs = world_engine.build_world_npcs("save_img", "")
    for n in npcs:
        # Visual integration contract — required for Streamify/profile rendering.
        assert "avatar_external_url" in n
        assert "banner_external_url" in n
        assert "bio_image_external_url" in n
        assert "avatar_asset" in n
        assert "banner_asset" in n
        assert "default_cover_asset" in n
        assert "main_genre" in n
        assert "tier" in n
        assert "home_market" in n
        # At least one usable avatar source
        assert n["avatar_external_url"] or n["avatar_asset"]


# ---------------------------------------------------------------------------
# PART 3 — Cover resolver
# ---------------------------------------------------------------------------
def test_cover_standalone_single_uses_single_cover():
    res = cover_rules.resolve_cover_art(
        release={"release_type": "single", "cover_b64": "USER_B64"},
        artist={"default_cover_asset": "assets/covers/defaults/pop_cover.png"},
        context="single_card",
    )
    assert res["cover_b64"] == "USER_B64"
    assert res["source"] == "release"


def test_cover_album_uses_album_cover():
    res = cover_rules.resolve_cover_art(
        release={"release_type": "album", "cover_asset": "assets/covers/album1.png"},
        artist={"default_cover_asset": "assets/covers/defaults/pop_cover.png"},
        context="album_card",
    )
    assert res["cover_asset"] == "assets/covers/album1.png"
    assert res["source"] == "release"


def test_cover_ep_uses_ep_cover():
    res = cover_rules.resolve_cover_art(
        release={"release_type": "ep", "cover_asset": "assets/covers/ep1.png"},
        context="ep_card",
    )
    assert res["cover_asset"] == "assets/covers/ep1.png"
    assert res["release_type"] == "ep"


def test_cover_album_track_inherits_parent():
    res = cover_rules.resolve_cover_art(
        track={"is_single": False, "single_cover_asset": None},
        release={"release_type": "album", "cover_asset": "assets/covers/album1.png"},
        context="album_track_row",
    )
    assert res["cover_asset"] == "assets/covers/album1.png"
    assert res["source"] == "release"


def test_cover_album_track_promoted_as_single_uses_single_cover():
    res = cover_rules.resolve_cover_art(
        track={"is_single": True, "single_cover_asset": "assets/covers/track_single.png"},
        release={"release_type": "album", "cover_asset": "assets/covers/album1.png"},
        context="single_card",
    )
    assert res["cover_asset"] == "assets/covers/track_single.png"
    assert res["source"] == "track_single"


def test_cover_missing_falls_back_to_artist_default():
    res = cover_rules.resolve_cover_art(
        release={"release_type": "single"},
        artist={"default_cover_asset": "assets/covers/defaults/pop_cover.png"},
        context="single_card",
    )
    assert res["cover_asset"] == "assets/covers/defaults/pop_cover.png"
    assert res["source"] == "artist_default"


def test_cover_missing_artist_falls_back_to_genre_default():
    res = cover_rules.resolve_cover_art(
        release={"release_type": "single", "genre": "Pop"},
        context="single_card",
    )
    assert res["cover_asset"].endswith("pop_cover.png")
    assert res["source"] == "genre_default"


# ---------------------------------------------------------------------------
# PART 4 — No phantom messages from db.messages
# ---------------------------------------------------------------------------
def test_world_notifications_messages_comes_from_career_messages():
    """Smoke check: ensure the source code wires the badge to career_messages."""
    src = (BACKEND_DIR / "world_router.py").read_text(encoding="utf-8")
    # The /world/notifications route must count career_messages.
    notif_block_start = src.index("@router.get(\"/world/notifications/{artist_id}\")")
    notif_block = src[notif_block_start:notif_block_start + 1500]
    assert "db.career_messages.count_documents" in notif_block
    assert "db.messages.count_documents" not in notif_block, \
        "phantom badge still wired to legacy db.messages"


def test_no_legacy_db_messages_writes_remain():
    """Ensure init_game/generate_random_message no longer write to db.messages.
    (Reads from db.messages are still allowed for the GET /messages endpoint,
    which is a read-only legacy surface; writes are what cause phantom badges.)"""
    src = (BACKEND_DIR / "server.py").read_text(encoding="utf-8")
    assert "db.messages.insert_one" not in src, "legacy db.messages.insert_one still present"
