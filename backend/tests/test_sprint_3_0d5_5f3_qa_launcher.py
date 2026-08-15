from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_principal_bat_keeps_f3_projects_qa_focused_and_separate_from_economy():
    bat = read("QA_PRINCIPAL.bat")
    assert "[5] Albuns/EPs F3 - regressao focada + stress de catalogo" in bat
    assert 'QA_PROFILE=release_projects_f3' in bat
    assert 'project_track_truth_qa.py" --iterations 5000' in bat
    f3_block = bat.split(":MODE_TARGET_PROJECTS_F3", 1)[1].split(":MODE_TARGET_BILLBOWL_F4", 1)[0]
    assert "run_f2_gate_qa.py" not in f3_block
    assert "local_performance_qa.py" not in f3_block


def test_principal_bat_exposes_fast_billbowl_f4_profile():
    bat = read("QA_PRINCIPAL.bat")
    assert "[6] Billbowl F4 - contratos + 3 advance-week + performance rapida" in bat
    assert 'QA_PROFILE=billbowl_f4' in bat
    assert 'billbowl_fast_qa.py" --api-base %API_BASE% --weeks 3' in bat
    assert "test_sprint_3_0d5_5f4_billbowl_readonly_performance.py" in bat


def test_master_and_bundle_include_project_and_billbowl_evidence():
    master = read("dev_tools/local_qa/scripts/local_master_qa_report.py")
    bundle = read("dev_tools/local_qa/scripts/local_qa_delivery_bundle.py")
    for source in (master, bundle):
        assert "release_projects_f3" in source
        assert "LATEST_PROJECT_TRACK_TRUTH_QA.md" in source
        assert "LATEST_PROJECT_TRACK_TRUTH_QA.json" in source
        assert "billbowl_f4" in source
        assert "LATEST_BILLBOWL_FAST_QA.md" in source
        assert "LATEST_BILLBOWL_FAST_QA.json" in source


def test_readme_tells_user_exact_billbowl_menu_path_and_zip_to_send():
    readme = read("QA_README.txt")
    assert "escolha [2] e depois [6]" in readme
    assert "RISING_STAR_QA_DIRECIONADO.zip" in readme
    assert "Não executa mais o Gate F2 econômico completo" in readme


def test_project_truth_runner_supports_json_and_markdown_outputs():
    runner = read("dev_tools/local_qa/scripts/project_track_truth_qa.py")
    assert 'parser.add_argument("--markdown-output", type=Path)' in runner
    assert "args.markdown_output.write_text" in runner


def test_release_playlist_http_contract_matches_current_editorial_architecture():
    source = read("backend/tests/test_releases_playlists.py")
    for obsolete in ("ed-rapcaviar", "ed-mint", "ed-rnb-x", "ed-rock-classics", "ed-feel-good", "ed-night-rider"):
        assert obsolete not in source
    assert '"pl-global-hot-100": "ed-todays-top"' in source
    assert 'assert pl.get("id") == canonical_id' in source
    assert 'not guaranteed a premium slot' in source
