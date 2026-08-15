from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


def _load(root: Path, relative: str) -> Any:
    return json.loads((root / relative).read_text(encoding="utf-8"))


def current_logical_versions(root: Path) -> tuple[str, str]:
    backend = (root / "backend/app_version.py").read_text(encoding="utf-8")
    frontend = (root / "frontend/src/version.ts").read_text(encoding="utf-8")
    backend_match = re.search(r'^APP_VERSION\s*=\s*"([^"]+)"', backend, re.MULTILINE)
    frontend_match = re.search(r'^export const APP_VERSION\s*=\s*"([^"]+)"', frontend, re.MULTILINE)
    assert backend_match, "backend/app_version.py must declare the current APP_VERSION"
    assert frontend_match, "frontend/src/version.ts must export the current APP_VERSION"
    return backend_match.group(1), frontend_match.group(1)


def assert_current_release_alignment(root: Path) -> dict[str, Any]:
    """Validate current release metadata without hard-coding a historical app version.

    Historical sprint tests should prove their own feature markers while this helper
    proves that the active package, lockfile, Expo config and logical versions agree.
    """
    package = _load(root, "frontend/package.json")
    lock = _load(root, "frontend/package-lock.json")
    expo = _load(root, "frontend/app.json")["expo"]

    version = package["version"]
    assert version == lock["version"] == lock["packages"][""]["version"] == expo["version"]

    ios_build = int(expo["ios"]["buildNumber"])
    android_build = int(expo["android"]["versionCode"])
    assert ios_build == android_build
    # The project intentionally maps the patch component to the mobile build number.
    assert int(version.rsplit(".", 1)[-1]) == ios_build

    backend_logical, frontend_logical = current_logical_versions(root)
    assert backend_logical == frontend_logical

    return {
        "package": package,
        "lock": lock,
        "expo": expo,
        "version": version,
        "build": ios_build,
        "logical_version": backend_logical,
    }
