"""
新厝邊 AI — Source Manager v0.3
STEP 10.5：依問題自動調整來源排序、網域審核及網址去重。
權重是排序政策，不是內容真實性的機率或保證。
"""
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode
from typing import Any, Dict, Iterable, List, Optional

DOMAIN_REGISTRY = [
    {"domain":"law.moj.gov.tw","category":"official_law","label":"政府法規資料庫","reviewed":True},
    {"domain":"judicial.gov.tw","category":"official_court","label":"司法機關","reviewed":True},
    {"domain":"nhi.gov.tw","category":"official_agency","label":"中央健康保險署","reviewed":True},
    {"domain":"mohw.gov.tw","category":"official_agency","label":"衛生福利部","reviewed":True},
    {"domain":"immigration.gov.tw","category":"official_agency","label":"移民署","reviewed":True},
    {"domain":"mol.gov.tw","category":"official_agency","label":"勞動部","reviewed":True},
    {"domain":"moe.gov.tw","category":"official_agency","label":"教育部","reviewed":True},
    {"domain":"motc.gov.tw","category":"official_agency","label":"交通部","reviewed":True},
    {"domain":"gov.tw","category":"official_agency","label":"政府機關網站（機關待辨識）","reviewed":True},
    {"domain":"twreporter.org","category":"quality_media","label":"報導者","reviewed":True},
    {"domain":"pts.org.tw","category":"quality_media","label":"公共電視","reviewed":True},
]
CUSTOM_DOMAIN_REGISTRY: List[Dict[str, Any]] = []
BLOCKED_DOMAINS = set()

CATEGORY_LABELS = {
    "official_law":"政府法規資料庫", "official_agency":"政府主管機關",
    "official_court":"司法機關", "official_news":"政府新聞／公告",
    "quality_media":"公共及深度調查媒體", "academic":"學術及專業研究",
    "general_media":"一般新聞媒體", "unknown":"未知來源（待審核）",
    "blocked":"管理者排除來源", "invalid":"無效網址",
}

TOPIC_PROFILES = {
    "legal_policy": {
        "label":"法律／政策／行政資格",
        "scores":{"official_law":100,"official_agency":96,"official_court":90,
                  "official_news":82,"academic":84,"quality_media":70,
                  "general_media":52,"unknown":25}
    },
    "health_service": {
        "label":"就醫／健保／健康服務",
        "scores":{"official_agency":100,"official_law":97,"official_court":82,
                  "academic":88,"official_news":84,"quality_media":76,
                  "general_media":54,"unknown":25}
    },
    "social_experience": {
        "label":"社會議題／生活經驗／新住民處境",
        "scores":{"quality_media":100,"academic":94,"official_agency":86,
                  "official_law":82,"official_news":78,"general_media":72,
                  "official_court":68,"unknown":25}
    },
    "education_work": {
        "label":"教育／就業／職場",
        "scores":{"official_agency":100,"official_law":96,"academic":88,
                  "quality_media":82,"official_news":80,"official_court":76,
                  "general_media":58,"unknown":25}
    },
    "general": {
        "label":"一般生活資訊",
        "scores":{"official_agency":96,"official_law":90,"academic":86,
                  "quality_media":84,"official_news":82,"official_court":75,
                  "general_media":65,"unknown":25}
    },
}
TOPIC_KEYWORDS = {
    "legal_policy":["法律","法規","條文","法條","政策","申請資格","居留資格","工作許可","行政程序","法定","施行細則","法令","規定"],
    "health_service":["健保","全民健康保險","健康保險","就醫","醫療","看病","疫苗","醫院","診所","生育","產檢","健康服務"],
    "social_experience":["新住民","移工","生活經驗","遭遇","歧視","霸凌","融入","社會議題","人權","文化差異","家庭暴力","實際困難","生活困難","社會觀察"],
    "education_work":["教育","學校","就學","子女教育","勞工","勞動","職場","就業","薪資","勞動權益","職業訓練"],
}
TRACKING_KEYS = {"fbclid","gclid","dclid","mc_cid","mc_eid","ref_src","ref_url"}

def get_domain(url: Any) -> Optional[str]:
    if not isinstance(url,str) or not url.strip(): return None
    try:
        p=urlparse(url.strip())
        if p.scheme.lower() not in {"http","https"} or not p.hostname or p.username or p.password: return None
        return p.hostname.lower().rstrip(".")
    except (TypeError,ValueError): return None

def _matches(host: str, domain: str) -> bool:
    host=(host or "").lower().rstrip("."); domain=(domain or "").lower().rstrip(".")
    return bool(host and domain and (host==domain or host.endswith("."+domain)))

def canonicalize_url(url: Any) -> Optional[str]:
    """移除追蹤參數與 fragment；保留 PCode、lawno、sid 等可能有意義的參數。"""
    if not isinstance(url,str) or not url.strip(): return None
    try:
        p=urlparse(url.strip())
        if p.scheme.lower() not in {"http","https"} or not p.hostname or p.username or p.password: return None
        host=p.hostname.lower().rstrip(".")
        if host.startswith("www."): host=host[4:]
        pairs=[]
        for k,v in parse_qsl(p.query,keep_blank_values=True):
            kl=k.lower()
            if kl.startswith("utm_") or kl in TRACKING_KEYS: continue
            pairs.append((k,v))
        pairs.sort(key=lambda x:(x[0].lower(),x[1]))
        path=p.path or "/"
        if path!="/": path=path.rstrip("/")
        return urlunparse((p.scheme.lower(),host,path,"",urlencode(pairs,doseq=True),""))
    except (TypeError,ValueError): return None

def _dedup_key(item: Dict[str,Any]) -> str:
    url=item.get("url") or item.get("source_url") or ""
    canonical=canonicalize_url(url) or str(url)
    p=urlparse(canonical)
    if (p.hostname or "").lower()=="law.moj.gov.tw":
        q=dict(parse_qsl(p.query,keep_blank_values=True))
        pcode=q.get("PCode") or q.get("pcode")
        if pcode: return "law.moj.gov.tw::PCode="+pcode.upper()
    return canonical

def deduplicate_sources(sources: Iterable[Dict[str,Any]]) -> Dict[str,Any]:
    unique={}; duplicates=0; original=0
    for raw in sources or []:
        if not isinstance(raw,dict): continue
        original+=1; item=dict(raw); url=item.get("url") or item.get("source_url")
        key=_dedup_key(item)
        if key not in unique:
            item["canonical_url"]=canonicalize_url(url); item["duplicate_count"]=0
            unique[key]=item
        else:
            duplicates+=1; unique[key]["duplicate_count"]+=1
            old=str(unique[key].get("title") or "").strip()
            new=str(item.get("title") or "").strip()
            if (not old or old==unique[key].get("url")) and new: unique[key]["title"]=new
    return {"sources":list(unique.values()),"duplicate_count":duplicates,"original_count":original}

def detect_topic_profile(query: Any) -> Dict[str,Any]:
    text=str(query or "").strip()
    matches={k:[w for w in words if w in text] for k,words in TOPIC_KEYWORDS.items()}
    matches={k:v for k,v in matches.items() if v}
    if not matches:
        profile="general"; hits=[]; confidence="low"
    else:
        tie=["health_service","legal_policy","education_work","social_experience"]
        profile=sorted(matches,key=lambda k:(-len(matches[k]),tie.index(k)))[0]
        hits=matches[profile]; confidence="high" if len(hits)>1 else "medium"
    return {"profile":profile,"label":TOPIC_PROFILES[profile]["label"],
            "matched_keywords":hits,"confidence":confidence}

def classify_source(url: Any) -> Dict[str,Any]:
    host=get_domain(url)
    if not host:
        return {"category":"invalid","name":CATEGORY_LABELS["invalid"],"weight":0,
                "verified":False,"domain":None,"domain_status":"invalid"}
    if any(_matches(host,d) for d in BLOCKED_DOMAINS):
        return {"category":"blocked","name":CATEGORY_LABELS["blocked"],"weight":0,
                "verified":False,"domain":host,"domain_status":"blocked"}
    entries=DOMAIN_REGISTRY+CUSTOM_DOMAIN_REGISTRY
    found=[x for x in entries if _matches(host,x["domain"])]
    if found:
        entry=max(found,key=lambda x:len(x["domain"]))
        cat=entry["category"]
        return {"category":cat,"name":CATEGORY_LABELS.get(cat,entry.get("label",cat)),
                "weight":0,"verified":bool(entry.get("reviewed")),"domain":host,
                "domain_status":"reviewed" if entry.get("reviewed") else "pending_review",
                "registry_label":entry.get("label","")}
    return {"category":"unknown","name":CATEGORY_LABELS["unknown"],"weight":0,
            "verified":False,"domain":host,"domain_status":"pending_review"}

def rank_sources(sources: Iterable[Dict[str,Any]], query: str="", topic_profile: Optional[str]=None,
                 include_blocked: bool=False) -> List[Dict[str,Any]]:
    topic=topic_profile if topic_profile in TOPIC_PROFILES else detect_topic_profile(query)["profile"]
    scores=TOPIC_PROFILES[topic]["scores"]
    dedup=deduplicate_sources(sources)["sources"]; ranked=[]
    for raw in dedup:
        item=dict(raw); url=item.get("url") or item.get("source_url") or ""
        ev=classify_source(url); cat=ev["category"]
        if cat=="invalid" or (cat=="blocked" and not include_blocked): continue
        score=scores.get(cat,scores["unknown"])
        item.update(ev); item.update({"base_weight":score,"topic_adjustment":0,
            "weight":score,"topic_profile":topic,"topic_label":TOPIC_PROFILES[topic]["label"],
            "canonical_url":canonicalize_url(url)})
        ranked.append(item)
    ranked.sort(key=lambda x:x["weight"],reverse=True)
    return ranked

def summarize_sources(sources: Iterable[Dict[str,Any]], query: str="", topic_profile: Optional[str]=None) -> Dict[str,Any]:
    dedup=deduplicate_sources(sources)
    ranked=rank_sources(dedup["sources"],query=query,topic_profile=topic_profile)
    keys=["official_law","official_agency","official_court","official_news",
          "quality_media","academic","general_media","unknown"]
    summary={k:0 for k in keys}
    for item in ranked:
        if item["category"] in summary: summary[item["category"]]+=1
    summary.update({"total":len(ranked),"duplicate_count":dedup["duplicate_count"],
                    "original_count":dedup["original_count"]})
    topic=topic_profile if topic_profile in TOPIC_PROFILES else detect_topic_profile(query)["profile"]
    return {"sources":ranked,"summary":summary,
            "topic":{"profile":topic,"label":TOPIC_PROFILES[topic]["label"]}}

def register_domain(domain: str, category: str, label: str, reviewed: bool=False) -> Dict[str,Any]:
    """加入執行期間的自訂網域；正式保存應由管理者設定檔／介面處理。"""
    domain=(domain or "").lower().strip().rstrip(".")
    allowed={"official_law","official_agency","official_court","official_news",
             "quality_media","academic","general_media"}
    if not domain or "." not in domain: raise ValueError("請提供有效網域")
    if category not in allowed: raise ValueError("不支援的來源類別")
    entry={"domain":domain,"category":category,"label":label.strip() or domain,
           "reviewed":bool(reviewed)}
    CUSTOM_DOMAIN_REGISTRY[:]=[x for x in CUSTOM_DOMAIN_REGISTRY if x.get("domain")!=domain]
    CUSTOM_DOMAIN_REGISTRY.append(entry)
    return entry
