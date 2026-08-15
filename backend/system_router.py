"""System / config / health-style routes for Rising Star.

This router keeps small operational/debug endpoints out of server.py so the
main server module can remain a bootstrap/router hub.
"""

import os
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, HTTPException
import asyncio
from fastapi.responses import FileResponse

try:
    import app_version
except Exception:
    app_version = None

router = APIRouter(prefix="/api")
_ROOT_DIR: Optional[Path] = None
_DB = None
_RUNTIME_PUBLIC_CONFIG: dict[str, Any] = {}


def bind_context(*, root_dir: Path | None = None, db=None, runtime_public_config: Optional[dict[str, Any]] = None) -> None:
    """Bind filesystem, database and safe public runtime context."""
    global _ROOT_DIR, _DB, _RUNTIME_PUBLIC_CONFIG
    _ROOT_DIR = root_dir
    _DB = db
    _RUNTIME_PUBLIC_CONFIG = dict(runtime_public_config or {})


@router.get("/")
async def root():
    return {
        "app": "Rising Star: Music Mogul",
        "version": getattr(app_version, "APP_VERSION", "dev"),
        "build_label": getattr(app_version, "APP_BUILD_LABEL", "Development build"),
    }


def _truthy_env(value: str | None) -> bool:
    """Return True for common truthy env flag values."""
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _flag_from_env_file(name: str) -> bool:
    """Read a public config flag directly from backend/.env when needed."""
    candidates = []
    if _ROOT_DIR is not None:
        candidates.append(_ROOT_DIR / ".env")
        candidates.append(_ROOT_DIR.parent / ".env")
    candidates.append(Path.cwd() / "backend" / ".env")
    candidates.append(Path.cwd() / ".env")
    for env_path in candidates:
        try:
            if not env_path.exists():
                continue
            for raw in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                if key.strip() == name and _truthy_env(value.strip().strip('"').strip("'")):
                    return True
        except Exception:
            continue
    return False


def _dev_tools_enabled() -> bool:
    """Return the public Billbowl DEV flag."""
    return _truthy_env(os.environ.get("BILLBOWL_ENABLE_DEV_TOOLS")) or _flag_from_env_file("BILLBOWL_ENABLE_DEV_TOOLS")


@router.get("/config")
async def app_config():
    """Small public runtime config used by the frontend for safe feature flags."""
    enabled = _dev_tools_enabled()
    return {
        "billbowl_dev_tools_enabled": enabled,
        # Generic alias used only by the frontend safety fallback. The official
        # public key remains billbowl_dev_tools_enabled.
        "dev_tools_enabled": enabled,
        "version": getattr(app_version, "APP_VERSION", "dev"),
        "build_label": getattr(app_version, "APP_BUILD_LABEL", "Development build"),
        "runtime": dict(_RUNTIME_PUBLIC_CONFIG),
    }


@router.get("/health/live")
async def health_live():
    """Process liveness check. It never mutates game state."""
    return {
        "status": "ok",
        "service": "rising-star-api",
        "version": getattr(app_version, "APP_VERSION", "dev"),
    }


@router.get("/health/ready")
async def health_ready():
    """Database readiness check with a bounded timeout."""
    if _DB is None:
        raise HTTPException(503, "Database context is not bound")
    try:
        await asyncio.wait_for(_DB.command("ping"), timeout=2.0)
    except Exception as exc:
        raise HTTPException(503, f"Database unavailable: {type(exc).__name__}") from exc
    return {
        "status": "ready",
        "database": "mongodb",
        "version": getattr(app_version, "APP_VERSION", "dev"),
    }


@router.get("/world/audit-report")
async def download_audit_report():
    """Serve the World Engine audit report as a downloadable .txt."""
    # Keep the historical Emergent path first for endpoint compatibility.
    candidates = [Path("/app/AUDITORIA_WORLD_ENGINE.txt")]
    if _ROOT_DIR is not None:
        candidates.append(_ROOT_DIR.parent / "AUDITORIA_WORLD_ENGINE.txt")
        candidates.append(_ROOT_DIR / "AUDITORIA_WORLD_ENGINE.txt")

    path = next((p for p in candidates if p.exists()), None)
    if path is None:
        raise HTTPException(404, "Audit report not generated yet")
    return FileResponse(
        path=str(path),
        media_type="text/plain; charset=utf-8",
        filename="AUDITORIA_WORLD_ENGINE.txt",
    )
