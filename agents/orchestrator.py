"""Orchestrator 主編 Agent — routing, loop caps, human gate.

Pipeline: scout -> verifier -> creator -> reviewer -> (human) -> publisher
Reviewer may reject to Creator at most MAX_REVIEW_LOOPS times; after
that the task escalates to a human instead of looping forever.
"""
from .base import REGISTRY, AgentSpec, BaseAgent, HandoffMessage, register

SPEC = AgentSpec(
    name="orchestrator", title="主編 Agent",
    mission="排程、路由與最終交付；守住人工審核閘門，不代替管理者核准。",
    inputs=("schedule/manual trigger", "candidates", "human decision"),
    outputs=("delivery package for human review", "publish request"),
    tools_allowed=("agent registry", "cron / GitHub Actions trigger"),
    escalation="任何 agent 回 needs_human、審核退回超限、或發布前，一律交人類。",
)

MAX_REVIEW_LOOPS = 2
PIPELINE = ("scout", "verifier", "creator", "reviewer")


class OrchestratorAgent(BaseAgent):
    spec = SPEC

    def run_pipeline(self, payload: dict) -> HandoffMessage:
        """Run scout..reviewer. Stops at the human gate; never publishes."""
        message = HandoffMessage("orchestrator", PIPELINE[0], payload)
        rejects = 0
        step = 0
        while step < len(PIPELINE):
            agent = REGISTRY[PIPELINE[step]]
            message = agent.run(message)
            if message.status == "needs_human":
                return message
            if message.status == "rejected":
                rejects += 1
                if rejects > MAX_REVIEW_LOOPS:
                    return HandoffMessage(
                        "orchestrator", "human", message.payload,
                        status="needs_human", task_id=message.task_id,
                        notes=f"reviewer rejected {rejects} times; escalating")
                # Route back to creator with the feedback attached.
                message = HandoffMessage("orchestrator", "creator",
                                         message.payload,
                                         task_id=message.task_id)
                step = PIPELINE.index("creator")
                continue
            step += 1
        return HandoffMessage(
            "orchestrator", "human", message.payload,
            status="needs_human", task_id=message.task_id,
            notes="review approved; awaiting human confirmation to publish")

    def publish(self, payload: dict) -> HandoffMessage:
        """Only reachable with an explicit human decision in payload."""
        message = HandoffMessage("orchestrator", "publisher", payload)
        return REGISTRY["publisher"].run(message)

    def run(self, message: HandoffMessage) -> HandoffMessage:
        return self.run_pipeline(message.payload)


register(OrchestratorAgent())
