"""Development-only visual layout tuner export routes.

This module never mutates gameplay state. It only writes explicit DEV layout
reports under docs/qa/ENTREGA_CHATGPT so a visual tuning session performed on
a real device can be handed back to the implementation workflow exactly.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/dev/layout", tags=["dev-layout"])
_ROOT_DIR: Optional[Path] = None


class HomeLayoutExportRequest(BaseModel):
    report: dict[str, Any] = Field(default_factory=dict)


def bind_context(*, root_dir: Path | None = None) -> None:
    global _ROOT_DIR
    _ROOT_DIR = root_dir


def _delivery_dir() -> Path:
    if _ROOT_DIR is None:
        raise HTTPException(503, "Layout tuner root directory is not bound")
    project_root = _ROOT_DIR.parent
    target = project_root / "docs" / "qa" / "ENTREGA_CHATGPT"
    target.mkdir(parents=True, exist_ok=True)
    return target


@router.post("/home/export")
async def export_home_layout(payload: HomeLayoutExportRequest):
    report = dict(payload.report or {})
    if report.get("kind") != "rising-stars-home-layout-tuner":
        raise HTTPException(422, "Invalid Home Layout Tuner report")

    now = datetime.now(timezone.utc)
    report.setdefault("exported_at_utc", now.isoformat())
    raw = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    stamp = now.strftime("%Y%m%d_%H%M%S")
    filename = f"HOME_LAYOUT_TUNER_{stamp}.json"
    delivery = _delivery_dir()
    path = delivery / filename
    latest = delivery / "LATEST_HOME_LAYOUT_TUNER.json"
    path.write_bytes(raw)
    latest.write_bytes(raw)

    return {
        "ok": True,
        "filename": filename,
        "relative_path": f"docs/qa/ENTREGA_CHATGPT/{filename}",
        "latest_relative_path": "docs/qa/ENTREGA_CHATGPT/LATEST_HOME_LAYOUT_TUNER.json",
        "sha256": digest,
        "bytes": len(raw),
    }
