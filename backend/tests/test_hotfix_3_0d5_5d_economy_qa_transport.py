from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = ROOT / "dev_tools" / "local_qa" / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPT_DIR / filename)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class _Response:
    def __init__(self, payload=None, status_code: int = 200):
        self._payload = payload if payload is not None else {"ok": True}
        self.status_code = status_code
        self.ok = 200 <= status_code < 400
        self.text = json.dumps(self._payload)

    def json(self):
        return self._payload

    def close(self):
        return None


class _Session:
    def __init__(self, outcomes):
        self.outcomes = outcomes
        self.calls = 0

    def request(self, *_args, **_kwargs):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    def close(self):
        return None


def test_get_retries_after_connection_reset_without_replaying_mutations(monkeypatch):
    common = _load("qa_common_transport_hotfix", "local_qa_common.py")
    outcomes = [requests.ConnectionError("reset"), _Response({"week": 26})]
    created = []

    def session_factory():
        session = _Session(outcomes)
        created.append(session)
        return session

    monkeypatch.setattr(common.requests, "Session", session_factory)
    monkeypatch.setattr(common.time, "sleep", lambda _seconds: None)
    client = common.ApiClient("http://localhost/api", transport_retries=2)
    assert client.get("/game/state/test") == {"week": 26}
    assert sum(session.calls for session in created) == 2


def test_post_transport_failure_is_not_retried(monkeypatch):
    common = _load("qa_common_no_post_retry", "local_qa_common.py")
    outcomes = [requests.ConnectionError("reset"), _Response({"duplicated": True})]
    created = []

    def session_factory():
        session = _Session(outcomes)
        created.append(session)
        return session

    monkeypatch.setattr(common.requests, "Session", session_factory)
    client = common.ApiClient("http://localhost/api", transport_retries=4)
    try:
        client.post("/money/spend", {"amount": 100})
    except RuntimeError as exc:
        assert "apos 1 tentativa" in str(exc)
    else:
        raise AssertionError("POST não idempotente não pode ser repetido automaticamente")
    assert sum(session.calls for session in created) == 1


def test_failed_cases_are_not_reused_as_completed_checkpoint(tmp_path, monkeypatch):
    qa = _load("economy_runtime_checkpoint_hotfix", "local_economy_runtime_qa.py")
    checkpoint = tmp_path / "checkpoint.json"
    monkeypatch.setattr(qa, "CHECKPOINT_PATH", checkpoint)
    checkpoint.write_text(
        json.dumps(
            {
                "model_version": qa.MODEL_VERSION,
                "mode": "standard",
                "completed": {
                    "bad:26": {"status": "FAIL"},
                    "good:26": {"status": "PASS"},
                },
            }
        ),
        encoding="utf-8",
    )
    loaded = qa._load_checkpoint("standard")
    assert "bad:26" not in loaded["completed"]
    assert loaded["completed"]["good:26"]["status"] == "PASS"


def test_failed_runtime_rows_do_not_claim_zero_economy_or_ledger_success():
    qa = _load("economy_runtime_report_hotfix", "local_economy_runtime_qa.py")
    payload = {
        "model_version": qa.MODEL_VERSION,
        "mode": "quick",
        "status": "FAIL",
        "api_base": "http://localhost/api",
        "runtime_seconds": 1,
        "results": [
            {
                "status": "FAIL",
                "scenario_label": "Teste",
                "horizon_weeks": 26,
                "metrics": {},
                "errors": ["connection reset"],
            }
        ],
        "findings": qa._aggregate_findings(
            [{"status": "FAIL", "metrics": {}, "final": {}, "horizon_weeks": 26}]
        ),
    }
    report = qa._report_markdown(payload)
    assert "| — | — | — |" in report
    assert "Ledger reconciliou" not in "\n".join(payload["findings"])
    assert "falharam antes da captura final" in "\n".join(payload["findings"])


def test_master_and_delivery_read_separate_economy_stage_status(tmp_path, monkeypatch):
    master = _load("master_report_economy_stage_hotfix", "local_master_qa_report.py")
    bundle = _load("delivery_bundle_economy_stage_hotfix", "local_qa_delivery_bundle.py")
    fake_root = tmp_path
    status = fake_root / "docs" / "qa" / "logs" / "LATEST_ECONOMY_QA_STAGE_STATUS.json"
    status.parent.mkdir(parents=True)
    status.write_text(
        json.dumps({"foundation_exit": 0, "runtime_exit": 1}),
        encoding="utf-8",
    )
    monkeypatch.setattr(master, "ROOT", fake_root)
    monkeypatch.setattr(bundle, "ROOT", fake_root)
    assert master.economy_stage_exits("economy_quick", 1, 1) == (0, 1)
    assert bundle.economy_stage_exits("economy_quick", 1, 1) == (0, 1)
