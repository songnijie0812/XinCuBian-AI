from topic_config import (
    TOPIC_CONFIG,
    add_topic,
    find_keyword_matches,
    get_topic,
    list_topics,
    remove_topic,
    validate_topic_config,
)


def run_tests():
    assert len(TOPIC_CONFIG) == 8
    assert validate_topic_config() == []
    print("[TEST 1] 八大領域設定完整：PASS")

    health_query = "越南籍新住民在台灣申請全民健康保險的資格及辦理方式"
    matches = find_keyword_matches(health_query)
    ids = {item["topic_id"] for item in matches}
    assert "health" in ids
    assert "public_services" in ids
    print("[TEST 2] 健保問題多標籤初步分類：PASS")

    social_query = "越南籍新住民在台灣生活可能面臨哪些文化差異、社會歧視與融入困難？"
    matches = find_keyword_matches(social_query)
    ids = {item["topic_id"] for item in matches}
    assert "society_culture" in ids
    print("[TEST 3] 社會文化議題辨識：PASS")

    assert get_topic("health")["name"] == "醫療與健康"
    assert len(list_topics()) == 8
    print("[TEST 4] 領域查詢與清單輸出：PASS")

    custom = {}
    add_topic(
        "digital_literacy",
        "數位生活",
        "數位工具、網路安全及資訊識讀。",
        {"online_safety": {"name": "網路安全", "keywords": ["網路安全", "個資保護"]}},
        config=custom,
    )
    assert "digital_literacy" in custom
    assert validate_topic_config(custom) == []
    print("[TEST 5] 新增自訂領域：PASS")

    try:
        add_topic(
            "digital_literacy", "重複領域", "測試",
            config=custom,
        )
    except ValueError:
        pass
    else:
        raise AssertionError("重複領域 ID 應被拒絕")
    print("[TEST 6] 防止重複領域 ID：PASS")

    try:
        remove_topic("health")
    except ValueError:
        pass
    else:
        raise AssertionError("預設八大領域不可直接刪除")
    print("[TEST 7] 保護預設核心領域：PASS")

    print("\n全部 STEP 10.6.1 離線測試通過！")


if __name__ == "__main__":
    run_tests()
