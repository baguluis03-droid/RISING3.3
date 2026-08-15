"""Foundation contract for Rising Star system agents.

Sprint 2.1G intentionally adds a small, testable contract instead of moving
large gameplay systems at once. Future agents (Streamify, Listener, Space,
Billbowl, Press, NPC, Events, Labels, Tour, Manager, Awards) should use this
shape or a compatible one when making decisions that depend on artist/release
reality.

Rules:
- Core Reality Engine is the authority for reality/stage/hype/value/reach.
- Agents interpret that reality for their own system and return reasons.
- Agents should be deterministic and QA-readable.
- Agents should not mutate saves or call online LLMs directly.
- Optional LLM text polish can happen after an agent has already decided what
  happened, with offline fallback templates.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping


CONTRACT_VERSION = "2.1G-agent-contract"


class AgentAuthority(str, Enum):
    """Decision authority levels used in QA/debug metadata."""

    CORE_REQUIRED = "core_required"
    CORE_DERIVED = "core_derived"
    SYSTEM_LOCAL = "system_local"
    TEXT_ONLY = "text_only"


@dataclass(frozen=True)
class AgentInputContext:
    """Common context shape passed into a system agent.

    `core_snapshot` should contain values derived from
    backend/core_reality_engine.py when the decision depends on reality.
    The other dictionaries are intentionally generic so each system can evolve
    without forcing a huge shared schema too early.
    """

    agent_name: str
    artist_id: str | None = None
    release_id: str | None = None
    week: int | None = None
    core_snapshot: Mapping[str, Any] = field(default_factory=dict)
    system_context: Mapping[str, Any] = field(default_factory=dict)
    request_context: Mapping[str, Any] = field(default_factory=dict)

    def requires_core(self) -> bool:
        """Return True when the context already carries Core-derived data."""

        return bool(self.core_snapshot)


@dataclass(frozen=True)
class AgentDebugTrace:
    """QA-friendly trace attached to every important agent decision."""

    agent_name: str
    contract_version: str = CONTRACT_VERSION
    core_stage: str | None = None
    core_version: str | None = None
    authority: AgentAuthority = AgentAuthority.CORE_DERIVED
    signals: Mapping[str, Any] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "agent_name": self.agent_name,
            "contract_version": self.contract_version,
            "core_stage": self.core_stage,
            "core_version": self.core_version,
            "authority": self.authority.value,
            "signals": dict(self.signals),
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True)
class AgentDecision:
    """Standard output shape for a system-agent decision."""

    agent_name: str
    decision_type: str
    decision: str
    allowed: bool = True
    score: float | None = None
    reasons: tuple[str, ...] = ()
    debug: AgentDebugTrace | None = None
    payload: Mapping[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "agent_name": self.agent_name,
            "decision_type": self.decision_type,
            "decision": self.decision,
            "allowed": self.allowed,
            "score": self.score,
            "reasons": list(self.reasons),
            "debug": self.debug.as_dict() if self.debug else None,
            "payload": dict(self.payload),
        }


def build_agent_decision(
    *,
    context: AgentInputContext,
    decision_type: str,
    decision: str,
    allowed: bool = True,
    score: float | None = None,
    reasons: list[str] | tuple[str, ...] | None = None,
    payload: Mapping[str, Any] | None = None,
    authority: AgentAuthority = AgentAuthority.CORE_DERIVED,
) -> AgentDecision:
    """Build a QA-readable agent decision from shared context.

    This helper does not calculate gameplay by itself. It only standardizes the
    return shape so future systems do not invent incompatible debug metadata.
    """

    core = dict(context.core_snapshot or {})
    debug = AgentDebugTrace(
        agent_name=context.agent_name,
        core_stage=core.get("stage") or core.get("core_reality_stage"),
        core_version=core.get("core_version") or core.get("model_version"),
        authority=authority,
        signals={
            "artist_id": context.artist_id,
            "release_id": context.release_id,
            "week": context.week,
            "has_core_snapshot": bool(core),
        },
    )
    return AgentDecision(
        agent_name=context.agent_name,
        decision_type=decision_type,
        decision=decision,
        allowed=allowed,
        score=score,
        reasons=tuple(reasons or ()),
        debug=debug,
        payload=dict(payload or {}),
    )


def validate_agent_decision(decision: AgentDecision) -> list[str]:
    """Return non-fatal contract warnings for tests, QA and future tooling."""

    warnings: list[str] = []
    if not decision.agent_name:
        warnings.append("agent_name_missing")
    if not decision.decision_type:
        warnings.append("decision_type_missing")
    if not decision.decision:
        warnings.append("decision_missing")
    if not decision.reasons:
        warnings.append("reasons_missing")
    if decision.debug is None:
        warnings.append("debug_missing")
    elif decision.debug.contract_version != CONTRACT_VERSION:
        warnings.append("contract_version_mismatch")
    return warnings
