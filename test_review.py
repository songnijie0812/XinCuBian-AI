import unittest, copy
from video_gate import check_evidence
class Test(unittest.TestCase):
 def setUp(self):
  self.url='https://example.gov.tw/a'; self.sources=[{'url':self.url}]; self.e=[{'url':self.url,'text':'這是第一段足夠長度的官方測試文字。 這是第二段足夠長度的官方測試文字。'}]; self.r={'complete':True,'conflict':False,'claims':[{'claim':'測試','scope':'測試','location':'第一幕','status':'supported','citations':[{'url':self.url,'excerpt':'這是第一段足夠長度的官方測試文字。'},{'url':self.url,'excerpt':'這是第二段足夠長度的官方測試文字。'}]}],'reviews':{k:{'status':'pass','notes':'測試'} for k in ('language','risk','creative')}}
 def check(self): return check_evidence(self.r,self.sources,self.e)
 def test_pass(self): self.assertTrue(self.check()); self.assertTrue(self.r['review_warnings'])
 def test_fake(self): self.r['claims'][0]['citations'][0]['excerpt']='這是一段不存在的虛構官方測試文字'; self.assertFalse(self.check())
 def test_url(self): self.r['claims'][0]['citations'][0]['url']='https://other.gov.tw'; self.assertFalse(self.check())
 def test_unknown(self): self.r['claims'][0]['status']='unknown'; self.assertFalse(self.check())
 def test_conflict(self): self.r['conflict']=True; self.assertFalse(self.check())
 def test_empty(self): self.r['claims']=[]; self.assertFalse(self.check())
 def test_risk(self): self.r['reviews']['risk']['status']='review'; self.assertFalse(self.check())
 def test_language(self): self.r['reviews']['language']['status']='fail'; self.assertFalse(self.check())
 def test_missing(self): del self.r['reviews']; self.assertFalse(self.check())
 def test_whitespace(self): self.e[0]['text']=self.e[0]['text'].replace('。 這','。\n  這'); self.assertTrue(self.check())
if __name__=='__main__': unittest.main()
