"""Canonical economy catalog access.

The catalog stores shared economic categories, policies and current price
baselines. Domain modules still own their formulas, but they no longer hide
independent price constants that can drift from the rest of the game.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterable

CATALOG_PATH = Path(__file__).resolve().parent / "data" / "economy_catalog_v1.json"


@lru_cache(maxsize=1)
def get_economy_catalog() -> Dict[str, Any]:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def reload_economy_catalog() -> Dict[str, Any]:
    get_economy_catalog.cache_clear()
    return get_economy_catalog()


def category_exists(category: str, *, income: bool | None = None) -> bool:
    catalog = get_economy_catalog()
    if income is True:
        return category in catalog["income_categories"]
    if income is False:
        return category in catalog["expense_categories"]
    return category in catalog["income_categories"] or category in catalog["expense_categories"]


def audit_target(domain: str) -> Dict[str, Any]:
    return dict(get_economy_catalog().get("audit_targets", {}).get(domain, {}))


def domain_pricing(domain: str) -> Dict[str, Any]:
    return dict(get_economy_catalog().get("domain_pricing", {}).get(domain, {}))


def pricing_value(path: Iterable[str] | str, default: Any = None) -> Any:
    """Read a nested value under ``domain_pricing`` without hardcoding JSON IO."""
    parts = [path] if isinstance(path, str) else list(path)
    current: Any = get_economy_catalog().get("domain_pricing", {})
    for part in parts:
        if not isinstance(current, dict) or part not in current:
            return default
        current = current[part]
    return current


CANONICAL_ECONOMIC_STAGES = ("unknown", "local", "emerging", "rising", "breakthrough", "mainstream", "superstar", "legend")

def stage_band(stage: str) -> Dict[str, Any]:
    key = str(stage or "unknown").strip().lower()
    if key == "established":
        key = "mainstream"
    if key not in CANONICAL_ECONOMIC_STAGES:
        key = "unknown"
    return dict(get_economy_catalog().get("career_stage_bands", {}).get(key, {}))

def wealth_milestones() -> Dict[str, Any]:
    return dict(get_economy_catalog().get("wealth_milestones", {}))

def availability_policy() -> Dict[str, Any]:
    return dict(get_economy_catalog().get("availability_policy", {}))
