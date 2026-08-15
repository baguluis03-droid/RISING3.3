from pathlib import Path
import importlib
import sys

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "dev_tools/local_qa/scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))



def test_rotation_qa_uses_a_dedicated_week_one_save_and_observed_weeks() -> None:
    src = (ROOT / "dev_tools/local_qa/scripts/local_backend_qa.py").read_text(encoding="utf-8")
    assert 'TEST_PLAYLIST_ROTATION_QA_' in src
    assert '"purpose": "isolated_exact_week_playlist_rotation"' in src
    assert '"requested_week": cp, "observed_week": observed_week' in src
    assert 'row = [observed_week]' in src
    assert 'Fresh isolated save started at week 1.' in src


def test_visual_qa_attributes_and_hard_fails_raw_view_text() -> None:
    src = (ROOT / "dev_tools/local_qa/scripts/local_visual_qa.py").read_text(encoding="utf-8")
    assert '"qa_step": console_context.get("step", "unknown")' in src
    assert '"page_url": console_context.get("url", "")' in src
    assert '"Console raw text-node regression"' in src
    assert '"fail"' in src


def test_view_backed_wrappers_normalize_primitive_children() -> None:
    ui = (ROOT / "frontend/src/ui.tsx").read_text(encoding="utf-8")
    shell = (ROOT / "frontend/components/social/_shell.tsx").read_text(encoding="utf-8")
    contract = (ROOT / "frontend/components/social/messages/ContractModal.tsx").read_text(encoding="utf-8")
    assert 'export function normalizeViewChildren' in ui
    assert '{normalizeViewChildren(children)}' in ui
    assert '{normalizeViewChildren(action)}' in ui
    assert '{normalizeViewChildren(children)}' in shell
    assert '{normalizeViewChildren(children)}' in contract


def test_2_8a2_version_and_documentation() -> None:
    backend_version = (ROOT / "backend/app_version.py").read_text(encoding="utf-8")
    frontend_version = (ROOT / "frontend/src/version.ts").read_text(encoding="utf-8")
    assert 'APP_VERSION = "3.0C2"' in backend_version
    assert 'APP_VERSION = "3.0C2"' in frontend_version
    history = (ROOT / "docs/VERSION_HISTORY.md").read_text(encoding="utf-8")
    assert history.startswith("# Rising Star: Music Mogul — Version History")
    assert "## 3.0A" in history
    assert (ROOT / "docs/SPRINT_2_8A2_EXACT_WEEK_QA_RNW_TEXT_CLEANUP.md").exists()


def test_rotation_capture_advances_to_exact_observed_weeks(monkeypatch) -> None:
    qa = importlib.import_module("local_backend_qa")

    class FakeApi:
        week = 1

        def get(self, path: str):
            if path.startswith("/world/playlist-library/"):
                return {"playlists": [
                    {"id": "ed-on-the-rise", "name": "On The Rise"},
                    {"id": "ed-viral-hits", "name": "Viral Hits"},
                ]}
            if path.startswith("/world/playlist/"):
                playlist_id = path.split("/world/playlist/", 1)[1].split("?", 1)[0]
                return {"tracks": [{
                    "title": f"{playlist_id}-week-{self.week}",
                    "artist": f"Artist {self.week}",
                }]}
            raise AssertionError(path)

    api = FakeApi()
    monkeypatch.setattr(qa, "get_state", lambda _api, _aid: {"state": {"week": api.week}})
    monkeypatch.setattr(qa, "get_game_state", lambda payload: payload["state"])
    monkeypatch.setattr(qa, "advance_weeks", lambda _api, _aid, count: setattr(api, "week", api.week + count))

    raw = {}
    checks = []
    rows = qa.capture_playlist_rotation(api, "rotation-save", raw, checks)

    assert [row[0] for row in rows] == [1, 4, 8, 14]
    assert [row["observed_week"] for row in raw["playlist_rotation_checkpoint_audit"]] == [1, 4, 8, 14]
    assert all(row["ok"] for row in raw["playlist_rotation_checkpoint_audit"])
    assert not [check for check in checks if check.status == "fail"]
