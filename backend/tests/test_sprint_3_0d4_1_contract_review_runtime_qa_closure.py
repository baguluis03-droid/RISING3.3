from __future__ import annotations

import json
from pathlib import Path

import events_system
import festival_contract_runtime

ROOT = Path(__file__).resolve().parents[2]


def _event(status="offer_pending", tier=1):
    return {
        "id": "contract-event",
        "name": "Local Frequency",
        "status": status,
        "tier": tier,
        "event_week": 8,
        "market": "USA",
        "venue_name": "Signal Room",
        "guarantee": 1200,
        "billing": "Opening Slot",
        "set_duration_minutes": 30,
        "production_cost": 300,
        "application_fee": 50,
        "acquisition_channel": "self_application",
        "contract_offer": {
            "guarantee": 1200,
            "billing": "Opening Slot",
            "duration_minutes": 30,
            "production_cost": 300,
            "application_fee": 50,
            "event_week": 8,
            "market": "USA",
            "venue_name": "Signal Room",
        },
        "contract_history": [{"week": 3, "action": "application_approved_offer_created"}],
    }


def test_small_event_application_approval_exposes_simple_contract_review():
    public = events_system._public_event(_event(tier=1), {"week": 3, "money": 5000, "energy": 100})
    assert public["status_label"] == "Contrato aguardando revisão"
    assert public["participation_contract"]["review_required"] is True
    assert public["participation_contract"]["can_accept"] is True
    assert public["participation_contract"]["can_negotiate"] is False
    assert public["negotiation_contract"]["simple_contract"] is True
    assert public["participation_contract"]["terms"]["guarantee"] == 1200


def test_large_event_offer_keeps_manual_negotiation_available():
    public = events_system._public_event(_event(tier=4), {"week": 3, "money": 5000, "energy": 100})
    assert public["participation_contract"]["can_negotiate"] is True
    assert public["negotiation_contract"]["enabled"] is True
    assert public["negotiation_contract"]["manager_system_active"] is False


def test_confirmed_contract_remains_visible_and_manageable():
    event = _event(status="scheduled", tier=4)
    event["accepted_week"] = 4
    event["accepted_contract_terms"] = dict(event["contract_offer"])
    event["contract_history"].append({"week": 4, "action": "accepted", "terms": event["accepted_contract_terms"]})
    public = events_system._public_event(event, {"week": 5, "money": 5000, "energy": 100})
    contract = public["participation_contract"]
    assert contract["status"] == "confirmed"
    assert contract["review_required"] is False
    assert contract["can_cancel"] is True
    assert contract["accepted_week"] == 4
    assert len(contract["history"]) == 2
    assert contract["cancellation_policy"]["event_week_cancellation_is_no_show"] is True


def test_application_resolution_creates_offer_instead_of_auto_booking():
    system = (ROOT / "backend/events_system.py").read_text(encoding="utf-8")
    block = system.split("async def process_applications", 1)[1].split("async def _record_event_log", 1)[0]
    assert '"status": "offer_pending"' in block
    assert "festival_contract_runtime.offer_update" in block
    assert 'source="application_approval"' in block
    assert "_confirm_player_in_festival" not in block
    assert "_booking_preparation" not in block


def test_frontend_only_exposes_contract_after_real_offer_or_confirmation():
    detail = (ROOT / "frontend/app/festival-detail.tsx").read_text(encoding="utf-8")
    assert "CONTRATO PARA REVISÃO" in detail
    assert 'testID="festival-contract-summary"' not in detail
    assert 'if (!contract?.available) return null' in detail
    assert 'label="REVISAR OFERTA"' in detail
    assert 'label="VER CONTRATO"' in detail
    assert 'event.status === "invited" || event.status === "offer_pending"' in detail
    assert '"CANDIDATURA EM ANÁLISE"' in detail
    status_panel = detail.split("function StatusPanel", 1)[1].split("function ContractModal", 1)[0]
    assert 'const applied = event?.status === "applied";' in status_panel
    assert ': applied' in status_panel


def test_search_prewarm_and_billbowl_visual_truth_gate_are_not_silenced():
    api = (ROOT / "frontend/src/api.ts").read_text(encoding="utf-8")
    streamify = (ROOT / "frontend/app/social/streamify.tsx").read_text(encoding="utf-8")
    visual = (ROOT / "dev_tools/local_qa/scripts/local_visual_qa.py").read_text(encoding="utf-8")
    assert api.count("ttlMs: 45000") >= 4
    assert "prewarmStreamifySearch" in streamify
    assert "Promise.allSettled" in streamify
    assert 'label == "Billbowl" and len(txt) < 900' in visual
    assert '"[api slow]"' in visual


def test_d4_1_versions_and_docs_are_current():
    backend = (ROOT / "backend/app_version.py").read_text(encoding="utf-8")
    frontend = (ROOT / "frontend/src/version.ts").read_text(encoding="utf-8")
    package = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))
    app_json = json.loads((ROOT / "frontend/app.json").read_text(encoding="utf-8"))
    assert 'APP_VERSION = "3.0D4.1"' in backend
    assert 'APP_VERSION = "3.0D4.1"' in frontend
    assert tuple(int(part) for part in package["version"].split(".")) >= (3, 0, 23)
    assert tuple(int(part) for part in app_json["expo"]["version"].split(".")) >= (3, 0, 23)
    assert (ROOT / "docs/SPRINT_3_0D4_1_CONTRACT_REVIEW_RUNTIME_QA_VISUAL_TRUTH_CLOSURE.md").exists()


def test_contract_read_model_is_unavailable_before_offer():
    open_view = festival_contract_runtime.build_contract_view({
        "status": "open", "tier": 5, "billing": "Opening Slot", "guarantee": 220000,
        "event_week": 15, "production_cost": 52000,
    }, current_week=3)
    applied_view = festival_contract_runtime.build_contract_view({
        "status": "applied", "tier": 3, "billing": "Opening Slot", "guarantee": 25000,
        "event_week": 12, "production_cost": 5000, "contract_status": "awaiting_decision",
        "participation_contract_version": festival_contract_runtime.FESTIVAL_CONTRACT_VERSION,
    }, current_week=3)
    assert open_view["available"] is False
    assert open_view["terms"] == {}
    assert applied_view["available"] is False
    assert applied_view["can_accept"] is False
    assert applied_view["can_negotiate"] is False


def test_contract_read_model_is_available_for_offer_and_signed_booking():
    offer_view = festival_contract_runtime.build_contract_view({
        "status": "offer_pending", "tier": 5, "billing": "Opening Slot", "guarantee": 220000,
        "event_week": 15, "production_cost": 52000, "contract_status": "pending_review",
    }, current_week=3)
    signed_view = festival_contract_runtime.build_contract_view({
        "status": "scheduled", "tier": 5, "billing": "Headliner", "guarantee": 900000,
        "event_week": 15, "production_cost": 0, "contract_status": "confirmed",
        "participation_contract_version": festival_contract_runtime.FESTIVAL_CONTRACT_VERSION,
    }, current_week=3)
    assert offer_view["available"] is True
    assert offer_view["can_accept"] is True
    assert offer_view["can_negotiate"] is True
    assert signed_view["available"] is True
    assert signed_view["signed"] is True
    assert signed_view["can_cancel"] is True
