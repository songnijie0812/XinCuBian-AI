from source_evaluator import (
    build_assessment_template,
    evaluate_source,
    evaluate_sources,
)


SOURCE = {
    "title": "中央健康保險署：非本國籍人士",
    "url": "https://www.nhi.gov.tw/example",
    "publisher": "衛生福利部中央健康保險署",
    "published_at": "2026-01-01",
    "category": "official",
}

COMPLETE_ASSESSMENTS = {
    "credibility": {
        "score": 100,
        "reason": "發布機關為健保主管機關。",
        "evidence": "頁面機關資訊及官方網域。",
    },
    "relevance": {
        "score": 100,
        "reason": "內容直接討論非本國籍人士健保資格。",
        "evidence": "頁面標題及相關段落。",
    },
    "evidence_directness": {
        "score": 95,
        "reason": "頁面直接列出加保條件與辦理方式。",
        "evidence": "頁面資格及投保方式段落。",
    },
    "freshness": {
        "score": 90,
        "reason": "頁面可辨識發布或更新日期，仍應核對最新法規。",
        "evidence": "頁面日期欄位。",
    },
}


def run_tests():
    result = evaluate_source(
        source=SOURCE,
        topic_id="health",
        assessments=COMPLETE_ASSESSMENTS,
    )
    assert result["score_status"] == "complete"
    assert result["overall_score"] == 97.5
    print("[TEST 1] 四項指標完整時正確計算總分：PASS")

    partial = dict(COMPLETE_ASSESSMENTS)
    partial["freshness"] = {
        "score": None,
        "reason": "頁面沒有可辨識的發布或更新日期。",
        "evidence": "",
    }
    result = evaluate_source(
        source=SOURCE,
        topic_id="health",
        assessments=partial,
    )
    assert result["overall_score"] is None
    assert result["score_status"] == "incomplete"
    assert result["unknown_metrics"] == ["freshness"]
    assert result["coverage"] == 0.75
    print("[TEST 2] 未知指標不虛構分數：PASS")

    template = build_assessment_template()
    assert all(item["score"] is None for item in template.values())
    print("[TEST 3] 空白評估表預設為未知：PASS")

    try:
        bad = dict(COMPLETE_ASSESSMENTS)
        bad["relevance"] = {"score": 101, "reason": "超出範圍", "evidence": ""}
        evaluate_source(source=SOURCE, topic_id="health", assessments=bad)
    except ValueError:
        pass
    else:
        raise AssertionError("超出 0–100 的評分應被拒絕")
    print("[TEST 4] 評分範圍驗證：PASS")

    try:
        bad = dict(COMPLETE_ASSESSMENTS)
        bad["credibility"] = {"score": 90, "reason": "", "evidence": ""}
        evaluate_source(source=SOURCE, topic_id="health", assessments=bad)
    except ValueError:
        pass
    else:
        raise AssertionError("有分數但沒有理由應被拒絕")
    print("[TEST 5] 評分必須附理由：PASS")

    result = evaluate_source(
        source=SOURCE,
        topic_id="health",
        assessments=COMPLETE_ASSESSMENTS,
    )
    assert result["topic_source_prior"] == 100
    assert result["overall_score"] == 97.5
    assert result["topic_source_prior"] != result["overall_score"] or (
        result["topic_source_prior_note"]
    )
    print("[TEST 6] 來源類型先驗與文章分數分開：PASS")

    items = [
        {
            "source": {**SOURCE, "title": "完整評估來源"},
            "assessments": COMPLETE_ASSESSMENTS,
        },
        {
            "source": {**SOURCE, "title": "部分評估來源"},
            "assessments": partial,
        },
    ]
    ranked = evaluate_sources(items, topic_id="health")
    assert ranked[0]["source"]["title"] == "完整評估來源"
    assert ranked[1]["overall_score"] is None
    print("[TEST 7] 批次評估與排序：PASS")

    try:
        evaluate_source(
            source=SOURCE,
            topic_id="health",
            assessments={"credibility": COMPLETE_ASSESSMENTS["credibility"]},
        )
    except ValueError:
        pass
    else:
        raise AssertionError("缺少指標應被拒絕")
    print("[TEST 8] 必要指標完整性驗證：PASS")

    print("\n全部 STEP 10.6.4 離線測試通過！")


if __name__ == "__main__":
    run_tests()
