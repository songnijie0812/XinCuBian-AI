"""Creator 創作 Agent — storyboard schema validation is real;
script/video generation needs an external model and is an honest stub.
"""
from .base import AgentSpec, BaseAgent, HandoffMessage, register

SPEC = AgentSpec(
    name="creator", title="創作 Agent",
    mission="把查證過的事實做成中越雙語短劇；前三秒有 hook，結尾吉祥物提問。",
    inputs=("selected topic", "verified claims", "reviewer feedback (optional)"),
    outputs=("storyboard.json {scenes[{visual, zh, vi, seconds}], caption}"),
    tools_allowed=("LLM (injected generator)", "character_memory (mascot)",
                   "media_engine"),
    escalation="生成走樣（吉祥物不一致）重生成；兩次仍失敗交人類。",
)

SCENE_FIELDS = ("visual", "zh", "vi", "seconds")


def validate_storyboard(board: dict) -> list:
    """Return list of schema errors; empty = valid."""
    errors = []
    scenes = board.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        return ["scenes must be a non-empty list"]
    for i, scene in enumerate(scenes):
        for f in SCENE_FIELDS:
            if f not in scene or scene[f] in ("", None):
                errors.append(f"scene {i}: missing {f}")
        if isinstance(scene.get("seconds"), (int, float)) and scene["seconds"] <= 0:
            errors.append(f"scene {i}: seconds must be > 0")
    if not board.get("caption"):
        errors.append("caption is required")
    last = scenes[-1]
    if not last.get("mascot"):
        errors.append("final scene must feature the mascot (docs/MASCOT.md)")
    return errors


class CreatorAgent(BaseAgent):
    spec = SPEC

    def __init__(self, generator=None):
        # generator(payload) -> storyboard dict. Injected LLM wrapper.
        # None = honest stub: refuses instead of fabricating a script.
        self.generator = generator

    def run(self, message: HandoffMessage) -> HandoffMessage:
        board = message.payload.get("storyboard")
        if board is None:
            if self.generator is None:
                return self.reply(message, "orchestrator", {},
                                  status="needs_human",
                                  notes="no generator injected (stub); "
                                        "provide storyboard or LLM generator")
            board = self.generator(message.payload)
        errors = validate_storyboard(board)
        if errors:
            return self.reply(message, "creator", {"errors": errors},
                              status="rejected", notes="storyboard schema invalid")
        return self.reply(message, "reviewer",
                          {**message.payload, "storyboard": board})


register(CreatorAgent())
