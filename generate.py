#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Douyin AI Video Generator V4.1
Fixes:
- Chinese subtitles rendered from ASS with explicit 1080x1920 layout and bottom safe-area placement.
- Smaller subtitle font, controlled line wrapping and outline.
- 8 distinct scene searches for faster visual changes.
- Avoid reusing the same Pixabay video result within one video.
- Opening hook overlay for the first 2.8 seconds.
- Keeps Doubao, Pixabay, Edge TTS and optional MUSIC_URL support.
"""
import os
import re
import json
import time
import random
import subprocess
import asyncio
from pathlib import Path

import requests
import edge_tts

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
WORK = ROOT / "work"
OUT.mkdir(exist_ok=True)
WORK.mkdir(exist_ok=True)

PIXABAY_KEY = os.getenv("PIXABAY_API_KEY", "").strip()
DOUBAO_KEY = os.getenv("DOUBAO_API_KEY", "").strip()
MUSIC_URL = os.getenv("MUSIC_URL", "").strip()
DOUBAO_URL = "https://ark.cn-beijing.volces.com/api/v3/responses"
DOUBAO_MODEL = os.getenv("DOUBAO_MODEL", "doubao-seed-2-2-turbo-261215")
USED_PIXABAY_IDS = set()

FALLBACK = {
    "title": "深海中那些令人惊叹的生命",
    "hook": "没有阳光，深海生命如何生存？",
    "narration": (
        "没有阳光，深海生命如何生存？"
        "当阳光逐渐消失，海洋深处依然有生命在活动。"
        "一些水母的身体能够呈现迷人的光泽，在水中缓缓漂浮。"
        "不同种类的深海鱼，拥有适应黑暗环境的身体特征。"
        "还有一些生物生活在海底特殊环境附近，依靠不同方式获取能量。"
        "潜水器和科学考察帮助研究人员观察这些难以抵达的区域。"
        "但深海仍有许多未知，等待人类继续探索。"
    ),
    "scenes": [
        {"query": "deep ocean underwater dark blue", "caption": "阳光逐渐消失的海域"},
        {"query": "bioluminescent jellyfish underwater", "caption": "水母在水中缓缓漂浮"},
        {"query": "deep sea fish close up underwater", "caption": "深海鱼适应黑暗环境"},
        {"query": "underwater ocean creatures", "caption": "海洋深处仍有生命活动"},
        {"query": "hydrothermal vent deep sea", "caption": "海底存在特殊生态环境"},
        {"query": "deep sea research submarine", "caption": "科学家借助潜水器探索"},
        {"query": "underwater diver deep ocean", "caption": "人类不断观察深海世界"},
        {"query": "ocean underwater blue light rays", "caption": "深海仍有许多未知"}
    ]
}

def run(cmd):
    print("+", " ".join(str(x) for x in cmd))
    subprocess.run(cmd, check=True)

def probe_duration(path):
    p = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, check=True
    )
    return max(0.1, float(p.stdout.strip()))

def extract_response_text(data):
    if data.get("output_text"):
        return data["output_text"]
    chunks = []
    for item in data.get("output", []):
        for content in item.get("content", []):
            if content.get("type") in ("output_text", "text"):
                chunks.append(content.get("text", ""))
    return "\n".join(chunks)

def make_story():
    if not DOUBAO_KEY:
        print("DOUBAO_API_KEY 未设置，使用内置脚本。")
        return FALLBACK
    prompt = """请创作一条适合中国大陆短视频平台的中文科普短片，主题为“深海生命”。
只输出合法JSON，不要Markdown。字段：
title（不超过18个汉字），hook（一句不超过20字的悬念开场），
narration（约180-230个汉字，准确克制，不编造数据），
scenes（恰好8项，每项含query英文视频搜索词和caption中文短句）。
8个镜头必须对应文案不同内容，搜索词要具体且彼此不同。
不要重复镜头，不要把推测写成事实。"""
    payload = {
        "model": DOUBAO_MODEL,
        "input": [{"role": "user", "content": [{"type": "input_text", "text": prompt}]}]
    }
    try:
        resp = requests.post(
            DOUBAO_URL,
            headers={"Authorization": f"Bearer {DOUBAO_KEY}", "Content-Type": "application/json"},
            json=payload, timeout=90
        )
        resp.raise_for_status()
        raw = extract_response_text(resp.json()).strip()
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I)
        story = json.loads(raw)
        if not story.get("narration") or not isinstance(story.get("scenes"), list):
            raise ValueError("豆包返回缺少 narration 或 scenes")
        scenes = story["scenes"][:8]
        while len(scenes) < 8:
            scenes.append(FALLBACK["scenes"][len(scenes)])
        story["scenes"] = scenes
        story.setdefault("title", FALLBACK["title"])
        story.setdefault("hook", FALLBACK["hook"])
        return story
    except Exception as exc:
        print(f"豆包调用失败，改用内置脚本：{exc}")
        return FALLBACK

def download_pixabay_video(query, index):
    if not PIXABAY_KEY:
        print("PIXABAY_API_KEY 未设置，无法下载素材。")
        return None
    try:
        resp = requests.get(
            "https://pixabay.com/api/videos/",
            params={"key": PIXABAY_KEY, "q": query, "video_type": "film",
                    "per_page": 30, "safesearch": "true"},
            timeout=35
        )
        resp.raise_for_status()
        hits = resp.json().get("hits", [])
        random.shuffle(hits)
        for hit in hits:
            hit_id = hit.get("id")
            if hit_id in USED_PIXABAY_IDS:
                continue
            variants = hit.get("videos", {})
            variant = variants.get("large") or variants.get("medium") or variants.get("small")
            if not variant or not variant.get("url"):
                continue
            target = WORK / f"source_{index}.mp4"
            with requests.get(variant["url"], stream=True, timeout=70) as dl:
                dl.raise_for_status()
                with open(target, "wb") as f:
                    for chunk in dl.iter_content(256 * 1024):
                        if chunk:
                            f.write(chunk)
            if target.exists() and target.stat().st_size > 100_000:
                USED_PIXABAY_IDS.add(hit_id)
                return target
    except Exception as exc:
        print(f"Pixabay视频搜索失败（{query}）：{exc}")
    return None

def download_pixabay_image(query, index):
    if not PIXABAY_KEY:
        return None
    try:
        resp = requests.get(
            "https://pixabay.com/api/",
            params={"key": PIXABAY_KEY, "q": query, "image_type": "photo",
                    "orientation": "vertical", "safesearch": "true", "per_page": 20},
            timeout=30
        )
        resp.raise_for_status()
        hits = resp.json().get("hits", [])
        if not hits:
            return None
        hit = random.choice(hits)
        url = hit.get("largeImageURL") or hit.get("webformatURL")
        target = WORK / f"source_{index}.jpg"
        image_resp = requests.get(url, timeout=50)
        image_resp.raise_for_status()
        target.write_bytes(image_resp.content)
        return target if target.stat().st_size > 20_000 else None
    except Exception as exc:
        print(f"Pixabay图片搜索失败（{query}）：{exc}")
        return None

def make_clip(source, index, seconds):
    target = WORK / f"clip_{index:02d}.mp4"
    if source and source.suffix.lower() == ".mp4":
        # A clip may loop only when it is shorter than its assigned duration.
        source_duration = probe_duration(source)
        loop_args = ["-stream_loop", "-1"] if source_duration < seconds else []
        vf = (
            "scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,setsar=1,fps=25,"
            "eq=contrast=1.04:saturation=1.08,"
            "fade=t=in:st=0:d=0.25,fade=t=out:st="
            f"{max(0.1, seconds-0.25):.2f}:d=0.25"
        )
        run(["ffmpeg", "-y", *loop_args, "-i", str(source), "-t", f"{seconds:.2f}",
             "-an", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast",
             "-pix_fmt", "yuv420p", str(target)])
    elif source:
        vf = (
            "scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,zoompan=z='min(zoom+0.0007,1.07)':d=125:"
            "s=1080x1920:fps=25,setsar=1,"
            "fade=t=in:st=0:d=0.25,fade=t=out:st="
            f"{max(0.1, seconds-0.25):.2f}:d=0.25"
        )
        run(["ffmpeg", "-y", "-loop", "1", "-i", str(source), "-t", f"{seconds:.2f}",
             "-an", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast",
             "-pix_fmt", "yuv420p", str(target)])
    else:
        # Visible fallback rather than a broken/empty output.
        run(["ffmpeg", "-y", "-f", "lavfi", "-i",
             "color=c=0x09283a:s=1080x1920:r=25", "-t", f"{seconds:.2f}",
             "-vf", "format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
             str(target)])
    return target

def wrap_cn(text, width=16):
    text = re.sub(r"\s+", "", str(text))
    return r"\N".join(text[i:i+width] for i in range(0, len(text), width))

def ass_time(seconds):
    cs = int(max(0, seconds) * 100)
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

def write_ass(narration, duration, path):
    sentences = [s.strip() for s in re.split(r"(?<=[。！？；])", narration) if s.strip()]
    if not sentences:
        sentences = [narration]
    weights = [max(1, len(s)) for s in sentences]
    total_weight = sum(weights)
    header = r"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,Noto Sans CJK SC,38,&H00FFFFFF,&H0000FFFF,&H00101010,&H70000000,0,0,0,0,100,100,0,0,1,3,1,2,90,90,250,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    rows = []
    cursor = 0.0
    for i, (sentence, weight) in enumerate(zip(sentences, weights)):
        start = cursor
        end = duration if i == len(sentences)-1 else cursor + duration * weight / total_weight
        cursor = end
        text = wrap_cn(sentence, 16)
        rows.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Main,,0,0,0,,{text}")
    path.write_text(header + "\n".join(rows) + "\n", encoding="utf-8-sig")

async def make_voice(text, path):
    tts = edge_tts.Communicate(text, voice="zh-CN-YunxiNeural", rate="+3%", volume="+0%")
    await tts.save(str(path))

def download_music(path):
    if not MUSIC_URL:
        return None
    try:
        r = requests.get(MUSIC_URL, timeout=60)
        r.raise_for_status()
        path.write_bytes(r.content)
        return path if path.stat().st_size > 10_000 else None
    except Exception as exc:
        print(f"背景音乐下载失败，继续使用纯配音：{exc}")
        return None

def main():
    for item in WORK.iterdir():
        if item.is_file():
            item.unlink()
    USED_PIXABAY_IDS.clear()

    story = make_story()
    narration = str(story["narration"]).strip()
    hook = str(story.get("hook") or story.get("title") or FALLBACK["hook"]).strip()
    print("视频主题：", story.get("title", "AI科普短片"))

    voice = WORK / "voice.mp3"
    asyncio.run(make_voice(narration, voice))
    voice_duration = probe_duration(voice)
    total_duration = max(28.0, min(45.0, voice_duration + 0.5))
    scene_duration = total_duration / 8.0

    clips = []
    scenes = story["scenes"][:8]
    for index, scene in enumerate(scenes, 1):
        query = str(scene.get("query") or "underwater ocean").strip()
        print(f"正在准备镜头 {index}/8：{query}")
        source = download_pixabay_video(query, index)
        if not source:
            source = download_pixabay_image(query, index)
        clips.append(make_clip(source, index, scene_duration))

    concat_list = WORK / "concat.txt"
    concat_list.write_text(
        "".join(f"file '{clip.as_posix()}'\n" for clip in clips),
        encoding="utf-8"
    )
    silent_video = WORK / "joined.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
         "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
         "-an", str(silent_video)])

    ass = WORK / "captions.ass"
    write_ass(narration, total_duration, ass)
    font_path = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
    hook_file = WORK / "hook.txt"
    hook_file.write_text(hook.replace("\n", " "), encoding="utf-8")

    # Explicit ASS canvas and bottom margin keep subtitles away from the top and UI controls.
    ass_filter = f"ass={ass.as_posix()}"
    # Add a short, readable opening hook in the upper-middle area, only for the first 2.8 seconds.
    if Path(font_path).exists():
        hook_filter = (
            f"drawtext=fontfile={font_path}:textfile={hook_file.as_posix()}:"
            "fontcolor=white:fontsize=58:borderw=4:bordercolor=black:"
            "box=1:boxcolor=black@0.42:boxborderw=24:"
            "x=(w-text_w)/2:y=h*0.20:enable='between(t,0,2.8)'"
        )
    else:
        hook_filter = (
            f"drawtext=textfile={hook_file.as_posix()}:fontcolor=white:fontsize=54:"
            "borderw=4:bordercolor=black:x=(w-text_w)/2:y=h*0.20:"
            "enable='between(t,0,2.8)'"
        )
    video_filter = f"{hook_filter},{ass_filter}"

    final_path = OUT / f"douyin_v4_1_{time.strftime('%Y%m%d_%H%M%S')}.mp4"
    music = download_music(WORK / "music.mp3")
    if music:
        run([
            "ffmpeg", "-y", "-i", str(silent_video), "-i", str(voice),
            "-stream_loop", "-1", "-i", str(music),
            "-t", f"{total_duration:.2f}", "-vf", video_filter,
            "-filter_complex",
            "[1:a]volume=1.0[voice];[2:a]volume=0.10[music];"
            "[voice][music]amix=inputs=2:duration=first:dropout_transition=2[a]",
            "-map", "0:v:0", "-map", "[a]", "-c:v", "libx264",
            "-preset", "veryfast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
            str(final_path)
        ])
    else:
        run([
            "ffmpeg", "-y", "-i", str(silent_video), "-i", str(voice),
            "-t", f"{total_duration:.2f}", "-vf", video_filter,
            "-map", "0:v:0", "-map", "1:a:0", "-c:v", "libx264",
            "-preset", "veryfast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
            str(final_path)
        ])

    print(f"生成完成：{final_path}")
    print("请抽查字幕位置、素材与旁白是否匹配，并确认素材/音乐授权后再发布。")

if __name__ == "__main__":
    main()
