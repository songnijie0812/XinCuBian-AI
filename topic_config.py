"""
新厝邊 AI — Topic Configuration
STEP 10.6.1：八大領域、子議題、關鍵字與可擴充分類設定。

設計原則：
1. 八大領域是第一版預設分類，不是封閉清單。
2. 一個問題可以命中多個領域（multi-label）。
3. 分類關鍵字只用於初步提示，不能取代語意判斷或人工確認。
4. 新增分類時先驗證欄位，並可輸出成設定資料供管理者介面使用。
5. 本模組不呼叫 GPT API，也不進行網站可信度評分。
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, Iterable, List, Optional


TOPIC_CONFIG: Dict[str, Dict[str, Any]] = {
    "health": {
        "name": "醫療與健康",
        "description": "健保、就醫、醫療資源、生育與健康照護。",
        "subtopics": {
            "national_health_insurance": {
                "name": "全民健康保險",
                "keywords": ["健保", "全民健康保險", "健康保險", "加保", "投保", "保險費"],
            },
            "medical_access": {
                "name": "就醫與醫療資源",
                "keywords": ["就醫", "看病", "醫院", "診所", "掛號", "急診", "轉診"],
            },
            "maternal_child_health": {
                "name": "生育與婦幼健康",
                "keywords": ["懷孕", "生育", "產檢", "孕婦", "婦幼", "育兒健康"],
            },
            "vaccination": {
                "name": "疫苗與預防保健",
                "keywords": ["疫苗", "接種", "預防接種", "健康檢查", "篩檢"],
            },
            "mental_health": {
                "name": "心理健康",
                "keywords": ["心理健康", "心理諮商", "心理支持", "情緒困擾"],
            },
            "long_term_care": {
                "name": "長期照顧",
                "keywords": ["長照", "長期照顧", "居家照護", "照顧服務"],
            },
        },
    },
    "law_residency": {
        "name": "法律與居留",
        "description": "居留、簽證、國籍、家庭身分及法律權益。",
        "subtopics": {
            "residency": {
                "name": "居留與延期",
                "keywords": ["居留", "居留證", "延期居留", "永久居留", "外僑居留"],
            },
            "visa_entry_exit": {
                "name": "簽證與出入境",
                "keywords": ["簽證", "入境", "出境", "停留期限", "入出境"],
            },
            "nationality": {
                "name": "國籍與歸化",
                "keywords": ["國籍", "歸化", "喪失國籍", "雙重國籍", "入籍"],
            },
            "family_status": {
                "name": "婚姻與家庭身分",
                "keywords": ["外籍配偶", "婚姻", "離婚", "配偶", "依親"],
            },
            "legal_rights": {
                "name": "法律權益與法律扶助",
                "keywords": ["法律扶助", "法律權益", "法律諮詢", "訴訟", "法律責任"],
            },
        },
    },
    "employment": {
        "name": "就業與勞動",
        "description": "工作許可、求職、勞動條件及職場權益。",
        "subtopics": {
            "work_permit": {
                "name": "工作許可",
                "keywords": ["工作許可", "工作證", "聘僱許可", "工作資格"],
            },
            "job_search": {
                "name": "求職與就業服務",
                "keywords": ["求職", "找工作", "就業服務", "職業介紹", "履歷"],
            },
            "wages_hours": {
                "name": "薪資與工時",
                "keywords": ["薪資", "工資", "最低工資", "加班", "工時", "休假"],
            },
            "labor_rights": {
                "name": "勞動權益",
                "keywords": ["勞動權益", "勞基法", "資遣", "職災", "勞資爭議"],
            },
            "workplace_communication": {
                "name": "職場溝通",
                "keywords": ["職場溝通", "職場文化", "職場歧視", "職場霸凌"],
            },
        },
    },
    "education_family": {
        "name": "教育與家庭",
        "description": "子女就學、家庭教育、親職支持及語言學習。",
        "subtopics": {
            "school_enrollment": {
                "name": "子女就學與入學",
                "keywords": ["子女教育", "入學", "就學", "學區", "轉學", "註冊"],
            },
            "parenting": {
                "name": "親職與家庭支持",
                "keywords": ["親職", "家庭教育", "育兒", "親子", "托育"],
            },
            "language_learning": {
                "name": "語言學習",
                "keywords": ["中文學習", "華語", "語言課程", "母語", "越南語學習"],
            },
            "scholarships": {
                "name": "獎助學金與教育資源",
                "keywords": ["獎學金", "助學金", "教育補助", "學費補助"],
            },
        },
    },
    "daily_community": {
        "name": "生活與社區",
        "description": "租屋、交通、消費、環境及鄰里生活。",
        "subtopics": {
            "housing": {
                "name": "租屋與居住",
                "keywords": ["租屋", "租房", "租金", "租賃", "押金", "房東"],
            },
            "transportation": {
                "name": "交通與駕照",
                "keywords": ["交通", "駕照", "機車", "汽車", "大眾運輸", "公車"],
            },
            "consumer_protection": {
                "name": "消費與消費者保護",
                "keywords": ["消費糾紛", "消費者保護", "退貨", "詐騙", "契約"],
            },
            "waste_environment": {
                "name": "環境與垃圾回收",
                "keywords": ["垃圾", "回收", "資源回收", "環境清潔", "廢棄物"],
            },
            "neighbor_relations": {
                "name": "鄰里相處",
                "keywords": ["鄰居", "鄰里", "社區活動", "社區生活", "噪音"],
            },
        },
    },
    "society_culture": {
        "name": "社會與文化",
        "description": "文化差異、社會參與、歧視、多元文化及生活經驗。",
        "subtopics": {
            "cultural_adaptation": {
                "name": "文化差異與適應",
                "keywords": ["文化差異", "文化適應", "生活習慣", "跨文化", "文化衝擊"],
            },
            "discrimination": {
                "name": "歧視與平等",
                "keywords": ["歧視", "偏見", "不平等", "種族歧視", "性別歧視"],
            },
            "social_inclusion": {
                "name": "社會融入與參與",
                "keywords": ["社會融入", "融入", "社會參與", "歸屬感", "多元文化"],
            },
            "life_experience": {
                "name": "新住民生活經驗",
                "keywords": ["新住民生活", "生活經驗", "生活困難", "新住民處境", "移民經驗"],
            },
            "human_rights": {
                "name": "人權與支持服務",
                "keywords": ["人權", "家庭暴力", "人口販運", "求助", "保護服務"],
            },
        },
    },
    "finance_welfare": {
        "name": "經濟與福利",
        "description": "社會福利、補助、稅務、金融及家庭經濟支持。",
        "subtopics": {
            "social_benefits": {
                "name": "社會福利與補助",
                "keywords": ["社會福利", "補助", "津貼", "急難救助", "福利資格"],
            },
            "tax": {
                "name": "稅務與報稅",
                "keywords": ["報稅", "所得稅", "稅務", "扣繳", "免稅"],
            },
            "banking": {
                "name": "銀行與金融服務",
                "keywords": ["銀行開戶", "金融服務", "匯款", "貸款", "信用卡"],
            },
            "family_finance": {
                "name": "家庭經濟支持",
                "keywords": ["家庭經濟", "生活補助", "育兒津貼", "經濟扶助"],
            },
        },
    },
    "public_services": {
        "name": "公共服務",
        "description": "政府機關服務、行政申辦、文件及多語服務。",
        "subtopics": {
            "government_application": {
                "name": "政府申辦與行政流程",
                "keywords": ["政府申辦", "申請流程", "辦理方式", "申請文件", "行政程序"],
            },
            "document_services": {
                "name": "證明文件與文件驗證",
                "keywords": ["文件驗證", "證明文件", "戶籍謄本", "出生證明", "文件翻譯"],
            },
            "multilingual_services": {
                "name": "多語服務與通譯",
                "keywords": ["通譯", "翻譯服務", "多語服務", "越南語服務", "新住民服務中心"],
            },
            "local_government": {
                "name": "地方政府服務",
                "keywords": ["區公所", "鄉公所", "縣政府", "市政府", "服務中心"],
            },
        },
    },
}


def get_topic_config() -> Dict[str, Dict[str, Any]]:
    """回傳設定副本，避免呼叫端直接修改全域預設值。"""
    return deepcopy(TOPIC_CONFIG)


def list_topics() -> List[Dict[str, Any]]:
    """列出所有主要領域及其子議題。"""
    result = []
    for topic_id, config in TOPIC_CONFIG.items():
        result.append({
            "id": topic_id,
            "name": config["name"],
            "description": config["description"],
            "subtopics": [
                {
                    "id": subtopic_id,
                    "name": subtopic["name"],
                    "keywords": list(subtopic.get("keywords", [])),
                }
                for subtopic_id, subtopic in config.get("subtopics", {}).items()
            ],
        })
    return result


def get_topic(topic_id: str) -> Optional[Dict[str, Any]]:
    """依 ID 取得主要領域設定；不存在時回傳 None。"""
    config = TOPIC_CONFIG.get(topic_id)
    return deepcopy(config) if config else None


def find_keyword_matches(query: str) -> List[Dict[str, Any]]:
    """
    以關鍵字提供可解釋的初步多標籤分類結果。
    此函式不宣稱理解完整語意；未命中不代表問題不屬於該領域。
    """
    if not isinstance(query, str) or not query.strip():
        return []

    text = query.strip()
    matches = []

    for topic_id, config in TOPIC_CONFIG.items():
        matched_subtopics = []
        all_keywords = []

        for subtopic_id, subtopic in config.get("subtopics", {}).items():
            hits = [
                keyword for keyword in subtopic.get("keywords", [])
                if keyword and keyword in text
            ]
            if hits:
                matched_subtopics.append({
                    "id": subtopic_id,
                    "name": subtopic["name"],
                    "matched_keywords": hits,
                })
                all_keywords.extend(hits)

        if matched_subtopics:
            matches.append({
                "topic_id": topic_id,
                "topic_name": config["name"],
                "matched_keywords": sorted(set(all_keywords)),
                "matched_subtopics": matched_subtopics,
                "match_count": len(set(all_keywords)),
            })

    matches.sort(key=lambda item: item["match_count"], reverse=True)
    return matches


def add_topic(
    topic_id: str,
    name: str,
    description: str,
    subtopics: Optional[Dict[str, Dict[str, Any]]] = None,
    *,
    config: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    將新領域加入指定設定字典。
    預設寫入 TOPIC_CONFIG；可傳入 deepcopy(get_topic_config()) 做暫存編輯。
    正式持久化應由管理者介面寫入設定檔或資料庫。
    """
    target = TOPIC_CONFIG if config is None else config

    if not isinstance(topic_id, str) or not topic_id.strip():
        raise ValueError("topic_id 不可為空")
    if topic_id in target:
        raise ValueError(f"領域 ID 已存在：{topic_id}")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("領域名稱不可為空")
    if not isinstance(description, str) or not description.strip():
        raise ValueError("領域說明不可為空")

    clean_subtopics: Dict[str, Dict[str, Any]] = {}
    for sub_id, sub in (subtopics or {}).items():
        if not isinstance(sub_id, str) or not sub_id.strip():
            raise ValueError("子議題 ID 不可為空")
        if not isinstance(sub, dict):
            raise ValueError(f"子議題設定必須是字典：{sub_id}")
        sub_name = sub.get("name")
        keywords = sub.get("keywords", [])
        if not isinstance(sub_name, str) or not sub_name.strip():
            raise ValueError(f"子議題名稱不可為空：{sub_id}")
        if not isinstance(keywords, list) or not all(
            isinstance(word, str) and word.strip() for word in keywords
        ):
            raise ValueError(f"子議題關鍵字必須是非空字串清單：{sub_id}")
        clean_subtopics[sub_id] = {
            "name": sub_name.strip(),
            "keywords": list(dict.fromkeys(word.strip() for word in keywords)),
        }

    entry = {
        "name": name.strip(),
        "description": description.strip(),
        "subtopics": clean_subtopics,
    }
    target[topic_id] = entry
    return deepcopy(entry)


def remove_topic(
    topic_id: str,
    *,
    config: Optional[Dict[str, Dict[str, Any]]] = None,
) -> bool:
    """
    從指定設定字典移除自訂領域。
    預設設定中的八大領域受保護，避免誤刪核心分類。
    """
    target = TOPIC_CONFIG if config is None else config
    if config is None and topic_id in TOPIC_CONFIG:
        raise ValueError("預設八大領域不可直接刪除；請使用停用或封存機制")
    return target.pop(topic_id, None) is not None


def validate_topic_config(
    config: Optional[Dict[str, Dict[str, Any]]] = None,
) -> List[str]:
    """回傳設定錯誤清單；空清單代表結構檢查通過。"""
    target = TOPIC_CONFIG if config is None else config
    errors = []

    if not isinstance(target, dict) or not target:
        return ["領域設定必須是非空字典"]

    for topic_id, topic in target.items():
        if not isinstance(topic_id, str) or not topic_id.strip():
            errors.append("存在空白或無效的領域 ID")
            continue
        if not isinstance(topic, dict):
            errors.append(f"{topic_id} 的設定必須是字典")
            continue
        if not isinstance(topic.get("name"), str) or not topic["name"].strip():
            errors.append(f"{topic_id} 缺少有效的領域名稱")
        if not isinstance(topic.get("description"), str) or not topic["description"].strip():
            errors.append(f"{topic_id} 缺少有效的領域說明")
        if not isinstance(topic.get("subtopics", {}), dict):
            errors.append(f"{topic_id} 的 subtopics 必須是字典")
            continue

        for sub_id, sub in topic.get("subtopics", {}).items():
            if not isinstance(sub, dict):
                errors.append(f"{topic_id}.{sub_id} 必須是字典")
                continue
            if not isinstance(sub.get("name"), str) or not sub["name"].strip():
                errors.append(f"{topic_id}.{sub_id} 缺少有效名稱")
            keywords = sub.get("keywords", [])
            if not isinstance(keywords, list):
                errors.append(f"{topic_id}.{sub_id} 的 keywords 必須是清單")
            elif not all(isinstance(x, str) and x.strip() for x in keywords):
                errors.append(f"{topic_id}.{sub_id} 含有無效關鍵字")

    return errors
