from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"

SKIP_PARTS = {"node_modules", ".venv", "dist", ".expo", "android", "ios"}


def frontend_source_files(*suffixes: str):
    allowed = set(suffixes)
    for path in FRONTEND.rglob("*"):
        if any(part in SKIP_PARTS for part in path.parts):
            continue
        if path.is_file() and path.suffix in allowed:
            yield path



def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_billbowl_reanimated_false_positive_removed_at_source() -> None:
    source = read("frontend/app/social/billbowl.tsx")
    assert "backgroundColor: choice.value" not in source
    assert "const choiceColor = choice.value" in source
    assert "backgroundColor: choiceColor" in source


def test_rendered_frontend_has_no_deprecated_pointer_events_props() -> None:
    offenders = []
    for path in frontend_source_files(".tsx"):
        text = path.read_text(encoding="utf-8")
        if 'pointerEvents="' in text:
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_legacy_shadow_props_are_isolated_to_native_adapter() -> None:
    pattern = re.compile(r"\b(?:shadowColor|shadowOpacity|shadowRadius|shadowOffset|textShadowColor|textShadowRadius|textShadowOffset)\s*:")
    offenders = []
    adapter = FRONTEND / "src/utils/platformStyles.ts"
    for path in frontend_source_files(".ts", ".tsx"):
        if path == adapter:
            continue
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{path.relative_to(ROOT)}:{line_no}")
    assert offenders == []


def test_web_animations_do_not_request_native_driver_unconditionally() -> None:
    offenders = []
    for path in frontend_source_files(".tsx"):
        text = path.read_text(encoding="utf-8")
        if "useNativeDriver: true" in text:
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_platform_shadow_adapter_is_used_by_warning_hotspots() -> None:
    helper = read("frontend/src/utils/platformStyles.ts")
    assert 'Platform.OS === "web"' in helper
    assert "boxShadow" in helper
    assert "textShadow" in helper
    for rel in (
        "frontend/app/social/billbowl.tsx",
        "frontend/app/events.tsx",
        "frontend/app/festival-detail.tsx",
        "frontend/app/(tabs)/social.tsx",
        "frontend/components/social/apps/SpaceApp.tsx",
        "frontend/app/social/streamify.tsx",
    ):
        assert "platformStyles" in read(rel), rel


def test_visual_qa_blocks_closed_warning_signatures() -> None:
    source = read("dev_tools/local_qa/scripts/local_visual_qa.py").casefold()
    for signature in (
        "using shared value .value inside reanimated inline style",
        "props.pointerevents is deprecated",
        "shadow*",
        "textshadow*",
        "usenativedriver is not supported",
        "falling back to js-based animation",
        "mediatypeoptions have been deprecated",
        "[api slow]",
    ):
        assert signature in source
    assert '"console warning regression gate"' in source
    assert '"fail"' in source


def test_visual_qa_matcher_rejects_real_warning_examples() -> None:
    scripts = ROOT / "dev_tools/local_qa/scripts"
    sys.path.insert(0, str(scripts))
    try:
        spec = importlib.util.spec_from_file_location("rising_local_visual_qa", scripts / "local_visual_qa.py")
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(scripts))

    blocked = (
        '[Reanimated] Using shared value .value inside Reanimated inline style.',
        'props.pointerEvents is deprecated. Use style.pointerEvents',
        '"shadow*" style props are deprecated. Use "boxShadow".',
        '"textShadow*" style props are deprecated. Use "textShadow".',
        'Animated: useNativeDriver is not supported because the native animated module is missing. Falling back to JS-based animation.',
        'MediaTypeOptions have been deprecated. Use MediaType or an array of MediaType instead.',
        '[api slow] GET /api/billbowl/home 1478ms',
    )
    assert all(module.is_blocking_technical_warning(item) for item in blocked)
    assert not module.is_blocking_technical_warning('A harmless framework notice')


def test_billbowl_reads_are_parallelized_without_reordering_contract() -> None:
    source = read("backend/billbowl_v1.py")
    assert "import asyncio" in source
    assert source.count("await asyncio.gather(") >= 2
    assert '"hot100": hot_top' in source
    assert '"billbowl200": album_top' in source
    assert '"artist100": artist_top' in source
    assert "for cid, entries in zip(CHART_IDS, rows)" in source


def test_billbowl_hot_read_indexes_are_created_at_startup() -> None:
    source = read("backend/world_engine_sim.py")
    for signature in (
        'db.billbowl_chart_entries.create_index(',
        '[("artist_id", 1), ("chart_id", 1), ("week", -1), ("rank", 1)]',
        '[("artist_id", 1), ("week", -1), ("created_at", -1)]',
        '[("artist_id", 1), ("category", 1), ("cover_cycle", -1)]',
        'db.billbowl_articles.create_index([("artist_id", 1), ("id", 1)])',
        'db.billbowl_cover_invites.create_index(',
    ):
        assert signature in source


def test_versions_and_documentation_are_current() -> None:
    backend_version = read("backend/app_version.py")
    frontend_version = read("frontend/src/version.ts")
    package = json.loads(read("frontend/package.json"))
    app_json = json.loads(read("frontend/app.json"))
    assert 'APP_VERSION = "3.0D1.7.2"' in backend_version
    assert 'APP_VERSION = "3.0D1.7.2"' in frontend_version
    assert tuple(int(part) for part in package["version"].split(".")) >= (3, 0, 20)
    assert tuple(int(part) for part in app_json["expo"]["version"].split(".")) >= (3, 0, 20)
    assert (ROOT / "docs/SPRINT_3_0D1_7_2_CONSOLE_WARNING_ROOT_CAUSE_BILLBOWL_LATENCY_CLOSURE.md").exists()
