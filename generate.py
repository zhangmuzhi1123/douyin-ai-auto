import os, json, csv, random, subprocess, textwrap, urllib.parse, urllib.request
from pathlib import Path
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont
import edge_tts

API_KEY = os.environ.get("PIXABAY_API_KEY", "")

ROOT = Path(".")
OUT = ROOT / "output"
OUT.mkdir(exist_ok=True)

PIXABAY_KEY = API_KEY


OPENAI_KEY = os.getenv("OPENAI_API_KEY", "").strip()
VIDEOS_PER_RUN = max(1, min(int(os.getenv("VIDEOS_PER_RUN", "1")), 3))
WIDTH, HEIGHT = 1080, 1920

TOPICS = [
    ("奇闻异事", "世界上有些地方，至今仍藏着令人难以解释的现象。今天要说的这个故事，最奇怪的不是它有多神秘，而是它留下的问题，至今没有简单答案。"),
    ("历史故事", "历史的转折，有时就藏在一个不起眼的决定里。很多年后回头看，真正改变结局的，可能并不是战场上的胜负，而是当时一个少有人注意的细节。"),
    ("未解之谜", "有些谜团之所以吸引人，并不是因为答案有多惊人，而是因为现有证据仍然不完整。今天我们从已经能够确认的线索开始，一起看看事情究竟有多特别。"),
    ("科幻脑洞", "如果有一天，你发现熟悉的世界出现了一个微小变化，你会先怀疑自己，还是怀疑世界？这个脑洞故事，带你进入一个看似平常却逐渐失控的瞬间。"),
]

def run(cmd):
    subprocess.run(cmd, check=True)

def get_script(topic, seed):
    random.seed(seed)
    api_key = os.getenv("DEEPSEEK_API_KEY") or os.getenv("OPENAI_API_KEY", "")
    if not api_key:
        print("No API key, using fallback")
        category, variants = random.choice(TOPICS)
        return random.choice(variants), ["nature cinematic", "mystery landscape"]
    
    base_url = os.getenv("AI_BASE_URL", "https://api.deepseek.com")
    model = os.getenv("AI_MODEL", "deepseek-chat")
    
    system_prompt = (
        "你是抖音爆款短视频口播文案作者。写一段150-250字的中文口播稿。\n"
        "要求：\n"
        "1）第一句必须是强钩子，用悬念、反常识或提问开场，比如'这个秘密被埋了两千年'\n"
        "2）中间讲一个完整的故事或知识点，有转折\n"
        "3）结尾留悬念或引导互动\n"
        "4）语言口语化，短句为主，适合朗读，不要用书面语\n"
        "5）同时给出4个英文Pixabay搜索关键词，描述具体可视化的画面场景\n"
        "严格只返回JSON，不要markdown代码块，格式：\n"
        '{"script":"文案内容","keywords":["keyword1","keyword2","keyword3","keyword4"]}'
    )
    
    try:
        import urllib.request
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"主题：{topic}"}
            ],
            "temperature": 1.0,
            "max_tokens": 800
        }
        req = urllib.request.Request(
            base_url.rstrip("/") + "/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        
        content = data["choices"][0]["message"]["content"].strip()
        print(f"AI raw response: {content[:200]}")
        
        # 清理 markdown 代码块
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
            content = content.strip()
        
        # 提取 JSON（防止前后有多余文字）
        start = content.find("{")
        end = content.rfind("}") + 1
        if start >= 0 and end > start:
            content = content[start:end]
        
        result = json.loads(content)
        script = result.get("script", "").strip()
        keywords = result.get("keywords", [])
        
        if not script or len(script) < 50:
            raise ValueError(f"Script too short: {len(script)}")
        if not keywords or not isinstance(keywords, list):
            keywords = ["nature cinematic", "mystery landscape"]
        
        print(f"AI script length: {len(script)}")
        print(f"AI keywords: {keywords}")
        return script, keywords
        
    except Exception as e:
        import sys
        print(f"AI failed: {type(e).__name__}: {e}", file=sys.stderr)
        category, variants = random.choice(TOPICS)
        return random.choice(variants), ["nature cinematic", "mystery landscape"]



def pixabay_videos(query, count=8):
    if not PIXABAY_KEY:
        raise RuntimeError("缺少 PIXABAY_API_KEY。请在 GitHub 仓库 Settings → Secrets and variables → Actions 添加。")
    params = urllib.parse.urlencode({
        "key": PIXABAY_KEY, "q": query, "video_type": "film",
        "safesearch": "true", "per_page": count, "order": "popular"
    })
    url = "https://pixabay.com/api/videos/?" + params
    with urllib.request.urlopen(url, timeout=30) as r:
        data = json.loads(r.read().decode())
    hits = data.get("hits", [])
    random.shuffle(hits)
    return hits

def download_video(hit, path):
    files = hit.get("files", [])
    candidates = [f for f in files if f.get("quality") in ("medium", "small", "tiny")]
    if not candidates:
        candidates = files
    if not candidates:
        raise RuntimeError("Pixabay 返回的视频没有可用下载链接")
    url = candidates[0]["url"]
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    })
    with urllib.request.urlopen(req, timeout=30) as resp:
        with open(path, "wb") as f:
            f.write(resp.read())
    return path



def pixabay_images(query, per_page=12):
    """搜索 Pixabay 图片接口"""
    url = (f"https://pixabay.com/api/?key={API_KEY}"
           f"&q={urllib.parse.quote(query)}"
           f"&image_type=photo&per_page={per_page}"
           f"&orientation=vertical")
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    })
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode())
    return data.get("hits", [])


def download_image(url, path):
    """下载图片"""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        with open(path, "wb") as f:
            f.write(resp.read())
    return path


def image_to_clip(img_path, out_path, duration=5):
    """图片转视频片段，Ken Burns 缩放效果"""
    subprocess.run([
        "ffmpeg", "-y", "-loop", "1", "-i", str(img_path),
        "-vf", ("scale=1080:1920:force_original_aspect_ratio=increase,"
                "crop=1080:1920,"
                "zoompan=z='min(zoom+0.0015,1.2)'"
                ":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                f":d={int(duration*25)}:s=1080x1920"),
        "-t", str(duration), "-r", "25", "-pix_fmt", "yuv420p",
        str(out_path)
    ], check=True, capture_output=True)
    return out_path

def find_font():
    candidates = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "C:/Windows/Fonts/msyh.ttc"
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return None

def make_subtitle_png(text, path):
    img = Image.new("RGBA", (WIDTH, 260), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    font_path = find_font()
    font = ImageFont.truetype(font_path, 58) if font_path else ImageFont.load_default()
    # Wrap Chinese text by character count.
    lines = textwrap.wrap(text, width=16)[:3]
    y = 10
    for line in lines:
        box = draw.textbbox((0, 0), line, font=font, stroke_width=2)
        tw = box[2] - box[0]
        x = max(25, (WIDTH - tw) // 2)
        draw.text((x, y), line, font=font, fill="white",
                  stroke_width=3, stroke_fill=(0, 0, 0, 230))
        y += 72
    img.save(path)

async def make_voice(text, path):
    voice = os.getenv("TTS_VOICE", "zh-CN-YunxiNeural")
    communicate = edge_tts.Communicate(text, voice, rate="+5%", volume="+0%")
    await communicate.save(str(path))

def ffprobe_duration(path):
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)
    ]).decode().strip()
    return float(out)

def create_video(script, title, idx, keywords=None):

    import asyncio
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    work = OUT / f"work_{idx}"
    work.mkdir(exist_ok=True)
    voice = work / "voice.mp3"
    asyncio.run(make_voice(script, voice))
    duration = ffprobe_duration(voice)

     # Search several relevant stock-video terms; use broad visual terms
    queries = keywords if keywords else ["nature cinematic", "mystery landscape", "ancient ruins"]

    hits = []
    use_video = True

    for q in queries:
        try:
            hits = pixabay_videos(q, 12)
            if hits:
                break
        except Exception as e:
            print("Pixabay video search issue:", e)

    # 视频接口失败，降级到图片接口
    if not hits:
        print("视频接口不可用，切换到图片接口...")
        use_video = False
        for q in queries:
            try:
                hits = pixabay_images(q, 12)
                if hits:
                    break
            except Exception as e:
                print("Pixabay image search issue:", e)

    if not hits:
        raise RuntimeError("Pixabay 视频和图片接口均无可用素材，请检查 API Key 或稍后重试。")

    raw_files = []
    for n, hit in enumerate(hits[:5]):
        p = work / f"raw_{n}.mp4"
        try:
            if use_video:
                download_video(hit, p)
            else:
                img_path = work / f"img_{n}.jpg"
                download_image(hit["webformatURL"], img_path)
                image_to_clip(img_path, p, duration=5)
            raw_files.append(p)
        except Exception as e:
            print("Download failed:", e)

    if not raw_files:
        raise RuntimeError("视频素材下载失败。")
   

        # Build one vertical cinematic background from downloaded clips.
    n = len(raw_files)
    segment = max(4.0, duration / n)
    filters = []
    inputs = []

    for p in raw_files:
        inputs += ["-i", str(p)]

    for i in range(n):
        filters.append(
            f"[{i}:v]scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
            f"crop={WIDTH}:{HEIGHT},fps=30,setsar=1,"
            f"trim=duration={segment:.4f},setpts=PTS-STARTPTS[v{i}]"
        )

    concat = "".join(f"[v{i}]" for i in range(n))
    filters.append(concat + f"concat=n={n}:v=1:a=0,setpts=PTS-STARTPTS[bg]")

    # Burn readable subtitles in timed chunks.
    chunks = [script[i:i+16] for i in range(0, len(script), 16)]

    # 字幕数量不能超过视频段数，避免流索引越界
    if len(chunks) > n:
        merged = []
        per = -(-len(chunks) // n)
        for i in range(0, len(chunks), per):
            merged.append("".join(chunks[i:i+per]))
        chunks = merged[:n]

    for i, chunk in enumerate(chunks):
        png = work / f"sub_{i}.png"
        make_subtitle_png(chunk, png)
        inputs += ["-loop", "1", "-i", str(png)]

    current = "bg"
    for i in range(len(chunks)):
        nxt = f"s{i}" if i < len(chunks) - 1 else "final"
        start = duration * i / len(chunks)
        end = duration * (i + 1) / len(chunks)
        filters.append(
            f"[{current}][{n+i}:v]overlay=0:H-h-200:"
            f"enable='between(t,{start:.3f},{end:.3f})'[{nxt}]"
        )
        current = nxt

    output = OUT / f"douyin_{stamp}_{idx}.mp4"
    graph = ";".join(filters)
    cmd = ["ffmpeg", "-y"] + inputs + [
        "-i", str(voice), "-filter_complex", graph,
        "-map", f"[{current}]", "-map", f"{n+len(chunks)}:a",
        "-t", f"{duration:.2f}", "-c:v", "libx264", "-preset", "veryfast",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart", str(output)
    ]

    run(cmd)

    (OUT / f"{output.stem}.txt").write_text(
        f"标题：{title}\n\n口播文案：\n{script}\n\n建议话题：#奇闻异事 #历史故事",
        encoding="utf-8"
    )
    return output

def main():
    random.seed()
    for i in range(VIDEOS_PER_RUN):
        category, _ = random.choice(TOPICS)
        title = f"{category} | 你可能不知道的一个故事"
        script, keywords = get_script(category, i)
        print(f"Generating {i+1}/{VIDEOS_PER_RUN}: {title}")
        print(f"Keywords: {keywords}")
        result = create_video(script, title, i+1, keywords)
        print("Created:", result)


if __name__ == "__main__":
    main()
