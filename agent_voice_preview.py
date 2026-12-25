"""Optional local voice audition; never runs without explicit live request."""
import argparse
import os
from pathlib import Path
from agent_policy import BASE, load_policy
from media_engine import voice, duration

SAMPLE = "Xin chào! Hôm nay chúng ta cùng khám phá cuộc sống ở Đài Loan nhé."


def make_previews(client, folder, candidates):
    folder=Path(folder); folder.mkdir(parents=True,exist_ok=True)
    result=[]
    for name, voice_id in candidates.items():
        if name not in {"Mai","Minh"} or voice_id not in {"coral","onyx","sage","alloy"}:
            raise ValueError("候選角色或聲線不合法")
        out=folder/f"{name}_{voice_id}.wav"
        if not out.exists():
            tmp=out.with_suffix(".tmp.wav")
            voice(client,SAMPLE,voice_id,tmp)
            duration(tmp)
            tmp.replace(out)
        else:
            duration(out)
        result.append(out)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live",action="store_true",required=True,help="明確同意本次最多兩次配音 API")
    a=p.parse_args()
    from dotenv import load_dotenv
    from openai import OpenAI
    load_dotenv(BASE/".env")
    if not os.getenv("OPENAI_API_KEY","").strip():
        p.error("缺少 OPENAI_API_KEY；不可提交金鑰")
    roles=load_policy()["brand"]["roles"]
    paths=make_previews(OpenAI(timeout=120,max_retries=0),BASE/"outputs"/"voice_preview",
                        {r["name"]:r["voice_candidate"] for r in roles})
    for path in paths:
        print(path)
    print("請實際試聽兩位角色。預覽不代表聲線核准。")


if __name__=="__main__":main()
