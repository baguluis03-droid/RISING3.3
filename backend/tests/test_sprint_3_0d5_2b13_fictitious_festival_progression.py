from __future__ import annotations

import json
from pathlib import Path

import events_system

ROOT = Path(__file__).resolve().parents[2]
CATALOG_PATH = ROOT / "backend" / "data" / "events_catalog_v1.json"


def _catalog():
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def test_showcases_remain_entry_work_outside_festival_catalog():
    rows = _catalog()["templates"][:2]
    assert all(row["event_type"] == "showcase" for row in rows)
    assert all(row["festival_catalog_visible"] is False for row in rows)
    assert [row["capacity"] for row in rows] == [180, 650]


def test_four_regular_fictitious_festivals_form_strict_audience_ladder_below_monumentum():
    rows = _catalog()["templates"][2:]
    capacities = [row["capacity"] for row in rows]
    assert len(rows) == 4
    assert capacities == sorted(capacities)
    assert capacities == [6500, 15000, 30000, 55000]
    assert max(capacities) < 100_000
    assert all(row["festival_catalog_visible"] for row in rows)
    assert all(row["id"] != "monument-music-festival" for row in rows)


def test_small_fictitious_festival_is_not_coerced_to_10k_or_official_listener_gate():
    template = _catalog()["templates"][2]
    instance = events_system._template_instance({"id": "qa", "home_market": "USA"}, template, week=1, season=0)
    assert instance["event_type"] == "festival"
    assert instance["capacity"] == 6500
    assert instance["audience_total"] == 6500
    assert instance["festival_class"] == "discovery"
    public = events_system._public_event({**instance, "status": "open"}, {"week": 1, "monthly_listeners": 0, "money": 999999, "energy": 100})
    assert public["festival_eligibility"]["eligible"] is True
    assert public["festival_eligibility"]["minimum_monthly_listeners"] == 0


def test_retired_generic_festival_names_are_no_longer_generated():
    raw = CATALOG_PATH.read_text(encoding="utf-8")
    for name in [
        "Breakthrough Fields", "Crownline Festival", "Electric Nation", "Worldlight Festival",
        "Apex Global Live", "Eclipse Festival", "Atlas Music Weekend",
    ]:
        assert name not in raw
