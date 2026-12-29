"""Multi-agent base: handoff protocol, agent spec, registry.

Every inter-agent transfer is a HandoffMessage. Agents never call each
other directly; the Orchestrator routes messages, so every step is
auditable and replayable. See docs/MULTI_AGENT.md.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List

STATUSES = ("ok", "rejected", "needs_human", "error")


@dataclass
class HandoffMessage:
    """The only message type allowed between agents."""

    from_agent: str
    to_agent: str
    payload: Dict[str, Any]
    status: str = "ok"
    task_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    notes: str = ""

    def __post_init__(self) -> None:
        if not self.from_agent or not self.to_agent:
            raise ValueError("from_agent/to_agent are required")
        if self.status not in STATUSES:
            raise ValueError(f"invalid status: {self.status!r}")
        if not isinstance(self.payload, dict):
            raise ValueError("payload must be a dict")

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "HandoffMessage":
        return cls(
            from_agent=data["from_agent"],
            to_agent=data["to_agent"],
            payload=data["payload"],
            status=data.get("status", "ok"),
            task_id=data.get("task_id") or uuid.uuid4().hex[:12],
            notes=data.get("notes", ""),
        )


@dataclass(frozen=True)
class AgentSpec:
    """Role spec ('soul') for one agent. Mirrors docs/MULTI_AGENT.md."""

    name: str            # machine id, e.g. "verifier"
    title: str           # human title, e.g. "查證 Agent"
    mission: str
    inputs: tuple
    outputs: tuple
    tools_allowed: tuple
    escalation: str      # when to hand back to a human


class BaseAgent:
    spec: AgentSpec

    def run(self, message: HandoffMessage) -> HandoffMessage:  # pragma: no cover
        raise NotImplementedError

    def reply(self, message: HandoffMessage, to: str, payload: Dict[str, Any],
              status: str = "ok", notes: str = "") -> HandoffMessage:
        return HandoffMessage(
            from_agent=self.spec.name, to_agent=to, payload=payload,
            status=status, task_id=message.task_id, notes=notes,
        )


REGISTRY: Dict[str, BaseAgent] = {}


def register(agent: BaseAgent) -> BaseAgent:
    REGISTRY[agent.spec.name] = agent
    return agent


def agent_names() -> List[str]:
    return sorted(REGISTRY)
