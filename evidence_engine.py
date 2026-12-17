"""Local prototype: bounded official HTML retrieval; no redirects or PDF parsing."""
import re, ipaddress, socket
from datetime import datetime, timezone
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from html.parser import HTMLParser

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.parts=[]; self.skip=0
    def handle_starttag(self, tag, attrs):
        if tag in ('script','style','noscript','template'): self.skip+=1
        if tag in ('p','div','br','li','tr','h1','h2','h3'): self.parts.append(' ')
    def handle_endtag(self, tag):
        if tag in ('script','style','noscript','template'): self.skip=max(0,self.skip-1)
        if tag in ('p','div','li','tr'): self.parts.append(' ')
    def handle_data(self, data):
        if not self.skip: self.parts.append(data)

def normalize(text):
    return re.sub(r'\s+', ' ', text).strip()

def fetch_one(url):
    p=urlsplit(url); host=p.hostname or ''
    if p.scheme!='https' or not (host == 'gov.tw' or host.endswith('.gov.tw')) or p.username or p.password or p.port not in (None,443):
        raise ValueError('本版僅擷取台灣政府 HTTPS 網頁')
    addresses=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError('非公開網路位址')
    opener=build_opener(ProxyHandler({}),NoRedirect())
    with opener.open(Request(url,headers={'User-Agent':'XinCuBian-Evidence/0.1','Accept':'text/html'}),timeout=8) as r:
        if r.headers.get_content_type() not in ('text/html','application/xhtml+xml'): raise ValueError('非 HTML（PDF 尚未支援）')
        raw=r.read(1500001)
        if len(raw)>1500000: raise ValueError('網頁超出大小限制')
        charset=r.headers.get_content_charset() or 'utf-8'
    page=Page(); page.feed(raw.decode(charset,errors='replace'))
    text=normalize(''.join(page.parts))[:16000]
    if len(text)<100: raise ValueError('原文不足或需 JavaScript')
    return {'url':url,'text':text,'retrieved_at':datetime.now(timezone.utc).isoformat(),'published_at':None,'updated_at':None}

def collect(sources, fetch=fetch_one):
    evidence=[]; rows=[]
    for s in sources[:8]:
        try:
            item=fetch(s['url']); evidence.append(item); rows.append({'url':s['url'],'result':'已擷取原文','characters':len(item['text'])})
        except Exception as exc:
            rows.append({'url':s.get('url'),'result':str(exc)[:250]})
    return evidence,rows

import hashlib

def page_dates(page):
    result = dict(page)
    for key, label in [('published_at', r'發[布佈]日期'), ('updated_at', '更新日期')]:
        matches = set(re.findall(label+r'\s*[:：]\s*(\d{4}/\d{2}/\d{2})', page['text']))
        if len(matches)==1:
            try: result[key]=datetime.strptime(matches.pop(), '%Y/%m/%d').date().isoformat()
            except ValueError: pass
    return result

def build_index(evidence, sources):
    allowed={s['url'] for s in sources}
    index={}
    for raw in evidence:
        if raw['url'] not in allowed: continue
        page=page_dates(raw)
        text=page['text']
        # Overlap keeps context across fixed-size boundaries.
        for start in range(0,len(text),600):
            excerpt=text[start:start+800]
            if len(excerpt.strip())<12: continue
            digest=hashlib.sha256(excerpt.encode()).hexdigest()
            eid='E'+hashlib.sha256((page['url']+'\n'+str(start)+'\n'+digest).encode()).hexdigest()[:20]
            index[eid]={k:page.get(k) for k in ('url','retrieved_at','published_at','updated_at')}
            index[eid].update(excerpt=excerpt,sha256=digest,start=start)
    return index
