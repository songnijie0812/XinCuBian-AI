from 期末.conflict_detector import compare_claims, detect_conflicts, format_conflict_report


def make_claim(
    title, url, claim, subject="非受僱者", condition="持居留證且符合六個月居留條件",
    polarity=None, weight=100, valid_period="2026",
    topic="健保投保資格", metric=None, value=None, unit=None,
):
    return {
        "claim": claim,
        "source_title": title,
        "source_url": url,
        "source_category": "official" if weight == 100 else "quality_media",
        "source_weight": weight,
        "topic": topic,
        "subject": subject,
        "condition": condition,
        "polarity": polarity,
        "valid_period": valid_period,
        "metric": metric,
        "value": value,
        "unit": unit,
    }


def run_tests():
    # Test 1: 同對象、同條件、同期間，肯定與否定相反。
    a = make_claim(
        "官方資料 A", "https://example.gov.tw/a",
        "此類對象需要符合六個月居留條件。",
        polarity="positive",
    )
    b = make_claim(
        "來源 B", "https://example.org/b",
        "此類對象不需要符合六個月居留條件。",
        polarity="negative", weight=50,
    )
    assert compare_claims(a, b)["status"] == "contradiction"
    print("[TEST 1] 明確相反主張：PASS")

    # Test 2: 受僱者與非受僱者不同，不應誤判為矛盾。
    employed = make_claim(
        "官方資料 A", "https://example.gov.tw/employed",
        "受僱者自受僱日起投保。",
        subject="有一定雇主之受僱者",
        condition="受僱於符合規定的投保單位",
        polarity="positive",
    )
    non_employed = make_claim(
        "官方資料 B", "https://example.gov.tw/non-employed",
        "非受僱者須符合居留期間條件。",
        subject="非受僱者",
        condition="未受僱且持有居留證明文件",
        polarity="positive",
    )
    assert compare_claims(employed, non_employed)["status"] == "different_context"
    print("[TEST 2] 適用對象不同：PASS")

    # Test 3: 不同適用期間先標示期間不同。
    old = make_claim(
        "舊版資料", "https://example.gov.tw/old",
        "某項規定為六個月。",
        valid_period="2024",
        polarity="positive",
    )
    new = make_claim(
        "新版資料", "https://example.gov.tw/new",
        "某項規定已更新。",
        valid_period="2026",
        polarity="negative",
    )
    assert compare_claims(old, new)["status"] == "different_context"
    print("[TEST 3] 適用期間不同：PASS")

    # Test 4: 批次分析與報告輸出。
    report = detect_conflicts([a, b, employed, non_employed])
    assert report["total_claims"] == 4
    assert report["total_comparisons"] == 6
    assert report["summary"]["contradiction"] >= 1
    assert isinstance(format_conflict_report(report), str)
    print("[TEST 4] 批次分析與報告輸出：PASS")

    print("\n全部離線測試通過！")


if __name__ == "__main__":
    run_tests()
