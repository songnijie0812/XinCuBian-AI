import unittest, json, copy
from pathlib import Path
from unittest.mock import patch
from claim_review import claim_key, partition_report
from video_gate import check_evidence
class Tests(unittest.TestCase):
 def setUp(self):
  self.r=json.loads(Path('regression_report.json').read_text()); self.idx=json.loads(Path('regression_index.json').read_text()); self.sources=[{'url':v['url']} for v in self.idx.values()]; self.r['reviews']['risk']['status']='pass'
  self.c={'claim':'影片中對話與旁白的越南語詞彙使用符合台灣越南籍移工慣用表達，避免生硬或逐字翻譯。','scope':'影片對白用語','location':['完整旁白稿'],'status':'unknown','evidence_ids':[]}; self.r['claims'].append(self.c)
  self.d={claim_key(self.c):{'category':'language','reason':'純語言品質','confirmed':True}}
 def check(self,r):
  with patch('evidence_engine.build_index',return_value=self.idx): return check_evidence(r,self.sources,[])
 def test_default_blocks(self): self.assertFalse(self.check(partition_report(self.r,{})))
 def test_confirmed(self):
  out=partition_report(self.r,self.d); self.assertTrue(self.check(out)); self.assertEqual(out['human_classifications'][0]['original'],self.c); self.assertIn(self.c,self.r['claims'])
 def test_unconfirmed(self):
  self.d[claim_key(self.c)]['confirmed']=False; self.assertFalse(self.check(partition_report(self.r,self.d)))
 def test_conflict(self):
  self.r['conflict']=True; self.assertFalse(self.check(partition_report(self.r,self.d)))
 def test_blank_reason(self):
  self.d[claim_key(self.c)]['reason']=' '; self.assertFalse(self.check(partition_report(self.r,self.d)))
 def test_other_fact(self):
  self.r['claims'].append(dict(self.c,claim='1955 保證追回薪水')); self.assertFalse(self.check(partition_report(self.r,self.d)))
if __name__=='__main__': unittest.main()
