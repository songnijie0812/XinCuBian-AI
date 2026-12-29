"""XinCuBian multi-agent package: 1 orchestrator + 5 specialized agents.

Importing this package registers every agent in agents.base.REGISTRY.
See docs/MULTI_AGENT.md for the architecture.
"""
from .base import REGISTRY, AgentSpec, BaseAgent, HandoffMessage, agent_names
from . import scout, verifier, creator, reviewer, publisher, orchestrator  # noqa: F401

__all__ = ["REGISTRY", "AgentSpec", "BaseAgent", "HandoffMessage", "agent_names"]
