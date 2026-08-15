from __future__ import annotations

import json
from pathlib import Path

from backend.tests.version_test_utils import assert_current_release_alignment

ROOT = Path(__file__).resolve().parents[2]


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def load(relative: str):
    return json.loads(read(relative))


def test_final_checkpoint_release_alignment():
    release = assert_current_release_alignment(ROOT)
    assert release["logical_version"] in {"3.0D5.4", "3.0D5.5A", "3.0D5.5B", "3.0D5.5C", "3.0D5.5D", "3.0D5.5E", "3.0D5.5F1", "3.0D5.5F1.1", "3.0D5.5F2", "3.0D5.5F3", "3.0D5.5F4", "3.0D5.5F5C", "3.0D5.5F6D2", "3.0D5.5F6D3.2"}
    assert release["version"] in {"3.0.44", "3.0.45", "3.0.46", "3.0.47", "3.0.48", "3.0.49", "3.0.50", "3.0.52", "3.0.53", "3.0.54", "3.0.55", "3.0.57", "3.0.67"}
    assert release["build"] in {44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67}


def test_expo_doctor_is_archive_safe_without_silencing_real_failures():
    package = load("frontend/package.json")
    wrapper = read("frontend/scripts/run-expo-doctor.js")
    assert package["scripts"]["doctor"] == "node ./scripts/run-expo-doctor.js"
    assert "Git is required" not in wrapper
    assert "onlyArchiveGitFalsePositive" in wrapper
    assert "expo-doctor" in wrapper
    assert "process.exitCode" in wrapper
    assert "failedCount === 1" in wrapper
    assert "No failure was suppressed" in wrapper


def test_read_only_uncached_gets_never_flush_shared_api_cache():
    api = read("frontend/src/api.ts")
    mutation_block = api.split('if (method !== "GET")', 1)[1].split('if (!cacheable)', 1)[0]
    readonly_block = api.split('if (!cacheable)', 1)[1].split('const cached =', 1)[0]
    assert "clearApiMemoryCache()" in mutation_block
    assert "clearApiMemoryCache()" not in readonly_block
    assert "apiInflight.get(cacheKey)" in readonly_block
    assert "ttlMs: 5000" in api


def test_global_log_suppression_is_removed():
    layout = read("frontend/app/_layout.tsx")
    assert "LogBox.ignoreAllLogs" not in layout
    assert "import { LogBox" not in layout


def test_visual_qa_measures_cold_streamify_before_warming_browser_path():
    visual = read("dev_tools/local_qa/scripts/local_visual_qa.py")
    assert "Streamify Home cold preflight" in visual
    assert 'api.get(f"/world/home/{artist_id}")' in visual
    assert '"budget_ms": 1500' in visual
    assert '"pass" if streamify_cold_ms <= 1500 else "fail"' in visual


def test_apk_and_hosting_are_explicitly_deferred_from_this_checkpoint():
    report = read("docs/QA_3_0D5_4_FINAL_STABILIZATION_CLOSURE.md")
    assert "APK/AAB: adiado" in report
    assert "Hospedagem pública: adiada" in report
    assert "Expo Go" in report
