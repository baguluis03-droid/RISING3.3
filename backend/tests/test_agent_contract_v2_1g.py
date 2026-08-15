from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from system_agents.agent_contract import (
    AgentAuthority,
    AgentInputContext,
    CONTRACT_VERSION,
    build_agent_decision,
    validate_agent_decision,
)


def test_build_agent_decision_exports_core_debug_metadata():
    context = AgentInputContext(
        agent_name="streamify_agent",
        artist_id="artist-1",
        release_id="release-1",
        week=12,
        core_snapshot={
            "core_reality_stage": "local",
            "core_version": "2.1A-core",
        },
        system_context={"playlist": "Viral Hits"},
    )

    decision = build_agent_decision(
        context=context,
        decision_type="playlist_pitch",
        decision="reject_low_momentum",
        allowed=False,
        score=0.044,
        reasons=["Viral Hits requires real momentum."],
        payload={"playlist": "Viral Hits"},
        authority=AgentAuthority.CORE_REQUIRED,
    )

    data = decision.as_dict()
    assert data["agent_name"] == "streamify_agent"
    assert data["allowed"] is False
    assert data["score"] == 0.044
    assert data["reasons"] == ["Viral Hits requires real momentum."]
    assert data["debug"]["contract_version"] == CONTRACT_VERSION
    assert data["debug"]["core_stage"] == "local"
    assert data["debug"]["core_version"] == "2.1A-core"
    assert data["debug"]["authority"] == "core_required"
    assert data["payload"]["playlist"] == "Viral Hits"
    assert validate_agent_decision(decision) == []


def test_validate_agent_decision_warns_without_reasons():
    context = AgentInputContext(agent_name="space_agent")
    decision = build_agent_decision(
        context=context,
        decision_type="post_reaction",
        decision="skip_no_signal",
        reasons=[],
        authority=AgentAuthority.SYSTEM_LOCAL,
    )
    warnings = validate_agent_decision(decision)
    assert "reasons_missing" in warnings
