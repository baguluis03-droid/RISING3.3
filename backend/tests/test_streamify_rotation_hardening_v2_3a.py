from pathlib import Path

import streamify_playlist_lifecycle as life

ROOT = Path(__file__).resolve().parents[2]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_headline_rotation_policy_enabled_for_viral_and_discovery():
    for pid in ("ed-viral-hits", "ed-fresh-finds", "ed-on-the-rise", "ed-pop-rising"):
        policy = life.headline_rotation_policy(pid)
        assert policy["enabled"] is True
        assert policy["candidate_pool"] >= 7
        assert policy["model"] in {"2.3A-headline-rotation-hardening", "2.6A-headline-round-robin-lock-v1"}


def test_headline_rotation_policy_not_enabled_for_premium_hit_shelf():
    policy = life.headline_rotation_policy("ed-todays-top")
    assert policy["enabled"] is False
    assert policy["model"] in {"2.3A-headline-rotation-hardening", "2.6A-headline-round-robin-lock-v1"}


def test_streamify_router_applies_headline_rotation_after_diversity():
    router = read("backend/streamify_router.py")
    assert "def _apply_headline_rotation_hardening" in router
    assert "out_items = _apply_headline_rotation_hardening(" in router
    assert "candidate_source=items" not in router
    assert "deterministic_round_robin_bucket" in router


def test_qa_stress_expands_cross_app_coverage():
    qa = read("dev_tools/local_qa/scripts/local_backend_qa.py")
    assert "def run_cross_app_extreme_qa" in qa
    assert "Extreme Cross-App — Billbowl charts" in qa
    assert "Space feed" in qa and "Extreme Cross-App — {label}" in qa
    assert "Skills options" in qa
    assert "Extreme Cross-App — market/core fields" in qa
    assert "run_cross_app_extreme_qa(api, aid, raw, checks)" in qa


def test_versions_are_at_least_2_3a_family():
    # Later sprints in the 2.3 line are allowed to bump the app version while
    # preserving 2.3A headline rotation hardening.
    backend_version = read("backend/app_version.py")
    frontend_version = read("frontend/src/version.ts")
    package_version = read("frontend/package.json")
    assert any(f'APP_VERSION = "{v}' in backend_version for v in ('2.3', '2.4', '2.5', '2.6', '2.7', '2.8', '3.', '4.'))
    assert any(f'APP_VERSION = "{v}' in frontend_version for v in ('2.3', '2.4', '2.5', '2.6', '2.7', '2.8', '3.', '4.'))
    assert any(f'"version": "{v}' in package_version for v in ('2.3', '2.4', '2.5', '2.6', '2.7', '2.8', '3.', '4.'))


def test_server_py_still_untouched_by_agent_hardening():
    server = read("backend/server.py")
    assert "headline_rotation" not in server
    assert "streamify_agent" not in server
