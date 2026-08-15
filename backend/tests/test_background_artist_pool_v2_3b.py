from pathlib import Path

import background_artists

ROOT = Path(__file__).resolve().parents[2]


def test_background_pool_is_deterministic_and_lightweight():
    a = background_artists.generate_background_artists("artist-save-a", count=25)
    b = background_artists.generate_background_artists("artist-save-a", count=25)
    c = background_artists.generate_background_artists("artist-save-b", count=25)
    assert a == b
    assert a != c
    assert len(a) == 25
    assert all(x["is_background_artist"] is True for x in a)
    assert all(x["public_profile_available"] is False for x in a)
    assert all(x["career_mode"] == "static_listener_floor" for x in a)
    assert all("monthly_listeners" in x and x["monthly_listeners"] >= 0 for x in a)


def test_background_pool_is_listener_floor_not_virtual_release_catalog():
    rows = background_artists.top_global_barrier_rows("artist-save-a")
    assert len(rows) == 920
    assert all(row["is_background_artist"] for row in rows)
    assert not hasattr(background_artists, "playlist_background_candidates")


def test_top_global_barriers_are_not_billbowl_entities():
    summary = background_artists.background_pool_summary("artist-save-a")
    assert summary["artist_count"] >= 900
    assert summary["public_profile_available"] is False
    assert summary["career_mode"] == "static_listener_floor"
    assert summary["playlist_usage"] == "not_used_without_canonical_catalog_releases"
    assert summary["billbowl_usage"] == "not_used_for_official_charts"


def test_streamify_router_wires_background_artists_only_to_streamify_surfaces():
    text = (ROOT / "backend" / "streamify_router.py").read_text(encoding="utf-8")
    assert "import background_artists" in text
    assert "background_artist_pool" in text
    assert "background_artists_not_used_for_official_charts" in text
    assert "background_artist_pool" in text
    assert "playlist_background_candidates" not in text
    assert "@router.get(\"/world/top-artists/{artist_id}\")" in text


def test_reality_pacing_qa_is_enabled_in_full_backend_qa():
    text = (ROOT / "dev_tools" / "local_qa" / "scripts" / "local_backend_qa.py").read_text(encoding="utf-8")
    assert "run_reality_pacing_qa" in text
    assert "Reality/Pacing — Streamify background barriers" in text
    assert "Reality / Pacing QA V1" in text
    bat = (ROOT / "QA_PRINCIPAL.bat").read_text(encoding="utf-8")
    assert "--rotation --stress" in bat
    assert "local_backend_qa.py" in bat
