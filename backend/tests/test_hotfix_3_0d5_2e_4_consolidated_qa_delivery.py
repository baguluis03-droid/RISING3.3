from pathlib import Path
import json

from backend.tests.version_test_utils import assert_current_release_alignment

ROOT = Path(__file__).resolve().parents[2]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_current_version_is_synchronized():
    assert_current_release_alignment(ROOT)


def test_single_qa_launcher_generates_one_delivery_folder_and_zip():
    launcher = read("QA_PRINCIPAL.bat")
    assert "local_qa_delivery_bundle.py" in launcher
    assert "docs\\qa\\ENTREGA_CHATGPT" in launcher
    assert "RISING_STAR_QA_COMPLETO.zip" in launcher
    assert 'start "Rising Star - Entrega ChatGPT"' in launcher
    bats = sorted(path.name for path in ROOT.glob("*.bat"))
    assert bats == ["QA_PRINCIPAL.bat", "start_rising_local.bat"]


def test_delivery_bundle_has_every_expected_report_type():
    bundle = read("dev_tools/local_qa/scripts/local_qa_delivery_bundle.py")
    for required in [
        "LATEST_MASTER_QA_REPORT.md",
        "LATEST_MASTER_QA_REPORT.json",
        "LATEST_FRONTEND_BUILD_GATE.md",
        "LATEST_FRONTEND_BUILD_GATE.json",
        "LATEST_FRONTEND_BUILD_GATE.log",
        "LATEST_OFFLINE_PYTEST.xml",
        "LATEST_VISUAL_QA_REPORT.md",
        "LATEST_VISUAL_QA_REPORT.json",
        "LATEST_BACKEND_QA_REPORT.md",
        "LATEST_BACKEND_QA_REPORT.json",
        "LATEST_ALPHA_PLAYABLE_QA.md",
        "LATEST_ALPHA_PLAYABLE_QA.json",
        "QA_DELIVERY_MANIFEST.json",
        "RELATORIOS_AUSENTES.txt",
        "RISING_STAR_QA_COMPLETO.zip",
    ]:
        assert required in bundle


def test_master_report_reads_versions_instead_of_hardcoding_previous_release():
    master = read("dev_tools/local_qa/scripts/local_master_qa_report.py")
    assert "current_versions()" in master
    assert '"3.0D5.2E.2"' not in master
    assert '"3.0D5.2E.3"' not in master
    assert '"3.0.34"' not in master
    assert '"3.0.35"' not in master
    assert "delivery_zip" in master
