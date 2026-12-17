from topic_classifier import (
    classify_topic,
    classify_with_keywords,
    get_search_strategy,
)


def run_tests():
    health_query = "越南籍新住民在台灣申請全民健康保險的資格及辦理方式"
    result = classify_topic(health_query)
    ids = {item["topic_id"] for item in result["topics"]}
    assert result["success"]
    assert "health" in ids
    assert "public_services" in ids
    print("[TEST 1] 健保問題多標籤分類：PASS")

    employment_query = "外籍配偶沒有工作，居留滿六個月後如何申請健保？"
    result = classify_topic(employment_query)
    ids = {item["topic_id"] for item in result["topics"]}
    assert "health" in ids
    assert "law_residency" in ids
    print("[TEST 2] 跨領域問題辨識：PASS")

    culture_query = "新住民在台灣可能遇到文化差異、歧視與社會融入問題嗎？"
    result = classify_topic(culture_query)
    ids = {item["topic_id"] for item in result["topics"]}
    assert "society_culture" in ids
    print("[TEST 3] 社會文化議題辨識：PASS")

    result = classify_topic(health_query)
    primary = [item for item in result["topics"] if item["role"] == "primary"]
    assert len(primary) == 1
    assert result["primary_topic"] == primary[0]["topic_id"]
    print("[TEST 4] 主要與次要議題區分：PASS")

    result = classify_topic(health_query)
    for item in result["topics"]:
        assert item["reason"]
        assert 0 <= item["confidence"] <= 1
        assert item["source_priors"]
    print("[TEST 5] 分類理由、信心及議題權重輸出：PASS")

    strategy = get_search_strategy(classify_topic(health_query))
    assert strategy["topics"]
    assert strategy["primary_topic"] is not None
    print("[TEST 6] 連動搜尋策略與權重設定：PASS")

    unknown = classify_topic("請問這件事應該怎麼處理？")
    assert unknown["needs_review"]
    assert unknown["primary_topic"] is None
    print("[TEST 7] 不明確問題標記人工確認：PASS")

    try:
        classify_topic("   ")
    except ValueError:
        pass
    else:
        raise AssertionError("空白問題應拒絕分類")
    print("[TEST 8] 空白輸入驗證：PASS")

    print("\n全部 STEP 10.6.3 離線測試通過！")


if __name__ == "__main__":
    run_tests()
