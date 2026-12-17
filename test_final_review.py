import unittest, json, copy, hashlib
from pathlib import Path
from unittest.mock import patch
from video_gate import check_evidence, valid_location

class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.index=json.loads(Path('regression_index.json').read_text(encoding='utf-8'))
        self.report=json.loads(Path('regression_report.json').read_text(encoding='utf-8'))
        self.sources=[{'url':u} for u in {v['url'] for v in self.index.values()}]
    def check(self):
        with patch('evidence_engine.build_index',return_value=self.index):
            return check_evidence(self.report,self.sources,[])
    def test_real_report(self):
        self.assertTrue(self.check(),self.report['validation_errors'])
        self.assertTrue(any('risk' in w for w in self.report['review_warnings']))
    def test_hashes(self):
        for v in self.index.values(): self.assertEqual(hashlib.sha256(v['excerpt'].encode()).hexdigest(),v['sha256'])
    def test_location(self):
        for x in ('scene', ['scene','footer']): self.assertTrue(valid_location(x))
        for x in ([],[''],['scene',1],None,{}): self.assertFalse(valid_location(x))
    def test_invalid_location(self):
        self.report['claims'][0]['location']=[]; self.assertFalse(self.check())
    def test_bad_id(self):
        self.report['claims'][0]['evidence_ids']=['invalid']; self.assertFalse(self.check())
    def test_risk_fail(self):
        self.report['reviews']['risk']['status']='fail'; self.assertFalse(self.check())
    def test_unknown(self):
        self.report['claims'][0]['status']='unknown'; self.assertFalse(self.check())
    def test_conflict(self):
        self.report['conflict']=True; self.assertFalse(self.check())
if __name__=='__main__': unittest.main()
