from __future__ import annotations

import json
import re
from pathlib import Path

from backend.tests.version_test_utils import assert_current_release_alignment

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def load(relative: str):
    return json.loads(read(relative))


def test_hotfix_versions_and_identity_are_aligned():
    release = assert_current_release_alignment(ROOT)
    expo = release["expo"]
    assert expo["name"] == "Rising Star: Music Mogul"
    assert expo["slug"] == "rising-star-music-mogul"
    assert expo["scheme"] == "risingstar"


def test_lockfile_entries_match_resolved_tarball_versions():
    lock = load("frontend/package-lock.json")
    mismatches = []
    for key, entry in lock.get("packages", {}).items():
        resolved = str(entry.get("resolved") or "")
        version = str(entry.get("version") or "")
        match = re.search(r"-((?:\d+\.){2}\d+(?:[-+][A-Za-z0-9._-]+)?)\.tgz(?:$|[?#])", resolved)
        if match and version != match.group(1):
            mismatches.append((key, version, match.group(1)))
    assert mismatches == []


def test_lockfile_root_tracks_the_current_manifest():
    package = load("frontend/package.json")
    lock_root = load("frontend/package-lock.json")["packages"][""]
    for key in ["name", "version", "scripts", "engines", "dependencies", "devDependencies"]:
        assert lock_root[key] == package[key]


def test_real_build_gate_and_ci_are_present():
    scripts = load("frontend/package.json")["scripts"]
    assert scripts["verify:lockfile"] == "node ./scripts/verify-package-lock.js"
    assert scripts["type-safety:budget"] == "node ./scripts/check-type-safety-budget.js"
    assert scripts["doctor"] == "node ./scripts/run-expo-doctor.js"
    assert "expo-doctor" in read("frontend/scripts/run-expo-doctor.js")
    assert "export:web" in scripts["qa:build"]
    assert "export:android" in scripts["qa:build"]
    assert "prebuild:android:check" in scripts["qa:build"]
    assert scripts["ci"] == "npm run qa:build"
    assert (ROOT / ".github/workflows/ci.yml").exists()
    assert (ROOT / "QA_PRINCIPAL.bat").exists()


def test_central_api_contract_layer_exists_and_is_exported():
    index = read("frontend/src/contracts/index.ts")
    for module in ["common", "canonical", "artists", "releases", "events", "streamify", "billbowl", "messages"]:
        assert (FRONTEND / "src" / "contracts" / f"{module}.ts").exists()
        assert f'export * from "./{module}"' in index
    api = read("frontend/src/api.ts")
    assert 'from "./contracts"' in api
    assert "req<EventsOverviewResponse>" in api
    assert "req<StreamifyHomeResponse>" in api
    assert "req<BillbowlHomeResponse>" in api
    assert "req<CareerMessagesResponse>" in api


def test_strict_core_surfaces_have_zero_explicit_any_and_no_suppressions():
    strict_files = [
        "frontend/src/api.ts",
        "frontend/src/canonicalTruth.ts",
        "frontend/src/contracts/common.ts",
        "frontend/src/contracts/canonical.ts",
        "frontend/src/contracts/artists.ts",
        "frontend/src/contracts/releases.ts",
        "frontend/src/contracts/events.ts",
        "frontend/src/contracts/streamify.ts",
        "frontend/src/contracts/billbowl.ts",
        "frontend/src/contracts/messages.ts",
        "frontend/app/events.tsx",
        "frontend/app/release-detail.tsx",
        "frontend/app/release-wizard.tsx",
    ]
    explicit_any = re.compile(r":\s*any\b|\bas\s+any\b|<\s*any\s*>|\bany\s*\[\s*\]")
    offenders = []
    for relative in strict_files:
        text = read(relative)
        if explicit_any.search(text) or any(directive in text for directive in ("@ts-ignore", "@ts-nocheck", "@ts-expect-error")):
            offenders.append(relative)
    assert offenders == []


def test_type_safety_budget_prevents_debt_growth():
    budget = load("frontend/type-safety-budget.json")
    assert budget["version"] == 1
    assert "files" in budget
    assert "src/api.ts" not in budget["files"]
    assert "app/events.tsx" not in budget["files"]
    checker = read("frontend/scripts/check-type-safety-budget.js")
    assert "forbidden TypeScript suppression" in checker
    assert "count > budget" in checker


def test_runtime_configuration_does_not_ship_a_private_lan_backend():
    env = read("frontend/.env")
    assert "192.168." not in env
    assert "127.0.0.1" not in env
    assert "EXPO_PUBLIC_BACKEND_URL=" in env


def test_active_project_docs_and_install_guard_use_npm():
    project_readme = read("docs/README_PROJECT.md")
    frontend_readme = read("frontend/README.md")
    modes = read("frontend/scripts/cmd-guard/modes.js")
    rules = read("frontend/scripts/cmd-guard/rules.js")
    assert "npm ci" in project_readme
    assert "npm ci" in frontend_readme
    assert 'const INSTALL_FORM = "npx expo install"' in modes
    assert "npm install" in rules
    assert "npx expo install" in rules


def test_no_typescript_suppression_directives_remain():
    offenders = []
    for path in [*FRONTEND.rglob("*.ts"), *FRONTEND.rglob("*.tsx")]:
        if "node_modules" in path.parts or ".expo" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        if any(item in text for item in ("@ts-ignore", "@ts-nocheck", "@ts-expect-error")):
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []
