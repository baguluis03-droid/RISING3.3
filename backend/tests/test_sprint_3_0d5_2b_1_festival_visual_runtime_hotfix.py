from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DETAIL = ROOT / "frontend" / "app" / "festival-detail.tsx"
EVENTS = ROOT / "frontend" / "app" / "events.tsx"


def test_rewards_tab_destructures_the_asset_it_renders():
    source = DETAIL.read_text(encoding="utf-8")
    assert "function RewardsTab({ event, horizontal, rewardPreview, playerBooking, rewardAsset }: any)" in source
    assert "brandId," not in source[source.index("function RewardsTab("):source.index("function RewardsTab(") + 160]
    assert "rewardAsset={rewardsAsset}" in source
    assert "{rewardAsset ? (" in source


def test_local_static_media_uses_explicit_container_dimensions():
    detail = DETAIL.read_text(encoding="utf-8")
    events = EVENTS.read_text(encoding="utf-8")
    assert 'localMediaFill: { position: "absolute", top: 0, left: 0, width: "100%", height: "100%" }' in detail
    assert 'highlightSourceDedicated: { position: "absolute", top: 0, left: 0, width: "100%", height: "100%" }' in detail
    assert 'compactMedia: { width: "100%", height: "100%" }' in events
    assert 'style={s.compactMedia}' in events


def test_history_does_not_render_literal_backslash_n_labels_or_repeat_one_asset_for_every_moment():
    source = DETAIL.read_text(encoding="utf-8")
    assert 'label={"EDIÇÕES\\nNO SAVE"}' in source
    assert 'label={"PÚBLICO\\nTOTAL"}' in source
    assert 'label={"ARTISTAS\\nTOTAIS"}' in source
    assert 'label={"PAÍSES\\nALCANÇADOS"}' in source
    assert "momentAssets={historyMomentAssets}" in source
    assert "const momentAsset = Array.isArray(momentAssets)" in source


def test_unknown_relationship_is_not_exposed_as_user_facing_copy():
    source = DETAIL.read_text(encoding="utf-8")
    assert 'relationshipState !== "unknown"' in source
    assert 'String(relationship.state || "unknown").toUpperCase()' not in source


def test_local_history_art_is_presented_as_archive_not_failed_media():
    source = DETAIL.read_text(encoding="utf-8")
    assert "ACERVO VISUAL DO FESTIVAL" in source
    assert ') : heroAsset ? (' in source
