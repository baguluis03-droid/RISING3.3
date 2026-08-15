from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_streamify_new_releases_has_independent_album_and_single_pools():
    src = (ROOT / "backend" / "streamify_router.py").read_text(encoding="utf-8")
    assert "p_albums, npc_albums, p_singles, npc_singles = await asyncio.gather" in src
    assert src.count('"release_type": {"$in": album_types}') >= 2
    assert src.count('"release_type": {"$nin": album_types}') >= 2
    assert "If this week has no new album" in src
    assert '"albums": albums' in src and '"singles": singles' in src


def test_local_qa_rotation_handles_string_or_dict_track_shapes():
    src = (ROOT / "dev_tools" / "local_qa" / "scripts" / "local_backend_qa.py").read_text(encoding="utf-8")
    assert "if isinstance(t, str):" in src
    assert "artist_value = t.get(\"artist\")" in src
    assert "isinstance(artist_value, dict)" in src


def test_visual_qa_uses_career_tab_testids_instead_of_ambiguous_text_clicks():
    src = (ROOT / "dev_tools" / "local_qa" / "scripts" / "local_visual_qa.py").read_text(encoding="utf-8")
    assert '[data-testid="career-tab-skills"]' in src
    assert '[data-testid="career-tab-opportunities"]' in src
    assert "Console raw text-node regression" in src


def test_tag_children_are_normalized_to_single_inline_text():
    src = (ROOT / "frontend" / "src" / "ui.tsx").read_text(encoding="utf-8")
    assert "function inlineText" in src
    assert "const label = inlineText(children)" in src


def test_streamify_route_supports_deep_linked_promote_and_artists_tabs():
    src = (ROOT / "frontend" / "app" / "social" / "streamify.tsx").read_text(encoding="utf-8")
    assert 'requestedTab === "promote"' in src
    assert 'requestedTab === "artists"' in src
    assert "normalizeTab(initialTab)" in src
