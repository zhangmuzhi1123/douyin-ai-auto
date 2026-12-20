import os, re, json, time, random, subprocess, asyncio, hashlib
from pathlib import Path
import requests

OUT = Path('output'); WORK = Path('work')
OUT.mkdir(exist_ok=True); WORK.mkdir(exist_ok=True)
W, H, FPS = 1080, 1920, 25
PIXABAY_KEY = os.getenv('PIXABAY_API_KEY', '').strip()
DOUBAO_KEY = os.getenv('DOUBAO_API_KEY', '').strip()
DOUBAO_MODEL = os.getenv('DOUBAO_MODEL', 'doubao-seed-2-2-turbo-261215').strip()
MUSIC_URL = os.getenv('MUSIC_URL', '').strip()
COMMONS_API = 'https://commons.wikimedia.org/w/api.php'
HISTORY = Path('work/content_history.json')

# Ten tightly themed scenes. Pixabay tags are only a metadata filter, not visual AI recognition.
SCENES = [
 {'name':'发光水母','q':'bioluminescent jellyfish underwater','aliases':['jellyfish','medusa'],'zh':['水母'],'line':'发光水母在漆黑的海水中缓缓游动，像深海里漂浮的星光。'},
 {'name':'透明水母','q':'transparent jellyfish underwater','aliases':['jellyfish','medusa'],'zh':['水母'],'line':'透明水母的身体几乎融入海水，只留下轻柔摇曳的轮廓。'},
 {'name':'鮟鱇鱼','q':'anglerfish deep sea fish underwater','aliases':['anglerfish','angler fish'],'zh':['鮟鱇鱼','鮟鱇'],'line':'鮟鱇鱼头顶的发光诱饵，帮助它在黑暗中等待猎物。'},
 {'name':'皇带鱼','q':'oarfish ribbonfish underwater','aliases':['oarfish','ribbonfish'],'zh':['皇带鱼','带鱼'],'line':'皇带鱼身形细长，像一条银色丝带，在深海中缓缓摆动。'},
 {'name':'海底热液喷口','q':'deep sea hydrothermal vent black smoker','aliases':['hydrothermal vent','black smoker'],'zh':['热液喷口','海底热液'],'line':'海底热液喷口涌出富含矿物质的热流，孕育着独特的生态。'},
 {'name':'深潜器','q':'deep sea ROV underwater submersible','aliases':['rov','submersible'],'zh':['深潜器','潜水器'],'line':'深潜器的灯光划破黑暗，把镜头带到人类难以抵达的海底。'},
 {'name':'深海章鱼','q':'deep sea octopus underwater','aliases':['octopus'],'zh':['章鱼'],'line':'深海章鱼依靠灵活的腕足，在岩石和阴影之间悄然移动。'},
 {'name':'深海海参','q':'deep sea sea cucumber underwater','aliases':['sea cucumber'],'zh':['海参'],'line':'深海海参缓慢爬行，清理海底沉积的有机碎屑。'},
 {'name':'深海虾','q':'deep sea shrimp underwater','aliases':['deep sea shrimp'],'zh':['深海虾','虾'],'line':'深海虾适应了低温与黑暗，在海底寻找微小的食物。'},
 {'name':'深海鱼群','q':'deep sea fish school underwater dark','aliases':['deep sea fish','lanternfish'],'zh':['深海鱼','鱼群'],'line':'成群的深海鱼在幽暗水域中穿行，形成流动的银色光带。'},
]
# Rotating narration alternatives used when Doubao is unavailable.
LINE_VARIANTS = {
 '发光水母':['发光水母在幽暗海水中舒展触须，微弱光芒像星点般闪烁。','深海中的发光水母轻轻漂浮，身体边缘映出幽蓝色光晕。','当周围陷入黑暗，发光水母便成为水下最醒目的微光。'],
 '透明水母':['透明水母随着水流起伏，几乎像一把悬浮在海中的透明伞。','透过透明水母柔软的身体，可以看到海水中流动的光线。','透明水母没有坚硬骨骼，却能借助伞状身体在水中前行。'],
 '鮟鱇鱼':['鮟鱇鱼头顶的诱饵会发出微光，吸引靠近的猎物。','在深海黑暗中，鮟鱇鱼用发光的诱饵等待机会。','鮟鱇鱼将发光器官伸向前方，让猎物误以为那里藏着食物。'],
 '皇带鱼':['皇带鱼拥有带状的细长身体，是海中极特别的鱼类。','银白色的皇带鱼身形修长，身体边缘带着红色背鳍。','皇带鱼身形如带，常被视为神秘的深海鱼类之一。'],
 '海底热液喷口':['海底热液喷口不断释放高温流体，周围形成独特生态。','黑烟囱般的热液喷口从海床升起，矿物质随热流涌出。','在没有阳光的海底，热液喷口为特殊生物提供能量来源。'],
 '深潜器':['深潜器缓缓靠近海床，探照灯照亮未知的水下环境。','水下遥控潜器将镜头送往人类难以抵达的深海。','深潜器依靠照明与传感设备，记录海底隐秘景象。'],
 '深海章鱼':['深海章鱼伸展腕足，在海床岩石间灵活移动。','章鱼吸盘紧贴岩面，柔软腕足帮助它探索复杂地形。','深海中的章鱼善于改变姿态，在岩石缝隙间穿行。'],
 '深海海参':['海参缓慢移动，摄取海底沉积物中的有机质。','深海海参在海床上缓缓爬行，是海底生态的一部分。','柔软的海参贴近海床活动，帮助循环海底沉积物。'],
 '深海虾':['深海虾在海床附近活动，利用触须感知周围环境。','小型深海虾在岩石与沉积物间寻找食物。','适应黑暗环境的深海虾，依靠敏锐触觉探索海底。'],
 '深海鱼群':['深海鱼群在幽暗水层中聚散，银色身影不断闪过。','成群鱼类穿过深蓝色水域，形成流动的生命轨迹。','在微弱光线下，鱼群同步转向，像一道移动的暗流。']
}

# Additional image-search phrases. These are tried only after strict video matching fails.
IMAGE_QUERIES = {
 '发光水母':['glowing jellyfish underwater photo','bioluminescent jellyfish ocean','jellyfish close up underwater'],
 '透明水母':['moon jellyfish underwater photo','transparent jellyfish marine life','Aurelia aurita jellyfish'],
 '鮟鱇鱼':['deep sea anglerfish photo','anglerfish underwater marine animal','black seadevil anglerfish'],
 '皇带鱼':['oarfish Regalecus glesne photo','giant oarfish underwater','ribbonfish deep sea fish'],
 '海底热液喷口':['hydrothermal vent black smoker ocean','deep sea hydrothermal vents seafloor','underwater black smoker vent'],
 '深潜器':['deep sea ROV underwater vehicle','ocean exploration remotely operated vehicle','deep sea submersible underwater'],
 '深海章鱼':['deep sea octopus underwater photo','Dumbo octopus deep sea','octopus marine animal seafloor'],
 '深海海参':['deep sea sea cucumber photo','sea cucumber underwater marine animal','Peniagone sea cucumber deep sea'],
 '深海虾':['deep sea shrimp underwater photo','deep sea prawn marine animal','Benthic shrimp deep ocean'],
 '深海鱼群':['deep sea fish school underwater photo','lanternfish school deep sea','mesopelagic fish underwater']
}

BAD = {'person','people','man','woman','human','portrait','face','glasses','bed','bedroom','furniture','beach','shore','coast','landscape','mountain','river','waterfall','lake','forest','sky','sunset','boat','ship','aquarium','coral reef','reef','swimming pool','snorkeling','scuba diver','hotel','house','interior','sushi','restaurant','food','cuisine','rice','salmon','nigiri','chef','plate','dining','meal','christmas','santa','holiday','festive','cartoon','cute','toy','gift','military','navy','war','weapon','radar','surveillance','tactical'}


def run(cmd):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if p.returncode:
        raise RuntimeError(p.stderr[-3000:])
    return p.stdout.strip()

def probe_duration(path):
    s = run(['ffprobe','-v','error','-show_entries','format=duration','-of','default=noprint_wrappers=1:nokey=1',str(path)])
    return max(0.5, float(s))

def fallback_lines():
    # Choose a fresh, non-repeating phrasing for each scene; persist recent scripts.
    HISTORY.parent.mkdir(exist_ok=True)
    try: history=json.loads(HISTORY.read_text(encoding='utf-8'))
    except Exception: history=[]
    pool=[]
    for scene in SCENES:
        opts=LINE_VARIANTS.get(scene['name'],[scene['line']])
        recent={x.get('lines',[])[i] for x in history[-5:] if len(x.get('lines',[]))>i} if False else set()
        pool.append(random.choice(opts))
    digest=hashlib.sha256(''.join(pool).encode()).hexdigest()
    for _ in range(8):
        if all(pool[i] != h.get('lines',[None]*len(pool))[i] for h in history[-8:] for i in range(len(pool))): break
        pool=[random.choice(LINE_VARIANTS.get(sc['name'],[sc['line']])) for sc in SCENES]
    history.append({'hash':digest,'lines':pool,'created':int(time.time())})
    HISTORY.write_text(json.dumps(history[-20:],ensure_ascii=False,indent=2),encoding='utf-8')
    return pool

def doubao_lines():
    fallback=fallback_lines()
    if not DOUBAO_KEY: print('Doubao key missing; using rotating narration variants'); return fallback
    subjects='、'.join(s['name'] for s in SCENES)
    prompt=(f'请为一条深海纪录片创作{len(SCENES)}句全新中文旁白，按以下主体顺序逐句对应：{subjects}。'
            '每句约22至35个汉字，表达自然、有知识性和画面感；不要重复常见套话；每句必须准确描述对应主体，不能串场。'
            '只返回JSON字符串数组，不要标题和编号。')
    for attempt in range(2):
        try:
            r=requests.post('https://ark.cn-beijing.volces.com/api/v3/responses',headers={'Authorization':f'Bearer {DOUBAO_KEY}','Content-Type':'application/json'},json={'model':DOUBAO_MODEL,'input':prompt},timeout=(15,75))
            r.raise_for_status(); data=r.json(); out=''
            for item in data.get('output',[]):
                for c in item.get('content',[]):
                    if c.get('type') in ('output_text','text'): out += c.get('text','')
            m=re.search(r'\[[\s\S]*\]',out); arr=json.loads(m.group(0)) if m else []
            if len(arr)>=len(SCENES):
                clean=[]
                for scene,line in zip(SCENES,arr):
                    line=str(line).strip()
                    clean.append(line if any(term in line for term in scene['zh']) else fallback[len(clean)])
                print(f'Doubao generated fresh narration on attempt {attempt+1}')
                return clean
        except Exception as e:
            print(f'Doubao attempt {attempt+1} failed:',e)
    print('Doubao fallback: using rotating non-repeating narration variants')
    return fallback

def tags_match(hit, scene):
    # Pixabay tags are weak metadata. Be conservative: reject obvious context conflicts
    # and require the exact subject tag; never accept a generic word like shrimp/submarine.
    tags={x.strip().lower() for x in hit.get('tags','').split(',') if x.strip()}
    if tags & BAD: return False
    aliases={a.lower() for a in scene['aliases']}
    if not (tags & aliases): return False
    name=scene['name']
    if name == '深海虾' and not ({'deep sea shrimp','deep-sea shrimp'} & tags): return False
    if name == '深潜器' and not ({'rov','submersible'} & tags): return False
    if name == '深海章鱼' and not ({'deep sea','deep-sea','underwater','marine'} & tags): return False
    return True


def pixabay_video(scene, used):
    if not PIXABAY_KEY: return None
    try:
        r=requests.get('https://pixabay.com/api/videos/',params={'key':PIXABAY_KEY,'q':scene['q'],'per_page':100,'safesearch':'true','order':'popular'},timeout=30)
        r.raise_for_status(); hits=r.json().get('hits',[]); random.shuffle(hits)
        for hit in hits:
            if hit.get('id') in used or not tags_match(hit,scene): continue
            vids=hit.get('videos',{}); choice=vids.get('large') or vids.get('medium') or vids.get('small')
            if not choice or choice.get('width',0)<480 or not choice.get('url'): continue
            dest=WORK/f"clip_{hit['id']}.mp4"
            if not dest.exists():
                v=requests.get(choice['url'],timeout=75); v.raise_for_status(); dest.write_bytes(v.content)
            used.add(hit['id']); print(f"Matched video for {scene['name']}: {hit.get('tags','')}"); return dest
    except Exception as e: print('Pixabay video search failed:',e)
    return None

def pixabay_image(scene):
    """Try several subject-specific image queries; retain strict tag validation."""
    if not PIXABAY_KEY: return None
    queries=[scene['q']] + IMAGE_QUERIES.get(scene['name'], [])
    seen=set()
    for query in queries:
        try:
            r=requests.get('https://pixabay.com/api/',params={
                'key':PIXABAY_KEY,'q':query,'image_type':'photo',
                'orientation':'all','per_page':100,'safesearch':'true',
                'order':'popular'
            },timeout=30)
            r.raise_for_status(); hits=r.json().get('hits',[]); random.shuffle(hits)
            for hit in hits:
                if hit.get('id') in seen or not tags_match(hit,scene): continue
                seen.add(hit.get('id'))
                # Prefer reasonably large source images to avoid blurry vertical crops.
                if hit.get('imageWidth',0)<600 or hit.get('imageHeight',0)<400: continue
                url=hit.get('largeImageURL') or hit.get('webformatURL')
                if not url: continue
                dest=WORK/f"still_{hit['id']}.jpg"
                if not dest.exists():
                    rr=requests.get(url,timeout=60); rr.raise_for_status(); dest.write_bytes(rr.content)
                print(f"Matched still for {scene['name']} via '{query}': {hit.get('tags','')}")
                return dest
        except Exception as e: print(f"Pixabay image search failed for '{query}':",e)
    return None

def commons_image(scene):
    """Search Wikimedia Commons for a still; verify subject words in file metadata.
    Commons files have varying licenses; attribution is logged for every accepted asset.
    """
    queries=IMAGE_QUERIES.get(scene['name'],[scene['q']])
    aliases=[a.lower() for a in scene['aliases']]
    blocked=['market','seafood','restaurant','sushi','food','cartoon','christmas','toy','oil platform','drilling rig','hotel','aquarium']
    for query in queries[:3]:
        try:
            params={'action':'query','format':'json','generator':'search','gsrsearch':f'filetype:bitmap {query}',
                    'gsrnamespace':6,'gsrlimit':30,'prop':'imageinfo','iiprop':'url|extmetadata','iiurlwidth':1800}
            r=requests.get(COMMONS_API,params=params,headers={'User-Agent':'DouyinAIVideoBot/1.0 (educational video; contact: admin@example.com)'},timeout=25)
            r.raise_for_status(); pages=r.json().get('query',{}).get('pages',{})
            candidates=list(pages.values()); random.shuffle(candidates)
            for page in candidates:
                title=page.get('title','').lower(); info=(page.get('imageinfo') or [{}])[0]
                meta=info.get('extmetadata',{})
                desc=(meta.get('ImageDescription',{}).get('value','')+' '+meta.get('ObjectName',{}).get('value','')).lower()
                plain=re.sub('<[^>]+>',' ',desc)
                hay=title+' '+plain
                if any(b in hay for b in blocked): continue
                if not any(a in hay for a in aliases): continue
                url=info.get('thumburl') or info.get('url')
                if not url: continue
                ext=os.path.splitext(url.split('?')[0])[1].lower()
                if ext not in ('.jpg','.jpeg','.png','.webp'): continue
                key=hashlib.md5(url.encode()).hexdigest()[:12]; dest=WORK/f'commons_{key}{ext}'
                if not dest.exists():
                    rr=requests.get(url,headers={'User-Agent':'DouyinAIVideoBot/1.0'},timeout=50); rr.raise_for_status(); dest.write_bytes(rr.content)
                artist=meta.get('Artist',{}).get('value','Unknown')
                license_name=meta.get('LicenseShortName',{}).get('value','License not stated')
                license_url=meta.get('LicenseUrl',{}).get('value','')
                with open(WORK/'asset_attributions.txt','a',encoding='utf-8') as f:
                    f.write(f"{scene['name']} | {title} | Author: {artist} | License: {license_name} | {license_url} | {info.get('descriptionurl','')}\n")
                print(f"Matched Wikimedia Commons still for {scene['name']}: {title} [{license_name}]")
                return dest
        except Exception as e: print(f"Wikimedia Commons search failed for {scene['name']}: {e}")
    return None

async def make_tts(text,path):
    import edge_tts
    await edge_tts.Communicate(text,'zh-CN-YunxiNeural',rate='+3%',volume='+0%').save(str(path))

def ass_time(x):
    cs=max(0,int(x*100)); return f'{cs//360000}:{(cs//6000)%60:02}:{(cs//100)%60:02}.{cs%100:02}'

def make_ass(path,text,duration):
    text=text.replace('\\','\\\\').replace('{','（').replace('}','）')
    header='''[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 2\nScaledBorderAndShadow: yes\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: Default,Noto Sans CJK SC,64,&H00FFFFFF,&H000000FF,&H00101828,&H90000000,1,0,1,3,2,2,80,80,250,1\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n'''
    Path(path).write_text(header+f'Dialogue: 0,{ass_time(0.15)},{ass_time(max(0.3,duration-0.12))},Default,,0,0,0,,{text}\n',encoding='utf-8')

def make_fallback(path,duration,idx):
    colors=['03152b','041d36','06243c','03182f','051b32']
    c=colors[idx%len(colors)]
    run(['ffmpeg','-y','-f','lavfi','-i',f'color=c=#{c}:s={W}x{H}:r={FPS}:d={duration}','-vf','noise=alls=10:allf=t+u,format=yuv420p','-an','-c:v','libx264','-preset','veryfast','-crf','23',str(path)])

def main():
    lines=doubao_lines(); used=set(); segments=[]; wavs=[]; total_audio=0.0
    for i,scene in enumerate(SCENES):
        print(f"Scene {i+1}/{len(SCENES)}: {scene['q']}")
        audio_mp3=WORK/f'audio_{i}.mp3'; audio_wav=WORK/f'audio_{i}.wav'
        asyncio.run(make_tts(lines[i],audio_mp3))
        # Normalize each TTS clip to PCM WAV before joining, avoiding MP3 delay/padding gaps.
        run(['ffmpeg','-y','-i',str(audio_mp3),'-vn','-ac','1','-ar','44100','-c:a','pcm_s16le',str(audio_wav)])
        dur=probe_duration(audio_wav); total_audio += dur; wavs.append(audio_wav)
        source=pixabay_video(scene,used)
        still=None if source else pixabay_image(scene)
        if not source and not still:
            still=commons_image(scene)
        ass=WORK/f'sub_{i}.ass'; make_ass(ass,lines[i],dur)
        out=WORK/f'scene_{i}.mp4'
        if source:
            vf=f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},setsar=1,ass={ass.as_posix()},fade=t=in:st=0:d=0.18,fade=t=out:st={max(0.1,dur-0.18):.3f}:d=0.18"
            try:
                run(['ffmpeg','-y','-stream_loop','-1','-i',str(source),'-vf',vf,'-an','-t',f'{dur:.6f}','-c:v','libx264','-preset','veryfast','-crf','21','-r',str(FPS),'-pix_fmt','yuv420p','-video_track_timescale','25000',str(out)])
            except Exception as e:
                print('Clip processing fallback:',e); source=None
        if not source and still:
            vf=f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},zoompan=z='min(zoom+0.0008,1.08)':d=1:s={W}x{H}:fps={FPS},ass={ass.as_posix()},fade=t=in:st=0:d=0.18,fade=t=out:st={max(0.1,dur-0.18):.3f}:d=0.18"
            run(['ffmpeg','-y','-loop','1','-i',str(still),'-vf',vf,'-an','-t',f'{dur:.6f}','-c:v','libx264','-preset','veryfast','-crf','22','-r',str(FPS),'-pix_fmt','yuv420p',str(out)])
        if not source and not still:
            print(f"No verified asset for {scene['name']}; using neutral deep-sea fallback instead of unrelated footage")
            bg=WORK/f'bg_{i}.mp4'; make_fallback(bg,dur,i)
            vf=f"ass={ass.as_posix()},fade=t=in:st=0:d=0.18,fade=t=out:st={max(0.1,dur-0.18):.3f}:d=0.18"
            run(['ffmpeg','-y','-i',str(bg),'-vf',vf,'-an','-t',f'{dur:.6f}','-c:v','libx264','-preset','veryfast','-crf','22','-r',str(FPS),'-pix_fmt','yuv420p','-video_track_timescale','25000',str(out)])
        segments.append(out)

    video_list=WORK/'video_concat.txt'
    video_list.write_text(''.join(f"file '{p.resolve().as_posix()}'\n" for p in segments),encoding='utf-8')
    video_only=WORK/'video_only.mp4'
    run(['ffmpeg','-y','-f','concat','-safe','0','-i',str(video_list),'-an','-vf',f'fps={FPS},setsar=1','-c:v','libx264','-preset','veryfast','-crf','21','-pix_fmt','yuv420p','-movflags','+faststart',str(video_only)])

    audio_list=WORK/'audio_concat.txt'
    audio_list.write_text(''.join(f"file '{p.resolve().as_posix()}'\n" for p in wavs),encoding='utf-8')
    joined_wav=WORK/'joined_audio.wav'
    run(['ffmpeg','-y','-f','concat','-safe','0','-i',str(audio_list),'-c:a','pcm_s16le',str(joined_wav)])

    final=OUT/f"deepsea_v5_0_{time.strftime('%Y%m%d_%H%M%S')}.mp4"
    # Audio timeline is authoritative. Clone the final video frame and pad audio for tiny rounding differences.
    run(['ffmpeg','-y','-i',str(video_only),'-i',str(joined_wav),'-filter_complex',
         '[0:v]tpad=stop_mode=clone:stop_duration=2[v];[1:a]apad[a]',
         '-map','[v]','-map','[a]','-t',f'{total_audio:.6f}',
         '-c:v','libx264','-preset','veryfast','-crf','21','-r',str(FPS),
         '-c:a','aac','-b:a','160k','-ar','44100','-pix_fmt','yuv420p','-movflags','+faststart',str(final)])

    if MUSIC_URL:
        try:
            music=WORK/'music.mp3'; rr=requests.get(MUSIC_URL,timeout=40); rr.raise_for_status(); music.write_bytes(rr.content)
            mixed=WORK/'mixed.mp4'
            run(['ffmpeg','-y','-i',str(final),'-stream_loop','-1','-i',str(music),
                 '-filter_complex','[1:a]volume=0.10[bg];[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2,apad[a]',
                 '-map','0:v','-map','[a]','-t',f'{total_audio:.6f}','-c:v','copy','-c:a','aac','-b:a','160k','-movflags','+faststart',str(mixed)])
            mixed.replace(final)
        except Exception as e: print('Music skipped:',e)
    print('VIDEO_READY:',final)
    print('ASSET_POLICY: Pixabay video/photo + Wikimedia Commons still fallback; subject metadata validation; see work/asset_attributions.txt')

if __name__=='__main__': main()
