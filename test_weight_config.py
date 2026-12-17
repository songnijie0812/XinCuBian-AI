from weight_config import (
    METRIC_WEIGHTS,
    SOURCE_TYPES,
    TOPIC_SOURCE_PRIORS,
    calculate_source_score,
    get_metric_weights,
    get_topic_source_priors,
    set_metric_weights,
    set_topic_source_priors,
    validate_metric_weights,
    validate_topic_source_priors,
)


def run_tests():
    assert validate_metric_weights() == []
    assert abs(sum(METRIC_WEIGHTS.values()) - 1.0) < 1e-9
    print("[TEST 1] 四項指標比例總和為 100%：PASS")

    health = get_topic_source_priors("health")
    society = get_topic_source_priors("society_culture")
    assert health["official"] > health["quality_media"]
    assert society["quality_media"] > society["official"]
    print("[TEST 2] 不同議題具有不同來源優先順序：PASS")

    assert set(TOPIC_SOURCE_PRIORS) == {
        "health", "law_residency", "employment", "education_family",
        "daily_community", "society_culture", "finance_welfare",
        "public_services",
    }
    for topic_id, priors in TOPIC_SOURCE_PRIORS.items():
        assert validate_topic_source_priors(priors) == []
    print("[TEST 3] 八大領域來源設定完整：PASS")

    custom_priors = {
        "official": 98,
        "legal_primary": 95,
        "academic": 90,
        "quality_media": 88,
        "general_media": 60,
        "unknown": 20,
    }
    custom_config = {}
    saved = set_topic_source_priors(
        "digital_literacy", custom_priors, config=custom_config
    )
    assert saved["official"] == 98
    assert "digital_literacy" in custom_config
    print("[TEST 4] 新增自訂議題權重：PASS")

    temporary_weights = {}
    updated = set_metric_weights(
        {
            "credibility": 0.40,
            "relevance": 0.30,
            "evidence_directness": 0.20,
            "freshness": 0.10,
        },
        config=temporary_weights,
    )
    assert abs(sum(updated.values()) - 1.0) < 1e-9
    print("[TEST 5] 管理者調整指標比重：PASS")

    try:
        set_metric_weights(
            {
                "credibility": 0.40,
                "relevance": 0.30,
                "evidence_directness": 0.20,
                "freshness": 0.20,
            },
            config={},
        )
    except ValueError:
        pass
    else:
        raise AssertionError("總和不為 100% 的權重應被拒絕")
    print("[TEST 6] 無效指標比例拒絕儲存：PASS")

    score = calculate_source_score(
        {
            "credibility": 100,
            "relevance": 100,
            "evidence_directness": 95,
            "freshness": 90,
        }
    )
    assert score == 97.5
    print("[TEST 7] 四指標加權計算正確：PASS")

    try:
        calculate_source_score(
            {
                "credibility": 100,
                "relevance": 100,
                "evidence_directness": 95,
                "freshness": 101,
            }
        )
    except ValueError:
        pass
    else:
        raise AssertionError("超出 0–100 的分數應被拒絕")
    print("[TEST 8] 評估分數範圍驗證：PASS")

    print("\n全部 STEP 10.6.2 離線測試通過！")


if __name__ == "__main__":
    run_tests()
