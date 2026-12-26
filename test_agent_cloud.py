import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from agent_cloud import BASE, run, restore_voice
from agent_brand import register_reference, approved_reference
from agent_policy import load_policy
from agent_production import write_json
import json

class CloudTests(unittest.TestCase):
    def test_public_and_retried_runs_cannot_call_api(self):
        with patch("agent_cloud.tick") as tick:
            for env in ({}, {"GITHUB_ACTIONS":"true","XINCUBIAN_PRIVATE_REPO":"false","GITHUB_RUN_ATTEMPT":"1"},
                        {"GITHUB_ACTIONS":"true","XINCUBIAN_PRIVATE_REPO":"true","GITHUB_RUN_ATTEMPT":"2"}):
                with self.assertRaises(PermissionError):
                    run(live=True,environ=env)
            tick.assert_not_called()

    def test_missing_key_stops_before_execution(self):
        with patch("agent_cloud.tick") as tick, self.assertRaises(ValueError):
            run(live=True,environ={"GITHUB_ACTIONS":"true","XINCUBIAN_PRIVATE_REPO":"true","GITHUB_RUN_ATTEMPT":"1"})
        tick.assert_not_called()

    def test_preview_no_live(self):
        with patch("agent_cloud.tick") as tick, patch("agent_cloud.status"):
            run()
            self.assertFalse(tick.call_args.kwargs["live"])

    def test_exact_voice_transfer_and_tampered_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            folder=base/"brand"
            register_reference(BASE/load_policy()["brand"]["reference_path"],folder,confirmed=True)
            approved=BASE/"cloud_voice_approval.json"
            restore_voice(approved,folder)
            restore_voice(approved,folder)
            self.assertEqual(approved_reference(folder)[0]["voices"],{"Mai":"coral","Minh":"onyx"})
            bad=json.loads(approved.read_text())
            bad["profile_sha256"]="0"*64
            write_json(base/"bad.json",bad)
            with self.assertRaises(ValueError):
                restore_voice(base/"bad.json",folder)

if __name__=="__main__":
    unittest.main()
