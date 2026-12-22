#!/usr/bin/env python3
"""V10.0 zero-budget-first dynamic comic episode builder.
Uses the repository's existing Cloudflare Workers AI image credentials and Edge TTS.
No paid video-generation API is called; motion is created with FFmpeg camera moves.
"""
import os, json, base64, subprocess, urllib.request, urllib.error, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output" / "anime_v10"
WORK = ROOT / "work" / "anime_v10"
OUT.mkdir(parents=True, exist_ok=True)
WORK.mkdir(parents=True, exist_ok=True)
ACCOUNT = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
TOKEN = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
MODEL = (os.getenv("CF_IMAGE_MODEL") or "@cf/black-forest-labs/flux-1-schnell").strip()
IMAGE_URL = f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT}/ai/run/{MODEL}" if ACCOUNT else ""
W, H, FPS = 1080, 1920, 25

# Fixed visual bible: repeat the same character identity in every image prompt.
STYLE = (
    "premium Chinese donghua manhua key art, cinematic 2D anime illustration, "
    "high-detail inked linework, dramatic volumetric lighting, rich cel shading, "
    "vertical 9:16 composition, consistent art direction, no text, no watermark. "
)
HERO = (
    "MAIN CHARACTER LIN CHEN: a 22-year-old Chinese male cultivator, youthful "
    "sharp oval face, straight black eyebrows, calm dark eyes, long black hair "
    "tied half-up with a simple dark jade hair clasp, a subtle mark below "
    "the left eye, wearing the same plain midnight-blue robe with silver cloud "
    "trim. Keep his face, hairstyle, robe and age identical in every scene. "
)
VILLAIN = (
    "VILLAIN: a 40-year-old Chinese male, narrow cold eyes, thin moustache, "
    "dark maroon brocade robe and black jade ring. Keep his appearance consistent."
)

SCENES = [
    {"who":"旁白","voice":"zh-CN-XiaoxiaoNeural",
     "line":"暴雨之夜，青云城外，一名本该死去的少年突然睁开了眼。他叫林辰。三年前，他曾是青云宗最耀眼的天才，如今却成了人人唾弃的废人。",
     "visual":STYLE+HERO+"Wide establishing shot of an ancient Chinese mountain city at night in gentle rain, the adult hero seated on broad stone steps outside an old shrine, lanterns glowing through mist, distant mountain clouds, cinematic wide shot."},
    {"who":"林辰","voice":"zh-CN-YunxiNeural",
     "line":"这里是……青云城？我不是已经死在诛仙台了吗？等等，这只手……竟然没有断！难道，我真的回到了十六岁那年？",
     "visual":STYLE+HERO+"Close-up of the same adult hero opening his eyes on rain-soaked stone steps, looking thoughtfully at his open palm, raindrops catching lantern light, expressive eyes, dramatic close-up."},
    {"who":"旁白","voice":"zh-CN-XiaoxiaoNeural",
     "line":"前世，他被最信任的师兄夺走灵骨，又被未婚妻亲手推下诛仙台。临死前，他才知道，自己守护多年的宗门，早已把他当成一件可以随时丢弃的工具。",
     "visual":STYLE+HERO+"Dreamlike memory scene, the same adult hero in midnight-blue robe standing on a high stone terrace above soft clouds, distant robed figures in the background, moonlit sky, reflective and solemn atmosphere."},
    {"who":"林辰","voice":"zh-CN-YunxiNeural",
     "line":"既然老天让我重活一次，这一世，我不会再相信任何人。欠我的灵骨，我会亲手拿回来。那些背叛过我的人，一个也别想逃。",
     "visual":STYLE+HERO+"Medium close-up of the same adult hero standing in gentle rain, one hand relaxed at his side as soft blue spiritual light glows around his fingers, focused expression, low-angle cinematic shot."},
    {"who":"反派","voice":"zh-CN-YunyangNeural",
     "line":"哟，这不是林辰吗？一个连灵气都聚不起来的废物，也敢占着宗门的修炼资源？把令牌交出来，今天我还能让你少受点苦。",
     "visual":STYLE+HERO+VILLAIN+"The same adult hero meets the same adult rival at the entrance of an ancient shrine, the rival speaking with a confident expression, two distant students softly blurred in the background, rain and warm lantern light, cinematic over-the-shoulder composition."},
    {"who":"林辰","voice":"zh-CN-YunxiNeural",
     "line":"你刚才说谁是废物？三年前你跪在我面前求丹药的时候，可不是这副嘴脸。今天，我就让你记起什么叫规矩。",
     "visual":STYLE+HERO+VILLAIN+"The same adult hero calmly raises his eyes while the rival looks surprised, gentle blue magical light flowing around the hero's sleeve, elegant fantasy atmosphere, cinematic two-character composition."},
    {"who":"旁白","voice":"zh-CN-XiaoxiaoNeural",
     "line":"就在这时，林辰丹田深处，一枚沉寂三年的古老玉印忽然亮起。无数陌生的功法文字涌入脑海，一股远超他认知的力量，正在缓缓苏醒。",
     "visual":STYLE+HERO+"The same hero in a dark shrine interior, a mysterious ancient jade seal floating before his chest, luminous golden-blue runes spiraling around him, magical particles and strong backlight, dynamic composition."},
    {"who":"林辰","voice":"zh-CN-YunxiNeural",
     "line":"九转天衍诀……原来如此！这一世，我不仅要拿回属于我的一切，还要走出一条前人从未走过的仙路。至于你们，就从今晚开始偿还吧！",
     "visual":STYLE+HERO+"The adult hero stands calmly on shrine steps as a graceful column of blue-gold spiritual light rises around him, ancient mountain peaks behind him, hopeful determined expression, epic vertical final shot."}
]

def run(cmd):
    print("[V10.0] RUN", " ".join(map(str, cmd)), flush=True)
    subprocess.run(cmd, check=True)

def probe(path):
    value = subprocess.check_output(
        ["ffprobe","-v","error","-show_entries","format=duration",
         "-of","default=nw=1:nk=1",str(path)], text=True
    ).strip()
    return float(value)

def generate_image(prompt, target):
    if not ACCOUNT or not TOKEN:
        raise RuntimeError("Missing CLOUDFLARE_ACCOUNT_ID or CLOUDFLARE_API_TOKEN GitHub Secrets.")
    payload = json.dumps({"prompt": prompt}).encode("utf-8")
    req = urllib.request.Request(
        IMAGE_URL, data=payload,
        headers={"Authorization":"Bearer "+TOKEN,
                 "Content-Type":"application/json",
                 "Accept":"image/png, image/jpeg, application/json"},
        method="POST"
    )
    last = None
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=180) as response:
                raw = response.read()
                ctype = response.headers.get("Content-Type","").lower()
            if "json" in ctype or raw[:1] == b"{":
                obj = json.loads(raw.decode("utf-8"))
                encoded = (obj.get("result") or {}).get("image") or obj.get("image")
                if not encoded:
                    raise RuntimeError("Cloudflare response has no result.image")
                raw = base64.b64decode(encoded.split(",",1)[-1])
            if len(raw) < 8000:
                raise RuntimeError(f"Image response too small: {len(raw)} bytes")
            target.write_bytes(raw)
            from PIL import Image
            with Image.open(target) as im:
                im.verify()
            print(f"[V10.0] image ready: {target.name} ({len(raw)} bytes)", flush=True)
            return
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")[:1200]
            last = RuntimeError(f"Cloudflare HTTP {exc.code}: {body}")
            print(f"[V10.0] image attempt {attempt+1} failed: {last}", flush=True)
        except Exception as exc:
            last = exc
            print(f"[V10.0] image attempt {attempt+1} failed: {type(exc).__name__}: {exc}", flush=True)
            if attempt == 0:
                time.sleep(4)
    raise RuntimeError(f"Image generation failed for {target.name}: {last}")

def make_srt(entries, path):
    def stamp(sec):
        ms = int(round(sec * 1000))
        h, ms = divmod(ms, 3600000)
        m, ms = divmod(ms, 60000)
        s, ms = divmod(ms, 1000)
        return f"{h:02}:{m:02}:{s:02},{ms:03}"
    with path.open("w", encoding="utf-8") as f:
        for i, (start, end, text) in enumerate(entries, 1):
            f.write(f"{i}\n{stamp(start)} --> {stamp(end)}\n{text}\n\n")

def main():
    if not shutil_which("ffmpeg") or not shutil_which("ffprobe"):
        raise RuntimeError("FFmpeg/ffprobe not installed.")
    manifest = []
    concat = WORK / "clips.txt"
    concat.write_text("", encoding="utf-8")  # never reuse stale concat entries
    camera_modes = ["push_in", "pan_left", "pull_out", "pan_right", "push_in", "tilt_up", "pull_out", "push_in"]
    subtitle_entries = []
    cursor = 0.0
    for idx, scene in enumerate(SCENES, 1):
        image = WORK / f"scene_{idx:02d}.png"
        audio = WORK / f"voice_{idx:02d}.mp3"
        clip = WORK / f"clip_{idx:02d}.mp4"
        if not image.exists():
            generate_image(scene["visual"], image)
        run(["edge-tts","--voice",scene["voice"],"--text",scene["line"],"--write-media",str(audio)])
        duration = probe(audio) + 0.35
        frames = max(1, int(duration * FPS))
        # V10: varied cinematic camera choreography plus short fades to avoid a repetitive slideshow feel.
        mode = camera_modes[idx-1]
        if mode == "push_in":
            zoom = "min(zoom+0.00085,1.16)"
            xexpr, yexpr = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
        elif mode == "pull_out":
            zoom = "if(eq(on,0),1.14,max(zoom-0.00055,1.0))"
            xexpr, yexpr = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
        elif mode == "pan_left":
            zoom = "1.10"
            xexpr, yexpr = "max(0,(iw-iw/zoom)*(1-on/"+str(frames)+"))", "ih/2-(ih/zoom/2)"
        elif mode == "pan_right":
            zoom = "1.10"
            xexpr, yexpr = "(iw-iw/zoom)*(on/"+str(frames)+")", "ih/2-(ih/zoom/2)"
        else:
            zoom = "1.10"
            xexpr, yexpr = "iw/2-(iw/zoom/2)", "(ih-ih/zoom)*(1-on/"+str(frames)+")"
        fade = min(0.35, duration/8)
        vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
              f"zoompan=z='{zoom}':d={frames}:x='{xexpr}':y='{yexpr}':s={W}x{H}:fps={FPS},"
              f"fade=t=in:st=0:d={fade:.2f},fade=t=out:st={max(0,duration-fade):.2f}:d={fade:.2f},format=yuv420p")
        run(["ffmpeg","-y","-loop","1","-i",str(image),"-i",str(audio),
             "-vf",vf,"-t",f"{duration:.3f}","-r",str(FPS),
             "-c:v","libx264","-preset","veryfast","-crf","19",
             "-c:a","aac","-b:a","160k","-shortest",str(clip)])
        subtitle_entries.append((cursor, cursor + duration, scene["line"]))
        cursor += duration
        manifest.append({"scene":idx,"speaker":scene["who"],"voice":scene["voice"],
                         "duration_seconds":round(duration,2),"image":image.name})
        with concat.open("a", encoding="utf-8") as f:
            f.write(f"file '{clip.as_posix()}'\n")
    srt = WORK / "episode_01.srt"
    make_srt(subtitle_entries, srt)
    raw_video = WORK / "episode_01_raw.mp4"
    final_video = OUT / "凡尘仙骨_第01集_雨夜重生_V10.mp4"
    run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(concat),"-c","copy",str(raw_video)])
    subtitle_filter = f"subtitles={srt.as_posix()}:force_style='FontName=Noto Sans CJK SC,FontSize=20,PrimaryColour=&H00FFFFFF,OutlineColour=&H00101010,BorderStyle=1,Outline=2,Shadow=0,Alignment=2,MarginV=150'"
    run(["ffmpeg","-y","-i",str(raw_video),"-vf",subtitle_filter,
         "-c:v","libx264","-preset","veryfast","-crf","20",
         "-c:a","copy","-movflags","+faststart",str(final_video)])
    (OUT / "episode_01_manifest.json").write_text(
        json.dumps({"title":"凡尘仙骨","episode":1,"episode_title":"雨夜重生",
                    "format":"1080x1920","version":"V10.0","camera_modes":camera_modes,"duration_seconds":round(probe(final_video),2),
                    "scenes":manifest},ensure_ascii=False,indent=2),encoding="utf-8")
    # Export a clean cover frame and a ready-to-publish metadata pack.
    cover = OUT / "凡尘仙骨_第01集_封面.png"
    run(["ffmpeg","-y","-i",str(WORK / "scene_01.png"),"-vf",f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}","-frames:v","1",str(cover)])
    publish = {"title":"他死过一次，这一世要让整个宗门偿还","caption":"雨夜重生，灵骨被夺的林辰带着前世记忆归来。玉印觉醒，他的复仇之路才刚刚开始。","hashtags":["凡尘仙骨","AI漫剧","修仙","玄幻","国漫"],"cover_text":"雨夜重生｜这一世，谁也别想再夺走我的命"}
    (OUT / "抖音发布文案.json").write_text(json.dumps(publish,ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"[V10.0] SUCCESS: {final_video} duration={probe(final_video):.1f}s",flush=True)

def shutil_which(name):
    import shutil
    return shutil.which(name)

if __name__ == "__main__":
    main()
