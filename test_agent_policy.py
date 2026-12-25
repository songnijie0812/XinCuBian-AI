from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest

from agent_policy import load_policy, weekly_due
from agent_brand import register_reference, reference, check_brand_plan
from test_agent_production import fixture, synthetic_reference


class PolicyTests(unittest.TestCase):
    def test_preferences_and_safety(self):
        p = load_policy()
        self.assertEqual(p["episode_interval_days"], 7)
        self.assertFalse(p["scheduler_enabled"])
        self.assertEqual(p["publication"]["target_privacy"], "private")
        self.assertTrue(p["publication"]["public_requires_human"])
        self.assertFalse(p["publication"]["external_actions_enabled"])

    def test_weekly(self):
        last = "2026-12-18T10:00:00+08:00"
        self.assertTrue(weekly_due(None))
        self.assertFalse(weekly_due(last, datetime(2026,12,25,1,59,tzinfo=timezone.utc)))
        self.assertTrue(weekly_due(last, datetime(2026,12,25,2,0,tzinfo=timezone.utc)))
        with self.assertRaises(ValueError):
            weekly_due("2026-12-18T10:00:00")

    def test_reference_locked(self):
        with tempfile.TemporaryDirectory() as t:
            base=Path(t); source=base/"test.png"; source.write_bytes(synthetic_reference())
            folder=base/"brand"
            with self.assertRaises(ValueError):
                reference(folder)
            with self.assertRaises(PermissionError):
                register_reference(source,folder)
            binding=register_reference(source,folder,confirmed=True)
            self.assertEqual(reference(folder),(binding,synthetic_reference()))
            with self.assertRaises(FileExistsError):
                register_reference(source,folder,confirmed=True)
            (folder/"reference.png").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                reference(folder)

    def test_brand_voice_and_role_required(self):
        content=fixture()["content"]
        plan=content["plan"]; binding=content["brand"]
        check_brand_plan(plan,binding)
        name=binding["profile"]["name_zh"]
        plan["voice_choices"][name]="onyx"
        with self.assertRaises(ValueError):
            check_brand_plan(plan,binding)
        plan["voice_choices"][name]=binding["profile"]["voice"]
        for scene in plan["scenes"]:
            scene["speaker"]="another character"
        with self.assertRaises(ValueError):
            check_brand_plan(plan,binding)


if __name__ == "__main__":
    unittest.main()
