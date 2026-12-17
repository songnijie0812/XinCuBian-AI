from source_manager import (
    classify_source, detect_topic_profile, rank_sources,
    summarize_sources, canonicalize_url
)

def run_tests():
    health_query = "越南籍新住民在台灣申請全民健康保險的資格及辦理方式"
    assert detect_topic_profile(health_query)["profile"] == "health_service"
    sample = [
        {"title":"報導者","url":"https://www.twreporter.org/a/example"},
        {"title":"健保署","url":"https://www.nhi.gov.tw/ch/example"},
        {"title":"法規資料庫","url":"https://law.moj.gov.tw/LawClass/LawAll.aspx?PCode=L0060001"},
        {"title":"未知網站","url":"https://example.com/story"},
    ]
    ranked = rank_sources(sample, query=health_query)
    assert ranked[0]["category"] == "official_agency" and ranked[0]["weight"] == 100
    print("[TEST 1] 健保問題動態排序：PASS")

    social_query = "越南籍新住民在台灣生活遭遇的歧視與融入困難"
    assert detect_topic_profile(social_query)["profile"] == "social_experience"
    ranked_social = rank_sources(sample, query=social_query)
    assert ranked_social[0]["category"] == "quality_media" and ranked_social[0]["weight"] == 100
    print("[TEST 2] 社會議題動態排序：PASS")

    assert classify_source("https://law.moj.gov.tw/LawClass/LawAll.aspx?PCode=L0060001")["category"] == "official_law"
    print("[TEST 3] 官方法規來源細分類：PASS")

    a="https://law.moj.gov.tw/LawClass/LawAll.aspx?PCode=L0060001&utm_source=openai"
    b="https://law.moj.gov.tw/LawClass/LawAll.aspx?PCode=L0060001"
    assert canonicalize_url(a)==canonicalize_url(b)
    print("[TEST 4] URL 正規化：PASS")

    report=summarize_sources([
        {"title":"法規 A","url":a},{"title":"法規 A 副本","url":b},
        {"title":"法規 B","url":"https://law.moj.gov.tw/LawClass/LawAll.aspx?PCode=L0060009"}
    ],query="全民健康保險法")
    assert report["summary"]["duplicate_count"]==1
    assert report["summary"]["original_count"]==3 and report["summary"]["total"]==2
    print("[TEST 5] 重複來源合併：PASS")

    unknown=classify_source("https://law.lia-roc.org.tw/Law/Content")
    assert unknown["category"]=="unknown" and unknown["domain_status"]=="pending_review"
    print("[TEST 6] 未知網域待審核：PASS")
    print("\\n全部 STEP 10.5 離線測試通過！")

if __name__=="__main__":
    run_tests()
