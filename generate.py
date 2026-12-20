#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Douyin AI Video Generator V4.3 - deep-sea footage filtering and cinematic pacing."""
import os, re, json, time, random, subprocess, asyncio
from pathlib import Path
import requests
import edge_tts

ROOT = Path(__file__).resolve().parent
OUT, WORK = ROOT / "output", ROOT / "work"
OUT.mkdir(exist_ok=True); WORK.mkdir(exist_ok=True)
PIXABAY_KEY = os.getenv("PIXABAY_API_KEY", "").strip()
DOUBAO_KEY = os.getenv("DOUBAO_API_KEY", "").strip()
MUSIC_URL = os.getenv("MUSIC_URL", "").strip()
DOUBAO_MODEL = os.getenv("DOUBAO_MODEL", "doubao-seed-2-2-turbo-261215")
DOUBAO_URL = "https://ark.cn-beijing.volces.com/api/v3/responses"
USED_IDS = set()

# Fixed scene intent prevents generated scripts from drifting into unrelated scenery.
SCENES = [
    {"caption":"深海的黑暗世界", "queries":["deep sea underwater darkness", "deep ocean underwater blue", "ocean floor deep sea"], "need":["deep", "underwater", "ocean floor"], "ban":["mountain", "lake", "river", "waterfall", "beach", "wave", "surf"]},
    {"caption":"发光的水母", "queries":["jellyfish underwater close up", "glowing jellyfish deep ocean", "jellyfish blue water"], "need":["jellyfish"], "ban":["aquarium building", "cartoon"]},
    {"caption":"适应黑暗的深海鱼", "queries":["deep sea fish underwater", "anglerfish deep sea", "lanternfish underwater"], "need":["fish", "anglerfish", "lanternfish", "deep sea"], "ban":["fishing", "fisherman", "fish market", "aquarium building"]},
    {"caption":"奇特的深海生物", "queries":["deep sea creatures underwater", "deep ocean marine life", "bioluminescent sea life"], "need":["deep sea", "bioluminescent", "underwater", "marine life"], "ban":["dolphin show", "aquarium building", "fishing"]},
    {"caption":"海底热液生态", "queries":["hydrothermal vent deep sea", "black smoker ocean floor", "deep sea hydrothermal vents"], "need":["hydrothermal", "vent", "black smoker"], "ban":["volcano landscape", "waterfall", "river"]},
    {"caption":"深海潜水器", "queries":["deep sea submersible underwater", "ROV deep ocean exploration", "underwater research submarine"], "need":["submersible", "rov", "underwater", "submarine"], "ban":["military", "warship", "airplane"]},
    {"caption":"科学家的海底考察", "queries":["underwater scientific research diver", "deep sea exploration ROV", "ocean research underwater"], "need":["underwater", "research", "diver", "rov", "exploration"], "ban":["beach", "surfing", "swimming pool"]},
    {"caption":"仍待探索的海洋深处", "queries":["deep ocean underwater blue darkness", "deep sea ocean floor exploration", "underwater deep sea light rays"], "need":["deep", "underwater", "ocean"], "ban":["mountain", "lake", "river", "waterfall", "beach", "wave", "surf"]},
]
FALLBACK = {
    "title":"深海生命如何在黑暗中生存",
    "hook":"没有阳光，深海生命如何生存？",
    "narration":("没有阳光，深海生命如何生存？当阳光逐渐消失，海洋深处依然有生命活动。"
      "一些水母会在水中缓缓漂浮，身体呈现独特的光泽。不同种类的深海鱼，拥有适应黑暗环境的身体特征。"
      "海底某些区域还存在特殊生态系统，支持着不同的生命。科学家借助深海潜水器，观察这些难以抵达的区域。"
      "每一次探索，都帮助人们进一步认识海洋。但深海仍有许多未知，等待我们继续发现。")
}

def run(cmd):
    print("+", " ".join(map(str, cmd)))
    subprocess.run(cmd, check=True)

def duration(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)], capture_output=True, text=True, check=True)
    return max(.1, float(p.stdout.strip()))

def story_text(data):
    if data.get("output_text"): return data["output_text"]
    return "\n".join(c.get("text", "") for item in data.get("output", []) for c in item.get("content", []) if c.get("type") in ("output_text", "text"))

def get_story():
    if not DOUBAO_KEY: return FALLBACK
    prompt = "写一条中文深海科普短视频脚本，只输出JSON，字段title、hook、narration。hook不超过16个汉字；narration约180-220字，科学准确、悬念感强，不虚构数据。内容必须围绕深海黑暗、水母、深海鱼、深海特殊生态、深海潜水器和科学探索，不写普通海浪、海滩或风景。"
    try:
        r = requests.post(DOUBAO_URL, headers={"Authorization":f"Bearer {DOUBAO_KEY}","Content-Type":"application/json"}, json={"model":DOUBAO_MODEL,"input":[{"role":"user","content":[{"type":"input_text","text":prompt}]}]}, timeout=90)
        r.raise_for_status()
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", story_text(r.json()).strip(), flags=re.I)
        obj = json.loads(raw)
        if not obj.get("narration"): raise ValueError("豆包没有返回旁白")
        return {"title":str(obj.get("title") or FALLBACK["title"]), "hook":str(obj.get("hook") or FALLBACK["hook"]), "narration":str(obj["narration"])}
    except Exception as e:
        print("豆包脚本生成失败，使用内置脚本：", e)
        return FALLBACK

def tag_ok(hit, scene):
    tags = (str(hit.get("tags", "")) + " " + str(hit.get("pageURL", ""))).lower().replace("-", " ")
    if any(b in tags for b in scene["ban"]): return False
    # Require a scene-specific clue, not merely a generic ocean/water tag.
    return any(k in tags for k in scene["need"])

def search_asset(scene, idx, kind):
    if not PIXABAY_KEY: return None
    endpoint = "https://pixabay.com/api/videos/" if kind == "video" else "https://pixabay.com/api/"
    for query in scene["queries"]:
        try:
            params = {"key":PIXABAY_KEY,"q":query,"safesearch":"true","per_page":50}
            if kind == "video": params["video_type"] = "film"
            else: params.update({"image_type":"photo","orientation":"vertical"})
            r = requests.get(endpoint, params=params, timeout=35); r.raise_for_status()
            hits = r.json().get("hits", []); random.shuffle(hits)
            for hit in hits:
                hid = hit.get("id")
                if hid in USED_IDS or not tag_ok(hit, scene): continue
                if kind == "video":
                    variants = hit.get("videos", {}); v = variants.get("large") or variants.get("medium") or variants.get("small")
                    url = v.get("url") if v else None
                else: url = hit.get("largeImageURL") or hit.get("webformatURL")
                if not url: continue
                dest = WORK / (f"asset_{idx}.mp4" if kind == "video" else f"asset_{idx}.jpg")
                try:
                    with requests.get(url, stream=(kind == "video"), timeout=70) as dl:
                        dl.raise_for_status()
                        if kind == "video":
                            with open(dest,"wb") as f:
                                for chunk in dl.iter_content(256*1024):
                                    if chunk: f.write(chunk)
                        else: dest.write_bytes(dl.content)
                    if dest.exists() and dest.stat().st_size > (100_000 if kind == "video" else 20_000):
                        USED_IDS.add(hid); print(f"素材通过标签筛选：{hit.get('tags','')}"); return dest
                except Exception as e:
                    print("素材下载失败：", e)
                    dest.unlink(missing_ok=True)
        except Exception as e: print(f"Pixabay {kind}搜索失败 {query}: {e}")
    return None

def make_clip(src, idx, seconds):
    target = WORK / f"clip_{idx:02}.mp4"
    base = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=25,eq=contrast=1.07:saturation=1.12"
    if src and src.suffix.lower() == ".mp4":
        loop = ["-stream_loop","-1"] if duration(src) < seconds else []
        run(["ffmpeg","-y",*loop,"-i",str(src),"-t",f"{seconds:.3f}","-an","-vf",base+",fade=t=in:st=0:d=0.25,fade=t=out:st="+f"{max(0,seconds-.25):.3f}:d=0.25", "-c:v","libx264","-preset","veryfast","-pix_fmt","yuv420p",str(target)])
    elif src:
        vf = base + f",zoompan=z='min(zoom+0.0007,1.07)':d={max(1, int(seconds*25))}:s=1080x1920:fps=25"
        run(["ffmpeg","-y","-loop","1","-i",str(src),"-t",f"{seconds:.3f}","-an","-vf",vf,"-c:v","libx264","-preset","veryfast","-pix_fmt","yuv420p",str(target)])
    else:
        # Deliberately use an abstract deep-ocean visual instead of unrelated stock scenery.
        run(["ffmpeg","-y","-f","lavfi","-i","color=c=0x041a2b:s=1080x1920:r=25","-t",f"{seconds:.3f}","-vf","noise=alls=18:allf=t+u,eq=contrast=1.25:brightness=-0.04,vignette=PI/4,fade=t=in:st=0:d=0.3","-c:v","libx264","-preset","veryfast","-pix_fmt","yuv420p",str(target)])
    return target

def ass_stamp(t):
    cs=int(max(0,t)*100); h,cs=divmod(cs,360000); m,cs=divmod(cs,6000); s,cs=divmod(cs,100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

def write_ass(narration,total,path):
    sentences=[x.strip() for x in re.split(r"(?<=[。！？；])",narration) if x.strip()] or [narration]
    weights=[max(1,len(x)) for x in sentences]; denom=sum(weights); cursor=0.0
    header="""[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 2\nScaledBorderAndShadow: yes\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: Caption,Noto Sans CJK SC,54,&H00FFFFFF,&H0000FFFF,&H00101010,&HAA000000,0,0,0,0,100,100,0,0,1,3,1,2,80,80,235,1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"""
    lines=[]
    for i,(sentence,w) in enumerate(zip(sentences,weights)):
        start=cursor; end=total if i==len(sentences)-1 else cursor+total*w/denom; cursor=end
        if i==0 and start<2.8: start=min(2.8,end-.25)
        if end<=start: continue
        txt=re.sub(r"\s+","",sentence); txt=r"\N".join(txt[j:j+13] for j in range(0,len(txt),13))
        lines.append(f"Dialogue: 0,{ass_stamp(start)},{ass_stamp(end)},Caption,,0,0,0,,{txt}")
    path.write_text(header+"\n".join(lines)+"\n",encoding="utf-8-sig")

async def tts(text,dest):
    await edge_tts.Communicate(text,voice="zh-CN-YunxiNeural",rate="+3%",volume="+0%").save(str(dest))

def download_music(dest):
    if not MUSIC_URL:return None
    try:
        r=requests.get(MUSIC_URL,timeout=60);r.raise_for_status();dest.write_bytes(r.content)
        return dest if dest.stat().st_size>10000 else None
    except Exception as e: print("背景音乐不可用：",e);return None

def main():
    for p in WORK.iterdir():
        if p.is_file():p.unlink()
    USED_IDS.clear()
    script=get_story(); narration=str(script["narration"]).strip(); hook=str(script.get("hook") or FALLBACK["hook"]).strip()
    print("主题：",script.get("title",FALLBACK["title"]))
    voice=WORK/"voice.mp3";asyncio.run(tts(narration,voice));voice_len=duration(voice)
    total=max(28.0,min(45.0,voice_len+.8)); trans=.35; scene_len=(total+trans*7)/8
    clips=[]
    for idx,scene in enumerate(SCENES,1):
        print(f"素材 {idx}/8：{scene['caption']}")
        src=search_asset(scene,idx,"video")
        if not src:src=search_asset(scene,idx,"image")
        if not src:print("未找到符合主题的素材，使用深海氛围背景，不使用普通风景替代。")
        clips.append(make_clip(src,idx,scene_len))
    # Smooth cross-dissolves; overlap is accounted for in scene_len so final duration stays on target.
    inputs=[]
    for c in clips:inputs += ["-i",str(c)]
    filters=[]
    last="[0:v]"
    for i in range(1,len(clips)):
        out=f"[x{i}]"; offset=i*(scene_len-trans)
        filters.append(f"{last}[{i}:v]xfade=transition=fade:duration={trans}:offset={offset:.3f}{out}")
        last=out
    silent=WORK/"joined.mp4"
    run(["ffmpeg","-y",*inputs,"-filter_complex",";".join(filters),"-map",last,"-t",f"{total:.3f}","-an","-c:v","libx264","-preset","veryfast","-pix_fmt","yuv420p",str(silent)])
    ass=WORK/"captions.ass";write_ass(narration,total,ass)
    hook_txt=WORK/"hook.txt";hook_txt.write_text(hook.replace("\n"," "),encoding="utf-8")
    font="/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
    hook_filter=(f"drawtext=fontfile={font}:textfile={hook_txt}:fontcolor=white:fontsize=58:borderw=4:bordercolor=black:box=1:boxcolor=black@0.48:boxborderw=24:x=(w-text_w)/2:y=h*0.23:enable='between(t,0,2.8)'" if Path(font).exists() else f"drawtext=textfile={hook_txt}:fontcolor=white:fontsize=54:borderw=4:bordercolor=black:x=(w-text_w)/2:y=h*0.23:enable='between(t,0,2.8)'")
    video_filter=f"{hook_filter},ass={ass}"
    final=OUT/f"douyin_v4_3_{time.strftime('%Y%m%d_%H%M%S')}.mp4";music=download_music(WORK/"music.mp3")
    if music:
        run(["ffmpeg","-y","-i",str(silent),"-i",str(voice),"-stream_loop","-1","-i",str(music),"-t",f"{total:.2f}","-vf",video_filter,"-filter_complex","[1:a]volume=1.0[v];[2:a]volume=0.10[m];[v][m]amix=inputs=2:duration=first:dropout_transition=2[a]","-map","0:v:0","-map","[a]","-c:v","libx264","-preset","veryfast","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-movflags","+faststart",str(final)])
    else:
        run(["ffmpeg","-y","-i",str(silent),"-i",str(voice),"-t",f"{total:.2f}","-vf",video_filter,"-map","0:v:0","-map","1:a:0","-c:v","libx264","-preset","veryfast","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-movflags","+faststart",str(final)])
    print("视频生成完成：",final)
    print("提示：Pixabay标签过滤只能初筛素材，仍需抽查实际画面和授权。")

if __name__=="__main__":main()
