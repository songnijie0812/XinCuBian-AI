
from source_manager import rank_sources, summarize_sources
from tools.official_search import _extract_all_sources


# ==========================================
# TEST 1：來源分類與權重排序
# ==========================================

def test_source_ranking():

    sample = [
        {
            "title": "一般未知網站",
            "url": "https://example.com/story"
        },
        {
            "title": "公視新聞網",
            "url": "https://news.pts.org.tw/story"
        },
        {
            "title": "中央健康保險署",
            "url": "https://www.nhi.gov.tw/page"
        },
        {
            "title": "報導者",
            "url": "https://www.twreporter.org/a/story"
        },
        {
            "title": "不安全 HTTP",
            "url": "http://example.org/story"
        },
    ]

    ranked = rank_sources(sample)

    # 驗證分類
    expected_categories = [
        "official",
        "quality_media",
        "quality_media",
        "unknown",
    ]

    actual_categories = [
        item["category"] for item in ranked
    ]

    assert actual_categories == expected_categories, (
        f"分類不符合預期：{actual_categories}"
    )

    # 驗證權重
    expected_weights = [100, 85, 85, 30]

    actual_weights = [
        item["weight"] for item in ranked
    ]

    assert actual_weights == expected_weights, (
        f"權重不符合預期：{actual_weights}"
    )

    # 驗證統計
    report = summarize_sources(sample)
    summary = report["summary"]

    assert summary["official"] == 1
    assert summary["quality_media"] == 2
    assert summary["unknown"] == 1
    assert summary["invalid"] == 1

    print("\n[TEST 1] 來源分類與排序：PASS")

    for item in ranked:
        print(
            f"{item['name']} | "
            f"{item['weight']} | "
            f"{item['title']}"
        )


# ==========================================
# TEST 2：搜尋來源與引用合併
# ==========================================

def test_extract_sources_from_response_shape():

    fake_response = {
        "output": [
            {
                "type": "web_search_call",
                "action": {
                    "sources": [
                        {
                            "type": "url",
                            "url": "https://www.nhi.gov.tw/a"
                        }
                    ]
                }
            },
            {
                "type": "message",
                "content": [
                    {
                        "type": "output_text",
                        "annotations": [
                            {
                                "type": "url_citation",
                                "title": "健保署",
                                "url": "https://www.nhi.gov.tw/a"
                            },
                            {
                                "type": "url_citation",
                                "title": "報導者",
                                "url": "https://www.twreporter.org/b"
                            }
                        ]
                    }
                ]
            }
        ]
    }

    sources = _extract_all_sources(fake_response)

    assert len(sources) == 2, (
        f"來源數量錯誤：{len(sources)}"
    )

    assert sources[0]["title"] == "健保署"
    assert sources[1]["title"] == "報導者"

    print("\n[TEST 2] 搜尋來源與引用合併：PASS")


# ==========================================
# MAIN
# ==========================================

if __name__ == "__main__":

    print("=" * 50)
    print("新厝邊 AI｜來源整合測試")
    print("=" * 50)

    test_source_ranking()

    test_extract_sources_from_response_shape()

    print("\n" + "=" * 50)
    print("全部離線測試通過！")
    print("=" * 50)
