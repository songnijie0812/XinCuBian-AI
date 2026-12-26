"""Deterministic creative/technical diagnostics; never replaces fact or human review."""
import re
import unicodedata


# Mechanical checks only: a language model / human still checks meaning and translation.
CJK = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
LATIN = re.compile(r"[A-Za-zÀ-ỹĐđ]")
SPEAKER_LABEL = re.compile(
    r"(?<![\w])(?:Mai|Minh|nhân viên|lễ tân|staff|narrator|người dẫn chuyện|職員|櫃台|櫃檯|旁白|阿梅|阿明)\s*[:：]",
    re.IGNORECASE,
)
MAX_DIALOGUE_WORDS = 28
MAX_DIALOGUE_CHARS = 175
MAX_ZH_CHARS = 64

def dialogue_issues(scene):
    """Reject common mixed-language, multi-speaker and dense-caption failures."""
    vi=unicodedata.normalize("NFC",scene["dialogue"]).strip()
    zh=unicodedata.normalize("NFC",scene["zh"]).strip()
    issues=[]
    if SPEAKER_LABEL.search(vi) or SPEAKER_LABEL.search(zh):
        issues.append(("speaker_label","台詞含說話者標籤；每幕只可保留一位角色的純台詞"))
    if CJK.search(vi) or not LATIN.search(vi):
        issues.append(("dialogue_language","dialogue 必須為越南語，不可含中文"))
    if not CJK.search(zh) or vi.casefold()==zh.casefold():
        issues.append(("subtitle_language","zh 必須為對應繁中字幕，不可直接重複越南語"))
    if len(vi.split())>MAX_DIALOGUE_WORDS or len(vi)>MAX_DIALOGUE_CHARS or len(zh)>MAX_ZH_CHARS:
        issues.append(("dialogue_too_long","每幕台詞最多 28 個越南語空白分詞／175 字元，繁中最多 64 字元"))
    return issues


def inspect_plan(plan,timeline=None, *, target_seconds=30, source_card_seconds=0):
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
        for code, message in dialogue_issues(s):
            warn(code, f"第{s['id']}幕：{message}")
        if len(s["dialogue"].split())>22:
            warn("dialogue_too_long",f"第{s['id']}幕對白較長，可能影響分鏡節奏")
    result={"plan_scene_count":len(scenes),"warnings":warnings,"human_review_required":True,
            "scope":"機械式節奏、鏡頭與長度檢查；不證明內容正確、好看或語言自然"}
    if timeline is not None:
        narrative=list(timeline)
        if source_card_seconds:
            if (not narrative or narrative[-1].get("id")!="source_card"
                or abs(narrative[-1]["end"]-narrative[-1]["start"]-source_card_seconds)>0.01):
                warn("timing_overrun","片尾卡缺失或長度異常")
            if narrative and narrative[-1].get("id")=="source_card":
                narrative.pop()
        if len(narrative)!=len(scenes) or [t["id"] for t in narrative]!=[s["id"] for s in scenes]:
            warn("timing_overrun","實際時間軸與原始分鏡不一致")
        total=timeline[-1]["end"] if timeline else 0
        result["actual_seconds"]=round(total,3)
        result["source_card_seconds"]=source_card_seconds
        if not target_seconds-1<=total<=target_seconds+3:
            warn("timing_overrun",f"總長{total:.1f}秒，偏離{target_seconds}秒目標")
        for t,s in zip(narrative,scenes):
            if t["end"]-t["start"] > s["end"]-s["start"]+0.8:
                warn("timing_overrun",f"第{s['id']}幕配音超出原分鏡時間")
    result["codes"]=sorted(codes)
    return result
