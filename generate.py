import os
import re
import sys
import json
import time
import random
import subprocess
import urllib.parse
import urllib.request
from datetime import datetime

# ===== 配置 =====
PIXABAY_KEY = os.getenv("PIXABAY_API_KEY", "")
DOUBAO_KEY = os.getenv("DOUBAO_API_KEY", "")
DOUBAO_MODEL = os.getenv("DOUBAO_MODEL", "Doubao-Seed-2.2-turbo")
VIDEOS_PER_RUN = int(os.getenv("VIDEOS_PER_RUN", "1"))
TTS_VOICE = os.getenv("TTS_VOICE", "zh-CN-YunxiNeural")

WORK = "/home/runner/douyin-ai-auto"
OUT = os.path.join(WORK, "output")
os.makedirs(OUT, exist_ok=True)

FONT = "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"

W, H = 1080, 1920
FPS = 25


# ===== 工具函数 =====
def run(cmd, check=True):
    print("RUN:", " ".join(cmd) if isinstance(cmd, list) else cmd)
    return subprocess.run(cmd, shell=isinstance(cmd, str), check=check,
                          capture_output=True, text=True)


def ffprobe_duration(path):
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", path],
            capture_output=True, text=True, check=True
        ).stdout.strip()
        return float(out)
    except Exception:
        return 0.0


def make_subtitles(txt, srt_path):
    """简单按标点切分字幕，每段最多20字"""
    sentences = re.split(r'(?<=[。！？；\n])', txt)
    sentences = [s.strip() for s in sentences if s.strip()]

    total = len(txt)
    cur = 0
    lines = []

    for i, s in enumerate(sentences):
        start = cur / total * 100
        cur += len(s)
        end = cur / total * 100
        lines.append((start, end, s))

    with open(srt_path, "w", encoding="utf-8") as f:
        for i, (start, end, s) in enumerate(lines, 1):
            f.write(f"{i}\n")
            f.write(f"{fmt_time(start)} --> {fmt_time(end)}\n")
            f.write(f"{s}\n\n")


def fmt_time(pct):
    """把百分比转成 SRT 时间格式（总时长按100秒估算，实际会被subtitles滤镜自动缩放）"""
    total = 100.0
    sec = pct / 100 * total
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    ms = int((sec - int(sec)) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def make_subtitles_with_duration(txt, srt_path, duration):
    """按字符数比例分配真实时长"""
    sentences = re.split(r'(?<=[。！？；\n])', txt)
    sentences = [s.strip() for s in sentences if s.strip()]
    if not sentences:
        sentences = [txt]

    total = sum(len(s) for s in sentences) or 1
    cur = 0
    lines = []

    for s in sentences:
        start = cur / total * duration
        cur += len(s)
        end = cur / total * duration
        lines.append((start, end, s))

    def t(sec):
        h = int(sec // 3600)
        m = int((sec % 3600) // 60)
        s = int(sec % 60)
        ms = int((sec - int(sec)) * 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    with open(srt_path, "w", encoding="utf-8") as f:
        for i, (start, end, s) in enumerate(lines, 1):
            f.write(f"{i}\n")
            f.write(f"{t(start)} --> {t(end)}\n")
            f.write(f"{s}\n\n")


# ===== AI 文案生成 =====
def get_script(topic, seed):
    random.seed(seed)

    if not DOUBAO_KEY:
        print("No DOUBAO_API_KEY, using fallback")
        category, variants = random.choice(TOPICS)
        return random.choice(variants), ["nature cinematic", "mystery landscape"]

    system_prompt = (
        "你是抖音爆款短视频口播文案作者。写一段180-260字的中文口播稿。\n"
        "要求：\n"
        "1）第一句必须是强钩子，用悬念、反常识或提问开场\n"
        "2）中间讲一个完整的故事或知识点，有转折和细节\n"
        "3）结尾留悬念或引导互动\n"
        "4）语言口语化，短句为主，适合朗读，不要用书面语\n"
        "5）同时给出4个英文Pixabay搜索关键词，描述具体可视化的画面，不要用抽象词\n"
        "严格只返回JSON，不要markdown代码块，不要任何解释，格式：\n"
        '{"script":"文案内容","keywords":["keyword1","keyword2","keyword3","keyword4"]}'
    )

    try:
        url = "https://ark.cn-beijing.volces.com/api/v3/chat/completions"
        payload = {
            "model": DOUBAO_MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"主题：{topic}。请直接返回JSON。"}
            ],
            "temperature": 1.0,
            "max_tokens": 1024
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {DOUBAO_KEY}"
            },
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        content = data["choices"][0]["message"]["content"].strip()
        print(f"AI raw: {content[:300]}")

        # 去掉可能的 markdown 代码块
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
            content = content.strip()

        # 提取 JSON 部分
        start = content.find("{")
        end = content.rfind("}") + 1
        if start >= 0 and e
