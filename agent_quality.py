"""Deterministic creative/technical diagnostics; never replaces fact or human review."""
import unicodedata


def inspect_plan(plan,timeline=None):
    scenes=plan["scenes"]
    warnings=[]
    codes=set()
    def warn(code, message):
        warnings.append(message)
        codes.add(code)
    if scenes[0].get("beat")!="hook":
        warn("slow_intro","第一幕未標記為開場懸念")
    if scenes[-1].get("beat") not in ("resolution","takeaway"):
        warn("weak_ending","最後一幕缺少結局或行動重點")
    if len({s.get("shot") for s in scenes})<2:
        warn("scene_repetition","鏡頭景別變化不足")
    labels=[unicodedata.normalize("NFC",s["visual"]).strip().casefold() for s in scenes]
    if len(set(labels))<len(labels):
        warn("scene_repetition","部分畫面描述完全重複")
    for s in scenes:
        if len(s["dialogue"].split())>22:
            warn("dialogue_too_long",f"第{s['id']}幕對白較長，可能影響30秒節奏")
    result={"plan_scene_count":len(scenes),"warnings":warnings,"human_review_required":True,
            "scope":"機械式節奏、鏡頭與長度檢查；不證明內容正確、好看或語言自然"}
    if timeline is not None:
        if len(timeline)!=len(scenes) or [t["id"] for t in timeline]!=[s["id"] for s in scenes]:
            warn("timing_overrun","實際時間軸與原始分鏡不一致")
        total=timeline[-1]["end"] if timeline else 0
        result["actual_seconds"]=round(total,3)
        if not 29<=total<=33:
            warn("timing_overrun",f"總長{total:.1f}秒，偏離30秒目標")
        for t,s in zip(timeline,scenes):
            if t["end"]-t["start"] > s["end"]-s["start"]+0.8:
                warn("timing_overrun",f"第{s['id']}幕配音超出原分鏡時間")
    result["codes"]=sorted(codes)
    return result
