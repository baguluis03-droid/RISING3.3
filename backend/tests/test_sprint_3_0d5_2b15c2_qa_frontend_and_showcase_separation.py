from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_festival_catalog_contains_only_festival_surface():
    events = (ROOT / "frontend/app/events.tsx").read_text(encoding="utf-8")
    assert 'row?.event_type === "festival" || Boolean(row?.annual_festival) || Boolean(row?.festival)' in events
    assert 'row.event_type !== "festival"' not in events
    assert "Palcos em ascensão" not in events
    assert "Showcase de contratos" not in events
    assert "CareerRows rows={festivalCareerRows}" in events
    assert ".filter(isFestivalEvent)" in events


def test_showcases_and_clubs_remain_separate_from_festivals_inside_the_unified_work_hub():
    circuit = (ROOT / "frontend/app/live-circuit.tsx").read_text(encoding="utf-8")
    work = (ROOT / "frontend/app/work.tsx").read_text(encoding="utf-8")
    career = (ROOT / "frontend/app/(tabs)/career.tsx").read_text(encoding="utf-8")
    assert '<Redirect href="/work?tab=showcases" />' in circuit
    assert 'testID="work-showcases-ready"' in work
    assert 'row?.event_type !== "festival" && !row?.annual_festival && !row?.festival' in work
    assert 'testID="career-open-live-circuit"' not in career
    assert 'router.push("/live-circuit")' not in career
    assert "Minha carreira nos showcases" in work
    assert "circuitCareerRows" in work


def test_full_qa_runs_frontend_before_backend_and_never_short_circuits_between_suites():
    bat = (ROOT / "QA_PRINCIPAL.bat").read_text(encoding="utf-8")
    visual_pos = bat.index("local_visual_qa.py")
    backend_pos = bat.index("local_backend_qa.py")
    assert visual_pos < backend_pos
    assert "set \"VISUAL_EXIT=!ERRORLEVEL!\"" in bat
    assert "set \"BACKEND_EXIT=!ERRORLEVEL!\"" in bat
    assert "goto RUN_BACKEND" in bat
    assert "local_master_qa_report.py" in bat


def test_backend_qa_accepts_current_monumentum_truth_and_schedule_versions():
    qa = (ROOT / "dev_tools/local_qa/scripts/local_backend_qa.py").read_text(encoding="utf-8")
    assert 'accepted_truth_prefixes = ("3.0D1-", "3.0D5.2B15-")' in qa
    assert 'accepted_schedule_prefixes = ("3.0D1-", "3.0D5.2B15-")' in qa
    assert "truth_ok = truth_version.startswith(accepted_truth_prefixes)" in qa
    assert "schedule_version.startswith(accepted_schedule_prefixes)" in qa
