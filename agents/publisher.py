"""Publisher 發布 Agent — wraps instagram_publisher; fail-closed.

Publishes ONLY when payload human_confirmed is exactly True.
Token comes from environment/Secrets via InstagramConfig.from_env();
it is never accepted through the handoff payload.
"""
from .base import AgentSpec, BaseAgent, HandoffMessage, register

SPEC = AgentSpec(
    name="publisher", title="發布 Agent",
    mission="只在人類明確核准後，透過 Meta 官方 API 發布；其餘情況一律不發。",
    inputs=("video file/url", "caption", "human_confirmed: bool"),
    outputs=("media_id / permalink or refusal"),
    tools_allowed=("instagram_publisher (Meta Graph API)",),
    escalation="未核准、憑證缺失或 API 錯誤時停下回報，不重試發布。",
)


class PublisherAgent(BaseAgent):
    spec = SPEC

    def __init__(self, publisher=None):
        # Injectable for tests; default builds from env at publish time.
        self._publisher = publisher

    def run(self, message: HandoffMessage) -> HandoffMessage:
        p = message.payload
        if p.get("human_confirmed") is not True:
            return self.reply(message, "orchestrator", {},
                              status="needs_human",
                              notes="human_confirmed is not True; refusing to publish")
        if "access_token" in p or "token" in p:
            return self.reply(message, "orchestrator", {}, status="error",
                              notes="tokens must come from Secrets, not payload")
        publisher = self._publisher
        if publisher is None:
            from instagram_publisher import InstagramConfig, InstagramPublisher
            publisher = InstagramPublisher(InstagramConfig.from_env())
        if p.get("video_file"):
            result = publisher.publish_reel_file(
                video_file=p["video_file"], caption=p.get("caption", ""),
                ai_generated=p.get("is_ai_generated", True))
        else:
            result = publisher.publish_reel(
                video_url=p["video_url"], caption=p.get("caption", ""),
                share_to_feed=p.get("share_to_feed", True),
                ai_generated=p.get("is_ai_generated", True))
        return self.reply(message, "orchestrator", {"publish_result": result})


register(PublisherAgent())
