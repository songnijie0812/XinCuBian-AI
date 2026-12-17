import json, unittest, copy, hashlib
from pathlib import Path
from evidence_engine import build_index, page_dates
from video_gate import check_evidence
class Tests(unittest.TestCase):
    def setUp(self):
        self.pages=json.loads(Path(__file__).with_name('test_evidence.json').read_text(encoding='utf-8'))
        self.sources=[{'url':p['url']} for p in self.pages]
        self.idx=build_index(self.pages,self.sources)
        self.eid=next(iter(self.idx))
        self.report={'complete':True,'conflict':False,'claims':[{'claim':'測試主張','scope':'測試','location':'第一幕','status':'supported','evidence_ids':[self.eid]}],'reviews':{k:{'status':'pass','notes':'測試'} for k in ('language','risk','creative')}}
    def test_original(self):
        for item in self.idx.values():
            p=next(p for p in self.pages if p['url']==item['url']); self.assertEqual(item['excerpt'],p['text'][item['start']:item['start']+800]); self.assertEqual(item['sha256'],hashlib.sha256(item['excerpt'].encode()).hexdigest())
    def test_stable(self): self.assertEqual(self.idx,build_index(self.pages,self.sources))
    def test_date(self): self.assertEqual(page_dates(self.pages[0])['published_at'],'2026-04-20')
    def test_valid(self): self.assertTrue(check_evidence(self.report,self.sources,self.pages)); self.assertEqual(self.report['claims'][0]['citations'][0]['excerpt'],self.idx[self.eid]['excerpt'])
    def test_unknown(self):
        self.report['claims'][0]['evidence_ids']=['fake']; self.assertFalse(check_evidence(self.report,self.sources,self.pages))
    def test_revoked(self): self.assertFalse(check_evidence(self.report,self.sources[1:],self.pages))
    def test_unsupported(self):
        self.report['claims'][0]['status']='unknown'; self.assertFalse(check_evidence(self.report,self.sources,self.pages))
    def test_conflict(self):
        self.report['conflict']=True; self.assertFalse(check_evidence(self.report,self.sources,self.pages))
if __name__=='__main__': unittest.main()
