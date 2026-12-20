#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Douyin AI Video Generator V4
- Doubao Responses API for topic/script/storyboard (with safe fallback)
- Pixabay stock video clips
- Chinese Edge TTS narration
- Noto CJK + FFmpeg subtitles
- Optional licensed background music via MUSIC_URL
"""
import os
import re
import json
import time
import random
import subprocess
from pathlib import Path
from urllib.parse import quote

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
PIXABAY_API = "https://pixabay.com/api/videos/"
DOUBAO_URL = "https://ark.cn-beijing.volces.com/api/v3/responses"
DOUBAO_MODEL = os.getenv("DOUBAO_MODEL", "doubao-seed-2-2-turbo-261215")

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

def doubao_story():
    fallback = {
        "title": "深海中那些令人惊叹的生命",
        "hook": "如果海洋深处没有阳光，生命如何生存？",
        "narration": (
            "如果海洋深处没有阳光，生命如何生存？"
            "在阳光无法抵达的海域，依然生活着许多神奇生物。"
            "有些水母能够发出柔和的光，像漂浮在黑暗中的星星。"
            "深海鱼类也演化出独特的身体结构，适应高压与低温环境。"
            "科学家仍在探索深海，那里还有许多未知等待我们发现。"
            "海洋的神秘，远比我们想象的更加广阔。"
        ),
        "scenes": [
            {"query": "deep ocean underwater blue", "caption": "阳光无法抵达的海域"},
            {"query": "jellyfish underwater", "caption": "水母在黑暗中缓缓漂浮"},
            {"query": "deep sea fish underwater", "caption": "生命适应极端环境"},
            {"query": "underwater diver ocean", "caption": "人类仍在探索深海"},
            {"query": "ocean underwater light rays", "caption": "深海仍有无数未知"}
        ]
    }
    if not DOUBAO_KEY:
        print("DOUBAO_API_KEY 未设置，使用内置安全脚本。")
        return fallback

    prompt = """请创作一条适合中国大陆短视频平台的中文科普短片，主题为“深海生命”。
只输出合法JSON，不要Markdown。字段：
title(不超过18个汉字), hook(一句强悬念开场),
narration(约180-230个汉字，准确、克制，不编造具体数据),
scenes(恰好5项，每项包含query英文素材搜索词和caption中文短句)。
内容要有吸引力，但不能把推测写成事实。"""
    payload = {
        "model": DOUBAO_MODEL,
        "input": [{"role": "user", "content": [{"type": "input_text", "text": prompt}]}]
    }
    try:
        r = requests.post(
            DOUBAO_URL,
            headers={"Authorization": f"Bearer {DOUBAO_KEY}", "Content-Type": "application/json"},
            json=payload, timeout=90
        )
        r.raise_for_status()
        data = r.json()
        raw = data.get("output_text", "")
        if not raw:
            chunks = []
            for item in data.get("output", []):
                for c in item.get("content", []):
                    if c.get("type") in ("output_text", "text"):
                        chunks.append(c.get("text", ""))
            raw = "\n".join(chunks)
        raw = raw.strip()
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I)
        obj = json.loads(raw)
        if not obj.get("narration") or len(obj.get("scenes", [])) < 3:
            raise ValueError("Doubao返回内容不完整")
        scenes = obj["scenes"][:5]
        while len(scenes) < 5:
            scenes.append(fallback["scenes"][len(scenes)])
        obj["scenes"] = scenes
        obj.setdefault("title", fallback["title"])
        obj.setdefault("hook", fallback["hook"])
        return obj
    except Exception as e:
        print(f"Doubao调用失败，使用内置脚本：{e}")
        return fallback

def pixabay_video(query, index):
    if not PIXABAY_KEY:
        return None
    try:
        params = {
            "key": PIXABAY_KEY, "q": query, "video_type": "film",
            "per_page": 12, "safesearch": "true"
        }
        r = requests.get(PIXABAY_API, params=params, timeout=35)
        r.raise_for_status()
        hits = r.json().get("hits", [])
        random.shuffle(hits)
        for hit in hits:
            videos = hit.get("videos", {})
            choice = videos.get("large") or videos.get("medium") or videos.get("small")
            if not choice or not choice.get("url"):
                continue
            dest = WORK / f"scene_{index}.mp4"
            with requests.get(choice["url"], stream=True, timeout=60) as dl:
                dl.raise_for_status()
                with open(dest, "wb") as f:
                    for chunk in dl.iter_content(1024 * 256):
                        if chunk:
                            f.write(chunk)
            if dest.stat().st_size > 100_000:
                return dest
    except Exception as e:
        print(f"Pixabay素材下载失败（{query}）：{e}")
    return None

def pixabay_image(query, index):
    if not PIXABAY_KEY:
        return None
    try:
        r = requests.get(
            "https://pixabay.com/api/",
            params={"key": PIXABAY_KEY, "q": query, "image_type": "photo",
                    "orientation": "vertical", "safesearch": "true", "per_page": 10},
            timeout=30
        )
        r.raise_for_status()
        hits = r.json().get("hits", [])
        if not hits:
            return None
        hit = random.choice(hits)
        url = hit.get("largeImageURL") or hit.get("webformatURL")
        dest = WORK / f"scene_{index}.jpg"
        img = requests.get(url, timeout=45)
        img.raise_for_status()
        dest.write_bytes(img.content)
        return dest if dest.stat().st_size > 20_000 else None
    except Exception as e:
        print(f"Pixabay图片下载失败（{query}）：{e}")
        return None

def make_scene_clip(source, index, seconds):
    dest = WORK / f"clip_{index}.mp4"
    if source and source.suffix.lower() == ".mp4":
        vf = ("scale=1080:1920:force_original_aspect_ratio=increase,"
              "crop=1080:1920,setsar=1,fps=25,eq=contrast=1.04:saturation=1.08")
        run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(source),
             "-t", f"{seconds:.2f}", "-an", "-vf", vf,
             "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
             str(dest)])
    elif source:
        vf = ("scale=1080:1920:force_original_aspect_ratio=increase,"
              "crop=1080:1920,zoompan=z='min(zoom+0.0008,1.08)':d=125:"
              "s=1080x1920:fps=25,setsar=1")
        run(["ffmpeg", "-y", "-loop", "1", "-i", str(source),
             "-t", f"{seconds:.2f}", "-an", "-vf", vf,
             "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
             str(dest)])
    else:
        # Last-resort generated dark ocean gradient, so the workflow still creates a valid video.
        run(["ffmpeg", "-y", "-f", "lavfi", "-i",
             "gradients=s=1080x1920:c0=0x061b2a:c1=0x174b63:x0=0:y0=0:x1=1080:y1=1920",
             "-t", f"{seconds:.2f}", "-an", "-vf", "fps=25,format=yuv420p",
             "-c:v", "libx264", "-preset", "veryfast", str(dest)])
    return dest

def split_caption(text, limit=16):
    text = re.sub(r"\s+", "", text)
    return "\n".join(text[i:i+limit] for i in range(0, len(text), limit))

def write_srt(narration, total_seconds, path):
    # Split by Chinese punctuation and distribute timings by character count.
    parts = [x.strip() for x in re.split(r"(?<=[。！？；])", narration) if x.strip()]
    if not parts:
        parts = [narration]
    weights = [max(1, len(x)) for x in parts]
    total = sum(weights)
    cursor = 0.0
    rows = []
    for i, (part, weight) in enumerate(zip(parts, weights), 1):
        duration = total_seconds * weight / total
        start = cursor
        end = total_seconds if i == len(parts) else cursor + duration
        cursor = end
        def stamp(t):
            ms = int(max(0, t) * 1000)
            h, ms = divmod(ms, 3600000)
            m, ms = divmod(ms, 60000)
            s, ms = divmod(ms, 1000)
            return f"{h:02}:{m:02}:{s:02},{ms:03}"
        rows.append(f"{i}\n{stamp(start)} --> {stamp(end)}\n{split_caption(part)}\n")
    path.write_text("\n".join(rows), encoding="utf-8")

async def make_voice(text, path):
    communicate = edge_tts.Communicate(text, voice="zh-CN-YunxiNeural", rate="+5%", volume="+0%")
    await communicate.save(str(path))

def download_music(path):
    if not MUSIC_URL:
        return None
    try:
        r = requests.get(MUSIC_URL, timeout=60)
        r.raise_for_status()
        path.write_bytes(r.content)
        return path if path.stat().st_size > 10_000 else None
    except Exception as e:
        print(f"背景音乐下载失败，将只保留配音：{e}")
        return None

def main():
    # Clean temporary work files, preserve previous output videos.
    for p in WORK.glob("*"):
        if p.is_file():
            p.unlink()

    story = doubao_story()
    narration = str(story["narration"]).strip()
    print("本次视频主题：", story.get("title", "AI科普短片"))
    voice = WORK / "voice.mp3"

    import asyncio
    asyncio.run(make_voice(narration, voice))
    voice_seconds = probe_duration(voice)
    total_seconds = max(28.0, min(45.0, voice_seconds + 0.8))
    scene_seconds = total_seconds / 5.0

    clips = []
    for i, scene in enumerate(story["scenes"][:5], 1):
        query = str(scene.get("query", "underwater ocean")).strip()
        source = pixabay_video(query, i)
        if not source:
            source = pixabay_image(query, i)
        clips.append(make_scene_clip(source, i, scene_seconds))

    concat_file = WORK / "concat.txt"
    concat_file.write_text(
        "".join(f"file '{p.as_posix()}'\n" for p in clips), encoding="utf-8"
    )
    silent = WORK / "joined.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
         "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(silent)])

    srt = WORK / "captions.srt"
    write_srt(narration, total_seconds, srt)
    # Chinese font package is installed in daily.yml. Use ASS styling for legibility.
    subtitle_filter = (
        f"subtitles={srt.as_posix()}:"
        "force_style='FontName=Noto Sans CJK SC,FontSize=46,"
        "PrimaryColour=&H00FFFFFF,OutlineColour=&H00101010,"
        "BorderStyle=1,Outline=3,Shadow=1,Alignment=2,MarginV=230'"
    )

    final = OUT / f"douyin_v4_{time.strftime('%Y%m%d_%H%M%S')}.mp4"
    music = download_music(WORK / "music.mp3")
    if music:
        run(["ffmpeg", "-y", "-i", str(silent), "-i", str(voice), "-stream_loop", "-1",
             "-i", str(music), "-t", f"{total_seconds:.2f}", "-vf", subtitle_filter,
             "-filter_complex", "[1:a]volume=1.0[voice];[2:a]volume=0.12[music];[voice][music]amix=inputs=2:duration=first:dropout_transition=2[a]",
             "-map", "0:v:0", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
             str(final)])
    else:
        run(["ffmpeg", "-y", "-i", str(silent), "-i", str(voice),
             "-t", f"{total_seconds:.2f}", "-vf", subtitle_filter,
             "-map", "0:v:0", "-map", "1:a:0", "-c:v", "libx264", "-preset", "veryfast",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
             str(final)])

    print(f"视频生成成功：{final}")
    print(f"时长约 {total_seconds:.1f} 秒；请检查字幕、配音及素材授权后再发布。")

if __name__ == "__main__":
    main()
