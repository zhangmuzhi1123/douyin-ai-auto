import json
import os
import random
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
OUT.mkdir(exist_ok=True)

PIXABAY_KEY = os.getenv("PIXABAY_API_KEY", "").strip()
DOUBAO_KEY = os.getenv("DOUBAO_API_KEY", "").strip()
# The Endpoint/model ID shown in the user's Volcengine console screenshot.
DOUBAO_MODEL = os.getenv("DOUBAO_MODEL", "doubao-seed-2-2-turbo-261215").strip()
TTS_VOICE = os.getenv("TTS_VOICE", "zh-CN-YunxiNeural")
VIDEOS_PER_RUN = max(1, int(os.getenv("VIDEOS_PER_RUN", "1")))
W, H, FPS = 1080, 1920, 25

TOPICS = [
    ("历史知识", "讲一个有可靠史料依据的历史知识，避免编造考古发现。"),
    ("科技科普", "讲一个已经有公开研究或可靠资料支持的科技知识，避免夸大。"),
    ("自然地理", "讲一个真实的自然地理现象，解释原因并提醒知识边界。"),
    ("生活常识", "讲一个实用且有依据的生活科学知识。"),
]

FALLBACK_SCRIPTS = [
    "你有没有想过，为什么天空有时会呈现出特别鲜艳的颜色？这通常和阳光穿过大气层的路径有关。阳光包含多种颜色，不同颜色的光在空气分子和微小颗粒作用下，会发生不同程度的散射。日出日落时，阳光要穿过更厚的大气层，短波长的蓝光更容易被散射到其他方向，红色和橙色就更容易进入我们的视线。当然，云层、湿度和空气中的颗粒物也会改变最终效果。下次看到漂亮的晚霞，不妨留意一下云层和天气变化。",
    "为什么有些动物能在黑暗中看得比人类更清楚？关键在于眼睛结构和生活习性。有些夜行动物拥有更适合弱光环境的视网膜结构，眼睛还能通过特殊的反光层提高光线利用率。不过，夜视能力并不意味着它们能在完全没有光的环境里看见东西。不同动物适应黑暗的方式也不一样，有的依靠灵敏的听觉，有的依靠嗅觉，还有的能感知人类不容易察觉的环境信号。自然界的感官设计，远比我们想象的丰富。",
]

def log(message):
    print(message, flush=True)

def run(cmd, check=True):
    log("RUN: " + " ".join(map(str, cmd)))
    return subprocess.run(
        [str(x) for x in cmd],
        check=check,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )

def ffprobe_duration(path):
    try:
        result = run([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path)
        ])
        return max(0.0, float(result.stdout.strip()))
    except Exception as exc:
        log(f"ffprobe duration failed: {exc}")
        return 0.0

def parse_response_text(data):
    # Responses API commonly returns output[].content[].text.
    if isinstance(data.get("output_text"), str) and data["output_text"].strip():
        return data["output_text"].strip()
    pieces = []
    for item in data.get("output", []):
        if not isinstance(item, dict):
            continue
        for content in item.get("content", []):
            if isinstance(content, dict) and isinstance(content.get("text"), str):
                pieces.append(content["text"])
    if pieces:
        return "\n".join(pieces).strip()
    # Compatibility fallback for Chat Completions-shaped responses.
    try:
        return data["choices"][0]["message"]["content"].strip()
    except Exception:
        raise ValueError("API response contains no readable text")

def get_script(topic, instruction, seed):
    random.seed(seed)
    fallback = random.choice(FALLBACK_SCRIPTS)
    fallback_keywords = ["nature landscape", "science background", "cinematic nature"]

    if not DOUBAO_KEY:
        log("DOUBAO_API_KEY is not configured; using built-in script.")
        return fallback, fallback_keywords

    prompt = (
        "你是中文短视频口播文案编辑。写一段约180至260字的中文口播稿。"
        "开头有吸引力，中间解释清楚，结尾自然收束。"
        "只讲有依据的事实，不要编造研究、人物、数据或新闻。"
        "同时提供3个具体、可视化的英文素材搜索关键词。"
        '只返回JSON：{"script":"...","keywords":["...","...","..."]}'
    )
    payload = {
        "model": DOUBAO_MODEL,
        "input": [
            {"role": "system", "content": [{"type": "input_text", "text": prompt}]},
            {"role": "user", "content": [{"type": "input_text", "text": f"主题：{topic}。方向：{instruction}"}]},
        ],
        "max_output_tokens": 900,
    }
    request = urllib.request.Request(
        "https://ark.cn-beijing.volces.com/api/v3/responses",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {DOUBAO_KEY}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            data = json.loads(response.read().decode("utf-8"))
        content = parse_response_text(data)
        content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip(), flags=re.I)
        start, end = content.find("{"), content.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("Model did not return a JSON object")
        parsed = json.loads(content[start:end + 1])
        script = str(parsed.get("script", "")).strip()
        keywords = parsed.get("keywords", [])
        if not isinstance(keywords, list):
            keywords = []
        keywords = [str(k).strip() for k in keywords if str(k).strip()]
        if len(script) < 60:
            raise ValueError("Generated script is too short")
        log(f"Doubao script generated ({len(script)} chars).")
        return script, keywords[:5] or fallback_keywords
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1000]
        log(f"Doubao HTTP {exc.code}: {detail}")
    except Exception as exc:
        log(f"Doubao unavailable; using fallback script: {type(exc).__name__}: {exc}")
    return fallback, fallback_keywords

def pixabay_search(endpoint, query, per_page=5):
    if not PIXABAY_KEY:
        log("PIXABAY_API_KEY not configured; will use generated background.")
        return []
    params = {
        "key": PIXABAY_KEY,
        "q": query,
        "per_page": str(per_page),
        "safesearch": "true",
    }
    url = endpoint + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            data = json.loads(response.read().decode("utf-8"))
        hits = data.get("hits", [])
        log(f"Pixabay {endpoint} query '{query}' returned {len(hits)} results.")
        return hits
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        log(f"Pixabay HTTP {exc.code} for {endpoint}: {detail}")
    except Exception as exc:
        log(f"Pixabay search failed: {exc}")
    return []

def download(url, destination):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=90) as response, open(destination, "wb") as out:
            out.write(response.read())
        return Path(destination).stat().st_size > 1000
    except Exception as exc:
        log(f"Download failed: {exc}")
        return False

def make_fallback_image(path, title):
    # A locally generated background means the workflow can still produce an MP4
    # when Pixabay has no key or returns an API error.
    from PIL import Image, ImageDraw, ImageFont
    image = Image.new("RGB", (W, H))
    pixels = image.load()
    for y in range(H):
        t = y / max(1, H - 1)
        color = (int(12 + 20*t), int(28 + 38*t), int(55 + 70*t))
        for x in range(W):
            pixels[x, y] = color
    draw = ImageDraw.Draw(image)
    font_path = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
    try:
        font = ImageFont.truetype(font_path, 64)
    except Exception:
        font = ImageFont.load_default()
    draw.rounded_rectangle((70, 700, W-70, 1190), radius=36, fill=(8, 18, 35))
    draw.text((110, 850), title[:18], font=font, fill=(255, 255, 255))
    draw.text((110, 970), "AI知识短视频", font=font, fill=(180, 220, 255))
    image.save(path, quality=92)

def image_to_clip(image_path, output_path, duration):
    frames = max(1, int(duration * FPS))
    run([
        "ffmpeg", "-y", "-loop", "1", "-i", str(image_path),
        "-vf",
        f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
        f"zoompan=z='min(zoom+0.0005,1.12)':d={frames}:s={W}x{H}:fps={FPS}",
        "-t", f"{duration:.3f}", "-r", str(FPS),
        "-an", "-c:v", "libx264", "-preset", "veryfast",
        "-pix_fmt", "yuv420p", str(output_path),
    ])

def find_video_url(hit):
    videos = hit.get("videos", {})
    for quality in ("medium", "small", "large", "tiny"):
        item = videos.get(quality, {})
        if item.get("url"):
            return item["url"]
    return None

def make_subtitles(text, srt_path, duration):
    sentences = [s.strip() for s in re.split(r"(?<=[。！？；\n])", text) if s.strip()]
    if not sentences:
        sentences = [text]
    total = sum(len(s) for s in sentences) or 1
    elapsed = 0.0
    def stamp(seconds):
        ms_total = int(max(0, seconds) * 1000)
        hours, rem = divmod(ms_total, 3600000)
        minutes, rem = divmod(rem, 60000)
        seconds_i, ms = divmod(rem, 1000)
        return f"{hours:02}:{minutes:02}:{seconds_i:02},{ms:03}"
    with open(srt_path, "w", encoding="utf-8") as file:
        for index, sentence in enumerate(sentences, 1):
            start = elapsed
            elapsed += len(sentence) / total * duration
            # Ensure each subtitle has a positive display interval.
            end = max(start + 0.25, elapsed)
            file.write(f"{index}\n{stamp(start)} --> {stamp(min(duration, end))}\n{sentence}\n\n")

def make_final_video(source_path, audio_path, srt_path, output_path, duration):
    subtitle_path = str(srt_path).replace("\\", r"\\").replace(":", r"\:")
    vf = (
        f"scale={W}:{H}:force_original_aspect_ratio=increase,"
        f"crop={W}:{H},"
        f"subtitles='{subtitle_path}':force_style="
        "'FontName=Noto Sans CJK SC,FontSize=22,PrimaryColour=&H00FFFFFF,"
        "OutlineColour=&H00000000,Outline=2,Shadow=1,MarginV=110,Alignment=2'"
    )
    run([
        "ffmpeg", "-y", "-stream_loop", "-1", "-i", str(source_path),
        "-i", str(audio_path), "-t", f"{duration:.3f}",
        "-vf", vf, "-r", str(FPS),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-c:a", "aac", "-b:a", "128k", "-shortest",
        "-pix_fmt", "yuv420p", str(output_path),
    ])

def main():
    for index in range(VIDEOS_PER_RUN):
        seed = int(time.time()) + index
        topic, instruction = random.choice(TOPICS)
        script, keywords = get_script(topic, instruction, seed)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        job = ROOT / f"job_{stamp}_{index}"
        job.mkdir(exist_ok=True)

        audio = job / "voice.mp3"
        tts = [
            sys.executable, "-m", "edge_tts",
            "--voice", TTS_VOICE, "--text", script,
            "--write-media", str(audio),
        ]
        run(tts)
        duration = ffprobe_duration(audio)
        if duration < 5:
            raise RuntimeError(f"Generated narration is too short ({duration:.1f}s)")

        source = None
        for keyword in keywords + ["nature landscape"]:
            hits = pixabay_search("https://pixabay.com/api/videos/", keyword, 5)
            for hit in hits:
                video_url = find_video_url(hit)
                candidate = job / "source.mp4"
                if video_url and download(video_url, candidate):
                    source = candidate
                    break
            if source:
                break

        if source is None:
            # Try still images before creating a local fallback graphic.
            for keyword in keywords + ["nature landscape"]:
                hits = pixabay_search("https://pixabay.com/api/", keyword, 5)
                for hit in hits:
                    image_url = hit.get("largeImageURL") or hit.get("webformatURL")
                    candidate = job / "source.jpg"
                    if image_url and download(image_url, candidate):
                        source = candidate
                        image_to_clip(source, job / "source.mp4", duration)
                        source = job / "source.mp4"
                        break
                if source:
                    break

        if source is None:
            image_path = job / "fallback.jpg"
            make_fallback_image(image_path, topic)
            source = job / "source.mp4"
            image_to_clip(image_path, source, duration)

        subtitles = job / "subtitles.srt"
        make_subtitles(script, subtitles, duration)
        output = OUT / f"video_{stamp}_{index}.mp4"
        make_final_video(source, audio, subtitles, output, duration)
        log(f"VIDEO_CREATED={output}")
        log(f"Video duration: {ffprobe_duration(output):.1f}s")

if __name__ == "__main__":
    main()
