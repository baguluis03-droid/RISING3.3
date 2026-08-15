"""Shared test classification for a predictable offline default suite.

The historical suite mixes pure/static regressions with tests that require a
running HTTP backend or MongoDB.  A plain ``pytest`` run must not accidentally
contact a preview deployment or fail because optional local services are not
running.  Service-dependent tests remain available by opting in with the
corresponding environment variables.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest


def _truthy(name: str) -> bool:
    return str(os.environ.get(name, "")).strip().lower() in {"1", "true", "yes", "on"}


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    has_backend = bool(
        str(os.environ.get("EXPO_PUBLIC_BACKEND_URL") or os.environ.get("EXPO_BACKEND_URL") or "").strip()
    )
    run_http = has_backend and _truthy("RUN_HTTP_TESTS")
    run_mongo = _truthy("RUN_MONGO_TESTS")
    source_cache: dict[Path, str] = {}

    skip_http = pytest.mark.skip(
        reason="requires configured backend: set EXPO_PUBLIC_BACKEND_URL and RUN_HTTP_TESTS=1",
    )
    skip_mongo = pytest.mark.skip(
        reason="requires MongoDB/service runtime: set RUN_MONGO_TESTS=1",
    )

    for item in items:
        path = Path(str(item.fspath))
        source = source_cache.get(path)
        if source is None:
            try:
                source = path.read_text(encoding="utf-8")
            except OSError:
                source = ""
            source_cache[path] = source

        requires_http = (
            "import requests" in source
            or "from requests" in source
            or "requests.Session(" in source
        )
        requires_mongo = any(token in source for token in (
            "from pymongo import",
            "import pymongo",
            "from motor",
            "import motor",
            "AsyncIOMotorClient",
            "from server import app",
            "TestClient(app)",
        ))

        if requires_http:
            item.add_marker(pytest.mark.local_http)
            if not run_http:
                item.add_marker(skip_http)
        if requires_mongo:
            item.add_marker(pytest.mark.requires_mongo)
            if not run_mongo:
                item.add_marker(skip_mongo)
