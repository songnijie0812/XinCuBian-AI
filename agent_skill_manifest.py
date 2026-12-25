"""Read declarative skill descriptions; the Python host retains tool authority."""
import json
from pathlib import Path
from agent_core import ACTIONS

SKILLS_PATH=Path(__file__).resolve().parent/"skills"/"agent_skills.json"

def load_skill_context(path=SKILLS_PATH):
    data=json.loads(Path(path).read_text(encoding="utf-8"))
    if (data.get("version")!=1 or not isinstance(data.get("decision_skills"),dict)
        or set(data["decision_skills"])!=set(ACTIONS)
        or not isinstance(data.get("production_skills"),dict)
        or set(data["production_skills"])!={"prepare_storyboard","render","remember"}):
        raise ValueError("技能清單與宿主技能不符")
    for item in (data["decision_skills"],data["production_skills"]):
        if not all(isinstance(v,str) and 0<len(v)<=500 for v in item.values()):
            raise ValueError("無效技能說明")
    return "\n已載入技能清單（由宿主程式強制可用技能及審核規則）：\n"+json.dumps(data,ensure_ascii=False)
