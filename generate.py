import os, re, json, time, random, subprocess, requests, asyncio
from pathlib import Path

OUT = Path('output'); WORK = Path('work')
OUT.mkdir(exist_ok=True); WORK.mkdir(exist_ok=True)
W, H, FPS = 1080, 1920, 25
PIXABAY_KEY = os.getenv('PIXABAY_API_KEY', '').strip()
DOUBAO_KEY = os.getenv('DOUBAO_API_KEY', '').strip()
DOUBAO_MODEL = os.getenv('DOUBAO_MODEL', 'doubao-seed-2-2-turbo-261215').strip()
MUSIC_URL = os.getenv('MUSIC_URL', '').strip()

# Each scene has its own visual subject and matching narration.
SCENES = [
    {'q':'deep sea jellyfish underwater dark ocean', 'terms':['jellyfish','deep sea','underwater','ocean'], 'line':'在阳光无法抵达的深海，生命依然以令人惊叹的方式发光。'},
    {'q':'bioluminescent jellyfish deep ocean', 'terms':['jellyfish','bioluminescent','deep sea'], 'line':'有些水母身体近乎透明，却能在黑暗中展现梦幻般的光芒。'},
    {'q':'deep sea anglerfish underwater', 'terms':['anglerfish','deep sea fish','deep sea','underwater'], 'line':'鮟鱇鱼头顶的发光诱饵，是它在黑暗世界里的狩猎信号。'},
    {'q':'deep ocean glowing fish underwater', 'terms':['deep sea fish','glowing fish','underwater','ocean'], 'line':'许多深海鱼拥有发光器官，用微光交流，也用微光寻找猎物。'},
    {'q':'underwater hydrothermal vent deep sea', 'terms':['hydrothermal','vent','deep sea','underwater'], 'line':'在海底热液喷口附近，滚烫的矿物质为独特生态系统提供能量。'},
    {'q':'deep sea submarine underwater exploration', 'terms':['submarine','rov','underwater','deep sea'], 'line':'人类乘坐深潜器探索这里，每一次下潜都可能带来新的发现。'},
    {'q':'deep sea octopus underwater dark', 'terms':['octopus','deep sea','underwater'], 'line':'章鱼能够改变身体颜色与姿态，在复杂环境中悄然隐藏自己。'},
    {'q':'deep ocean bioluminescence underwater', 'terms':['bioluminescent','deep sea','underwater','ocean'], 'line':'深海仍有太多未知。那些微弱的光，提醒我们地球远比想象中神秘。'},
]
BAD = {'person','people','man','woman','human','portrait','face','glasses','beach','shore','coast','landscape','mountain','river','waterfall','lake','forest','sky','sunset','boat','ship','surfing','swimming pool'}


def run(cmd):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if p.returncode:
        raise RuntimeError(p.stderr[-2500:])
    return p.stdout.strip()

def probe_duration(path):
    s = run(['ffprobe','-v','error','-show_entries','format=duration','-of','default=noprint_wrappers=1:nokey=1',str(path)])
    return max(1.0, float(s))

def doubao_lines():
    if not DOUBAO_KEY: return [s['line'] for s in SCENES]
    prompt = '请用中文为一条深海纪录片短视频写8句旁白。每句约20至35个汉字，依次对应：发光水母、透明水母、鮟鱇鱼、发光深海鱼、海底热液喷口、深潜器、深海章鱼、深海未知。只返回JSON数组，不要标题。'
    try:
        r = requests.post('https://ark.cn-beijing.volces.com/api/v3/responses', headers={'Authorization':f'Bearer {DOUBAO_KEY}','Content-Type':'application/json'}, json={'model':DOUBAO_MODEL,'input':prompt}, timeout=45)
        r.raise_for_status(); data=r.json()
        text_out=''
        for item in data.get('output',[]):
            for c in item.get('content',[]):
                if c.get('type') in ('output_text','text'): text_out += c.get('text','')
        m=re.search(r'\[[\s\S]*\]', text_out)
        arr=json.loads(m.group(0)) if m else []
        if len(arr)>=8: return [str(x).strip() for x in arr[:8]]
    except Exception as e: print('Doubao fallback:',e)
    return [s['line'] for s in SCENES]

def pixabay_video(scene, used):
    if not PIXABAY_KEY: return None
    try:
        r=requests.get('https://pixabay.com/api/videos/',params={'key':PIXABAY_KEY,'q':scene['q'],'per_page':35,'safesearch':'true','order':'popular'},timeout=30)
        r.raise_for_status()
        hits=r.json().get('hits',[])
        random.shuffle(hits)
        for hit in hits:
            tags={x.strip().lower() for x in hit.get('tags','').split(',')}
            title=(hit.get('tags','')+' '+hit.get('user','')).lower()
            if hit.get('id') in used: continue
            if any(any(bad in t for bad in BAD) for t in tags): continue
            if not any(any(term in t or term in title for t in tags) for term in scene['terms']): continue
            videos=hit.get('videos',{})
            choice=videos.get('large') or videos.get('medium') or videos.get('small')
            if not choice or choice.get('width',0)<480: continue
            url=choice.get('url')
            if not url: continue
            dest=WORK/f"clip_{hit['id']}.mp4"
            if not dest.exists():
                v=requests.get(url,timeout=60); v.raise_for_status(); dest.write_bytes(v.content)
            used.add(hit['id']); return dest
    except Exception as e: print('Pixabay search failed:',e)
    return None

async def make_tts(text, path):
    import edge_tts
    communicate=edge_tts.Communicate(text, 'zh-CN-YunxiNeural', rate='+3%', volume='+0%')
    await communicate.save(str(path))

def make_ass(path, text, duration):
    # ASS bottom-safe subtitle; escape braces and backslashes.
    text=text.replace('\\','\\\\').replace('{','（').replace('}','）')
    header='''[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 2\nScaledBorderAndShadow: yes\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: Default,Noto Sans CJK SC,56,&H00FFFFFF,&H000000FF,&H00101828,&H90000000,1,0,3,2,0,2,90,90,285,1\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n'''
    end=max(1.0,duration-0.15)
    def ts(x):
        cs=int(x*100); return f'{cs//360000}:{(cs//6000)%60:02}:{(cs//100)%60:02}.{cs%100:02}'
    Path(path).write_text(header+f'Dialogue: 0,{ts(0.1)},{ts(end)},Default,,0,0,0,,{text}\n',encoding='utf-8')

def make_fallback(path, duration, idx):
    # Deep-ocean dark blue animated background, never substitutes unrelated stock footage.
    color=['03152b','041d36','06243c','03182f'][idx%4]
    run(['ffmpeg','-y','-f','lavfi','-i',f'color=c=#{color}:s={W}x{H}:r={FPS}:d={duration}',
         '-vf',f"noise=alls=12:allf=t+u,drawbox=x=0:y=0:w=iw:h=ih:color=0x001020@0.18:t=fill,format=yuv420p",
         '-an','-c:v','libx264','-preset','veryfast','-crf','23',str(path)])

def main():
    lines=doubao_lines(); used=set(); segments=[]
    for i,scene in enumerate(SCENES):
        print(f"Scene {i+1}/8: {scene['q']}")
        audio=WORK/f'audio_{i}.mp3'; asyncio.run(make_tts(lines[i],audio))
        dur=probe_duration(audio)+0.45
        source=pixabay_video(scene,used)
        ass=WORK/f'sub_{i}.ass'; make_ass(ass,lines[i],dur)
        out=WORK/f'scene_{i}.mp4'
        if source:
            vf=f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},setsar=1,fade=t=in:st=0:d=0.25,fade=t=out:st={max(0.1,dur-0.25):.2f}:d=0.25,ass={ass.as_posix()}"
            cmd=['ffmpeg','-y','-stream_loop','-1','-i',str(source),'-i',str(audio),'-t',f'{dur:.2f}','-vf',vf,'-af','afade=t=in:st=0:d=0.12,afade=t=out:st='+f'{max(0.1,dur-0.2):.2f}'+':d=0.2','-shortest','-c:v','libx264','-preset','veryfast','-crf','21','-c:a','aac','-b:a','160k','-pix_fmt','yuv420p',str(out)]
            try: run(cmd)
            except Exception as e:
                print('Clip processing fallback:',e); source=None
        if not source:
            bg=WORK/f'bg_{i}.mp4'; make_fallback(bg,dur,i)
            vf=f"ass={ass.as_posix()},fade=t=in:st=0:d=0.25,fade=t=out:st={max(0.1,dur-0.25):.2f}:d=0.25"
            run(['ffmpeg','-y','-i',str(bg),'-i',str(audio),'-t',f'{dur:.2f}','-vf',vf,'-c:v','libx264','-preset','veryfast','-crf','22','-c:a','aac','-shortest','-pix_fmt','yuv420p',str(out)])
        segments.append(out)
    concat=WORK/'concat.txt'
    concat.write_text(''.join(f"file '{p.resolve().as_posix()}'\n" for p in segments),encoding='utf-8')
    final=OUT/f"deepsea_v4_4_{time.strftime('%Y%m%d_%H%M%S')}.mp4"
    run(['ffmpeg','-y','-f','concat','-safe','0','-i',str(concat),'-c','copy',str(final)])
    if MUSIC_URL:
        try:
            music=WORK/'music.mp3'; rr=requests.get(MUSIC_URL,timeout=40); rr.raise_for_status(); music.write_bytes(rr.content)
            mixed=WORK/'mixed.mp4'
            run(['ffmpeg','-y','-i',str(final),'-stream_loop','-1','-i',str(music),'-filter_complex','[1:a]volume=0.12[bg];[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2[a]','-map','0:v','-map','[a]','-c:v','copy','-c:a','aac','-shortest',str(mixed)])
            mixed.replace(final)
        except Exception as e: print('Music skipped:',e)
    print('VIDEO_READY:',final)

if __name__=='__main__': main()
