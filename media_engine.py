import os, subprocess, wave, math, hashlib, json
from pathlib import Path

def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()

def run(args, timeout=120):
    cmd=[ffmpeg(),'-hide_banner','-nostdin','-loglevel','error','-y',*map(str,args)]
    try:
        p=subprocess.run(cmd,capture_output=True,timeout=timeout)
    except subprocess.TimeoutExpired as e:
        raise RuntimeError(f'FFmpeg 超過 {timeout} 秒；圖片與配音仍保留。命令：{cmd!r}；日誌：{(e.stderr or b"").decode(errors="replace")[-1500:]}') from e
    if p.returncode: raise RuntimeError(p.stderr.decode(errors='replace')[-2500:])

def voice(client, text, speaker, path):
    model=os.getenv('NEW_NEIGHBOR_TTS_MODEL','gpt-4o-mini-tts')
    with client.audio.speech.with_streaming_response.create(model=model,voice=speaker,input=text,response_format='wav',instructions='Read exactly the supplied text, naturally, friendly and lively. Do not add words.') as r:
        r.stream_to_file(path)

def normalize_audio(path, target):
    # Streaming WAV headers may contain placeholder sizes; count decoded samples instead.
    cmd=[ffmpeg(),'-hide_banner','-nostdin','-loglevel','error','-i',str(path),'-map','0:a:0','-t','241','-ac','1','-ar','24000','-f','s16le','pipe:1']
    result=subprocess.run(cmd,capture_output=True,timeout=30)
    if result.returncode:
        raise ValueError(f'音訊解碼失敗：{path.name}：{result.stderr.decode(errors="replace")[-1500:]}')
    raw=result.stdout
    seconds=len(raw)/48000
    if not 0 < seconds <= 240 or len(raw)%2:
        raise ValueError(f'實際音訊長度異常：{path.name}，{seconds:.2f} 秒')
    with wave.open(str(target),'wb') as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(24000); f.writeframes(raw)
    return seconds

def duration(path):
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        return normalize_audio(Path(path),Path(tmp)/'decoded.wav')

def _fontconfig_fonts(language):
    """Ask Linux fontconfig for paths; Windows and minimal systems can skip."""
    try:
        r=subprocess.run(['fc-list',':lang='+language,'-f','%{file}\n'],
                         capture_output=True,text=True,timeout=5,check=True)
        return sorted(set(r.stdout.splitlines()))
    except (OSError,subprocess.SubprocessError):
        return []

def font_path():
    candidates=[os.getenv('NEW_NEIGHBOR_FONT',''), 'C:/Windows/Fonts/msjh.ttc',
                'C:/Windows/Fonts/msjh.ttf','/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc']
    for p in candidates:
        if p and Path(p).is_file(): return p
    for p in _fontconfig_fonts('zh-tw'):
        if Path(p).is_file(): return p
    raise RuntimeError('找不到中文字型，請確認 fonts-noto-cjk 已安裝或設定 NEW_NEIGHBOR_FONT')

def _supports_vietnamese(path):
    # Compare rendered glyph masks against a deliberately unassigned code point.
    from PIL import ImageFont
    try:
        f=ImageFont.truetype(str(path),30)
        def glyph(c):
            mask=f.getmask(c)
            return mask.size, bytes(mask)
        missing=glyph(chr(0x10FFFF))
        chars='ĂăÂâĐđÊêÔôƠơƯưÀàÁáÃãÈèÉéÌìÍíÒòÓóÕõÙùÚúÝý'
        chars+=''.join(chr(i) for i in range(0x1EA0,0x1EFA))
        return all(glyph(c)!=missing and any(glyph(c)[1]) for c in chars)
    except (OSError,ValueError):
        return False

def vietnamese_font_path():
    candidates=[
        os.getenv('NEW_NEIGHBOR_VI_FONT',''),
        Path(__file__).resolve().parent/'fonts'/'DejaVuSans.ttf',
        'C:/Windows/Fonts/arial.ttf',
        'C:/Windows/Fonts/segoeui.ttf',
        '/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf',
        '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
    ]
    for p in candidates:
        if p and Path(p).is_file() and _supports_vietnamese(p): return str(p)
    for p in _fontconfig_fonts('vi'):
        if Path(p).is_file() and _supports_vietnamese(p): return p
    raise RuntimeError('找不到可完整顯示越南語的字型，請確認專案 fonts/DejaVuSans.ttf 已上傳，或設定 NEW_NEIGHBOR_VI_FONT')

def frame(image, scene, out, demo, size=(720,1280), transparent=False):
    from PIL import Image, ImageOps, ImageDraw, ImageFont
    if transparent:
        # Caption-only overlay: the scene image gets Ken Burns motion in
        # ffmpeg while these bars/text stay fixed and readable.
        im=Image.new('RGBA',(720,1280),(0,0,0,0))
    else:
        im=ImageOps.fit(Image.open(image).convert('RGB'),(720,1280))
    d=ImageDraw.Draw(im)
    import unicodedata
    latin_path=vietnamese_font_path()
    vi=ImageFont.truetype(latin_path,30); zh=ImageFont.truetype(font_path(),30); small=ImageFont.truetype(font_path(),22)
    def wrap(text,font):
        lines=[]; line=''
        for word in unicodedata.normalize('NFC',text).split():
            candidate=(line+' '+word).strip()
            if d.textlength(candidate,font=font)<=650: line=candidate; continue
            if line: lines.append(line); line=''
            for ch in word:
                if d.textlength(line+ch,font=font)>650: lines.append(line); line=''
                line+=ch
        if line: lines.append(line)
        return [(line,font) for line in lines]
    dialogue_font=zh if any('\u3400'<=c<='\u9fff' for c in scene['dialogue']) else vi
    lines=wrap(scene['dialogue'],dialogue_font)+wrap(scene['zh'],zh); h=46*len(lines)+24
    if h>650: raise ValueError('字幕過長，請縮短分鏡')
    d.rectangle((0,1200-h,720,1200),fill=(20,24,24,235) if transparent else (20,24,24))
    for i,(line,font) in enumerate(lines): d.text((360,1200-h+12+i*46),line,font=font,fill='white',anchor='mt')
    d.rectangle((0,0,720,48),fill=(20,24,24,235) if transparent else (20,24,24)); d.text((360,24),('虛構測試｜' if demo else '人工確認稿｜')+'AI 生成語音與畫面',font=small,fill='white',anchor='mm'); im.resize(size).save(out)

MOTION_KINDS=('zoom_in','pan_right','zoom_out','pan_left')

def ken_burns_filter(scene_index, seconds, fps, size):
    """ffmpeg filter: slow Ken Burns motion for one still scene image.

    The image is first scaled to twice the output size so zoompan samples
    from a larger frame, which avoids the jitter zoompan shows at 1x.
    Motion alternates per scene: zoom in, pan right, zoom out, pan left.
    """
    width,height=size
    frames=max(1,round(seconds*fps))
    kind=MOTION_KINDS[scene_index % len(MOTION_KINDS)]
    if kind=='zoom_in':
        zoom=f"min(1+0.12*on/{frames},1.12)"
        x="iw/2-(iw/zoom/2)"; y="ih/2-(ih/zoom/2)"
    elif kind=='zoom_out':
        zoom=f"max(1.12-0.12*on/{frames},1.0)"
        x="iw/2-(iw/zoom/2)"; y="ih/2-(ih/zoom/2)"
    elif kind=='pan_right':
        zoom="1.10"; x=f"(iw-iw/zoom)*on/{frames}"; y="ih/2-(ih/zoom/2)"
    else:  # pan_left
        zoom="1.10"; x=f"(iw-iw/zoom)*(1-on/{frames})"; y="ih/2-(ih/zoom/2)"
    return (
        f"scale={width*2}:{height*2}:force_original_aspect_ratio=increase,"
        f"crop={width*2}:{height*2},"
        f"zoompan=z='{zoom}':x='{x}':y='{y}':d={frames}:s={width}x{height}:fps={fps},"
        f"setsar=1"
    )

def bgm_path(folder=None):
    """Optional background music: env override, then assets/bgm.mp3."""
    env=os.getenv('NEW_NEIGHBOR_BGM','').strip()
    candidates=[Path(env)] if env else []
    candidates += [Path(__file__).resolve().parent/'assets'/'bgm.mp3',
                   Path.cwd()/'assets'/'bgm.mp3']
    if folder is not None:
        candidates.append(Path(folder)/'assets'/'bgm.mp3')
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None

def mix_bgm(video, bgm, out, seconds):
    """Mix BGM under the voice track with sidechain ducking."""
    run(['-i',video,'-stream_loop','-1','-i',bgm,
         '-filter_complex',
         '[1:a]volume=0.16,aresample=48000[bgm];'
         '[bgm][0:a]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[ducked];'
         '[0:a][ducked]amix=inputs=2:duration=first:dropout_transition=0[aout]',
         '-map','0:v:0','-map','[aout]','-c:v','copy',
         '-c:a','aac','-ar','48000','-ac','2','-t',str(seconds),
         '-movflags','+faststart',out])


def compose(folder,plan,demo, mode="快速", progress=lambda *args: None):
    size,fps,preset={"快速":((480,854),15,"ultrafast"),"標準":((720,1280),24,"veryfast"),"高畫質":((1080,1920),24,"fast")}[mode]
    folder=Path(folder); clips=[]; timeline=[]; cursor=0
    for index,s in enumerate(plan['scenes']):
        progress(f"編碼第 {s['id']} 幕",s['id']-1,len(plan['scenes']))
        n=s['id']; wav=folder/f'voice_{n:02}.wav'; img=folder/f'scene_{n:02}.png'; still=folder/f'caption_{n:02}.png'; clip=folder/f'clip_{n:02}.mp4'
        clean=folder/f'voice_{n:02}_normalized.wav'
        audio_seconds=normalize_audio(wav,clean)
        seconds=math.ceil(max(s['end']-s['start'],audio_seconds+.35)*fps)/fps
        frame(img,s,still,demo,size,transparent=True)
        if not math.isfinite(seconds) or not 0 < seconds <= 240:
            raise ValueError(f'第 {n} 幕音訊或分鏡長度異常：{seconds} 秒')
        tmp=clip.with_suffix('.tmp.mp4')
        silent=clip.with_suffix('.silent.mp4')
        tmp.unlink(missing_ok=True)
        # Ken Burns motion on the scene image; caption overlay stays fixed.
        motion=ken_burns_filter(index,seconds,fps,size)
        run(['-i',img,'-loop','1','-framerate',str(fps),'-i',still,
             '-filter_complex',
             f'[0:v]{motion}[bg];[1:v]format=rgba[ov];'
             f'[bg][ov]overlay=0:0,'
             f'fade=t=in:st=0:d=0.18,fade=t=out:st={max(seconds-.18,0)}:d=0.18[vout]',
             '-map','[vout]','-frames:v',str(round(seconds*fps)),'-an',
             '-c:v','libx264','-preset',preset,'-threads','2',
             '-filter_threads','1','-pix_fmt','yuv420p',silent])
        run(['-i',silent,'-i',clean,'-map','0:v:0','-map','1:a:0',
             '-c:v','copy',
             '-af',f'loudnorm=I=-16:TP=-1.5:LRA=11,apad=pad_dur={seconds}',
             '-t',str(seconds),'-c:a','aac','-ar','48000','-ac','2',tmp])
        silent.unlink(missing_ok=True)
        tmp.replace(clip)
        clips.append(clip); timeline.append({'id':n,'start':cursor,'end':cursor+seconds}); cursor+=seconds
        progress(f'第 {n} 幕編碼完成',n,len(plan['scenes']))
    listing=folder/'concat.txt'; listing.write_text('\n'.join("file '"+p.name+"'" for p in clips),encoding='utf-8')
    progress('合併影片',len(clips),len(clips)); out=folder/'video.tmp.mp4'; run(['-f','concat','-safe','0','-i',listing,'-c','copy','-movflags','+faststart',out])
    bgm=bgm_path(folder)
    if bgm is not None:
        progress('混入背景音樂',len(clips),len(clips))
        mixed=folder/'video.bgm.mp4'
        mix_bgm(out,bgm,mixed,cursor)
        mixed.replace(out)
    (folder/'actual_timeline.json').write_text(json.dumps(timeline,indent=2)); out.replace(folder/'video.mp4'); return folder/'video.mp4',cursor
