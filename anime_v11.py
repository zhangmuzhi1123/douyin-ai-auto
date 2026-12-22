"""凡尘仙骨 B 试播。python anime_v11.py 1 [--offline]"""
import argparse
import base64
import json
import math
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

# speaker | timed subtitle | shot direction
STORIES = [
"""兄|师弟，你的灵骨，我收下了！|a glowing ivory bone flies from a cliff into a black gauntlet, lightning strikes
林|等等，我的手……还能动？|closeup of trembling open hands in rain
林|这道疤，是我十六岁留下的。|thin crescent scar across left palm
旁|林辰一抬头，铜钟刚响了三声。|bronze bell swinging over mountain temple
林|三声钟响，今夜开禁地。|Lin staring up at a distant gate
林|就是今晚，师兄夺了我的灵骨！|memory of Shen holding a glowing bone
旁|门外，熟悉的脚步声停了。|wet boots stop on wooden porch
兄|师弟，师父叫你去趟禁地。|Shen at an open door holding a lantern
林|好啊。师兄，你怎么没带剑？|Lin smiling sideways
兄|接自己人，带什么剑？|Shen concealing one hand behind his back
旁|林辰低头，看见一滴水悬在半空。|single suspended raindrop reflecting lantern
林|前世他拔剑时，雨也停过。|sword blade among frozen raindrops
旁|掌心的玉印突然烫得发红。|crimson jade seal glowing on palm
林|这玉印上……怎么有两道命纹？|two red spirals on jade
旁|第二个重生的人，就站在门外。|Shen silhouette in doorway red eyes""",
"""兄|上辈子，你可没问过我的剑。|a steel sword bursts through a wooden door in a shower of splinters
林|你也记得诛仙台？|Lin startled under lantern light
兄|记得。你死后，我只多活了半刻。|Shen looking down at his chest
旁|师兄解开衣领，露出一道掌印。|dark handprint above collarbone
林|这是师父的碎心掌！|Lin recoiling in shock
兄|他要的从来都是两条命。|Shen holds up two jade tokens
兄|你若不信，看看你的令牌背面。|black jade token between fingers
旁|林辰将令牌贴近烛火。|token above candle flame
林|火里怎么会有我的影子？|Lin miniature silhouette inside fire
兄|捏碎它，看看谁会喊疼。|Shen pointing down at a token
旁|咔嚓一声，令牌裂成两半。|jade breaking into two halves
旁|门外忽然传来一声惨叫。|shadows recoiling on paper windows
林|谁在那里？|Lin rushing onto porch
旁|雨里跪着一个人，穿着他的旧衣。|kneeling double in blue robes seen from behind
林|那张脸……怎么跟我一模一样？|mirror image of Lin kneeling in rain""",
"""替|别让他碰你！他在借你的命！|a glowing red thread snaps taut between two identical young swordsmen
旁|两个林辰，同时指向了师兄。|two identical blue sleeves pointing at Shen
兄|玉印只能认一个主人。|Shen lifting a red seal
兄|谁敢把手按上去？|glowing jade on stone table
林|慢着。你说你是我？|Lin narrowing eyes
林|那你说，娘临走前给了我什么？|Lin fingers holding a cloth pouch
替|一枚玉印，和半卷剑谱。|kneeling Lin points at jade
林|错。是一碗面。|Lin quietly smiling
旁|林辰拔剑，却没刺向那个假货。|Lin drawing a sword
兄|你砍我的影子做什么！|Shen terrified looking down
林|师兄，雨水穿过了你的身子。|raindrops passing through ghostly Shen
林|可你的影子，却在水里留下脚印。|black shadow with ripples beneath boots
旁|剑锋落下，黑影里滚出一串佛珠。|broken prayer beads scatter across wet stone
林|师父，您还要藏多久？|Lin facing an empty shrine
旁|禁地深处，千百个林辰睁开了眼。|endless rows of identical blue robed Lin clones opening glowing eyes"""]
TITLES = ['雨夜重生', '第二条命', '影子的脚印']
CAST = {'林':'Yunxi', '兄':'Yunyang', '旁':'Xiaoxiao', '替':'Yunjian'}
STYLE = ('Vertical 9:16 Chinese xianxia ink manhua, teal night rain, amber lantern, '
         'center composition, same ancient mountain temple. Lin wears indigo robes, '
         'black high ponytail tied with a red ribbon. Shen wears white robes, silver crown, '
         'black gloves. Only show subjects named in this shot. No text or watermark. ')
ARK = 'https://ark.cn-beijing.volces.com/api/v3/contents/generations/tasks'

def request(url, token, data=None):
    req = urllib.request.Request(url, None if data is None else json.dumps(data).encode(),
        {'Authorization':'Bearer '+token,'Content-Type':'application/json'})
    with urllib.request.urlopen(req, timeout=150) as res:
        return res.read()

def budget():
    costs = [int(os.environ[k]) for k in ('VIDEO_MAX_FEN','OTHER_MAX_FEN')]
    if min(costs) < 0 or not 0 < costs[0] <= sum(costs) <= 500:
        raise ValueError('每集总预算须在500分以内，视频费用必须为正')
    return sum(costs)

def action(ep, prompt):
    # Explicit recovery only polls an existing task. Never retry a POST.
    task = os.getenv('RECOVER_TASK','').strip()
    if not task and os.getenv('PAID') != 'true':
        return None
    token = os.environ['ARK_API_KEY'].strip()
    if not token:
        raise ValueError('Missing ARK_API_KEY')
    if not task:
        total = budget()
        model = os.environ['VIDEO_MODEL'].strip()
        if not model or os.environ['GITHUB_REF'] != 'refs/heads/main':
            raise ValueError('Check VIDEO_MODEL and main branch')
        payload = dict(model=model, duration=5, ratio='9:16', resolution='720p',
                       content=[dict(type='text',text=prompt+' Fast continuous action, single shot.')])
        # Atomic one-time reservation across runs. Fail closed on any GitHub error.
        ref = f'refs/tags/v11-budget-ep{ep}'
        request('https://api.github.com/repos/'+os.environ['GITHUB_REPOSITORY']+'/git/refs',
                os.environ['GH_TOKEN'], dict(ref=ref,sha=os.environ['GITHUB_SHA']))
        print('Reserved',ref,total,'fen. No automatic resubmission.',flush=True)
        task = json.loads(request(ARK, token, payload))['id']
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,128}',task):
        raise ValueError('Invalid task id')
    Path('task.txt').write_text(task)
    for _ in range(90):
        info = json.loads(request(ARK+'/'+task,token))
        if info['status']=='succeeded':
            url = info['content']['video_url']
            if not url.startswith('https://'):
                raise ValueError('Expected HTTPS')
            with urllib.request.urlopen(url,timeout=120) as res:
                Path('action.mp4').write_bytes(res.read())
            if probe('action.mp4') < 4.8:
                raise ValueError('Short clip')
            return 'action.mp4'
        if info['status'] in ('failed','cancelled','expired'):
            raise RuntimeError('Task failed')
        time.sleep(10)
    raise TimeoutError('Recover with task id')

def run(*args):
    subprocess.run(args,check=True,timeout=240)

def ff(*args):
    run('ffmpeg','-loglevel','error','-y',*args)

def probe(path):
    return float(subprocess.check_output(['ffprobe','-v','error','-show_entries',
        'format=duration','-of','csv=p=0',path]))

def picture(prompt, path):
    from PIL import Image
    account = os.environ['CLOUDFLARE_ACCOUNT_ID']
    raw = request(f'https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/@cf/black-forest-labs/flux-1-schnell',
                  os.environ['CLOUDFLARE_API_TOKEN'],dict(prompt=prompt))
    if raw.lstrip().startswith(b'{'):
        raw = base64.b64decode(json.loads(raw)['result']['image'].split(',')[-1])
    Path(path).write_bytes(raw)
    with Image.open(path) as im:
        im.verify()

def stamp(frame):
    seconds,ms = divmod(frame*40,1000)
    return f'00:{seconds//60:02}:{seconds%60:02},{ms:03}'

def main(ep,offline):
    folder = Path('offline' if offline else 'output') / f'v11-ep{ep}'
    folder.mkdir(parents=True,exist_ok=True)
    os.chdir(folder)
    shots = [s.split('|') for s in STORIES[ep-1].splitlines()]
    assert len(shots)==15
    w,h = (180,320) if offline else (1080,1920)
    Path('story.txt').write_text(TITLES[ep-1]+'\n'+STORIES[ep-1])
    # Complete still images and voices before any paid request.
    for i,(who,line,scene) in enumerate(shots):
        print('Shot',i+1,who,line,flush=True)
        if offline:
            ff('-f','lavfi','-i',f'testsrc2=size={w}x{h}','-frames:v','1',f'{i}.png')
            ff('-f','lavfi','-i',f'sine=frequency={300+i*20}:duration=0.6',f'{i}.mp3')
        else:
            picture(STYLE+scene,f'{i}.png')
            for attempt in range(2):
                try:
                    run('edge-tts','--voice','zh-CN-'+CAST[who]+'Neural','--text',line,
                        '--write-media',f'{i}.mp3')
                    probe(f'{i}.mp3')
                    break
                except (subprocess.SubprocessError,ValueError):
                    if attempt: raise
                    time.sleep(3)
    movie = None
    if not offline:
        try:
            movie = action(ep,STYLE+shots[0][2])
        except Exception as error:
            print('::warning::Action unavailable, using still. Check reservation and billing before recovery.',
                  type(error).__name__,getattr(error,'code',''))
    pos = 0
    subtitles,files = [],[]
    for i,(_,line,_) in enumerate(shots):
        frames = math.ceil((probe(f'{i}.mp3')+0.28)*25)
        if i==0 and movie:
            frames = max(125,frames)
        duration = str(frames/25)
        scale = f'scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1'
        if i==0 and movie:
            source = movie
            vf = scale+',fps=25,tpad=stop_mode=clone:stop_duration='+duration
        else:
            source = f'{i}.png'
            z = ['1+0.14*on/'+str(frames),'1.14-0.14*on/'+str(frames),'1.12'][i%3]
            x = '(iw-iw/zoom)*'+('on/'+str(frames) if i%3==2 else '0.5')
            vf = scale+f",zoompan=z='{z}':x='{x}':y='(ih-ih/zoom)/2':d={frames}:s={w}x{h}:fps=25"
        ff('-i',source,'-i',f'{i}.mp3','-map','0:v','-map','1:a','-vf',vf,
           '-af','aresample=48000,apad','-ac','1','-t',duration,'-pix_fmt','yuv420p',
           '-c:v','libx264','-preset','veryfast','-c:a','pcm_s16le',f'{i}.mkv')
        files.append(f"file '{i}.mkv'")
        subtitles.append(f'{i+1}\n{stamp(pos)} --> {stamp(pos+frames)}\n{line}\n\n')
        pos += frames
    Path('list.txt').write_text('\n'.join(files))
    Path('sub.srt').write_text(''.join(subtitles))
    style = 'FontName=Noto Sans CJK SC,Fontsize=11,Outline=1,MarginV=48,MarginR=26,MarginL=14'
    ff('-f','concat','-safe','1','-i','list.txt','-vf',f"subtitles=sub.srt:force_style='{style}'",
       '-c:v','libx264','-preset','veryfast','-crf','19','-c:a','aac','-movflags','+faststart','check.mp4')
    if abs(probe('check.mp4')-pos/25)>0.15:
        raise ValueError('Timeline mismatch')
    Path('result.json').write_text(json.dumps(dict(episode=ep,seconds=pos/25,
        offline=offline,video_intro=bool(movie),shots=len(files))))
    Path('check.mp4').replace(f'EP{ep}.mp4')

if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('episode',type=int,choices=[1,2,3])
    parser.add_argument('--offline',action='store_true')
    args = parser.parse_args()
    main(args.episode,args.offline)
