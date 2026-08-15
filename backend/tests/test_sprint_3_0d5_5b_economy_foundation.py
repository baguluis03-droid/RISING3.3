from pathlib import Path
import json
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"backend"))
from economy_catalog import get_economy_catalog, category_exists
from system_agents.economy_agent import assess_transaction

def test_catalog_has_required_domains_and_horizons():
 c=get_economy_catalog()
 assert c["version"]=="3.0D5.5F5C-economy-catalog-v4"
 assert c["qa_horizons_weeks"]==[26,52,156,260]
 assert c["audit_targets"]["recording"]["legendary_package"]["current"] == 250000
 assert c["audit_targets"]["release_marketing"]["reference_tiers"][-1] == 680000

def test_economy_agent_is_pure_and_flags_unaffordable():
 r=assess_transaction(balance=5000,amount=32000,category="recording_cost",income=False)
 assert r["affordable"] is False
 assert r["risk"]=="unaffordable"
 assert r["balance_after"]==-27000

def test_unknown_category_is_rejected():
 assert not category_exists("magic_money")
 assert assess_transaction(balance=1000,amount=10,category="magic_money",income=False)["valid_category"] is False

def test_qa_launcher_exposes_economy_profile():
 text=(ROOT/"QA_PRINCIPAL.bat").read_text(encoding="utf-8",errors="ignore")
 assert "Economia" in text
 assert "run_economy_qa.py" in text
 assert (ROOT/"dev_tools/local_qa/scripts/local_economy_qa.py").exists()


def test_d5_5c_release_metadata_and_launcher_guard_are_aligned():
 package=json.loads((ROOT/"frontend/package.json").read_text(encoding="utf-8"))
 lock=json.loads((ROOT/"frontend/package-lock.json").read_text(encoding="utf-8"))
 app=json.loads((ROOT/"frontend/app.json").read_text(encoding="utf-8"))["expo"]
 launcher=(ROOT/"frontend/scripts/verify-launcher-package.js").read_text(encoding="utf-8")
 build_gate=(ROOT/"frontend/scripts/check-build-config.js").read_text(encoding="utf-8")
 backend_version=(ROOT/"backend/app_version.py").read_text(encoding="utf-8")
 frontend_version=(ROOT/"frontend/src/version.ts").read_text(encoding="utf-8")
 assert package["version"]==lock["version"]==lock["packages"][""]["version"]==app["version"]=="3.0.67"
 assert app["ios"]["buildNumber"]=="67"
 assert app["android"]["versionCode"]==67
 assert "version: '3.0.67'" in launcher
 assert "checkpoint F6D2.5 Home Visual Preview" in launcher
 assert "pkg.version === '3.0.67'" in build_gate
 assert "APP_VERSION = \"3.0D5.5E\"" in backend_version
 assert 'APP_VERSION = "3.0D5.5F6D3.2"' in frontend_version


def test_economy_qa_windows_runner_is_persistent_and_logged():
    bat=(ROOT/"QA_PRINCIPAL.bat").read_text(encoding="utf-8",errors="ignore")
    runner=ROOT/"dev_tools/local_qa/scripts/run_economy_qa.py"
    bundle=(ROOT/"dev_tools/local_qa/scripts/local_qa_delivery_bundle.py").read_text(encoding="utf-8")
    assert runner.exists()
    assert "CHECK_ECONOMY_RUNTIME" in bat
    assert "run_economy_qa.py" in bat
    assert "A janela permanecera aberta" in bat
    assert "LATEST_ECONOMY_QA_CONSOLE.log" in bat
    assert "LATEST_ECONOMY_QA_REPORT.md" in bundle
    assert "LATEST_ECONOMY_QA_CONSOLE.log" in bundle


def test_targeted_choice_captures_exact_selection_before_goto():
    bat=(ROOT/"QA_PRINCIPAL.bat").read_text(encoding="utf-8",errors="ignore")
    assert 'set "TARGET_SELECTION=!ERRORLEVEL!"' in bat
    assert 'if "!TARGET_SELECTION!"=="4" goto MODE_TARGET_ECONOMY' in bat
