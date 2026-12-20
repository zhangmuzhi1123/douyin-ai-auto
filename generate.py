#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Douyin AI Video Generator V4.2 - subtitle and footage matching fixes."""
import os, re, json, time, random, subprocess, asyncio
from pathlib import Path
import requests
import edge_tts

ROOT = Path(__file__).resolve().parent
OUT, WORK = ROOT / "output", ROOT / "work"
OUT.mkdir(exist_ok=True)
WORK.mkdir(exist_ok=True)

PIXABAY_KEY = os.getenv("PIXABAY_API_KEY", "").strip()
DOUBAO_KEY = os.getenv("DOUBAO_API_KEY", "").strip()
MUSIC_URL = os.getenv("MUSIC_URL", "").strip()
DOUBAO_MODEL = os.getenv("DOUBAO_MODEL", "doubao-seed-2-2-turbo-261215")
DOUBAO_URL = "https://ark.cn-beijing.volces.com/api/v3/responses"
USED_IDS = set()

FALLBACK = {
    "title": "深海生命如何在黑暗中生存",
    "hook": "没有阳光，深海生命如何生存？",
    "narration": (
        "没有阳光，深海生命如何生存？"
        "当阳光逐渐消失，海洋深处依然有生命活动。"
        "一些水母会在水中缓缓漂浮，身体呈现独特的光泽。"
        "不同种类的深海鱼，拥有适应黑暗环境的身体特征。"
        "海底某些区域还存在特殊生态系统，支持着不同的生命。"
        "科学家借助深海潜水器，观察这些难以抵达的区域。"
        "每一次探索，都帮助人们进一步认识海洋。"
        "但深海仍有许多未知，等待我们继续发现。"
    ),
    "scenes": [
        {"query": "deep ocean underwater dark blue", "caption": "深海环境"},
        {"query": "jellyfish underwater close up", "caption": "水母漂浮"},
        {"query": "deep sea fish underwater close up", "caption": "深海鱼类"},
        {"query": "deep sea marine animals underwater", "caption": "深海生物"},
        {"query": "hydrothermal vent underwater ocean floor", "caption": "海底特殊生态"},
        {"query": "deep sea research submersible underwater", "caption": "深海潜水器"},
        {"query": "scientific underwater exploration diver", "caption": "海洋科学探索"},
        {"query": "underwater blue ocean light rays", "caption": "探索海洋未知"}
    ]
}

def run(cmd):
    print("+", " ".join(map(str, cmd)))
    subprocess.run(cmd, check=True)

def duration(path):
    p = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, check=True
    )
    return max(0.1, float(p.stdout.strip()))

def story_text(data):
    if data.get("output_text"):
        return data["output_text"]
    parts = []
    for item in data.get("output", []):
        for c in item.get("content", []):
            if c.get("type") in ("output_text", "text"):
                parts.append(c.get("text", ""))
    return "\n".join(parts)

def get_story():
    if not DOUBAO_KEY:
        return FALLBACK
    prompt = """制作一条中文深海科普短视频脚本，只输出JSON。
字段 title、hook、narration、scenes。hook不超过18个汉字；
narration约180-220字，准确克制，不虚构数据；
scenes必须恰好8项，每项有query（具体英文素材搜索词）和caption。
8个query分别对应：深海环境、水母、深海鱼、深海生物、
海底特殊生态、深海潜水器、科学考察、海洋探索。不要把普通海浪
当成深海素材，搜索词要具体且互不重复。"""
    try:
        r = requests.post(
            DOUBAO_URL,
            headers={"Authorization": f"Bearer {DOUBAO_KEY}", "Content-Type": "application/json"},
            json={"model": DOUBAO_MODEL, "input": [
                {"role": "user", "content": [{"type": "input_text", "text": prompt}]}
            ]}, timeout=90
        )
        r.raise_for_status()
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", story_text(r.json()).strip(), flags=re.I)
        obj = json.loads(raw)
        if not obj.get("narration") or not isinstance(obj.get("scenes"), list):
            raise ValueError("豆包返回字段不完整")
        scenes = obj["scenes"][:8]
        while len(scenes) < 8:
            scenes.append(FALLBACK["scenes"][len(scenes)])
        obj["scenes"] = scenes
        obj.setdefault("hook", FALLBACK["hook"])
        obj.setdefault("title", FALLBACK["title"])
        return obj
    except Exception as e:
        print("豆包脚本生成失败，使用内置脚本：", e)
        return FALLBACK

def search_video(query, idx):
    if not PIXABAY_KEY:
        return None
    try:
        r = requests.get("https://pixabay.com/api/videos/",
            params={"key": PIXABAY_KEY, "q": query, "video_type": "film",
                    "per_page": 30, "safesearch": "true"}, timeout=35)
        r.raise_for_status()
        hits = r.json().get("hits", [])
        random.shuffle(hits)
        for hit in hits:
            if hit.get("id") in USED_IDS:
                continue
            variants = hit.get("videos", {})
            v = variants.get("large") or variants.get("medium") or variants.get("small")
            if not v or not v.get("url"):
                continue
            dest = WORK / f"source_{idx}.mp4"
            with requests.get(v["url"], stream=True, timeout=70) as dl:
                dl.raise_for_status()
                with open(dest, "wb") as f:
                    for chunk in dl.iter_content(256 * 1024):
                        if chunk:
                            f.write(chunk)
            if dest.exists() and dest.stat().st_size > 100_000:
                USED_IDS.add(hit.get("id"))
                return dest
    except Exception as e:
        print(f"视频素材搜索失败 {query}: {e}")
    return None

def search_image(query, idx):
    if not PIXABAY_KEY:
        return None
    try:
        r = requests.get("https://pixabay.com/api/",
            params={"key": PIXABAY_KEY, "q": query, "image_type": "photo",
                    "orientation": "vertical", "safesearch": "true", "per_page": 20},
            timeout=30)
        r.raise_for_status()
        hits = r.json().get("hits", [])
        if not hits:
            return None
        random.shuffle(hits)
        for hit in hits:
            url = hit.get("largeImageURL") or hit.get("webformatURL")
            if not url:
                continue
            dest = WORK / f"source_{idx}.jpg"
            img = requests.get(url, timeout=45)
            img.raise_for_status()
            dest.write_bytes(img.content)
            if dest.stat().st_size > 20_000:
                return dest
    except Exception as e:
        print(f"图片素材搜索失败 {query}: {e}")
    return None

def make_clip(src, idx, seconds):
    target = WORK / f"clip_{idx:02}.mp4"
    # Fill and crop to 9:16: avoids letterbox/black side bars.
    base = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=25,eq=contrast=1.04:saturation=1.08"
    if src and src.suffix.lower() == ".mp4":
        loop = ["-stream_loop", "-1"] if duration(src) < seconds else []
        vf = base + ",fade=t=in:st=0:d=0.18"
        run(["ffmpeg", "-y", *loop, "-i", str(src), "-t", f"{seconds:.3f}",
             "-an", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast",
             "-pix_fmt", "yuv420p", str(target)])
    elif src:
        vf = base + ",zoompan=z='min(zoom+0.0006,1.06)':d=125:s=1080x1920:fps=25"
        run(["ffmpeg", "-y", "-loop", "1", "-i", str(src), "-t", f"{seconds:.3f}",
             "-an", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast",
             "-pix_fmt", "yuv420p", str(target)])
    else:
        run(["ffmpeg", "-y", "-f", "lavfi", "-i",
             "color=c=0x09283a:s=1080x1920:r=25", "-t", f"{seconds:.3f}",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", str(target)])
    return target

def ass_stamp(t):
    cs = int(max(0, t) * 100)
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

def write_ass(narration, total, path, hook):
    sentences = [x.strip() for x in re.split(r"(?<=[。！？；])", narration) if x.strip()]
    if not sentences:
        sentences = [narration]
    weights = [max(1, len(x)) for x in sentences]
    weight_sum = sum(weights)
    # ASS PlayRes is fixed portrait. Font 44 and MarginV 245 keep captions in lower safe area.
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,Noto Sans CJK SC,44,&H00FFFFFF,&H0000FFFF,&H00101010,&H99000000,0,0,0,0,100,100,0,0,1,3,1,2,95,95,245,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines, cursor = [], 0.0
    for i, (sentence, weight) in enumerate(zip(sentences, weights)):
        start = cursor
        end = total if i == len(sentences) - 1 else cursor + total * weight / weight_sum
        cursor = end
        # Do not repeat the opening hook as a subtitle during its display window.
        if i == 0 and start < 2.8:
            start = min(2.8, end - 0.25)
        if end <= start:
            continue
        compact = re.sub(r"\s+", "", sentence)
        wrapped = r"\N".join(compact[j:j+15] for j in range(0, len(compact), 15))
        lines.append(f"Dialogue: 0,{ass_stamp(start)},{ass_stamp(end)},Caption,,0,0,0,,{wrapped}")
    path.write_text(header + "\n".join(lines) + "\n", encoding="utf-8-sig")

async def tts(text, dest):
    await edge_tts.Communicate(text, voice="zh-CN-YunxiNeural",
                               rate="+3%", volume="+0%").save(str(dest))

def download_music(dest):
    if not MUSIC_URL:
        return None
    try:
        r = requests.get(MUSIC_URL, timeout=60)
        r.raise_for_status()
        dest.write_bytes(r.content)
        return dest if dest.stat().st_size > 10_000 else None
    except Exception as e:
        print("背景音乐不可用，使用纯配音：", e)
        return None

def main():
    for p in WORK.iterdir():
        if p.is_file():
            p.unlink()
    USED_IDS.clear()

    script = get_story()
    narration = str(script["narration"]).strip()
    hook = str(script.get("hook") or script.get("title") or FALLBACK["hook"]).strip()
    print("主题：", script.get("title", "深海科普"))
    voice = WORK / "voice.mp3"
    asyncio.run(tts(narration, voice))
    voice_len = duration(voice)
    total = max(28.0, min(45.0, voice_len + 0.6))
    scene_len = total / 8.0

    clips = []
    for idx, scene in enumerate(script["scenes"][:8], 1):
        query = str(scene.get("query") or FALLBACK["scenes"][idx-1]["query"]).strip()
        print(f"素材 {idx}/8：{query}")
        src = search_video(query, idx)
        if not src:
            src = search_image(query, idx)
        clips.append(make_clip(src, idx, scene_len))

    concat = WORK / "concat.txt"
    concat.write_text("".join(f"file '{p.as_posix()}'\n" for p in clips), encoding="utf-8")
    silent = WORK / "joined.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat),
         "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
         "-an", str(silent)])

    ass = WORK / "captions.ass"
    write_ass(narration, total, ass, hook)
    hook_txt = WORK / "hook.txt"
    hook_txt.write_text(hook.replace("\n", " "), encoding="utf-8")
    font = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
    if Path(font).exists():
        hook_filter = (
            f"drawtext=fontfile={font}:textfile={hook_txt}:"
            "fontcolor=white:fontsize=56:borderw=4:bordercolor=black:"
            "box=1:boxcolor=black@0.45:boxborderw=22:"
            "x=(w-text_w)/2:y=h*0.20:enable='between(t,0,2.8)'"
        )
    else:
        hook_filter = (
            f"drawtext=textfile={hook_txt}:fontcolor=white:fontsize=52:"
            "borderw=4:bordercolor=black:x=(w-text_w)/2:y=h*0.20:"
            "enable='between(t,0,2.8)'"
        )
    video_filter = f"{hook_filter},ass={ass}"

    final = OUT / f"douyin_v4_2_{time.strftime('%Y%m%d_%H%M%S')}.mp4"
    music = download_music(WORK / "music.mp3")
    if music:
        run(["ffmpeg", "-y", "-i", str(silent), "-i", str(voice),
             "-stream_loop", "-1", "-i", str(music), "-t", f"{total:.2f}",
             "-vf", video_filter, "-filter_complex",
             "[1:a]volume=1.0[v];[2:a]volume=0.10[m];[v][m]amix=inputs=2:duration=first:dropout_transition=2[a]",
             "-map", "0:v:0", "-map", "[a]", "-c:v", "libx264",
             "-preset", "veryfast", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(final)])
    else:
        run(["ffmpeg", "-y", "-i", str(silent), "-i", str(voice),
             "-t", f"{total:.2f}", "-vf", video_filter, "-map", "0:v:0",
             "-map", "1:a:0", "-c:v", "libx264", "-preset", "veryfast",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
             "-movflags", "+faststart", str(final)])
    print("视频生成完成：", final)
    print("请检查实际镜头与旁白匹配度，并确认素材及音乐授权后再发布。")

if __name__ == "__main__":
    main()
