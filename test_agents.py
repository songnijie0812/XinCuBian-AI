"""Offline tests for the multi-agent package (no network, no tokens)."""
import unittest

from agents import REGISTRY, HandoffMessage, agent_names
from agents.orchestrator import MAX_REVIEW_LOOPS, OrchestratorAgent
from agents.publisher import PublisherAgent
from agents.scout import score_candidate

GOOD_BOARD = {
    "caption": "你是哪裡人？留言告訴我",
    "scenes": [
        {"visual": "night market", "zh": "妹妹，妳是哪裡人啊？",
         "vi": "Em là người ở đâu vậy?", "seconds": 5},
        {"visual": "mascot ending", "zh": "你會怎麼回答？",
         "vi": "Bạn sẽ trả lời thế nào?", "seconds": 4, "mascot": True},
        {"visual": "balcony", "zh": "這裡也是我的家。",
         "vi": "Đây cũng là nhà của tôi.", "seconds": 6},
    ],
}
# mascot must be final scene for validation
GOOD_BOARD["scenes"] = [GOOD_BOARD["scenes"][0], GOOD_BOARD["scenes"][2],
                        GOOD_BOARD["scenes"][1]]

CANDIDATES = [
    {"topic": "被問你是哪裡人", "category": "daily",
     "demand": 5, "fun": 5, "verifiable": 5, "risk": 5},
    {"topic": "冷門題", "category": "daily",
     "demand": 1, "fun": 1, "verifiable": 1, "risk": 1},
]


class TestHandoff(unittest.TestCase):
    def test_roundtrip(self):
        m = HandoffMessage("scout", "verifier", {"a": 1})
        self.assertEqual(HandoffMessage.from_dict(m.to_dict()).payload, {"a": 1})

    def test_invalid_status(self):
        with self.assertRaises(ValueError):
            HandoffMessage("a", "b", {}, status="whatever")


class TestRegistry(unittest.TestCase):
    def test_six_agents(self):
        self.assertEqual(agent_names(), ["creator", "orchestrator", "publisher",
                                         "reviewer", "scout", "verifier"])
        for agent in REGISTRY.values():
            self.assertTrue(agent.spec.mission)
            self.assertTrue(agent.spec.escalation)


class TestScout(unittest.TestCase):
    def test_scoring(self):
        self.assertEqual(score_candidate(CANDIDATES[0]), 20)
        with self.assertRaises(ValueError):
            score_candidate({"demand": 9, "fun": 1, "verifiable": 1, "risk": 1})


class TestPipeline(unittest.TestCase):
    def test_happy_path_stops_at_human_gate(self):
        result = OrchestratorAgent().run_pipeline(
            {"candidates": CANDIDATES, "claims": [], "storyboard": GOOD_BOARD})
        self.assertEqual(result.to_agent, "human")
        self.assertEqual(result.status, "needs_human")
        self.assertIn("awaiting human", result.notes)

    def test_sensitive_without_source_escalates(self):
        cands = [{**CANDIDATES[0], "category": "residency"}]
        result = OrchestratorAgent().run_pipeline(
            {"candidates": cands, "claims": [], "storyboard": GOOD_BOARD})
        self.assertEqual(result.status, "needs_human")
        self.assertIn("official source", result.notes)

    def test_reviewer_loop_cap(self):
        bad = {"caption": "x", "scenes": [
            {"visual": "v", "zh": "外勞", "vi": "x", "seconds": 15,
             "mascot": True}]}
        result = OrchestratorAgent().run_pipeline(
            {"candidates": CANDIDATES, "claims": [], "storyboard": bad})
        self.assertEqual(result.to_agent, "human")
        self.assertIn(f"rejected {MAX_REVIEW_LOOPS + 1} times", result.notes)


class TestPublisherGate(unittest.TestCase):
    def test_fail_closed_without_confirmation(self):
        called = []
        agent = PublisherAgent(publisher=type("P", (), {
            "publish_reel": lambda s, **k: called.append(k)})())
        msg = HandoffMessage("orchestrator", "publisher",
                             {"video_url": "https://example.com/v.mp4"})
        result = agent.run(msg)
        self.assertEqual(result.status, "needs_human")
        self.assertEqual(called, [])

    def test_token_in_payload_rejected(self):
        msg = HandoffMessage("orchestrator", "publisher",
                             {"human_confirmed": True, "access_token": "x"})
        self.assertEqual(PublisherAgent().run(msg).status, "error")


if __name__ == "__main__":
    unittest.main()
