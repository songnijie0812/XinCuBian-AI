"""python agent_cli.py --demo (零 API) | python agent_cli.py --live (需已設定 API)。"""
import argparse
import os
from pathlib import Path
from agent_core import Agent, Planner, ResponseBudget, recent_topics, save_run
from agent_policy import brand_prompt
from agent_reflection import lessons_prompt

BASE = Path(__file__).resolve().parent


class DemoPlanner:
    """固定測試案例，不是 GPT 推理。驗證分支、重試與審核閘門。"""
    def __init__(self):
        self.steps = iter([
            ("select_topic", "模擬主題 A"),
            ("search", "模擬查詢一"),
            ("select_topic", "模擬主題 B"),
            ("search", "模擬查詢二"),
            ("draft", "模擬初稿"),
            ("screen", ""),
            ("draft", "模擬修正稿"),
            ("screen", ""),
        ])

    def decide(self, state, history, goal):
        action, value = next(self.steps)
        return {"action":action,"value":value,"purpose":"離線測試案例"}


class DemoSkills:
    def __init__(self):
        self.searches = 0
        self.screens = 0

    def search(self, topic, query):
        self.searches += 1
        if self.searches == 1:
            return [], []
        return [{"url":"https://example.invalid/demo"}], [{"text":"測試資料，非真實證據"}]

    def draft(self, topic, sources, evidence, direction, old_draft, old_report):
        return "【離線測試稿，不可用於正式宣導】" + direction

    def screen(self, draft, sources, evidence):
        self.screens += 1
        # 故意維持阻擋：模擬資料永遠不能核准真實腳本。
        return {"validation_errors":["模擬審核：不具真實證據"]}, False


def main():
    p = argparse.ArgumentParser(description="新厝邊 AI Agent v2.1")
    modes = p.add_mutually_exclusive_group()
    modes.add_argument("--demo", action="store_true", help="離線固定情境測試")
    modes.add_argument("--live", action="store_true", help="明確同意本次呼叫 OpenAI API")
    p.add_argument("--model", default=os.getenv("NEW_NEIGHBOR_AGENT_MODEL", "gpt-4.1-mini"))
    p.add_argument("--max-calls", type=int, default=18, choices=range(1, 19), metavar="1-18")
    p.add_argument("--max-steps", type=int, default=12, choices=range(1, 13), metavar="1-12")
    args = p.parse_args()
    print("新厝邊 AI Agent v2.1｜" + ("LIVE（可能產生費用）" if args.live else "DEMO（離線，不呼叫 API）"))
    folder = BASE / "data" / "agent_runs"
    budget = None
    if args.live:
        from dotenv import load_dotenv
        from openai import OpenAI
        from sqlite_source_registry import SQLiteSourceRegistry
        from agent_tools import ExistingSkills
        load_dotenv(BASE / ".env")
        if not os.getenv("OPENAI_API_KEY", "").strip():
            p.error("未設定 OPENAI_API_KEY。請使用安全的環境變數；勿貼在聊天或提交到 GitHub。")
        soul = (BASE / "soul.md").read_text(encoding="utf-8") + "\n" + brand_prompt() + lessons_prompt()
        budget = ResponseBudget(OpenAI(timeout=90, max_retries=0), args.max_calls)
        registry = SQLiteSourceRegistry()
        planner = Planner(budget, args.model, soul)
        skills = ExistingSkills(budget, args.model, registry, soul)
    else:
        planner, skills = DemoPlanner(), DemoSkills()
    def log(e):
        print(f"[{e['action']}] {e['outcome']}", flush=True)
    agent = Agent(planner, skills, max_steps=min(args.max_steps,8) if not args.live else args.max_steps, on_event=log)
    state = agent.run(history=recent_topics(folder) if args.live else [])
    result = save_run(state, folder, api_calls=budget.used if budget else 0, demo=not args.live)
    print(f"結果：{state.status}\nAPI 呼叫：{budget.used if budget else 0}\n紀錄：{result.relative_to(BASE)}")
    if args.live and state.status != "awaiting_human_review":
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
