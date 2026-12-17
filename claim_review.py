import copy, hashlib, json

def claim_key(claim):
    return hashlib.sha256(json.dumps({k:v for k,v in claim.items() if k not in ('citations','original_number')},sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def partition_report(report, decisions):
    result=copy.deepcopy(report)
    result['claims']=[]
    result['human_classifications']=[]
    for i, c in enumerate(report.get('claims',[]),1):
        d=decisions.get(claim_key(c)) if isinstance(c,dict) else None
        if (isinstance(d,dict) and d.get('category') in ('language','risk','creative') and d.get('confirmed') is True and isinstance(d.get('reason'),str) and d['reason'].strip() and c.get('status') in ('unknown','supported','review') and c.get('evidence_ids')==[]):
            result['human_classifications'].append({'original':copy.deepcopy(c),**d})
        else:
            item=copy.deepcopy(c)
            if isinstance(item,dict): item.setdefault('original_number',i)
            result['claims'].append(item)
    return result
