from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_streamify_uses_central_cover_resolver_for_release_surfaces():
    src = read("backend/streamify_router.py")
    assert "import cover_resolver" in src
    assert "def _cover_payload_from_release" in src
    assert "cover_resolver.resolve_cover_payload" in src
    assert "cover_rule" in read("backend/cover_resolver.py")


def test_billbowl_uses_track_aware_cover_payload_for_hot100_rows():
    src = read("backend/billbowl_v1.py")
    assert "import cover_resolver" in src
    assert "**_cover_payload(release, track" in src
    assert "parent_project_cover" in read("backend/cover_resolver.py")


def test_space_music_cards_use_cover_resolver_and_not_fake_cover_rules():
    src = read("backend/space_module.py")
    assert "import cover_resolver" in src
    assert "cover_resolver.resolve_cover_payload" in src
    assert "Sprint 0.9A rule: no fake Space music cards" in src
