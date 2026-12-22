#!/usr/bin/env python3
# Douyin AI Auto Video V7.3 — adaptive multi-source visual retrieval
# Python 3.11 + FFmpeg. Secrets are read from environment variables.
import os, re, json, time, random, hashlib, base64, subprocess, urllib.parse, urllib.request, urllib.error
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
WORK = ROOT / "work"
OUT.mkdir(exist_ok=True); WORK.mkdir(exist_ok=True)
W, H, FPS = 1080, 1920, 25
PIXABAY_KEY = os.getenv("PIXABAY_API_KEY", "").strip()
PEXELS_KEY = os.getenv("PEXELS_API_KEY", "").strip()
DOUBAO_KEY = os.getenv("DOUBAO_API_KEY", "").strip()
DOUBAO_MODEL = (os.getenv("DOUBAO_MODEL") or "doubao-seed-2-2-turbo-261215").strip()
DOUBAO_URL = (os.getenv("DOUBAO_BASE_URL") or "https://ark.cn-beijing.volces.com/api/v3/chat/completions").strip()
CF_ACCOUNT_ID = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
CF_API_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
CF_IMAGE_MODEL = (os.getenv("CF_IMAGE_MODEL") or "@cf/black-forest-labs/flux-1-schnell").strip()
CF_IMAGE_URL = f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/{CF_IMAGE_MODEL}" if CF_ACCOUNT_ID else ""
VOICE = os.getenv("TTS_VOICE", "zh-CN-YunxiNeural")
VIDEO_SECONDS = int(os.getenv("VIDEO_SECONDS", "45"))
SCENE_COUNT = int(os.getenv("SCENE_COUNT", "7"))
SAMPLE_MODE = os.getenv("SAMPLE_MODE", "").strip().lower()
UA = "DouyinAIAuto/6.0 (educational video generator)"

# Curated subject dictionaries prevent vague/unsafe fallback searches.
TOPICS = [
 {"topic":"深海发光生物","terms":["deep sea jellyfish","bioluminescent jellyfish","anglerfish underwater","deep sea octopus","deep sea shrimp","underwater hydrothermal vent"],"must":[["jellyfish"],["jellyfish"],["anglerfish"],["octopus"],["shrimp"],["hydrothermal","vent"]]},
 {"topic":"宇宙深空探索","terms":["spiral galaxy telescope","nebula space","Saturn planet","Mars rover surface","astronaut spacewalk","solar eclipse"],"must":[["galaxy"],["nebula"],["saturn"],["mars","rover"],["astronaut"],["eclipse"]]},
 {"topic":"远古文明遗迹","terms":["ancient Egyptian temple","pyramids Giza","ancient Roman ruins","Mayan temple","Petra ancient city","archaeological excavation"],"must":[["egypt","pyramid"],["pyramid"],["roman"],["mayan"],["petra"],["archaeolog","excavat"]]},
 {"topic":"野生动物奇观","terms":["snow leopard wild","elephant herd savanna","humpback whale underwater","penguin colony","tiger in forest","sea turtle underwater"],"must":[["leopard"],["elephant"],["whale"],["penguin"],["tiger"],["turtle"]]}
]
NEGATIVE = {"market","wet-market","seafood","sushi","restaurant","food","menu","oil platform","drilling rig","industrial plant","christmas","cartoon","illustration","clipart","logo","poster","toy","aquarium tunnel","3d model","3d render","cgi","computer generated","simulation","diagram","educational model","low poly","game asset","architectural visualization"}
FALLBACKS = {
 "深海发光生物":"在漆黑的深海里，有些生命不需要阳光，也能点亮自己的身体。它们发出的光并不是装饰，而是一种生存语言：有的用来吸引猎物，有的用来迷惑天敌，还有的借此寻找同伴。科学家发现，深海发光现象远比想象中普遍。越往深处，阳光越稀薄，黑暗却并不意味着寂静。那些微弱的蓝绿色光点，正在组成一套我们仍未完全读懂的密码。下一次看到深海照片时，不妨想一想：黑暗之中，究竟还有多少生命正在发光？",
 "宇宙深空探索":"抬头看到的星空，其实是一部穿越时间的纪录片。遥远星系发出的光，可能已经走了数百万年才抵达地球。望远镜越强大，我们看到的宇宙就越古老。星云是恒星诞生的摇篮，恒星燃烧数十亿年，最终又把元素散播到太空。构成我们身体的许多元素，也来自遥远恒星的演化。换句话说，我们并不是宇宙的旁观者，而是宇宙历史的一部分。下一次仰望夜空，你看到的也许不只是星星，而是自己的起源。",
 "远古文明遗迹":"一座古老遗迹，往往藏着比传说更复杂的答案。石墙、道路、神庙和墓葬，不只是建筑遗存，也是古人如何组织社会、利用资源和理解世界的证据。考古学家不会只凭一件器物就下结论，而是把地层、材料、文字和环境线索放在一起分析。新的测绘技术还能帮助研究者发现被植被覆盖的遗迹轮廓。但遗迹不会自动讲述完整故事，真正重要的是持续验证每一条线索。那些沉默的石头，仍在等待我们提出更好的问题。",
 "野生动物奇观":"野外动物的生存，远比我们想象的精妙。它们需要在有限的食物、水源和栖息地之间做出选择，也必须适应季节、气候和天敌的变化。迁徙、伪装、群体协作和特殊感官，都是漫长演化留下的答案。科学家通过长期观察和追踪，逐渐理解动物行为背后的原因。但生态系统并不是孤立的物种名单，一种动物的减少，可能影响整条食物链。保护野生动物，最终也是保护人类赖以生存的自然环境。"}
def log(msg): print(f"[V7.3] {msg}", flush=True)
def run(cmd):
    log("RUN " + " ".join(map(str,cmd)))
    subprocess.run(list(map(str,cmd)), check=True)
def probe(path):
    try:
        x=subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","default=nw=1:nk=1",str(path)],text=True).strip()
        return float(x)
    except Exception: return 0.0
def http_json(url, headers=None, timeout=25):
    req=urllib.request.Request(url,headers=headers or {"User-Agent":UA})
    with urllib.request.urlopen(req,timeout=timeout) as r: return json.loads(r.read().decode("utf-8"))
def post_json(url,payload,headers,timeout=85):
    req=urllib.request.Request(url,data=json.dumps(payload).encode(),headers=headers,method="POST")
    with urllib.request.urlopen(req,timeout=timeout) as r: return json.loads(r.read().decode())
def clean_script(s):
    s=str(s or "").replace("**","").replace("`","").strip()
    # Strip model-added production notes and headings; retain spoken narration.
    s=re.sub(r"^(?:创作步骤|制作思路|分镜说明|旁白|口播稿)[:：][^。！？]*[。！？]","",s)
    s=re.sub(r"^#+[^\n]*\n?","",s)
    s=re.sub(r"\s+","",s)
    # Target a short-form narration and cut at a sentence boundary.
    if len(s)>260:
        kept=""
        for part in re.split(r"(?<=[。！？])",s):
            if part and len(kept)+len(part)<=255: kept+=part
            elif kept: break
        s=kept if len(kept)>=100 else s[:255]
    return s
def make_story(topic, brief=None):
    fallback=FALLBACKS[topic]
    sample_mode = SAMPLE_MODE == "deep_sea_5" and topic == "深海发光生物"
    if sample_mode:
        fallback = ("在深海，黑暗并不代表没有光。鮟鱇鱼用头顶的发光诱饵吸引猎物；灯笼鱼利用身体上的发光器，在深海中隐藏轮廓。"
                    "有些水母会发出柔和的蓝光，像漂浮的灯。巨型管水母由许多个体组成，能形成很长的透明群体。"
                    "萤火鱿在海中闪烁，可能用于迷惑天敌。这些光各有用途，并不是深海生物共同的魔法。"
                    "如果只能选一种，你最想近距离观察哪一种？")
    if not DOUBAO_KEY:
        log("DOUBAO_API_KEY missing; use curated fallback narration")
        return fallback
    # Plain text avoids JSON truncation and quoting failures in narration.
    brief = brief or {}
    brief_context = (
        "本期栏目："+str(brief.get("series", ""))+"；"
        "切入角度："+str(brief.get("angle", ""))+"；"
        "开场钩子参考："+str(brief.get("hook", ""))+"；"
        "结尾互动方向："+str(brief.get("cta", ""))+"。"
    )
    if sample_mode:
        prompt=("你是严谨的中文海洋纪录片编剧。只输出约210至245个汉字的中文口播稿，不要标题、JSON或解释。"
                "主题是深海生物如何发光。必须按顺序准确介绍五种对象：鮟鱇鱼（发光诱饵）、灯笼鱼（身体发光器）、"
                "发光水母（柔和生物荧光）、巨型管水母（由多个个体组成的群体）、萤火鱿（海中闪光行为）。"
                "每种只讲可靠且不过度绝对化的事实，不编造具体深度、数量或科学家发现。开头3秒有强悬念，"
                "每种生物之间有自然过渡，结尾提出一个具体互动问题。简体中文。")
    else:
        prompt=("你是中文短视频科普纪录片编剧。只输出一段约160至200个汉字的中文口播旁白。"
                "不要JSON、标题、Markdown、创作步骤或解释。前两句必须迅速建立好奇心，中间讲清楚一个具体知识点，结尾留下记忆点。"
                "围绕真实存在、可拍摄的具体主体展开，内容准确，不编造研究结论、年份、数字或奇闻。"
                "不要照抄参考钩子，必须写成自然、原创的口播。栏目策划："+brief_context+"主题："+topic)
    payload={"model":DOUBAO_MODEL,"messages":[
        {"role":"system","content":"你擅长严谨、易懂、有画面感的中文纪录片旁白。"},
        {"role":"user","content":prompt}],
        "temperature":0.65,"max_tokens":5000}
    for attempt in range(2):
        started=time.time()
        try:
            log(f"Doubao request {attempt+1}/2 model={DOUBAO_MODEL} max_tokens=5000")
            data=post_json(DOUBAO_URL,payload,{"Content-Type":"application/json","Authorization":"Bearer "+DOUBAO_KEY},timeout=85)
            choice=data["choices"][0]
            message=choice.get("message") or {}
            content=message.get("content") or ""
            log(f"Doubao response diagnostics: finish_reason={choice.get('finish_reason')} message_keys={list(message.keys())} content_type={type(content).__name__} usage={data.get('usage',{})}")
            if isinstance(content,list):
                content="".join(str(v.get("text","")) for v in content if isinstance(v,dict))
            if not isinstance(content,str): raise ValueError("unexpected narration content type")
            content=content.strip()
            if content.startswith("```"):
                content=re.sub(r"^```[^\n]*\n?|\n?```$","",content).strip()
            # Tolerate legacy JSON responses, but never use reasoning_content as narration.
            if content.startswith("{"):
                obj=json.loads(content)
                content=obj.get("script","")
            script=clean_script(content)
            if len(script)<100 or not re.search(r"[\u4e00-\u9fff]",script):
                log(f"Doubao unusable text: extracted_chars={len(script)}; reasoning_content_present={bool(message.get('reasoning_content'))}")
                raise ValueError("model narration missing or too short; finish_reason="+str(choice.get("finish_reason")))
            log(f"Doubao success in {time.time()-started:.1f}s; chars={len(script)}; finish_reason={choice.get('finish_reason')}")
            return script
        except urllib.error.HTTPError as e:
            body=e.read().decode("utf-8","ignore")[:350]
            log(f"Doubao HTTP {e.code}: {body}")
            if e.code in (400,401,403,404): break
        except Exception as e: log(f"Doubao {type(e).__name__}: {e}; elapsed={time.time()-started:.1f}s")
        if attempt==0: time.sleep(3)
    log("Doubao unavailable; using curated fallback narration")
    return fallback
def build_image_prompt(topic, segment, scene_query=None):
    # Hard visual category constraints reduce cross-topic hallucinations.
    subject = scene_query or ""
    if topic == "宇宙深空探索":
        subject = subject or "deep space astrophotography showing a distant galaxy, colorful nebula and stars"
        rules = "ASTRONOMY ONLY: show outer space, galaxies, nebulae, stars, planets or real spacecraft. Absolutely no animals, people, forests, oceans, buildings, ruins, food or terrestrial wildlife."
        style = "authentic space telescope astrophotography, scientifically plausible astronomical scene"
    elif topic == "深海发光生物":
        subject = subject or "bioluminescent deep sea jellyfish floating in the dark ocean"
        rules = "DEEP OCEAN ONLY: underwater marine organisms and deep sea environment. Absolutely no land animals, savanna, forests, buildings, outer space, planets or astronomy."
        style = "realistic underwater natural history photography, dark deep ocean, subtle blue bioluminescence"
    elif topic == "远古文明遗迹":
        subject = subject or "authentic ancient stone temple and archaeological ruins"
        rules = "ARCHAEOLOGY ONLY: authentic ancient human-made stone structures, excavation sites, inscriptions or artifacts. Absolutely no modern construction machinery, wildlife close-ups, outer space, oceans or futuristic buildings."
        style = "documentary archaeological photography, historically plausible weathered stone and excavation context"
    else:
        subject = subject or "wild animals in their natural habitat"
        rules = "WILDLIFE ONLY: real wild animals in natural habitats. Absolutely no outer space, planets, ancient ruins, buildings, machinery, food markets or domestic pets."
        style = "authentic wildlife documentary photography, natural behavior and habitat"
    if scene_query:
        subject = scene_query
    return (
        "Create ONE photorealistic vertical 9:16 documentary photograph. "
        f"MAIN SUBJECT MUST BE: {subject}. "
        f"TOPIC LOCK: {rules} "
        f"VISUAL STYLE: {style}. "
        f"Context from narration (use only if consistent with the required topic): {segment[:260]}. "
        "The requested main subject must dominate the frame and be immediately recognizable. "
        "Do not substitute a different subject or mix unrelated categories. One coherent real photographic moment, "
        "natural lighting, realistic details, professional documentary composition. "
        "No text, captions, logos, watermark, collage, cartoon, illustration, CGI, 3D render or diagram."
    )


def generate_cloudflare_image(topic, segment, path, scene_query=None):
    """Generate a documentary still using Cloudflare Workers AI.

    Workers AI image models may return either raw image bytes or JSON with
    result.image containing a base64-encoded JPEG/PNG. Handle both formats.
    """
    if not CF_ACCOUNT_ID or not CF_API_TOKEN:
        log("Cloudflare credentials missing; skip AI image generation")
        return False
    prompt = build_image_prompt(topic, segment, scene_query)
    payload = {"prompt": prompt}
    req = urllib.request.Request(
        CF_IMAGE_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + CF_API_TOKEN,
            "Accept": "image/png, image/jpeg, application/json"
        },
        method="POST"
    )
    for attempt in range(2):
        try:
            log(f"Cloudflare Workers AI request {attempt+1}/2 model={CF_IMAGE_MODEL}")
            with urllib.request.urlopen(req, timeout=180) as response:
                raw = response.read()
                content_type = response.headers.get("Content-Type", "").lower()

            image_bytes = raw
            # Flux Schnell commonly returns JSON: {"result":{"image":"<base64>"}}
            # Some model/API versions instead return the image bytes directly.
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                parsed = None

            if isinstance(parsed, dict):
                if parsed.get("success") is False or parsed.get("errors"):
                    errors = parsed.get("errors") or parsed.get("messages") or []
                    raise RuntimeError("Cloudflare API error: " + str(errors)[:350])
                result = parsed.get("result") or {}
                encoded = result.get("image") if isinstance(result, dict) else None
                if not encoded:
                    encoded = parsed.get("image")
                if not isinstance(encoded, str) or not encoded.strip():
                    raise RuntimeError("Cloudflare JSON response did not contain result.image")
                encoded = encoded.strip()
                if encoded.startswith("data:") and "," in encoded:
                    encoded = encoded.split(",", 1)[1]
                try:
                    image_bytes = base64.b64decode(encoded, validate=True)
                except Exception as decode_error:
                    raise RuntimeError(f"Cloudflare result.image base64 decode failed: {decode_error}")

            if len(image_bytes) < 10000:
                raise RuntimeError(f"Cloudflare image response too small: {len(image_bytes)} bytes")

            # Verify that the decoded payload is a real image before saving it.
            from PIL import Image
            import io
            try:
                with Image.open(io.BytesIO(image_bytes)) as im:
                    im.verify()
                    image_format = (im.format or "").upper()
            except Exception as image_error:
                raise RuntimeError(f"Cloudflare returned invalid image data: {image_error}")
            if image_format not in ("JPEG", "PNG", "WEBP"):
                raise RuntimeError(f"Unsupported Cloudflare image format: {image_format}")

            Path(path).write_bytes(image_bytes)
            log(f"Cloudflare image saved: format={image_format}, bytes={len(image_bytes)}")
            return True
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "ignore")[:500]
            log(f"Cloudflare Workers AI HTTP {e.code}: {body}")
            if e.code in (400, 401, 403, 404):
                break
        except Exception as e:
            log(f"Cloudflare Workers AI {type(e).__name__}: {e}")
        if attempt == 0:
            time.sleep(4)
    log("Cloudflare Workers AI unavailable; falling back to Pixabay/Commons")
    return False

def tags_ok(tags, required):
    raw=str(tags).lower().replace("_"," ").replace("-"," ")
    compact=" ".join(re.findall(r"[a-z0-9]+",raw))
    padded=" "+compact+" "
    # Reject common synthetic/irrelevant asset labels before accepting metadata matches.
    if any((" "+bad+" ") in padded for bad in NEGATIVE): return False
    return all(any(term.lower() in compact for term in group) for group in required)

def pixabay_video_search(query, required, used_assets):
    if not PIXABAY_KEY or not query: return []
    params={"key":PIXABAY_KEY,"q":query,"per_page":30,"safesearch":"true"}
    try:
        data=http_json("https://pixabay.com/api/videos/?"+urllib.parse.urlencode(params),timeout=25)
        hits=data.get("hits",[])
        good=[h for h in hits if str(h.get("id") or h.get("pageURL") or "") not in used_assets and tags_ok(h.get("tags",""),required)]
        def quality(h):
            files=h.get("videos") or {}
            best=max(files.values(),key=lambda v:int(v.get("width") or 0)*int(v.get("height") or 0),default={})
            width=int(best.get("width") or 0); height=int(best.get("height") or 0)
            duration=float(h.get("duration") or 0)
            return (1 if width>=720 and height>=720 else 0, min(width*height,4000000), min(duration,60))
        good.sort(key=quality,reverse=True)
        log(f"Pixabay video query={query!r}: returned={len(hits)} matched={len(good)}")
        return good
    except Exception as e:
        log(f"Pixabay video search error: {e}")
        return []

def pixabay_image_search(query, required, used_assets):
    if not PIXABAY_KEY or not query: return []
    params={"key":PIXABAY_KEY,"q":query,"per_page":30,"safesearch":"true","image_type":"photo"}
    try:
        data=http_json("https://pixabay.com/api/?"+urllib.parse.urlencode(params),timeout=25)
        return [h for h in data.get("hits",[]) if str(h.get("id") or h.get("pageURL") or "") not in used_assets and tags_ok(h.get("tags",""),required)]
    except Exception as e:
        log(f"Pixabay image search error: {e}")
        return []

def pexels_video_search(query, used_assets):
    if not PEXELS_KEY or not query: return []
    params={"query":query,"per_page":15,"orientation":"portrait"}
    try:
        data=http_json("https://api.pexels.com/videos/search?"+urllib.parse.urlencode(params),
                       headers={"Authorization":PEXELS_KEY,"User-Agent":UA},timeout=30)
        hits=[]
        for item in data.get("videos",[]):
            asset_id=str(item.get("id",""))
            if asset_id and asset_id not in used_assets:
                files=item.get("video_files") or []
                candidates=[v for v in files if v.get("link") and (v.get("file_type") or "").lower().startswith("video/")]
                if candidates:
                    candidates.sort(key=lambda v:(abs(int(v.get("width") or 0)-1080), -(int(v.get("height") or 0))))
                    hits.append((item,candidates[0]))
        hits.sort(key=lambda pair: (int(pair[1].get("width") or 0)*int(pair[1].get("height") or 0), float(pair[0].get("duration") or 0)), reverse=True)
        log(f"Pexels video query={query!r}: returned={len(data.get('videos',[]))} usable={len(hits)}")
        return hits
    except Exception as e:
        log(f"Pexels video search error for query={query!r}: {type(e).__name__}: {e}")
        return []

def nasa_video_search(query, used_assets):
    if not query: return []
    params={"q":query,"media_type":"video","page_size":12}
    try:
        data=http_json("https://images-api.nasa.gov/search?"+urllib.parse.urlencode(params),timeout=30)
        hits=[]
        for item in (data.get("collection") or {}).get("items",[]):
            item_data=(item.get("data") or [{}])[0]
            asset_id=str(item_data.get("nasa_id") or item_data.get("title") or "")
            if not asset_id or asset_id in used_assets: continue
            asset_url=(item.get("href") or "").strip()
            if not asset_url: continue
            urls=http_json(asset_url,timeout=30)
            mp4=[u for u in urls if isinstance(u,str) and u.lower().split("?")[0].endswith(".mp4")] if isinstance(urls,list) else []
            if mp4: hits.append((item_data,mp4[0],asset_id))
        return hits
    except Exception as e:
        log(f"NASA video search error: {e}")
        return []

def internet_archive_video_search(query, required, used_assets):
    """Search Internet Archive and accept only clearly reusable commercial licenses."""
    if not query: return []
    params=[
        ("q",f'title:("{query}") AND mediatype:movies'),
        ("fl[]","identifier"),("fl[]","title"),("fl[]","licenseurl"),("fl[]","creator"),
        ("rows","15"),("page","1"),("output","json")
    ]
    try:
        data=http_json("https://archive.org/advancedsearch.php?"+urllib.parse.urlencode(params),
                       headers={"User-Agent":UA},timeout=30)
        docs=(data.get("response") or {}).get("docs",[])
        log(f"Internet Archive query={query!r}: search_results={len(docs)}")
        results=[]; rejected_license=0; rejected_title=0; no_video=0
        for item in docs:
            identifier=str(item.get("identifier") or "")
            title=str(item.get("title") or "")
            license_url=str(item.get("licenseurl") or "").lower()
            if not identifier or identifier in used_assets: continue
            if not tags_ok(title,required):
                rejected_title+=1; continue
            license_path=urllib.parse.urlparse(license_url).path.lower()
            permissive=("/publicdomain/" in license_path or "/zero/" in license_path
                or bool(re.search(r"/licenses/by/(?:[0-9.]+)(?:/|$)",license_path))
                or bool(re.search(r"/licenses/by-sa/(?:[0-9.]+)(?:/|$)",license_path)))
            if not permissive:
                rejected_license+=1; continue
            metadata=http_json("https://archive.org/metadata/"+urllib.parse.quote(identifier,safe=""),
                               headers={"User-Agent":UA},timeout=30)
            candidates=[]
            for entry in metadata.get("files") or []:
                name=str(entry.get("name") or "")
                fmt=str(entry.get("format") or "").lower()
                try: size=int(entry.get("size") or 0)
                except (TypeError,ValueError): size=0
                if Path(name).suffix.lower() not in (".mp4",".webm",".ogv"): continue
                if fmt and not any(x in fmt for x in ("mpeg4","h.264","webm","ogg video","ogv")): continue
                if size and not 100*1024<=size<=300*1024*1024: continue
                candidates.append((name,size))
            if not candidates:
                no_video+=1; continue
            candidates.sort(key=lambda x:(x[0].lower().endswith(".mp4"),x[1]),reverse=True)
            filename=candidates[0][0]
            results.append({"url":"https://archive.org/download/"+urllib.parse.quote(identifier,safe="")+"/"+urllib.parse.quote(filename,safe="/"),
                "identifier":identifier,"title":title,"creator":item.get("creator","unknown"),
                "license":item.get("licenseurl",""),"source":"https://archive.org/details/"+urllib.parse.quote(identifier,safe="")})
        log(f"Internet Archive diagnostics: approved={len(results)} title_rejected={rejected_title} license_rejected={rejected_license} no_video_file={no_video}")
        return results
    except Exception as e:
        log(f"Internet Archive search failed query={query!r}: {type(e).__name__}: {e}")
        return []

def render_stock_video(url, clip, duration, label):
    suffix=Path(urllib.parse.urlparse(url).path).suffix or ".mp4"
    raw=clip.with_name(clip.stem+"_source"+suffix)
    if not download(url,raw): return False
    try:
        if probe(raw)<=0:
            log(f"{label}: downloaded file is not a readable video")
            return False
        run(["ffmpeg","-y","-stream_loop","-1","-i",str(raw),"-t",f"{duration:.3f}",
             "-vf",f"scale=1200:2134:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},setsar=1",
             "-an","-c:v","libx264","-preset","veryfast","-pix_fmt","yuv420p",str(clip)])
        log(f"SCENE_SOURCE={label}")
        return clip.exists() and probe(clip)>0
    except Exception as e:
        log(f"{label} render failed: {e}")
        return False

def commons_video_search(query, required, used_assets):
    api="https://commons.wikimedia.org/w/api.php?"
    params={"action":"query","generator":"search","gsrsearch":query+" filetype:video","gsrnamespace":6,
            "gsrlimit":20,"prop":"imageinfo","iiprop":"url|extmetadata","format":"json"}
    try:
        data=http_json(api+urllib.parse.urlencode(params),headers={"User-Agent":UA},timeout=30)
        pages=(data.get("query") or {}).get("pages",{})
        for page in pages.values():
            title=page.get("title","")
            if title in used_assets or not tags_ok(title,required): continue
            info=(page.get("imageinfo") or [{}])[0]
            url=info.get("url","")
            if urllib.parse.urlparse(url).path.lower().endswith((".webm",".ogv",".mp4")):
                meta=info.get("extmetadata",{})
                return {"url":url,"title":title,"license":meta.get("LicenseShortName",{}).get("value","see source"),
                        "source":info.get("descriptionurl","")}
    except Exception as e:
        log(f"Commons video search error: {e}")
    return None

def pixabay_search(query, required, used_assets):
    if not PIXABAY_KEY: return []
    params={"key":PIXABAY_KEY,"q":query,"per_page":30,"safesearch":"true"}
    for kind in ("videos","images"):
        p=dict(params)
        if kind=="images": p.update(image_type="photo",orientation="vertical")
        url="https://pixabay.com/api/"+("videos/" if kind=="videos" else "")+"?"+urllib.parse.urlencode(p)
        try:
            data=http_json(url,timeout=25)
            hits=data.get("hits",[])
            good=[]
            for h in hits:
                tags=h.get("tags","")
                if str(h.get("id") or h.get("pageURL") or "") not in used_assets and tags_ok(tags,required): good.append((kind,h))
            if good: return good
        except Exception as e: log(f"Pixabay {kind} search error: {e}")
    return []
def commons_search(query, required):
    api="https://commons.wikimedia.org/w/api.php?"
    params={"action":"query","generator":"search","gsrsearch":query,"gsrnamespace":6,
            "gsrlimit":15,"prop":"imageinfo","iiprop":"url|extmetadata","iiurlwidth":1400,
            "format":"json"}
    try:
        data=http_json(api+urllib.parse.urlencode(params),headers={"User-Agent":UA},timeout=30)
        pages=(data.get("query") or {}).get("pages",{})
        for page in pages.values():
            title=page.get("title","")
            if not tags_ok(title,required): continue
            info=(page.get("imageinfo") or [{}])[0]
            meta=info.get("extmetadata",{})
            return {"url":info.get("thumburl") or info.get("url"),"title":title,
                    "artist":meta.get("Artist",{}).get("value","unknown"),
                    "license":meta.get("LicenseShortName",{}).get("value","see source"),
                    "source":info.get("descriptionurl","")}
    except Exception as e: log(f"Commons search error: {e}")
    return None
def download(url,path):
    try:
        req=urllib.request.Request(url,headers={"User-Agent":UA})
        with urllib.request.urlopen(req,timeout=60) as r: data=r.read()
        if len(data)<5000: return False
        Path(path).write_bytes(data); return True
    except Exception as e: log(f"download failed: {e}"); return False
def asset_digest(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""): h.update(block)
    return h.hexdigest()
def srt_time(sec):
    ms=int(round(sec*1000)); h,ms=divmod(ms,3600000); m,ms=divmod(ms,60000); s,ms=divmod(ms,1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"
def ass_time(sec):
    cs=max(0,int(round(sec*100))); h,cs=divmod(cs,360000); m,cs=divmod(cs,6000); s,cs=divmod(cs,100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"
def split_subtitles(text,duration,path):
    # ASS subtitles use an explicit bottom-center anchor and safe margins.
    chunks=[]
    for sentence in re.split(r"(?<=[。！？；])",text):
        sentence=sentence.strip()
        while len(sentence)>14:
            chunks.append(sentence[:14]); sentence=sentence[14:]
        if sentence: chunks.append(sentence)
    if not chunks: chunks=[text]
    weights=[max(5,len(x)) for x in chunks]; total=sum(weights); cur=0
    with open(path,"w",encoding="utf-8-sig") as f:
        f.write("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 2\nScaledBorderAndShadow: yes\n\n")
        f.write("[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n")
        f.write("Style: Default,Noto Sans CJK SC,48,&H00FFFFFF,&H000000FF,&H00101010,&H80000000,0,0,0,0,100,100,0,0,1,3,1,2,90,90,270,1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
        for chunk,w in zip(chunks,weights):
            a=duration*cur/total; cur+=w; b=duration*cur/total
            f.write(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},Default,,0,0,0,,{{\\an2}}{chunk}\n")
def make_image_clip(img,out,duration):
    frames=max(1,int(duration*FPS))
    vf=f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},zoompan=z='min(zoom+0.0005,1.12)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps={FPS},format=yuv420p"
    run(["ffmpeg","-y","-loop","1","-i",img,"-vf",vf,"-t",f"{duration:.3f}","-r",str(FPS),"-an","-c:v","libx264","-preset","veryfast","-crf","21",out])
def split_narration_scenes(script, count):
    # Keep sentences in their original order and group them into similarly sized,
    # semantically continuous chunks. Each chunk gets its own visual query.
    sentences=[x.strip() for x in re.split(r"(?<=[。！？；])",script) if x.strip()]
    if not sentences: sentences=[script]
    count=max(1,min(count,len(sentences),8))
    groups=[]; current=[]; current_len=0
    target=max(1,len(script)/count)
    for idx,sentence in enumerate(sentences):
        remaining=count-len(groups)
        if current and len(groups)<count-1 and current_len>=target and remaining>1:
            groups.append("".join(current)); current=[]; current_len=0
        current.append(sentence); current_len+=len(sentence)
    if current: groups.append("".join(current))
    return groups

# Chinese narration concepts -> specific real-world visual subjects.
# If no reliable subject is detected, the scene deliberately becomes a topic card.
SCENE_RULES = [
    (("驯鹿",), "reindeer herd migrating across tundra", [["reindeer"]]),
    (("草原","羚羊","斑马"), "wild antelope zebra herd African grassland", [["antelope","zebra","grassland"]]),
    (("鱼群",), "school of fish swimming underwater", [["fish"]]),
    (("海鸟","飞鸟","候鸟","鸟群","群鸟","椋鸟"), "flock of wild birds flying in formation", [["bird"]]),
    (("鱼群","鱼群","鱼群","鱼群","鱼群","鱼群"), "school of fish swimming underwater", [["fish"]]),
    (("鲸","座头鲸","海豚"), "humpback whale underwater ocean", [["whale"]]),
    (("大象","象群"), "elephant herd in African savanna", [["elephant"]]),
    (("企鹅","企鹅群"), "penguin colony on ice", [["penguin"]]),
    (("老虎","虎"), "wild tiger in natural forest", [["tiger"]]),
    (("雪豹","豹"), "snow leopard in wild mountains", [["leopard"]]),
    (("海龟","乌龟"), "sea turtle swimming underwater", [["turtle"]]),
    (("鮟鱇鱼","鮟鱇"), "anglerfish bioluminescent lure deep sea close up", [["anglerfish"]]),
    (("灯笼鱼",), "lanternfish bioluminescent photophores deep ocean", [["lanternfish"]]),
    (("巨型管水母","管水母"), "giant siphonophore long transparent colony deep sea", [["siphonophore"]]),
    (("萤火鱿","发光鱿鱼"), "firefly squid bioluminescent underwater", [["squid","bioluminescent"]]),
    (("水母","发光水母"), "bioluminescent jellyfish underwater", [["jellyfish"]]),
    (("章鱼","乌贼"), "octopus underwater in ocean", [["octopus"]]),
    (("鲨鱼",), "shark swimming underwater", [["shark"]]),
    (("星系","银河系","星云"), "galaxy nebula deep space telescope", [["galaxy","nebula"]]),
    (("土星",), "Saturn planet in space", [["saturn"]]),
    (("火星",), "Mars rover on planet surface", [["mars"]]),
    (("金字塔",), "Giza pyramids Egypt", [["pyramid"]]),
    (("神庙","寺庙","石墙","石柱","古老建筑","古代建筑"), "ancient stone temple stone architecture ruins", [["temple","stone","ruins"]]),
    (("道路","古道","墓葬","陵墓","石棺"), "ancient archaeological stone road tomb excavation", [["archaeolog","ancient","ruins"]]),
    (("测绘","遥感","航拍","植被覆盖","遗迹轮廓"), "archaeological ruins aerial survey lidar landscape", [["archaeolog","ruins","aerial"]]),
    (("地层","陶器","文物","出土"), "archaeological excavation artifacts pottery dig site", [["archaeolog","excavat","artifact"]]),
    (("罗马","斗兽场"), "ancient Roman ruins colosseum", [["roman"]]),
    (("玛雅",), "Mayan ancient temple ruins", [["mayan"]]),
    (("佩特拉",), "Petra ancient city Jordan", [["petra"]]),
    (("考古","遗址"), "archaeological excavation ancient ruins", [["archaeolog","ruins"]]),
    (("火山",), "volcano erupting natural landscape", [["volcano"]]),
    (("瀑布",), "large waterfall flowing nature", [["waterfall"]]),
    (("森林",), "old growth forest wildlife nature", [["forest"]]),
    (("迁徙",), "wild animals migration herd", [["migration","herd"]]),
]
# Topic-level fallback queries ensure every narration segment has searchable,
# English visual concepts even when no phrase matches SCENE_RULES.
TOPIC_QUERY_FALLBACKS = {
    "宇宙深空探索": [
        ("deep space telescope galaxy stars", [["galaxy","nebula","telescope","stars"]]),
        ("NASA spacecraft deep space", [["spacecraft","space","NASA","probe"]]),
        ("colorful nebula star field", [["nebula","stars","galaxy"]]),
        ("planet orbit outer space", [["planet","space","orbit"]]),
        ("astronomical observatory night sky", [["telescope","observatory","stars"]]),
        ("Milky Way galaxy space", [["galaxy","milky","stars"]])
    ],
    "深海发光生物": [
        ("bioluminescent jellyfish dark ocean", [["jellyfish","bioluminescent"]]),
        ("deep sea creatures underwater", [["deep","sea","underwater"]]),
        ("glowing plankton underwater", [["plankton","glowing","bioluminescent"]]),
        ("underwater coral reef fish", [["underwater","fish","coral"]]),
        ("deep ocean hydrothermal vent", [["hydrothermal","vent","ocean"]])
    ],
    "远古文明遗迹": [
        ("ancient archaeological ruins", [["ancient","archaeological","ruins"]]),
        ("ancient stone temple", [["temple","stone","ancient"]]),
        ("pyramids ancient civilization", [["pyramid","ancient"]]),
        ("archaeological excavation artifacts", [["archaeological","excavation","artifact"]])
    ],
    "野生动物奇观": [
        ("wild animals in natural habitat", [["wild","animal","nature"]]),
        ("wildlife herd migration", [["wildlife","migration","herd"]]),
        ("wild birds flying in nature", [["bird","wild","flock"]]),
        ("underwater marine wildlife", [["marine","underwater","wildlife"]])
    ]
}
QUERY_ALIASES = {
    "flock of wild birds flying in formation":["starling murmuration flying flock","birds flock aerial sky"],
    "school of fish swimming underwater":["underwater fish school swimming","shoal of fish ocean"],
    "bioluminescent jellyfish underwater":["glowing jellyfish dark ocean","jellyfish drifting underwater"],
    "ancient stone temple stone architecture ruins":["ancient temple ruins","stone ruins archaeological site"],
    "archaeological excavation ancient ruins":["archaeological dig excavation","ancient ruins aerial"],
    "galaxy nebula deep space telescope":["spiral galaxy space","colorful nebula stars","Milky Way galaxy"],
    "humpback whale underwater ocean":["whale swimming underwater","humpback whale ocean"],
    "wild animals migration herd":["wildlife herd migration","animals moving across savanna"],
    "Mars rover on planet surface":["NASA Mars rover","Mars landscape space exploration"],
    "Saturn planet in space":["Saturn rings telescope","Saturn planet orbit"]
}

def scene_query_variants(query, segment, topic=None, scene_index=0):
    """Build 3–5 distinct English queries; never return an empty search plan."""
    variants=[]
    if query and re.search(r"[A-Za-z]", query):
        variants.append(query)
    for alt in QUERY_ALIASES.get(query or "", []):
        if alt not in variants: variants.append(alt)
    if topic in TOPIC_QUERY_FALLBACKS:
        pool=TOPIC_QUERY_FALLBACKS[topic]
        start=scene_index % len(pool)
        for offset in range(len(pool)):
            candidate=pool[(start+offset)%len(pool)][0]
            if candidate not in variants: variants.append(candidate)
            if len(variants)>=5: break
    return variants[:5]

def scene_visual_query(topic, segment, scene_index=0):
    for terms,query,required in SCENE_RULES:
        if any(term in segment for term in terms):
            return query,required
    pool=TOPIC_QUERY_FALLBACKS.get(topic, [])
    if pool:
        return pool[scene_index % len(pool)]
    return "documentary nature video", [["nature"]]

def make_video(topic,script,stamp):
    job=WORK/f"job_{stamp}"; job.mkdir(parents=True,exist_ok=True)
    audio=job/"voice.mp3"
    run(["edge-tts","--voice",VOICE,"--text",script,"--write-media",str(audio)])
    duration=probe(audio)
    if duration<8: raise RuntimeError(f"TTS audio too short: {duration}")
    log(f"Audio duration {duration:.2f}s")
    scenes=split_narration_scenes(script,SCENE_COUNT)
    n=len(scenes); seg=duration/n
    log(f"V8.1 multi-source retrieval: {n} scenes; target_dynamic_ratio=70%; Pexels_key_present={bool(PEXELS_KEY)}")
    clips=[]; attribution=[]; used_assets=set(); used_hashes=set()
    counts={"dynamic":0,"ai_still":0,"stock_still":0,"card":0}
    for i,segment in enumerate(scenes):
        query,required=scene_visual_query(topic,segment,i)
        queries=scene_query_variants(query,segment,topic,i)
        log(f"Scene {i+1}/{n}: subject={query or topic}; query_variants={queries}; narration={segment[:42]}")
        clip=job/f"scene_{i:02}.mp4"; source_done=False

        # Search every available dynamic-video source with focused query variants
        # before spending image-generation quota or accepting a still image.
        for q in queries:
            if source_done: break
            for h in pixabay_video_search(q,required or [],used_assets):
                asset_id=str(h.get("id") or h.get("pageURL") or "")
                files=h.get("videos") or {}
                file_info=files.get("large") or files.get("medium") or files.get("small") or {}
                url=file_info.get("url")
                if url and render_stock_video(url,clip,seg,"Pixabay video"):
                    used_assets.add(asset_id); attribution.append(f"Pixabay video: {h.get('pageURL','')}")
                    source_done=True; break
        if not source_done and PEXELS_KEY:
            for q in queries:
                if source_done: break
                for item,file_info in pexels_video_search(q,used_assets):
                    if render_stock_video(file_info["link"],clip,seg,"Pexels video"):
                        used_assets.add(str(item.get("id","")))
                        attribution.append(f"Pexels video: {item.get('url','')} | creator={item.get('user',{}).get('name','unknown')}")
                        source_done=True; break
        if not source_done and topic=="宇宙深空探索":
            for q in queries:
                if source_done: break
                for item,url,asset_id in nasa_video_search(q,used_assets):
                    if render_stock_video(url,clip,seg,"NASA video"):
                        used_assets.add(asset_id); attribution.append(f"NASA video: {item.get('title','')} | {item.get('nasa_id','')} | https://images.nasa.gov/")
                        source_done=True; break
        if not source_done:
            for q in queries:
                if source_done: break
                cv=commons_video_search(q,required or [],used_assets)
                if cv and cv.get("url") and render_stock_video(cv["url"],clip,seg,"Wikimedia Commons video"):
                    used_assets.add(cv["title"]); attribution.append(f"Wikimedia Commons video: {cv['title']} | {cv['license']} | {cv['source']}")
                    source_done=True
        if not source_done:
            for q in queries:
                if source_done: break
                for item in internet_archive_video_search(q,required or [],used_assets):
                    if render_stock_video(item["url"],clip,seg,"Internet Archive video"):
                        used_assets.add(item["identifier"])
                        attribution.append(f"Internet Archive video: {item['title']} | creator={item['creator']} | license={item['license']} | {item['source']}")
                        source_done=True; break

        if source_done:
            counts["dynamic"]+=1
        else:
            if SAMPLE_MODE == "deep_sea_5":
                raise RuntimeError(
                    f"STRICT_DYNAMIC_SAMPLE: scene {i+1} has no verified moving-video source "
                    f"for subject={query!r}; refusing to replace it with a still image or title card"
                )
            ai_image=job/f"cloudflare_{i:02}.jpg"
            generated=generate_cloudflare_image(topic,segment,ai_image,query)
            if generated:
                digest=asset_digest(ai_image)
                if digest not in used_hashes:
                    used_hashes.add(digest); make_image_clip(ai_image,clip,seg)
                    attribution.append(f"Cloudflare Workers AI image: {CF_IMAGE_MODEL}")
                    log("SCENE_SOURCE=Cloudflare AI still"); counts["ai_still"]+=1; source_done=True
            if not source_done and required:
                for q in queries:
                    if source_done: break
                    for h in pixabay_image_search(q,required or [],used_assets):
                        img_url=h.get("largeImageURL") or h.get("webformatURL")
                        img=job/f"scene_{i:02}.jpg"
                        if img_url and download(img_url,img):
                            digest=asset_digest(img)
                            if digest not in used_hashes:
                                used_hashes.add(digest); used_assets.add(str(h.get("id","")))
                                make_image_clip(img,clip,seg); attribution.append(f"Pixabay image: {h.get('pageURL','')}")
                                log("SCENE_SOURCE=Pixabay still"); counts["stock_still"]+=1; source_done=True; break
            if not source_done:
                cm=None
                for q in queries:
                    cm=commons_search(q,required or [])
                    if cm and cm.get("title") not in used_assets and cm.get("url"): break
                    cm=None
                if cm:
                    img=job/f"commons_{i:02}.jpg"
                    if download(cm["url"],img):
                        digest=asset_digest(img)
                        if digest not in used_hashes:
                            used_hashes.add(digest); used_assets.add(cm["title"]); make_image_clip(img,clip,seg)
                            attribution.append(f"Wikimedia Commons image: {cm['title']} | {cm['artist']} | {cm['license']} | {cm['source']}")
                            log("SCENE_SOURCE=Wikimedia Commons still"); counts["stock_still"]+=1; source_done=True
            if not source_done:
                card=job/f"card_{i:02}.png"; make_card(topic,query,card); make_image_clip(card,clip,seg)
                attribution.append(f"Generated text card for scene: {query}"); log("SCENE_SOURCE=topic card")
                counts["card"]+=1
        if not clip.exists(): raise RuntimeError(f"Scene {i+1} failed to render")
        clips.append(clip)
    dynamic_ratio=counts["dynamic"]/max(1,n)*100
    log(f"V8.1 SOURCE SUMMARY: dynamic_video={counts['dynamic']}/{n} ({dynamic_ratio:.1f}%), AI_still={counts['ai_still']}, stock_still={counts['stock_still']}, cards={counts['card']}; target=70% (not guaranteed)")
    concat=job/"concat.txt"
    concat.write_text("".join(f"file '{p.as_posix()}'\n" for p in clips),encoding="utf-8")
    silent=job/"silent.mp4"
    run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(concat),"-c","copy","-an",str(silent)])
    srt=job/"subtitles.ass"; split_subtitles(script,duration,srt)
    out=OUT/f"douyin_v8_1_{stamp}.mp4"
    vf=f"ass={srt.as_posix()}"
    run(["ffmpeg","-y","-i",str(silent),"-i",str(audio),"-vf",vf,"-map","0:v:0","-map","1:a:0","-t",f"{duration:.3f}","-c:v","libx264","-preset","veryfast","-crf","21","-pix_fmt","yuv420p","-c:a","aac","-b:a","160k","-af","apad","-shortest","-movflags","+faststart",str(out)])
    final=probe(out)
    log(f"VIDEO_READY_V8.1: {out} duration={final:.2f}s audio_master={duration:.2f}s")
    (job/"asset_attributions.txt").write_text("\n".join(attribution),encoding="utf-8")
    return out

def make_card(topic,query,path):
    # Pillow is installed as an explicit dependency.
    query = str(query or "本段以旁白内容为主")
    from PIL import Image, ImageDraw, ImageFont
    im=Image.new("RGB",(W,H),(8,18,32)); d=ImageDraw.Draw(im)
    fontpath="/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
    if not os.path.exists(fontpath): fontpath="/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"
    try: big=ImageFont.truetype(fontpath,64); small=ImageFont.truetype(fontpath,34)
    except: big=ImageFont.load_default(); small=big
    d.rectangle((70,650,1010,1260),outline=(90,160,190),width=3)
    d.text((110,760),topic,font=big,fill=(235,245,250))
    d.text((110,900),"本段暂无通过验证的实景素材",font=small,fill=(170,205,220))
    d.text((110,990),query,font=small,fill=(120,170,195))
    im.save(path)
def main():
    random.seed()
    from content_engine import select_topic, build_brief, save_package, record_publish
    topic_names=[item["topic"] for item in TOPICS]
    topic = "深海发光生物" if SAMPLE_MODE == "deep_sea_5" else select_topic(topic_names)
    brief=build_brief(topic)
    log(f"V8.1 selected topic: {topic}; sample_mode={SAMPLE_MODE or 'off'}; series={brief['series']}; angle={brief['angle']}")
    log(f"Content hook: {brief['hook']}")
    script=make_story(topic,brief)
    log(f"Narration chars={len(script)}; preview={script[:55]}")
    stamp=datetime.now().strftime("%Y%m%d_%H%M%S")
    out=make_video(topic,script,stamp)
    (OUT/f"script_{stamp}.txt").write_text(f"{topic}\n栏目：{brief['series']}\n切入角度：{brief['angle']}\n\n{script}",encoding="utf-8")
    package_path=save_package(brief,stamp)
    record_publish(topic,stamp,package_path)
    post_text=(f"{brief['title']}\n\n{brief['cta']}\n\n" + " ".join("#"+tag for tag in brief["hashtags"]))
    (OUT/f"publish_{stamp}.txt").write_text(post_text,encoding="utf-8")
    log(f"V8.0 content package saved: {package_path}")
    log(f"V8.0 publish copy saved: output/publish_{stamp}.txt")
    log(f"SUCCESS {out}")
if __name__=="__main__":
    main()
