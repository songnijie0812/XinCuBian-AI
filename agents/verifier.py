"""Verifier 查證 Agent — wraps conflict_detector; fail-closed.

Policy/rights/medical/residency facts MUST carry an official source.
No source, or contradictory claims -> needs_human. Never invents facts.
"""
from .base import AgentSpec, BaseAgent, HandoffMessage, register

SPEC = AgentSpec(
    name="verifier", title="查證 Agent",
    mission="事實正確優於速度；查無官方來源就停，不捏造、不選邊。",
    inputs=("selected topic", "claims[{text, source_url, official}]"),
    outputs=("verified claims + sources", "conflict report"),
    tools_allowed=("evidence_engine", "conflict_detector", "source_manager"),
    escalation="政策/權益/醫療/居留類無官方來源，或主張互相矛盾時交人類。",
)

SENSITIVE = ("policy", "rights", "medical", "residency", "legal")


class VerifierAgent(BaseAgent):
    spec = SPEC

    def run(self, message: HandoffMessage) -> HandoffMessage:
        from conflict_detector import detect_conflicts

        payload = message.payload
        claims = payload.get("claims") or []
        category = (payload.get("selected") or {}).get("category", "daily")

        if category in SENSITIVE:
            official = [c for c in claims if c.get("official") and c.get("source_url")]
            if not official:
                return self.reply(
                    message, "orchestrator", {"selected": payload.get("selected")},
                    status="needs_human",
                    notes=f"sensitive category {category!r} without official source")

        report = detect_conflicts(claims) if claims else {"counts": {}}
        counts = report.get("counts", {})
        if counts.get("contradiction") or counts.get("possible_conflict"):
            return self.reply(message, "orchestrator",
                              {"conflicts": report}, status="needs_human",
                              notes="contradictory claims; human must decide")

        return self.reply(message, "creator",
                          {**payload, "verified_claims": claims,
                           "conflict_counts": counts})


register(VerifierAgent())
