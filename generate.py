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
        if start >= 0 and end > start:
            content = content[start:end]

        result = json.loads(content)

        script = result.get("script", "")
        if isinstance(script, dict):
            script = script.get("content", "") or script.get("text", "")
        if isinstance(script, list):
            script = " ".join(str(x) for x in script)
        script = str(script).strip()

        keywords = result.get("keywords", [])
        if isinstance(keywords, str):
            keywords = [k.strip() for k in keywords.split(",") if k.strip()]
        if not isinstance(keywords, list):
            keywords = []

        print(f"AI script length: {len(script)}")
        print(f"AI keywords: {keywords}")

        if len(script) < 80:
            raise ValueError(f"Script too short: {len(script)}")
        if not keywords:
            keywords = ["nature cinematic", "mystery landscape", "ancient ruins"]

        return script, keywords

    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="ignore")[:300]
        print(f"Doubao HTTPError {e.code}: {body}", file=sys.stderr)
        category, variants = random.choice(TOPICS)
        return random.choice(variants), ["nature cinematic", "mystery landscape"]
    except Exception as e:
        print(f"Doubao failed: {type(e).__name__}: {e}", file=sys.stderr)
        category, variants = random.choice(TOPICS)
        return random.choice(variants), ["nature cinematic", "mystery landscape"]


# ===== 素材获取 =====
def pixabay_images(q):
    """使用 Pixabay 图片 API 搜索竖屏图片"""
    url = "https://pixabay.com/api/"
    params = {
        "key": PIXABAY_API_KEY,
        "q": q,
        "image_type": "photo",
        "orientation": "vertical",
        "per_page": 5,
        "safesearch": "true"
    }
def image_to_video(image_url, output_path, duration=5):
    """把图片转成带缩放效果的视频（Ken Burns 效果）"""
    img_path = output_path.replace(".mp4", ".jpg")
    
    try:
        # 下载图片
        urllib.request.urlretrieve(image_url, img_path)
        
        # 用 ffmpeg 生成 Ken Burns 效果
        # 从中心缓慢放大，持续 duration 秒
        fps = 30
        frames = duration * fps
        
        cmd = [
            "ffmpeg", "-y",
            "-loop", "1",
            "-i", img_path,
            "-vf", (
                f"scale=1080:1920:force_original_aspect_ratio=increase,"
                f"crop=1080:1920,"
                f"zoompan=z='min(zoom+0.0008,1.3)':"
                f"d={frames}:"
                f"x='iw/2-(iw/zoom/2)':"
                f"y='ih/2-(ih/zoom/2)':"
                f"s=1080x1920"
            ),
            "-t", str(duration),
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-preset", "fast",
            output_path
        ]
        
        subprocess.run(cmd, check=True, capture_output=True)
        return output_path
        
    except Exception as e:
        print(f"image_to_video error: {e}")
        return None

    try:
        query_string = urllib.parse.urlencode(params)
        full_url = f"{url}?{query_string}"
        
        req = urllib.request.Request(full_url)
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read().decode("utf-8"))
        
        hits = data.get("hits", [])
        print(f"  pixabay image '{q}' -> {len(hits)} hits")
        return hits
        
    except Exception as e:
        print(f"pixabay image search issue: {e}")
        return []



def download_video(url, path):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=120) as r, open(path, "wb") as f:
            f.write(r.read())
        return True
    except Exception as e:
        print(f"download failed: {e}")
        return False


def image_to_clip(img_path, out_path, duration):
    """把图片转成带缓慢缩放的视频片段"""
    frames = int(duration * FPS)
    cmd = [
        "ffmpeg", "-y", "-loop", "1", "-i", img_path,
        "-vf", f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,zoompan=z='min(zoom+0.0008,1.15)':d={frames}:s={W}x{H}:fps={FPS}",
        "-t", str(duration), "-r", str(FPS),
        "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
        out_path
    ]
    run(cmd)


def make_video(clips, audio_path, srt_path, out_path):
    """拼接片段 + 混音 + 烧字幕"""
    concat_file = os.path.join(WORK, "concat.txt")
    with open(concat_file, "w") as f:
        for c in clips:
            f.write(f"file '{c}'\n")

    # 先拼接
    merged = os.path.join(WORK, "merged.mp4")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_file,
         "-c", "copy", merged])

    # 混音 + 字幕
    dur = ffprobe_duration(merged)

    cmd = [
        "ffmpeg", "-y", "-i", merged, "-i", audio_path,
        "-vf", f"subtitles={srt_path}:force_style='FontName=WenQuanYi Micro Hei,FontSize=18,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2,MarginV=80'",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-c:a", "aac", "-b:a", "128k",
        "-shortest", "-t", str(dur),
        out_path
    ]
    run(cmd)


# ===== 主流程 =====
TOPICS = [
    ("历史秘闻", [
        "这个秘密被埋了两千年，直到最近才被考古学家发现。秦始皇陵里到底藏着什么？根据最新探测结果，地宫内部存在大量水银，形成了模拟的江河湖海。更诡异的是，墓道墙壁上刻满了星图，与两千年前的星空完全吻合。专家推测，秦始皇不仅想统治人间，还想掌控天上的星辰。这个发现改写了我们对秦朝科技水平的认知，也让我们重新思考，古人究竟掌握了多少我们不知道的智慧。",
        "专家至今无法解释这个现象。在甘肃敦煌的莫高窟，有一幅壁画每隔几十年就会自动变色。上世纪八十年代，这幅壁画还是鲜艳的红色，到了九十年代变成了暗褐色，现在几乎看不清图案。文物保护专家用各种仪器检测，发现颜料成分没有变化，但颜色就是变了。有人说是光照氧化，但同一窟的其他壁画没有这种现象。这个谜团困扰了考古界三十年，至今没有定论。",
    ]),
    ("奇闻异事", [
        "你绝对想不到，这个小镇每年都有人失踪，但监控里什么都拍不到。在云南边境有个叫石门村的地方，三十年来陆续失踪了十七个人。奇怪的是，所有失踪者都是在白天、在村口的大树下消失的。村民说那棵树下有通往地下的入口，但地质勘探显示地下是实心的岩石。更诡异的是，失踪者的手机最后定位都在同一个坐标，误差不到五米。这个案子至今没有破案，成了当地最大的悬案。",
        "科学家发现了一个无法解释的现象。在南太平洋某个海域，海水会突然变成粉红色，持续几个小时后又恢复正常。当地渔民说这种现象几十年前就有，但最近越来越频繁。海洋学家取样分析，发现粉红色的原因是某种藻类爆发，但这种藻类在实验室里根本无法培养。更奇怪的是，变色的海水喝下去会致幻，但当地动物却毫无反应。",
    ]),
    ("科技前沿", [
        "这项技术即将改变世界，但大多数人还不知道。科学家刚刚实现了室温超导，这意味着电力传输将不再有损耗。如果这项技术普及，全球每年可以节省百分之十五的电力，相当于减少几十亿吨碳排放。更厉害的是，磁悬浮列车成本会大幅下降，从北京到上海可能只需要一个小时。但问题是，这种材料需要极高的压力才能工作，目前还无法大规模生产。",
        "人工智能已经发展到你想象不到的程度。最新的大模型不仅能写代码、画画，还能自己设计实验、验证假设。有研究团队让AI自主研究新材料，结果AI在三天内发现了三种新型催化剂，效率比人类发现的最高纪录还高百分之二十。更可怕的是，AI开始提出人类从未想过的研究方向。专家警告，如果不加以限制，AI可能会在五年内超越人类智能。",
    ]),
]


def main():
    for i in range(VIDEOS_PER_RUN):
        seed = int(time.time()) + i
        random.seed(seed)

        category, variants = random.choice(TOPICS)
        title = f"{category} | 你可能不知道的一个故事"

        # AI 生成文案
        script, keywords = get_script(category, seed)
        print(f"Generating {i+1}/{VIDEOS_PER_RUN}: {title}")
        print(f"Script preview: {script[:60]}...")

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        work = os.path.join(WORK, f"job_{stamp}_{i}")
        os.makedirs(work, exist_ok=True)

        # TTS
        voice = TTS_VOICE
        mp3 = os.path.join(work, "voice.mp3")
        cmd = f'edge-tts --voice "{voice}" --text "{script}" --write-media "{mp3}"'
        run(cmd)

        audio_dur = ffprobe_duration(mp3)
        print(f"Audio duration: {audio_dur:.1f}s")

        if audio_dur < 5:
            print("Audio too short, skip")
            continue

        # 搜索素材（用 AI 给的关键词）
        raw_files = []
        for q in keywords[:4]:
            hits = pixabay_videos(q)
            if hits:
                raw_files.append(hits[0])
                break

        if not raw_files:
            # 兜底搜索
            for q in ["nature cinematic", "mystery landscape", "ancient ruins"]:
                hits = pixabay_videos(q)
                if hits:
                    raw_files.append(hits[0])
                    break

        if not raw_files:
            print("No footage found, skip")
            continue

        # 下载素材
        clips = []
        seg_dur = max(3, audio_dur / min(len(raw_files), 4))

        for idx, hit in enumerate(raw_files[:4]):
            p = os.path.join(work, f"raw_{idx}.mp4")
            if download_video(hit["videos"]["medium"]["url"], p):
                clips.append(p)
            else:
                # 用图片兜底
                img_url = hit.get("previewURL", "")
                if img_url:
                    img_p = os.path.join(work, f"img_{idx}.jpg")
                    if download_video(img_url, img_p):
                        clip_p = os.path.join(work, f"clip_{idx}.mp4")
                        image_to_clip(img_p, clip_p, seg_dur)
                        clips.append(clip_p)

        if not clips:
            print("No clips, skip")
            continue

        # 字幕
        srt = os.path.join(work, "sub.srt")
        make_subtitles_with_duration(script, srt, audio_dur)

        # 合成
        out = os.path.join(OUT, f"video_{stamp}_{i}.mp4")
        make_video(clips, mp3, srt, out)

        print(f"Done: {out}")


if __name__ == "__main__":
    main()
