import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from agent_dashboard_actions import (
    operator_allowed,exclusive_operation,run_live,audition,confirm_voices,
    prepare_live,render_reviewed,bounded,source_check
)
from test_agent_dashboard import create_work


class ActionTests(unittest.TestCase):
    def test_authorization(self):
        self.assertFalse(operator_allowed(False,"secret","secret"))
        self.assertFalse(operator_allowed(True,"",""))
        self.assertFalse(operator_allowed(True,"secret","wrong"))
        self.assertTrue(operator_allowed(True,"secret","secret"))
        for limit in (0,19,True,"4"):
            with self.assertRaises(ValueError):
                bounded(limit,18)
        with tempfile.TemporaryDirectory() as tmp:
            client=Mock()
            with self.assertRaises(PermissionError):
                run_live(tmp,client,None,operator=True,confirmed=False)
            with self.assertRaises(PermissionError):
                audition(tmp,client,operator=False,confirmed=True)
            with self.assertRaises(PermissionError):
                prepare_live(tmp,client,None,"invalid",operator=False,confirmed=True)
            with self.assertRaises(PermissionError):
                confirm_voices(tmp,operator=True,listened=False)
            self.assertFalse(client.mock_calls)

    def test_lock_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"data"/"agent_dashboard_operation.lock"
            with exclusive_operation(tmp):
                self.assertTrue(path.is_file())
                with self.assertRaises(ValueError):
                    with exclusive_operation(tmp):
                        self.fail("nested operation should be blocked")
            self.assertFalse(path.exists())
            with self.assertRaises(RuntimeError):
                with exclusive_operation(tmp):
                    raise RuntimeError("fixture")
            self.assertFalse(path.exists())

    def test_render_requires_all_confirmations_and_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            _,package=create_work(base)
            pid=package["sha256"]
            with patch("agent_dashboard_actions.render") as mocked:
                with self.assertRaises(PermissionError):
                    render_reviewed(base,None,None,pid,operator=True,confirmed=True,
                                    facts_confirmed=True,language_confirmed=False,risk_confirmed=True)
                with self.assertRaises(ValueError):
                    render_reviewed(base,None,None,pid,operator=True,confirmed=True,
                                    facts_confirmed=True,language_confirmed=True,risk_confirmed=True)
                mocked.assert_not_called()
            with patch("agent_dashboard_actions.source_check") as checked, patch("agent_dashboard_actions.render",return_value=("ok",{})) as mocked:
                render_reviewed(base,object(),None,pid,operator=True,confirmed=True,
                                facts_confirmed=True,language_confirmed=True,risk_confirmed=True,offline=True)
                checked.assert_called_once()
                self.assertIsNone(mocked.call_args.args[0])
                self.assertEqual(mocked.call_args.kwargs["max_calls"],0)
                self.assertEqual(mocked.call_args.args[2],pid)

    def test_real_agent_budget_forwarded_and_saved(self):
        from agent_core import State
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);(base/"soul.md").write_text("test",encoding="utf-8")
            client=Mock()
            with patch("agent_dashboard_actions.Agent") as agent, patch("agent_dashboard_actions.Planner") as planner:
                agent.return_value.run.return_value=State(topic="測試",status="deferred")
                path=run_live(base,client,None,operator=True,confirmed=True,limit=3)
                self.assertTrue(path.is_file())
                self.assertEqual(planner.call_args.args[0].limit,3)
                self.assertEqual(agent.call_args.kwargs["max_steps"],12)
                self.assertIn('"published": false',path.read_text())


if __name__=="__main__":
    unittest.main()
