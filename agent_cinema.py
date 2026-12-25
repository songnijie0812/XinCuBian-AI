"""Local cinematic motion for still images; fixed captions, finite FFmpeg jobs.
This is camera motion, not generated character animation or lip sync.
"""
import math
import json
from pathlib import Path
import unicodedata

MOTIONS = ("push_in", "pull_back", "pan_left", "pan_right", "still")
BEATS = ("hook", "problem", "discovery", "resolution", "takeaway")
SHOT_TYPES = ("wide", "medium", "close_up", "detail")
SOURCE_CARD_SECONDS = 5

DIRECTOR_PROMPT = """
採電影化生活短劇：前3秒以具體可視化問題吸引注意，不用空洞標題或台詞。
以一個問題、一個主要行動與一個清楚結尾為主，適度幽默但不取笑文化、口音或移工。
每幕額外輸出 beat、shot、motion；beat 用 hook/problem/discovery/resolution/takeaway；
shot 用 wide/medium/close_up/detail；motion 用 push_in/pull_back/pan_left/pan_right/still。
每幕畫面描述應明確交代誰在做什麼、場景及表情。維持角色辨識特徵。
角色為自然半寫實電影級成年人物，而非幼童卡通。
對白簡短且生活化，完整保留已查證的事實、適用條件與來源。
不為了反轉而虛構政策、承諾結果或增加未核實資訊。
"""


def scene_direction(scene, i, total):
    default_beat = "hook" if i == 0 else "takeaway" if i == total-1 else "problem" if i == 1 else "discovery"
    for key, allowed, fallback in (
        ("beat", BEATS, default_beat),
        ("shot", SHOT_TYPES, ("medium","wide","close_up","detail")[i%4]),
        ("motion", MOTIONS, MOTIONS[i%4]),
    ):
        val = scene.get(key, fallback)
        if not isinstance(val,str) or val not in allowed:
            raise ValueError("分鏡導演欄位不合法：" + key)
        scene[key] = val
    return scene


def motion_filter(motion, frames, size, fps):
    if motion not in MOTIONS or frames < 1:
        raise ValueError("運鏡設定異常")
    w,h=size
    progress=f"on/{max(1,frames-1)}"
    z,x,y="1","iw/2-iw/zoom/2","ih/2-ih/zoom/2"
    if motion=="push_in":
        z=f"1+0.07*({progress})"
    elif motion=="pull_back":
        z=f"1.07-0.07*({progress})"
    elif motion in ("pan_left","pan_right"):
        z="1.085"
        x=f"(iw-iw/zoom)*({progress})" if motion=="pan_right" else f"(iw-iw/zoom)*(1-({progress}))"
    return (f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps={fps},setsar=1")


def caption_overlay(scene, output, demo, size, *, draft=False):
    """Render fixed transparent captions; background camera moves underneath."""
    from PIL import Image, ImageDraw, ImageFont
    from media_engine import font_path, vietnamese_font_path
    frame=Image.new("RGBA",(720,1280),(0,0,0,0))
    d=ImageDraw.Draw(frame)
    vi=ImageFont.truetype(vietnamese_font_path(),31)
    zh=ImageFont.truetype(font_path(),30)
    small=ImageFont.truetype(font_path(),22)
    def wrap(text,font):
        lines=[]; line=""
        for word in unicodedata.normalize("NFC",text).split():
            candidate=(line+" "+word).strip()
            if d.textlength(candidate,font=font)<=630:
                line=candidate; continue
            if line: lines.append(line); line=""
            for ch in word:
                if line and d.textlength(line+ch,font=font)>630:
                    lines.append(line); line=""
                line+=ch
        if line: lines.append(line)
        return [(s,font) for s in lines]
    lines=wrap(scene["dialogue"],zh if any("\u3400"<=c<="\u9fff" for c in scene["dialogue"]) else vi)+wrap(scene["zh"],zh)
    box_height=43*len(lines)+34
    if box_height>600:
        raise ValueError("字幕過長，請縮短分鏡")
    top=1180-box_height
    d.rounded_rectangle((20,top,700,1180),radius=14,fill=(15,21,21,220))
    for n,(line,font) in enumerate(lines):
        d.text((360,top+14+n*43),line,font=font,anchor="mt",fill="white")
    d.rectangle((0,0,720,44),fill=(15,21,21,220))
    d.text((360,22),("待審草稿・勿發布｜" if draft else "虛構測試｜" if demo else "人工確認稿｜")+"AI 生成畫面與語音",font=small,fill="white",anchor="mm")
    frame.resize(size,Image.Resampling.LANCZOS).save(output)


def compose(folder, plan, demo, mode="快速", *, source_card=None, draft=False):
    from PIL import Image,ImageOps
    from media_engine import normalize_audio, run
    size,fps,preset={"快速":((480,854),15,"ultrafast"),"標準":((720,1280),24,"veryfast"),"高畫質":((1080,1920),24,"fast")}[mode]
    folder=Path(folder); clips=[]; timeline=[]; cursor=0.0
    if source_card is not None:
        if demo:
            raise ValueError("虛構測試不得插入官方資料片尾卡")
        source_card=Path(source_card)
        with Image.open(source_card) as im:
            if im.size != (720,1280):
                raise ValueError("片尾卡尺寸異常")
            im.verify()
    for s in plan["scenes"]:
        n=s["id"]
        seconds_audio=normalize_audio(folder/f"voice_{n:02}.wav",folder/f"voice_{n:02}_normalized.wav")
        seconds=max(s["end"]-s["start"],seconds_audio+0.35)
        if not math.isfinite(seconds) or not 0 < seconds <= 240:
            raise ValueError("分鏡音訊長度異常")
        frames=math.ceil(seconds*fps); seconds=frames/fps
        still=folder/f"camera_{n:02}.png"; overlay=folder/f"overlay_{n:02}.png"
        with Image.open(folder/f"scene_{n:02}.png") as im:
            ImageOps.fit(im.convert("RGB"),(size[0]*2,size[1]*2),Image.Resampling.LANCZOS).save(still)
        caption_overlay(s,overlay,demo,size,draft=draft)
        clip=folder/f"clip_{n:02}.mp4"; tmp=clip.with_suffix(".tmp.mp4")
        vf="[0:v]"+motion_filter(s.get("motion","still"),frames,size,fps)+"[camera];[camera][1:v]overlay=0:0:repeatlast=1,format=yuv420p[out]"
        run(["-i",still,"-i",overlay,"-i",folder/f"voice_{n:02}_normalized.wav",
             "-filter_complex_threads","1","-filter_complex",vf,"-map","[out]","-map","2:a:0",
             "-frames:v",str(frames),"-t",str(seconds),"-c:v","libx264","-preset",preset,
             "-threads","2","-c:a","aac","-ar","48000","-ac","2","-af","apad",tmp])
        tmp.replace(clip); clips.append(clip)
        timeline.append({"id":n,"start":cursor,"end":cursor+seconds,"audio_seconds":seconds_audio,"motion":s.get("motion","still")})
        cursor+=seconds
    if source_card is not None:
        # Static high-contrast QR, with its own finite silent AAC stream.
        # Match all narrative stream settings so concat does not drop audio.
        clip=folder/"clip_source_card.mp4"; tmp=clip.with_suffix(".tmp.mp4")
        seconds=SOURCE_CARD_SECONDS
        run(["-loop","1","-framerate",str(fps),"-i",source_card,
             "-f","lavfi","-i","anullsrc=channel_layout=stereo:sample_rate=48000",
             "-map","0:v:0","-map","1:a:0","-vf",
             f"scale={size[0]}:{size[1]}:flags=neighbor,setsar=1,format=yuv420p",
             "-t",str(seconds),"-c:v","libx264","-preset",preset,"-crf","16",
             "-threads","2","-c:a","aac","-ar","48000","-ac","2",tmp])
        tmp.replace(clip); clips.append(clip)
        timeline.append({"id":"source_card","start":cursor,"end":cursor+seconds,
                         "audio_seconds":0,"motion":"still"})
        cursor+=seconds
    listing=folder/"concat.txt"
    listing.write_text("\n".join("file '"+p.name+"'" for p in clips),encoding="utf-8")
    out=folder/"video.tmp.mp4"
    run(["-f","concat","-safe","0","-i",listing,"-c","copy","-movflags","+faststart",out])
    out.replace(folder/"video.mp4")
    (folder/"actual_timeline.json").write_text(json.dumps(timeline,indent=2),encoding="utf-8")
    return folder/"video.mp4",cursor
