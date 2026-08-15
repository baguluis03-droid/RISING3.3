from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_early_career_has_one_public_hub_for_work_gigs_and_showcases():
    work = read("frontend/app/work.tsx")
    career = read("frontend/app/(tabs)/career.tsx")
    redirect = read("frontend/app/live-circuit.tsx")

    assert 'testID="work-screen-ready"' in work
    assert 'testID={`work-tab-${id}`}' in work
    assert 'id="gig"' in work
    assert 'id="showcase"' in work
    assert 'id="job"' in work
    assert "candidatura, proposta, contrato, agenda e histórico" in work
    assert "Trabalho, Shows & Showcases" in career
    assert 'testID="career-open-live-circuit"' not in career
    assert 'router.push("/live-circuit")' not in career
    assert '<Redirect href="/work?tab=showcases" />' in redirect


def test_local_festival_like_work_option_is_explicitly_not_a_canonical_festival():
    work = read("frontend/app/work.tsx")
    assert "Palco comunitário local" in work
    assert "Não é candidatura nem participação no sistema oficial de festivais" in work
    assert "festivais permanecem no catálogo oficial" in work


def test_festival_catalog_still_excludes_showcases():
    events = read("frontend/app/events.tsx")
    assert 'row?.event_type === "festival" || Boolean(row?.annual_festival) || Boolean(row?.festival)' in events
    assert "Palcos em ascensão" not in events
    assert "Showcases & Clubes" not in events


def test_billbowl_only_reports_ready_after_editorial_payload_is_rendered():
    billbowl = read("frontend/app/social/billbowl.tsx")
    qa = read("dev_tools/local_qa/scripts/local_visual_qa.py")

    assert 'testID="billbowl-home-ready"' in billbowl
    assert "hasEditorialContent" in billbowl
    assert "O backend respondeu sem conteúdo editorial do Billbowl" in billbowl
    assert '"Billbowl": "billbowl-home-ready"' in qa
    assert 'elif label == "Billbowl" and len(txt) < 900' in qa


def test_visual_qa_covers_unified_showcase_hub_and_legacy_redirect():
    qa = read("dev_tools/local_qa/scripts/local_visual_qa.py")
    assert '("Live Circuit", "/live-circuit"' not in qa
    assert '("Work", "/work", ["Trabalho", "Shows locais", "Showcases"])' in qa
    assert '"Work Showcases & Clubs"' in qa
    assert '"Legacy Live Circuit Redirect"' in qa
    assert "showcases live inside /work" in qa


def test_full_qa_keeps_visual_first_and_collects_both_exit_codes():
    bat = read("QA_PRINCIPAL.bat")
    assert bat.index("local_visual_qa.py") < bat.index("local_backend_qa.py")
    assert 'set "VISUAL_EXIT=!ERRORLEVEL!"' in bat
    assert 'set "BACKEND_EXIT=!ERRORLEVEL!"' in bat


def test_alpha_runtime_qa_harness_covers_26_and_52_week_saves_and_docs_reports():
    script = read("dev_tools/local_qa/scripts/local_alpha_playable_qa.py")
    bat = read("QA_PRINCIPAL.bat")
    assert "for horizon in (26, 52)" in script
    assert 'api.post("/work/start"' in script
    assert "create_song_release" in script
    assert 'api.get(f"/events/{artist_id}")' in script
    assert 'api.get(f"/billbowl/{artist_id}/home")' in script
    assert 'ROOT / "docs" / "qa" / "local_alpha"' in script
    assert "local_alpha_playable_qa.py" in bat
