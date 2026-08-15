from __future__ import annotations

import json
import os
import struct
from pathlib import Path

from backend.tests.version_test_utils import assert_current_release_alignment

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
BACKEND = ROOT / "backend"


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def load(relative: str):
    return json.loads(read(relative))


def png_dimensions(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", data[16:24])


def test_release_alignment_advances_to_d5_4_build_44():
    release = assert_current_release_alignment(ROOT)
    assert release["logical_version"] in {"3.0D5.4", "3.0D5.5A", "3.0D5.5B", "3.0D5.5C", "3.0D5.5D", "3.0D5.5E", "3.0D5.5F1", "3.0D5.5F1.1", "3.0D5.5F2", "3.0D5.5F3", "3.0D5.5F4", "3.0D5.5F5C", "3.0D5.5F6D2", "3.0D5.5F6D3.2"}
    assert release["version"] in {"3.0.44", "3.0.45", "3.0.46", "3.0.47", "3.0.48", "3.0.49", "3.0.50", "3.0.52", "3.0.53", "3.0.54", "3.0.55", "3.0.57", "3.0.67"}
    assert release["build"] in {44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67}


def test_app_icons_are_square_and_expo_colors_are_full_hex():
    app = load("frontend/app.json")["expo"]
    for relative in (
        app["icon"],
        app["android"]["adaptiveIcon"]["foregroundImage"],
    ):
        width, height = png_dimensions(FRONTEND / relative.removeprefix("./"))
        assert width == height
        assert width >= 512
    assert app["android"]["adaptiveIcon"]["backgroundColor"] == "#000000"
    assert app["androidStatusBar"]["backgroundColor"] == "#000000"
    assert ".expo/" in read(".gitignore")
    assert "frontend/.expo/" in read(".gitignore")


def test_runtime_policy_is_online_central_and_production_is_explicit(monkeypatch):
    from backend import runtime_settings

    monkeypatch.setenv("RISING_ENV", "production")
    monkeypatch.setenv(
        "RISING_CORS_ORIGINS",
        "https://game.example.com,http://unsafe.example.com,https://admin.example.com",
    )
    monkeypatch.setenv("RISING_ALLOWED_HOSTS", "api.example.com")
    settings = runtime_settings.load_runtime_settings()

    assert settings.production is True
    assert settings.cors_origins == (
        "https://game.example.com",
        "https://admin.example.com",
    )
    assert settings.cors_origin_regex is None
    assert settings.allowed_hosts == ("api.example.com",)
    assert settings.public_config()["online_required"] is True
    assert settings.public_config()["backend_authority"] == "central_fastapi_mongodb"


def test_local_runtime_accepts_only_private_development_origins(monkeypatch):
    from backend import runtime_settings

    monkeypatch.setenv("RISING_ENV", "development")
    monkeypatch.delenv("RISING_CORS_ORIGINS", raising=False)
    monkeypatch.delenv("RISING_ALLOWED_HOSTS", raising=False)
    settings = runtime_settings.load_runtime_settings()
    assert "http://localhost:3000" in settings.cors_origins
    assert "192\\.168" in str(settings.cors_origin_regex)
    assert settings.allowed_hosts == ("*",)


def test_server_stays_a_thin_composition_root_with_runtime_middleware_externalized():
    server = read("backend/server.py")
    middleware = read("backend/runtime_middleware.py")
    assert len(server.splitlines()) <= 260
    assert "runtime_middleware.install_runtime_middleware" in server
    assert "@app.middleware" not in server
    assert "CORSMiddleware" in middleware
    assert "TrustedHostMiddleware" in middleware
    assert "X-Request-ID" in middleware
    assert "Server-Timing" in middleware
    assert "slow_request" in middleware
    assert "retry" not in middleware.lower()
    assert "load_dotenv(ROOT_DIR / '.env', override=False)" in server


def test_health_readiness_and_safe_public_runtime_config_exist():
    router = read("backend/system_router.py")
    assert '@router.get("/health/live")' in router
    assert '@router.get("/health/ready")' in router
    assert 'await asyncio.wait_for(_DB.command("ping"), timeout=2.0)' in router
    assert '"runtime": dict(_RUNTIME_PUBLIC_CONFIG)' in router


def test_streamify_hot_surfaces_use_bounded_read_model_caches_and_parallel_reads():
    source = read("backend/streamify_router.py")
    for marker in (
        "_PLAYLIST_SOURCE_CACHE",
        "_PLAYLIST_DETAIL_CACHE",
        "_TOP_ARTISTS_CACHE",
        "_NEW_RELEASES_CACHE",
        "async def _playlist_source_snapshot",
        "await asyncio.gather",
        "invalidate_streamify_read_models",
        "3.0D5.2F-playlist-library",
        "3.0D5.2F-new-releases",
        "3.0D5.2F-top-artists",
    ):
        assert marker in source


def test_streamify_mutations_invalidate_derived_caches_without_replaying_commands():
    releases = read("backend/releases_router.py")
    game_loop = read("backend/game_loop_router.py")
    streamify = read("backend/streamify_router.py")
    assert "invalidate_streamify_read_models(req.artist_id)" in releases
    assert "invalidate_streamify_read_models(payload.artist_id)" in releases
    assert "invalidate_streamify_read_models(artist_id)" in game_loop
    assert streamify.count("invalidate_streamify_read_models(") >= 4
    assert "retry" not in game_loop[game_loop.find("invalidate_streamify_read_models"):game_loop.find("return {", game_loop.find("invalidate_streamify_read_models"))].lower()


def test_frontend_avoids_duplicate_bootstrap_and_caches_read_surfaces():
    onboarding = read("frontend/app/onboarding.tsx")
    api = read("frontend/src/api.ts")
    assert "useRef" in onboarding
    assert "bootstrapChecked.current" in onboarding
    assert "worldTopArtists" in api and "ttlMs: 45000" in api
    assert "worldPlaylistDetail" in api and "staleWhileRevalidateMs: 90000" in api
    assert "worldPlaylistLibrary" in api and "ttlMs: 45000" in api


def test_qa_is_immutable_and_covers_runtime_security_and_performance():
    gate = read("dev_tools/local_qa/scripts/run_frontend_build_gate.js")
    qa = read("QA_PRINCIPAL.bat")
    backend_qa = read("dev_tools/local_qa/scripts/local_backend_qa.py")
    assert "expo install --fix" not in gate
    assert "expo install --fix" not in qa
    assert "protectedFiles" in gate and "sha256" in gate
    assert "run_runtime_security_qa" in backend_qa
    assert "Runtime — central online authority" in backend_qa
    assert "Security — explicit local CORS preflight" in backend_qa
    assert "run_performance_loading_qa" in backend_qa


def test_runtime_middleware_emits_headers_and_explicit_cors():
    import logging
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from backend.runtime_middleware import install_runtime_middleware
    from backend.runtime_settings import RuntimeSettings

    app = FastAPI()
    settings = RuntimeSettings(
        environment="test",
        cors_origins=("http://localhost:3000",),
        cors_origin_regex=None,
        allowed_hosts=("*",),
        slow_request_ms=30000,
        docs_enabled=False,
        security_headers_enabled=True,
    )
    install_runtime_middleware(app, settings, logger=logging.getLogger("qa"))

    @app.get("/probe")
    async def probe():
        return {"ok": True}

    client_factory = TestClient
    client = client_factory(app)
    response = client.get("/probe", headers={"X-Request-ID": "qa-probe"})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "qa-probe"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Server-Timing"].startswith("app;dur=")

    preflight = client.options(
        "/probe",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers["Access-Control-Allow-Origin"] == "http://localhost:3000"
