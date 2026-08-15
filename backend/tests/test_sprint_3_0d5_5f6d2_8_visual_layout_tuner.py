import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
import dev_layout_router


def test_f6d28_frontend_tuner_contract_is_present():
    home = (ROOT / "frontend" / "app" / "(tabs)" / "home-preview.tsx").read_text(encoding="utf-8")
    panel = (ROOT / "frontend" / "components" / "dev" / "HomeLayoutTunerPanel.tsx").read_text(encoding="utf-8")
    tuner = (ROOT / "frontend" / "src" / "homeLayoutTuner.ts").read_text(encoding="utf-8")
    api = (ROOT / "frontend" / "src" / "api.ts").read_text(encoding="utf-8")

    assert "home-preview-layout-tuner" in home
    assert "PanResponder.create" in home
    assert "pointDistance" in home
    assert "movement_history" in home
    assert "normalized_layout" in home
    assert "Share.share" in home
    assert "HomeLayoutTunerPanel" in home
    for target in ["background", "identity", "avatar", "resources", "lower_cards", "advance"]:
        assert target in tuner
    assert 'testID={`home-layout-target-${target.id}`}' in panel
    assert "HOME_LAYOUT_TUNER_STORAGE_KEY" in tuner
    assert "exportHomeLayoutTuner" in api
    assert "/dev/layout/home/export" in api


def test_f6d28_backend_export_writes_chatgpt_delivery_json(tmp_path):
    backend_root = tmp_path / "backend"
    backend_root.mkdir(parents=True)
    dev_layout_router.bind_context(root_dir=backend_root)
    report = {
        "kind": "rising-stars-home-layout-tuner",
        "schema_version": 1,
        "sprint": "3.0D5.5F6D3.2",
        "device": {"viewport_width": 390, "viewport_height": 844},
        "layout": {"avatar": {"x": -12, "y": 28, "scale": 0.96, "locked": False}},
        "movement_history": [],
    }
    payload = dev_layout_router.HomeLayoutExportRequest(report=report)
    result = asyncio.run(dev_layout_router.export_home_layout(payload))

    delivery = tmp_path / "docs" / "qa" / "ENTREGA_CHATGPT"
    output = delivery / result["filename"]
    latest = delivery / "LATEST_HOME_LAYOUT_TUNER.json"
    assert result["ok"] is True
    assert output.exists()
    assert latest.exists()
    saved = json.loads(output.read_text(encoding="utf-8"))
    assert saved["layout"]["avatar"]["x"] == -12
    assert len(result["sha256"]) == 64


def test_f6d28_server_registers_dev_layout_router():
    server = (ROOT / "backend" / "server.py").read_text(encoding="utf-8")
    assert "import dev_layout_router" in server
    assert "dev_layout_router.bind_context(root_dir=ROOT_DIR)" in server
    assert "app.include_router(dev_layout_router.router)" in server


def test_f6d28_versions_are_aligned():
    backend_version = (ROOT / "backend" / "app_version.py").read_text(encoding="utf-8")
    frontend_version = (ROOT / "frontend" / "src" / "version.ts").read_text(encoding="utf-8")
    package = json.loads((ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((ROOT / "frontend" / "package-lock.json").read_text(encoding="utf-8"))
    expo = json.loads((ROOT / "frontend" / "app.json").read_text(encoding="utf-8"))["expo"]
    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in backend_version
    assert 'APP_VERSION = "3.0D5.5F6D3.2"' in frontend_version
    assert package["version"] == lock["version"] == lock["packages"][""]["version"] == expo["version"] == "3.0.67"
    assert expo["ios"]["buildNumber"] == "67"
    assert expo["android"]["versionCode"] == 67
