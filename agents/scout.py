"""Scout 趨勢選題 Agent — trend candidates scored by rubric.

Scoring is real and deterministic. Trend *collection* (IG search etc.)
is injected by the caller as candidate dicts; this agent does not
scrape anything itself.
"""
from .base import AgentSpec, BaseAgent, HandoffMessage, register

SPEC = AgentSpec(
    name="scout", title="趨勢選題 Agent",
    mission="從趨勢候選中初篩出值得做、做得對的題目；不追流量犧牲正確性。",
    inputs=("candidates[{topic, demand, fun, verifiable, risk}] (each 1-5)",),
    outputs=("ranked candidates with total score", "selected topic"),
    tools_allowed=("trend search (injected)", "topic_classifier"),
    escalation="全部候選總分 < 12 或風險分 <= 2 時，交人類決定是否換題。",
)

CRITERIA = ("demand", "fun", "verifiable", "risk")  # risk: 5 = safest
MIN_TOTAL = 12


def score_candidate(c: dict) -> int:
    total = 0
    for key in CRITERIA:
        value = c.get(key)
        if not isinstance(value, int) or not 1 <= value <= 5:
            raise ValueError(f"{key} must be int 1-5, got {value!r}")
        total += value
    return total


class ScoutAgent(BaseAgent):
    spec = SPEC

    def run(self, message: HandoffMessage) -> HandoffMessage:
        candidates = message.payload.get("candidates") or []
        if not candidates:
            return self.reply(message, "orchestrator", {},
                              status="needs_human", notes="no candidates")
        ranked = sorted(
            ({**c, "total": score_candidate(c)} for c in candidates),
            key=lambda c: c["total"], reverse=True,
        )
        best = ranked[0]
        if best["total"] < MIN_TOTAL or best["risk"] <= 2:
            return self.reply(message, "orchestrator", {"ranked": ranked},
                              status="needs_human",
                              notes="best candidate below threshold")
        return self.reply(message, "verifier",
                          {**message.payload, "ranked": ranked, "selected": best})


register(ScoutAgent())
