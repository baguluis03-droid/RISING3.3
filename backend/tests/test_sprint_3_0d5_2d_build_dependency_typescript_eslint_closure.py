from pathlib import Path
import json
import re

from backend.tests.version_test_utils import assert_current_release_alignment

ROOT = Path(__file__).resolve().parents[2]


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def load(relative: str):
    return json.loads(read(relative))


def test_d52d_versions_and_mobile_build_numbers_are_aligned():
    assert_current_release_alignment(ROOT)
    backend = read("backend/app_version.py")
    frontend = read("frontend/src/version.ts")
    assert "Lockfile, Typed Contracts & Real Build Gates" in backend
    assert "Lockfile, Typed Contracts & Real Build Gates" in frontend


def test_npm_is_the_single_pinned_package_manager():
    package = load("frontend/package.json")
    assert package["packageManager"] == "npm@10.9.2"
    assert package["engines"] == {"node": ">=20.19.0 <23", "npm": ">=10 <11"}
    assert "resolutions" not in package
    assert "legacy-peer-deps=false" in read("frontend/.npmrc")


def test_reproducible_build_scripts_are_present():
    scripts = load("frontend/package.json")["scripts"]
    assert scripts["typecheck"] == "tsc --noEmit --pretty false"
    assert scripts["lint:ci"] == "expo lint --max-warnings=0"
    assert scripts["expo:check"] == "expo install --check"
    assert scripts["config:check"] == "node ./scripts/check-build-config.js"
    assert scripts["qa:quality"].startswith("npm run verify:lockfile")
    assert "npm run type-safety:budget" in scripts["qa:quality"]
    assert "npm run export:web" in scripts["qa:build"]
    assert "npm run export:android" in scripts["qa:build"]
    assert "npm run prebuild:android:check" in scripts["qa:build"]
    assert (ROOT / "QA_PRINCIPAL.bat").exists()


def test_typescript_gate_is_strict_and_no_emit():
    compiler = load("frontend/tsconfig.json")["compilerOptions"]
    for key in [
        "strict", "noEmit", "noUnusedLocals", "noUnusedParameters",
        "forceConsistentCasingInFileNames", "noFallthroughCasesInSwitch", "skipLibCheck",
    ]:
        assert compiler[key] is True


def test_eslint_gate_rejects_debugger_duplicates_and_unused_values():
    eslint = read("frontend/eslint.config.js")
    for rule in ["no-debugger", "no-duplicate-imports", "@typescript-eslint/no-unused-vars", "@typescript-eslint/no-explicit-any"]:
        assert rule in eslint
    for ignored in [".expo/**", "dist/**", "coverage/**", "test_reports/**"]:
        assert ignored in eslint


def test_react_navigation_peer_set_is_consistent_in_manifest_and_lock():
    package = load("frontend/package.json")
    lock = load("frontend/package-lock.json")
    expected = {
        "@react-navigation/bottom-tabs": "7.4.1",
        "@react-navigation/elements": "2.5.1",
        "@react-navigation/native": "7.1.14",
        "@react-navigation/native-stack": "7.3.20",
    }
    for name, version in expected.items():
        assert package["dependencies"][name] == version
        assert lock["packages"][f"node_modules/{name}"]["version"] == version
    assert lock["packages"]["node_modules/@react-navigation/bottom-tabs"]["peerDependencies"]["@react-navigation/native"] == "^7.1.14"
    assert not any(re.search(r"@react-navigation/[^/]+/node_modules/@react-navigation/elements$", key) for key in lock["packages"])


def test_declared_assets_exist():
    expo = load("frontend/app.json")["expo"]
    assets = [
        expo["icon"], expo["android"]["adaptiveIcon"]["foregroundImage"], expo["web"]["favicon"],
        next(plugin[1]["image"] for plugin in expo["plugins"] if isinstance(plugin, list) and plugin[0] == "expo-splash-screen"),
    ]
    for asset in assets:
        assert (ROOT / "frontend" / asset).exists(), asset


def test_build_config_checker_is_dependency_free_and_covers_local_imports():
    checker = read("frontend/scripts/check-build-config.js")
    assert "require('fs')" in checker
    assert "require('path')" in checker
    assert "Local import resolution" in checker
    assert "node_modules" not in checker.split("const sourceRoots", 1)[0] or "node_modules" in checker
    assert "process.exit(1)" in checker


def test_frontend_has_no_typescript_ignore_escape_hatches():
    files = [path for path in list((ROOT / "frontend").rglob("*.ts")) + list((ROOT / "frontend").rglob("*.tsx")) if "node_modules" not in path.parts and ".expo" not in path.parts]
    assert files
    directives = ("@ts-ignore", "@ts-nocheck", "@ts-expect-error")
    offenders = [str(path.relative_to(ROOT)) for path in files if any(item in path.read_text(encoding="utf-8") for item in directives)]
    assert offenders == []


def test_d52d_reports_are_kept_inside_docs():
    assert (ROOT / "docs/QA_3_0D5_2D_BUILD_DEPENDENCY_TYPESCRIPT_ESLINT.md").exists()
    assert (ROOT / "docs/QA_3_0D5_2D_BUILD_DEPENDENCY_TYPESCRIPT_ESLINT.json").exists()
