"""Reviewer 審核 Agent — soul.md compliance checklist.

Can reject back to Creator. The Orchestrator caps the loop at 2
rejections, then escalates to a human (see orchestrator.MAX_REVIEW_LOOPS).
"""
from .base import AgentSpec, BaseAgent, HandoffMessage, register
from .creator import validate_storyboard

SPEC = AgentSpec(
    name="reviewer", title="審核 Agent",
    mission="守住正確、文化尊重與品牌規範；不合格退回創作，不將就發布。",
    inputs=("storyboard", "verified claims"),
    outputs=("approve / reject + checklist results"),
    tools_allowed=("soul.md checklist (this module)",),
    escalation="退回 2 次仍不合格，或涉及文化敏感判斷時交人類審核者。",
)

# Stereotype / mockery markers that must never appear (soul.md: 不以國籍、
# 文化、族群或弱勢身分作為嘲笑對象).
BANNED = ("外勞", "越南妹", "假結婚", "洗人口")


def checklist(board: dict) -> list:
    """Return failed checks; empty = pass."""
    fails = list(validate_storyboard(board))
    text = " ".join(
        str(s.get(k, "")) for s in board.get("scenes", []) for k in ("zh", "vi")
    ) + str(board.get("caption", ""))
    for word in BANNED:
        if word in text:
            fails.append(f"banned stereotype term: {word}")
    total = sum(s.get("seconds", 0) for s in board.get("scenes", [])
                if isinstance(s.get("seconds"), (int, float)))
    if total and not 10 <= total <= 60:
        fails.append(f"duration {total}s outside 10-60s Reel range")
    return fails


class ReviewerAgent(BaseAgent):
    spec = SPEC

    def run(self, message: HandoffMessage) -> HandoffMessage:
        board = message.payload.get("storyboard") or {}
        fails = checklist(board)
        if fails:
            return self.reply(message, "creator",
                              {**message.payload, "review_fails": fails},
                              status="rejected",
                              notes="; ".join(fails))
        return self.reply(message, "orchestrator",
                          {**message.payload, "review": "approved"})


register(ReviewerAgent())
