import json, os, random, re, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
OUT.mkdir(exist_ok=True)
PIXABAY_KEY = os.getenv("PIXABAY_API_KEY", "").strip()
DOUBAO_KEY = os.getenv("DOUBAO_API_KEY", "").strip()
DOUBAO_MODEL = os.getenv("DOUBAO_MODEL", "doubao-seed-2-2-turbo-261215").strip()
TTS_VOICE = os.getenv("TTS_VOICE", "zh-CN-YunxiNeural")
VIDEOS_PER_RUN = max(1, int(os.getenv("VIDEOS_PER_RUN", "1")))
W, H, FPS = 1080, 1920, 25

TOPICS = [
    ("奇妙动物世界", "用一个真实、有趣的动物知识做短视频，避免编造。", ["owl wildlife", "cat eyes night", "fox forest", "wildlife close up"]),
    ("未解科学现象", "解释一个有科学依据、仍有研究空间的自然或科学现象，不要把猜测说成事实。", ["scientist laboratory", "space telescope", "ocean underwater", "scientific experiment"]),
    ("历史冷知识", "讲一个有可靠史料依据的历史细节，不要虚构人物、事件和数据。", ["ancient ruins", "historical architecture", "museum artifacts", "old city aerial"]),
    ("自然地理", "讲一个真实的自然地理现象，解释原因。", ["dramatic mountains", "ocean waves", "volcano landscape", "aerial forest"]),
]
FALLBACKS = {
    "奇妙动物世界": ("为什么有些动物在微弱光线下行动自如？这和它们长期适应夜间环境有关。部分夜行动物的眼睛拥有更适合收集微弱光线的结构，视网膜中的感光细胞也有不同特点。有些动物眼内还有反光层，能让光线再次经过感光区域，提高弱光利用效率。不过，这不代表它们能在完全漆黑的环境中看见东西。不同动物还会结合听觉、嗅觉和触觉来判断周围环境。夜行能力不是超能力，而是自然选择形成的一套生存策略。", ["owl wildlife", "cat eyes close up", "fox at night", "wildlife forest"]),
    "未解科学现象": ("为什么深海看起来像一个完全不同的世界？阳光进入海水后会逐渐被吸收，不同波长的光消失速度也不同，因此海洋越深，环境通常越暗，颜色也会发生变化。许多深海生物演化出了适应黑暗、高压和食物稀少环境的身体特征。有些生物还能产生生物荧光，用于交流、伪装或捕食。但深海并不是一个静止的世界，那里仍然存在复杂的生态关系。科学家借助深潜器和遥控设备，才逐步揭开它的面貌。", ["deep sea underwater", "bioluminescent ocean", "submarine ocean", "deep sea creatures"]),
    "历史冷知识": ("古代城市为什么常常依河而建？河流能提供饮用水，也方便灌溉农田和运输货物。对早期城市来说，稳定的水源意味着更容易养活人口，河道还可能成为天然交通路线。不过，靠近河流也有洪水和疾病传播等风险，因此城市发展往往需要堤坝、渠道和水利管理。观察古代城市遗址的分布，可以发现水资源、地形和贸易路线经常共同影响城市的兴起。", ["ancient city river", "historical ruins", "old architecture", "river aerial"]),
    "自然地理": ("为什么从高空看，河流常常会弯弯曲曲？水流会受到地形、流速和河岸材料影响。在弯道处，水流对外侧河岸的冲刷通常更强，内侧则更容易沉积泥沙。经过很长时间，弯道可能逐渐变得明显，形成蜿蜒河道。河流并不是随意改变方向，而是在持续调整水流和泥沙之间的关系。卫星影像让我们能清楚看到这种地貌过程留下的痕迹。", ["winding river aerial", "river landscape drone", "river bend", "mountain river"]),
}

def log(s): print(s, flush=True)
def run(cmd):
    log("RUN: " + " ".join(map(str, cmd)))
    p = subprocess.run([str(x) for x in cmd], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if p.returncode:
        raise RuntimeError(p.stdout[-5000:])
    return p.stdout

def duration(path):
    try:
        return float(run(["ffprobe","-v","error","-show_entries","format=duration","-of","default=nw=1:nk=1",path]).strip())
    except Exception: return 0.0

def response_text(d):
    if d.get("output_text"): return d["output_text"]
    parts=[]
    for item in d.get("output",[]):
        for c in item.get("content",[]) if isinstance(item,dict) else []:
            if isinstance(c,dict) and c.get("text"): parts.append(c["text"])
    if parts: return "\n".join(parts)
    try: return d["choices"][0]["message"]["content"]
    except Exception: raise ValueError("No text in model response")

def make_script(topic, instruction, default_keywords):
    fallback, fallback_kw = FALLBACKS[topic]
    if not DOUBAO_KEY:
        log("No DOUBAO_API_KEY; using safe built-in script.")
        return fallback, fallback_kw
    prompt = (
        "你是中文纪录片短视频编导。写一段约180-240字的中文口播稿，开头3秒有悬念，"
        "语言自然、事实准确，不编造数据或研究。按叙事顺序给出4个适合真实纪录片实拍素材的英文搜索词。"
        '只返回JSON：{"script":"口播稿","visual_queries":["query1","query2","query3","query4"]}'
    )
    payload={"model":DOUBAO_MODEL,"input":[
        {"role":"system","content":[{"type":"input_text","text":prompt}]},
        {"role":"user","content":[{"type":"input_text","text":f"主题：{topic}。要求：{instruction}"}]}
    ],"max_output_tokens":1000}
    req=urllib.request.Request("https://ark.cn-beijing.volces.com/api/v3/responses",
        data=json.dumps(payload,ensure_ascii=False).encode(),
        headers={"Authorization":f"Bearer {DOUBAO_KEY}","Content-Type":"application/json"},method="POST")
    try:
        with urllib.request.urlopen(req,timeout=90) as r: data=json.loads(r.read().decode())
        raw=re.sub(r"^```(?:json)?\s*|\s*```$","",response_text(data).strip(),flags=re.I)
        obj=json.loads(raw[raw.find("{"):raw.rfind("}")+1])
        text=obj.get("script","").strip()
        queries=obj.get("visual_queries",[])
        queries=[str(x).strip() for x in queries if str(x).strip()] if isinstance(queries,list) else []
        if len(text)<60: raise ValueError("Script too short")
        return text, (queries[:6] or default_keywords)
    except urllib.error.HTTPError as e:
        log(f"Doubao HTTP {e.code}: {e.read().decode(errors='replace')[:800]}")
    except Exception as e: log(f"Doubao failed, fallback used: {e}")
    return fallback, fallback_kw

def pixabay(query, is_video=True, count=8):
    if not PIXABAY_KEY: return []
    endpoint="https://pixabay.com/api/videos/" if is_video else "https://pixabay.com/api/"
    params={"key":PIXABAY_KEY,"q":query,"per_page":str(count),"safesearch":"true"}
    req=urllib.request.Request(endpoint+"?"+urllib.parse.urlencode(params),headers={"User-Agent":"Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req,timeout=35) as r: return json.loads(r.read().decode()).get("hits",[])
    except urllib.error.HTTPError as e:
        log(f"Pixabay HTTP {e.code}: {e.read().decode(errors='replace')[:350]}")
    except Exception as e: log(f"Pixabay search error: {e}")
    return []

def fetch(url,path):
    try:
        req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"})
        with urllib.request.urlopen(req,timeout=90) as r, open(path,"wb") as f: f.write(r.read())
        return Path(path).stat().st_size>5000
    except Exception as e:
        log(f"Asset download failed: {e}"); return False

def video_url(hit):
    v=hit.get("videos",{})
    for q in ("medium","small","large","tiny"):
        if v.get(q,{}).get("url"): return v[q]["url"]
    return None

def make_scene_clips(queries, job, target_seconds):
    clips=[]
    # Seek several distinct stock-footage scenes, not one repeated background.
    for q in queries:
        if len(clips)>=5: break
        hits=pixabay(q,True,8)
        random.shuffle(hits)
        for hit in hits:
            url=video_url(hit)
            if not url: continue
            raw=job/f"raw_{len(clips)}.mp4"
            if not fetch(url,raw): continue
            d=duration(str(raw))
            if d<3: continue
            clips.append(raw); log(f"Downloaded scene {len(clips)} for query: {q}")
            break
    if not clips:
        # Still-photo fallback: each distinct search can become its own subtle-motion scene.
        for q in queries[:4]:
            hits=pixabay(q,False,5); random.shuffle(hits)
            for hit in hits:
                url=hit.get("largeImageURL") or hit.get("webformatURL")
                img=job/f"still_{len(clips)}.jpg"
                if url and fetch(url,img):
                    clips.append(img); break
    return clips

def create_still_clip(img, out, seconds):
    frames=max(1,int(seconds*FPS))
    run(["ffmpeg","-y","-loop","1","-i",str(img),"-vf",
         f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},zoompan=z='min(zoom+0.0006,1.10)':d={frames}:s={W}x{H}:fps={FPS}",
         "-t",f"{seconds:.3f}","-an","-c:v","libx264","-preset","veryfast","-pix_fmt","yuv420p",str(out)])

def make_fallback_scene(path, title):
    from PIL import Image, ImageDraw, ImageFont
    im=Image.new("RGB",(W,H)); p=im.load()
    for y in range(H):
        t=y/(H-1); col=(int(8+15*t),int(20+25*t),int(38+55*t))
        for x in range(W): p[x,y]=col
    d=ImageDraw.Draw(im)
    try: f=ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",58)
    except: f=ImageFont.load_default()
    d.rounded_rectangle((65,690,W-65,1220),radius=38,fill=(10,18,30))
    d.text((110,850),title,font=f,fill="white")
    d.text((110,970),"真实知识 · 影像纪录",font=f,fill=(190,215,235))
    im.save(path)

def build_montage(assets, job, total):
    if not assets:
        still=job/"fallback.jpg"; make_fallback_scene(still,"知识探索")
        assets=[still]

    # 第三代：约4.2秒切换一个镜头；素材不足时循环不同片段，避免一个镜头撑满全片。
    segment = 4.2
    scene_count = max(1, int(total / segment) + 1)
    normalized=[]
    for i in range(scene_count):
        a = assets[i % len(assets)]
        out=job/f"scene_{i}.mp4"
        if a.suffix.lower() in (".jpg",".jpeg",".png"):
            create_still_clip(a,out,segment)
        else:
            d=duration(str(a))
            # 同一素材再次使用时改变截取位置，尽量减少重复感。
            max_start=max(0.0,d-segment)
            start=min(max_start, (i // max(1,len(assets))) * 1.7 + (i % 3) * 0.35)
            run(["ffmpeg","-y","-ss",f"{start:.2f}","-i",str(a),"-t",f"{segment:.2f}",
                 "-vf",f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},eq=contrast=1.08:saturation=1.12",
                 "-an","-c:v","libx264","-preset","veryfast","-crf","22","-pix_fmt","yuv420p",str(out)])
        normalized.append(out)
    listing=job/"clips.txt"
    listing.write_text("".join(f"file '{p.as_posix()}'\n" for p in normalized),encoding="utf-8")
    joined=job/"montage.mp4"
    run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(listing),"-t",f"{total:.3f}",
         "-c:v","libx264","-preset","veryfast","-crf","22","-pix_fmt","yuv420p",str(joined)])
    return joined

def make_hook_srt(text, path):
    # 从口播第一句话提取开场钩子，前2.6秒显示，避免遮挡主体太久。
    first = re.split(r"(?<=[。！？；])", text.strip())[0].strip()
    hook = first[:22] if first else "你知道这是为什么吗？"
    hook = hook.replace("&", "和").replace("<", "《").replace(">", "》")
    with open(path, "w", encoding="utf-8") as f:
        f.write("1\n00:00:00,250 --> 00:00:02,850\n" + hook + "\n\n")

def subtitles(text,path,total):
    # Shorter subtitle chunks improve mobile readability.
    chunks=[]
    for sentence in re.split(r"(?<=[。！？；])",text):
        sentence=sentence.strip()
        while len(sentence)>18:
            chunks.append(sentence[:18]); sentence=sentence[18:]
        if sentence: chunks.append(sentence)
    if not chunks: chunks=[text]
    weights=[max(1,len(x)) for x in chunks]; denom=sum(weights); cursor=0.0
    def ts(t):
        ms=int(t*1000); h,ms=divmod(ms,3600000); m,ms=divmod(ms,60000); s,ms=divmod(ms,1000)
        return f"{h:02}:{m:02}:{s:02},{ms:03}"
    with open(path,"w",encoding="utf-8") as f:
        for i,(chunk,w) in enumerate(zip(chunks,weights),1):
            start=cursor; cursor+=total*w/denom
            f.write(f"{i}\n{ts(start)} --> {ts(min(total,cursor))}\n{chunk}\n\n")

def mux(video,audio,srt,hook_srt,out,total,job):
    sub=str(srt).replace("\\","\\\\").replace(":","\\:")
    hook=str(hook_srt).replace("\\","\\\\").replace(":","\\:")
    vf=(f"subtitles='{hook}':force_style='FontName=Noto Sans CJK SC,FontSize=32,"
        "Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H00101010,Outline=3,Shadow=1,"
        "MarginV=520,Alignment=8',"
        f"subtitles='{sub}':force_style='FontName=Noto Sans CJK SC,FontSize=25,"
        "PrimaryColour=&H00FFFFFF,OutlineColour=&H00101010,Outline=2,Shadow=1,"
        "MarginV=230,Alignment=2'")
    music_url=os.getenv("MUSIC_URL","").strip()
    music_args=[]
    if music_url:
        music=job/"background_music.mp3"
        if fetch(music_url,music):
            music_args=["-stream_loop","-1","-i",str(music)]
    if music_args:
        run(["ffmpeg","-y","-i",str(video),"-i",str(audio),*music_args,
             "-t",f"{total:.3f}","-vf",vf,
             "-filter_complex","[1:a]volume=1.0[voice];[2:a]volume=0.10,afade=t=in:st=0:d=1.5,afade=t=out:st="+f"{max(0,total-2):.2f}"+":d=2[music];[voice][music]amix=inputs=2:duration=first:dropout_transition=2[aout]",
             "-map","0:v","-map","[aout]","-c:v","libx264","-preset","veryfast","-crf","22",
             "-c:a","aac","-b:a","160k","-shortest","-pix_fmt","yuv420p",str(out)])
    else:
        run(["ffmpeg","-y","-i",str(video),"-i",str(audio),"-t",f"{total:.3f}",
             "-vf",vf,"-c:v","libx264","-preset","veryfast","-crf","22",
             "-c:a","aac","-b:a","128k","-shortest","-pix_fmt","yuv420p",str(out)])

def main():
    for n in range(VIDEOS_PER_RUN):
        topic,instruction,default_queries=random.choice(TOPICS)
        script,queries=make_script(topic,instruction,default_queries)
        stamp=datetime.now().strftime("%Y%m%d_%H%M%S")
        job=ROOT/f"job_{stamp}_{n}"; job.mkdir(exist_ok=True)
        audio=job/"voice.mp3"
        run([sys.executable,"-m","edge_tts","--voice",TTS_VOICE,"--text",script,"--write-media",str(audio)])
        total=duration(str(audio))
        if total<5: raise RuntimeError("Narration audio generation failed or too short.")
        assets=make_scene_clips(queries,job,total)
        montage=build_montage(assets,job,total)
        srt=job/"captions.srt"; subtitles(script,srt,total)
        hook=job/"hook.srt"; make_hook_srt(script,hook)
        out=OUT/f"cinematic_v3_{stamp}_{n}.mp4"
        mux(montage,audio,srt,hook,out,total,job)
        log(f"SUCCESS: {out} ({duration(str(out)):.1f}s)")

if __name__=="__main__": main()
