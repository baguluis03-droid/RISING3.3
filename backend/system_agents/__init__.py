"""Shared system-agent contract helpers for Rising Star.

System agents are deterministic interpreter layers that consult the Core
Reality Engine and return decisions with QA-friendly reasons/debug metadata.
They are not routers, not LLM wrappers, and not save-mutating services.
"""

from .agent_contract import (
    AgentDecision,
    AgentInputContext,
    AgentAuthority,
    AgentDebugTrace,
    build_agent_decision,
    validate_agent_decision,
)

__all__ = [
    "AgentDecision",
    "AgentInputContext",
    "AgentAuthority",
    "AgentDebugTrace",
    "build_agent_decision",
    "validate_agent_decision",
]
# System agents are intentionally imported explicitly by feature modules.
