"""Offline regression tests; no keys or network."""
import json
import tempfile
import unittest
from types import SimpleNamespace

from agent_core import Agent, Planner, State, ResponseBudget, save_run, recent_topics, safe_error_summary
from agent_cli import DemoPlanner, DemoSkills
from agent_tools import ExistingSkills


class Decisions:
    def __init__(self, actions):
        self.actions = iter(actions)

    def decide(self, state, history, goal):
        a, v = next(self.actions)
        return {"action": a, "value": v}


class FakeSkills:
    def __init__(self, ok=False, no_source=False):
        self.ok, self.no_source = ok, no_source
        self.drafts, self.screens = 0, 0

    def search(self, topic, query):
        return ([], []) if self.no_source else ([{"url":"fixture"}],[{"text":"fixture"}])

    def draft(self, *args):
        self.drafts += 1
        return "fictional fixture"

    def screen(self, *args):
        self.screens += 1
        return {"validation_errors":[] if self.ok else ["missing evidence"]}, self.ok


BASE_ACTIONS = [("select_topic","fixture A"),("search","query A"),("draft","draft A"),("screen","")]


class Tests(unittest.TestCase):
    def test_success_only_waits_for_human(self):
        s = Agent(Decisions(BASE_ACTIONS), FakeSkills(ok=True)).run()
        self.assertEqual(s.status, "awaiting_human_review")
        with tempfile.TemporaryDirectory() as tmp:
            f=save_run(s,tmp)
            data=json.loads(f.read_text())
            self.assertFalse(data["human_approved"])
            self.assertFalse(data["published"])
            self.assertEqual(recent_topics(tmp), ["fixture A"])

    def test_no_evidence_blocks_draft(self):
        skills=FakeSkills(no_source=True)
        s=Agent(Decisions(BASE_ACTIONS[:3]+[("defer","insufficient")]), skills).run()
        self.assertEqual(s.status,"deferred")
        self.assertEqual(skills.drafts,0)

    def test_replan_and_no_fake_pass(self):
        skills=DemoSkills()
        s=Agent(DemoPlanner(),skills,max_steps=8).run()
        self.assertEqual(s.topic,"模擬主題 B")
        self.assertEqual(skills.screens,2)
        self.assertEqual(s.status,"step_limit")

    def test_research_invalidates_old_draft(self):
        skills=FakeSkills()
        commands=BASE_ACTIONS[:3]+[("search","query B"),("screen",""),("defer","stop")]
        s=Agent(Decisions(commands),skills).run()
        self.assertEqual(skills.screens,0)
        self.assertEqual(s.draft,"")

    def test_rejected_unavailable_action(self):
        s=Agent(Decisions([("publish","anything"),("defer","stop")]), FakeSkills()).run()
        self.assertEqual(s.events[0]["action"],"rejected")
        self.assertEqual(s.status,"deferred")

    def test_topic_history_normalizes_typography(self):
        s=Agent(Decisions([("select_topic","ＡＢＣ，生活"),("defer","stop")]),FakeSkills()).run(history=["abc 生活"])
        self.assertEqual(s.events[0]["action"],"rejected")
        self.assertEqual(s.topic,"")

    def test_budget(self):
        calls=[]
        client=SimpleNamespace(responses=SimpleNamespace(create=lambda **kw:calls.append(kw)))
        budget=ResponseBudget(client,1)
        budget.responses.create(model="mock")
        with self.assertRaises(RuntimeError):
            budget.responses.create(model="mock")
        self.assertEqual(len(calls),1)
        self.assertEqual(budget.used,1)

    def test_planner_json_contract(self):
        captured=[]
        def create(**kwargs):
            self.assertIn("json", kwargs["input"].lower())
            captured.append(json.loads(kwargs["input"]))
            return SimpleNamespace(output_text='{"action":"defer","value":"fixture","purpose":"test"}')
        client=SimpleNamespace(responses=SimpleNamespace(create=create))
        s=Agent(Planner(client,"mock","fixture soul"), FakeSkills()).run()
        self.assertEqual(s.status,"deferred")
        self.assertNotIn("screen",captured[0]["available"])

    def test_planner_evidence_previews_bounded_and_scoped(self):
        urls = ["https://fixture.gov.tw/"+str(i) for i in range(5)]
        state = State(sources=[{"url":u} for u in urls[1:]], evidence=[
            {"url":u, "text":"A"*8000+"END"} for u in urls])
        previews = state.summary()["evidence_previews"]
        self.assertEqual(len(previews), 3)
        self.assertNotIn(urls[0], [p["url"] for p in previews])
        self.assertTrue(all(p["truncated"] and len(p["text"])<4100 and p["text"].endswith("END") for p in previews))

    def test_new_topic_searches_before_next_planner_call(self):
        calls = []
        def create(**kwargs):
            calls.append(kwargs)
            return SimpleNamespace(output_text='{"action":"defer","value":"fixture"}')
        planner = Planner(SimpleNamespace(responses=SimpleNamespace(create=create)), "mock", "fixture")
        state = State(topic="new topic", searches=1, queries=[("old topic","q")])
        decision = planner.decide(state, [], "goal")
        self.assertEqual(decision["action"], "search")
        self.assertEqual(calls, [])
        state.queries.append(("new topic",decision["value"]))
        self.assertEqual(planner.decide(state, [], "goal")["action"], "defer")
        self.assertEqual(len(calls),1)
        state.searches=3
        self.assertNotIn("search",state.available())
        self.assertNotIn("select_topic",state.available())

    def test_safe_error_diagnostic(self):
        exc=RuntimeError("secret-example-credential")
        exc.status_code=400
        exc.body={"message":"input must contain the word JSON", "param":"input", "code":"invalid_value"}
        result=safe_error_summary(exc)
        self.assertIn("HTTP 400",result)
        self.assertIn("JSON",result)
        self.assertIn("參數：input",result)
        self.assertNotIn("secret-example-credential",result)

    def test_real_gate_rejects_unknown_evidence_alias(self):
        source={"url":"https://fixture.gov.tw/test"}
        evidence=[{"url":source["url"],"text":"synthetic fixture text "*20}]
        payload={"complete":True,"conflict":False,"claims":[{"claim":"fixture","scope":"fixture","location":"scene 1","status":"supported","evidence_ids":["E999"]}],
                 "reviews":{key:{"status":"pass","notes":"fixture"} for key in ("language","risk","creative")}}
        client=SimpleNamespace(responses=SimpleNamespace(create=lambda **kw:SimpleNamespace(output_text=json.dumps(payload))))
        report,ok=ExistingSkills(client,"mock",None,"fixture").screen("fixture",[source],evidence)
        self.assertFalse(ok)
        self.assertTrue(any("證據 ID" in e for e in report["validation_errors"]))

    def test_real_gate_positive_id_still_requires_human(self):
        source={"url":"https://fixture.gov.tw/test"}
        evidence=[{"url":source["url"],"text":"synthetic fixture text "*20}]
        payload={"complete":True,"conflict":False,"claims":[{"claim":"fixture","scope":"fixture","location":"scene 1","status":"supported","evidence_ids":["E001"]}],
                 "reviews":{key:{"status":"pass","notes":"fixture"} for key in ("language","risk","creative")}}
        client=SimpleNamespace(responses=SimpleNamespace(create=lambda **kw:SimpleNamespace(output_text=json.dumps(payload))))
        report,ok=ExistingSkills(client,"mock",None,"fixture").screen("fixture",[source],evidence)
        self.assertTrue(ok)
        self.assertTrue(report["review_warnings"])


if __name__ == "__main__":
    unittest.main()
