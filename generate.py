import os, re, json, time, random, subprocess, asyncio
from pathlib import Path
import requests

OUT = Path('output'); WORK = Path('work')
OUT.mkdir(exist_ok=True); WORK.mkdir(exist_ok=True)
W, H, FPS = 1080, 1920, 25
PIXABAY_KEY = os.getenv('PIXABAY_API_KEY', '').strip()
DOUBAO_KEY = os.getenv('DOUBAO_API_KEY', '').strip()
DOUBAO_MODEL = os.getenv('DOUBAO_MODEL', 'doubao-seed-2-2-turbo-261215').strip()
MUSIC_URL = os.getenv('MUSIC_URL', '').strip()

# Ten tightly themed scenes. Pixabay tags are only a metadata filter, not visual AI recognition.
SCENES = [
 {'q':'bioluminescent jellyfish dark underwater', 'terms':['jellyfish','bioluminescent'], 'line':'在阳光无法抵达的深海，发光生物点亮了无边的黑暗。'},
 {'q':'transparent jellyfish deep ocean underwater', 'terms':['jellyfish','underwater'], 'line':'透明的水母随着海流缓缓漂浮，身体仿佛由光与水组成。'},
 {'q':'deep sea anglerfish underwater', 'terms':['anglerfish','deep sea fish'], 'line':'鮟鱇鱼头顶的发光诱饵，是它在黑暗中等待猎物的信号。'},
 {'q':'bioluminescent deep sea fish', 'terms':['bioluminescent','deep sea fish'], 'line':'一些深海鱼能够自行发光，用微弱光芒寻找同伴或吸引猎物。'},
 {'q':'deep sea hydrothermal vent underwater', 'terms':['hydrothermal','vent'], 'line':'海底热液喷口不断释放矿物质，周围形成了独特的生命世界。'},
 {'q':'ROV deep ocean exploration submarine', 'terms':['rov','submarine','deep sea'], 'line':'深潜器将摄像机带入人类难以抵达的海底，记录未知的景象。'},
 {'q':'deep sea octopus underwater', 'terms':['octopus','underwater'], 'line':'深海章鱼善于隐藏身形，在岩石与阴影之间悄然移动。'},
 {'q':'deep sea sea cucumber underwater', 'terms':['sea cucumber','deep sea'], 'line':'海底也有缓慢移动的生物，它们参与着深海生态的循环。'},
 {'q':'deep sea shrimp underwater dark', 'terms':['deep sea','shrimp'], 'line':'在极端环境中，小型甲壳动物依然找到适合自己的生存方式。'},
 {'q':'deep ocean bioluminescence dark underwater', 'terms':['bioluminescent','underwater','deep sea'], 'line':'深海仍有许多谜团，每一次探索都让我们更接近海洋的秘密。'},
]
BAD = {'person','people','man','woman','human','portrait','face','glasses','beach','shore','coast','landscape','mountain','river','waterfall','lake','forest','sky','sunset','boat','ship','aquarium','aquariums','coral reef','reef','swimming pool','snorkeling','scuba diver'}

def run(cmd):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if p.returncode:
        raise RuntimeError(p.stderr[-3000:])
    return p.stdout.strip()

def probe_duration(path):
    s = run(['ffprobe','-v','error','-show_entries','format=duration','-of','default=noprint_wrappers=1:nokey=1',str(path)])
    return max(0.5, float(s))

def doubao_lines():
    fallback=[s['line'] for s in SCENES]
    if not DOUBAO_KEY: return fallback
    prompt='请写10句中文深海纪录片旁白，每句约18至30个汉字，依次对应：发光水母、透明水母、鮟鱇鱼、发光深海鱼、海底热液喷口、深潜器、深海章鱼、海参、深海虾、深海未知。只返回JSON字符串数组。'
    try:
        r=requests.post('https://ark.cn-beijing.volces.com/api/v3/responses',headers={'Authorization':f'Bearer {DOUBAO_KEY}','Content-Type':'application/json'},json={'model':DOUBAO_MODEL,'input':prompt},timeout=45)
        r.raise_for_status(); data=r.json(); out=''
        for item in data.get('output',[]):
            for c in item.get('content',[]):
                if c.get('type') in ('output_text','text'): out += c.get('text','')
        m=re.search(r'\[[\s\S]*\]',out); arr=json.loads(m.group(0)) if m else []
        if len(arr)>=10: return [str(x).strip() for x in arr[:10]]
    except Exception as e: print('Doubao fallback:',e)
    return fallback

def pixabay_video(scene, used):
    if not PIXABAY_KEY: return None
    try:
        r=requests.get('https://pixabay.com/api/videos/',params={'key':PIXABAY_KEY,'q':scene['q'],'per_page':50,'safesearch':'true','order':'popular'},timeout=30)
        r.raise_for_status(); hits=r.json().get('hits',[]); random.shuffle(hits)
        for hit in hits:
            if hit.get('id') in used: continue
            tags={x.strip().lower() for x in hit.get('tags','').split(',')}
            tag_text=' '.join(tags)
            if any(bad in tag_text for bad in BAD): continue
            if not any(any(term in t for t in tags) for term in scene['terms']): continue
            vids=hit.get('videos',{}); choice=vids.get('large') or vids.get('medium') or vids.get('small')
            if not choice or choice.get('width',0)<480 or not choice.get('url'): continue
            dest=WORK/f"clip_{hit['id']}.mp4"
            if not dest.exists():
                v=requests.get(choice['url'],timeout=75); v.raise_for_status(); dest.write_bytes(v.content)
            used.add(hit['id']); return dest
    except Exception as e: print('Pixabay search failed:',e)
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
        ass=WORK/f'sub_{i}.ass'; make_ass(ass,lines[i],dur)
        out=WORK/f'scene_{i}.mp4'
        if source:
            vf=f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},setsar=1,ass={ass.as_posix()},fade=t=in:st=0:d=0.18,fade=t=out:st={max(0.1,dur-0.18):.3f}:d=0.18"
            try:
                run(['ffmpeg','-y','-stream_loop','-1','-i',str(source),'-vf',vf,'-an','-t',f'{dur:.6f}','-c:v','libx264','-preset','veryfast','-crf','21','-r',str(FPS),'-pix_fmt','yuv420p','-video_track_timescale','25000',str(out)])
            except Exception as e:
                print('Clip processing fallback:',e); source=None
        if not source:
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

    final=OUT/f"deepsea_v4_6_{time.strftime('%Y%m%d_%H%M%S')}.mp4"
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

if __name__=='__main__': main()

