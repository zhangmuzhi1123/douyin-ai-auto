"""凡尘仙骨 V11.1 B 试播。python anime_v11.py 1 [--offline]"""
import argparse
import tempfile
import motion_v114 as motion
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
VERSION = '11.4'
STYLE = ('Chinese xianxia ink manhua, vertical panel, teal shadows, amber rim light, '
         'rainy night, sharp brushwork, central subject, clean unlettered illustration.')
PORTRAITS = {
    'lin': ('1boy, solo, male swordsman, strong jaw, thick black brows, determined dark eyes, '
            'black ponytail, red ribbon, ancient Chinese navy hanfu, high blue silk collar, '
            'medium portrait, looking right, night, blue rim light. ', 17161),
    'shen': ('1man, solo, male swordsman, sharp angular chin, ancient Chinese white silk hanfu, gold trim, '
             'narrow eyes, black topknot under small silver crown, white robes with black trim, '
             'looking left, medium portrait, dark doorway. ', 28272)
}
# One subject per insert. Only actual portrait shots include the actor description.
PANELS = [
    ['A black gauntlet snatching one radiant ivory spirit bone above a cliff, forked lightning',
     'First person view of trembling open hands, indigo sleeves, rain striking palms',
     'Extreme closeup of one left palm, distinct crescent scar across its center',
     'Huge ancient bronze temple bell swinging on a wooden beam, clapper visible, empty belfry',
     'lin', 'A radiant ivory bone clenched in a black glove, red flashback, blurred abyss',
     'Ground level, wet black boots stopping on a wooden porch, puddle splashing',
     'shen', 'lin', 'Black gloved hand concealed behind a white sleeve beside an empty sword belt',
     'Macro of ONE spherical water droplet hovering in midair with an upside down lantern reflection',
     'Polished sword blade half drawn from a scabbard surrounded by suspended droplets',
     'Open palm supporting a small translucent jade seal glowing crimson, red light spills onto fingers',
     'Extreme macro of jade seal surface engraved with exactly two glowing crimson spiral sigils side by side',
     'Backlit male silhouette in long white hanfu standing outside a temple doorway, ominous shadow, rain'],
    ['Steel sword thrusting through a wooden door, flying splinters', 'lin','shen',
     'Closeup of a dark palm-shaped bruise at a white robe collar, cropped below chin',
     'lin','Two black jade tokens lying side by side in a black glove',
     'Closeup of engraved back of a black jade token between gloved fingers',
     'Dark jade token held just above a candle flame',
     'Macro of a tiny dark ponytailed silhouette inside a bright candle flame',
     'shen','Black jade token shattering into two halves on stone',
     'A distorted shadow falling against translucent paper windows',
     'Wet porch seen through a suddenly opened door',
     'Back view only, kneeling figure with black ponytail and red tie in rain soaked indigo robes',
     'lin'],
    ['Crimson thread pulled taut between two identical indigo sleeves, sparks',
     'Two identical indigo sleeves pointing toward a white robe, hands only',
     'shen','A single luminous red jade seal on wet stone table','lin',
     'Indigo sleeve and fingers clutching a worn cloth pouch',
     'A small jade seal beside half a torn sword scroll','lin',
     'Steel sword sliding free of scabbard beside indigo sleeve','shen',
     'Transparent white robe pierced by streaks of rain, silver crown, silhouette only',
     'Black shadow with deep rippling footprints in a puddle beneath floating boots',
     'Broken wooden prayer beads scattering across wet stone by a sword tip',
     'Back view only, indigo robe and black ponytail with red tie facing an empty shrine',
     'Vast dark cavern filled with hundreds of identical indigo silhouettes, rows of glowing eyes']
]

def panel(ep, i):
    key = PANELS[ep-1][i]
    if key in PORTRAITS:
        subject, seed = PORTRAITS[key]
        version = int(os.getenv('CAST_VERSION') or '1')
        if version not in (1,2,3):
            raise ValueError('Unknown cast version')
        return key, subject+STYLE, seed+1000*(version-1)
    return 'insert', key+'. Tight framing, faces outside the frame. '+STYLE, 31000+ep*100+i

def trim_voice(source, target):
    """Trim only outside speech, retaining breaths and internal dramatic pauses."""
    import array
    import sys
    import wave
    rate = 24000
    raw = subprocess.check_output(['ffmpeg','-v','error','-i',source,'-ar',str(rate),
                                   '-ac','1','-f','s16le','-'],timeout=60)
    samples = array.array('h',raw)
    if sys.byteorder != 'little':
        samples.byteswap()
    step = rate//100
    # 10 ms windows, peak near -50 dBFS. Leave 80 ms head and 120 ms tail.
    active = [p for p in range(0,len(samples),step)
              if max(map(abs,samples[p:p+step])) >= 104]
    if not active:
        raise ValueError('No audible speech in '+source)
    start = max(0,active[0]-8*step)
    end = min(len(samples),active[-1]+13*step)
    with wave.open(target,'wb') as out:
        out.setparams((1,2,rate,0,'NONE','NONE'))
        out.writeframes(raw[2*start:2*end])
    return (end-start)/rate

DREAM = 'Lykon/dreamshaper-8'
HF_DIR = Path(__file__).resolve().parent / '.hf-v114'


# SD1.5-compatible, public model repositories. Load only safetensors.
CANDIDATES = ('andite/anything-v4.0','Linaqruf/anything-v3.0',
              'stablediffusionapi/anything-v5','hakurei/waifu-diffusion',
              'stablediffusionapi/meinamix-meina-v11',DREAM)

def select_unet(api):
    for repo in CANDIDATES:
        try:
            info = api.model_info(repo)
            license_id = (info.card_data or {}).get('license','unspecified')
            print('Model:',repo,'license:',license_id,'revision:',info.sha,flush=True)
            if license_id not in ('creativeml-openrail-m','openrail','openrail++','apache-2.0'):
                continue
            files = {f.rfilename for f in info.siblings}
            weights = next((f for f in ('unet/diffusion_pytorch_model.fp16.safetensors',
                              'unet/diffusion_pytorch_model.safetensors') if f in files),None)
            if weights:
                return repo,info.sha,license_id,weights
            print('No separate safetensors UNet',repo,flush=True)
        except Exception as exc:
            print('Skipping unavailable model',repo,type(exc).__name__,flush=True)
    raise ValueError('No eligible model')


def prepare_art():
    """Download only public config and safe UNet weights. No remote inference."""
    token = os.environ.pop('HF_TOKEN','').strip() or False
    from huggingface_hub import HfApi, hf_hub_download
    api = HfApi(token=token)
    if token:
        try:
            api.whoami(token=token)
            print('HF authentication verified',flush=True)
        except Exception as exc:
            print('::warning::HF authentication unavailable:',type(exc).__name__)
            token = False
            api = HfApi(token=False)
    else:
        print('::warning::HF_TOKEN missing, public download only')
    repo,revision,license_id,weights = select_unet(api)
    for filename in ('unet/config.json',weights):
        hf_hub_download(repo,filename,revision=revision,local_dir=HF_DIR,token=token)
    (HF_DIR/'ready.json').write_text(json.dumps(dict(model=repo,revision=revision,
        license=license_id,variant='fp16' if '.fp16.' in weights else None)))
    print(repo,'weights ready',flush=True)


def local_prompt(prompt):
    subject = prompt.split('Chinese xianxia')[0].split('. Tight framing')[0]
    return ('anime screencap, '+subject+
            ', wuxia, atmospheric rain, teal and gold, ink lines, cel shading, dramatic light')


# Reuse background plates and actor portraits. Animated foregrounds carry the action.
PLATES = {0:'Thunderclouds over dark jagged mountain peaks, golden lightning, night sky',
          3:'Ancient Chinese wooden belfry, empty beams, misty mountains in distance',
          6:'Dark wooden temple steps, wet courtyard at night, paper lanterns',
          14:'Huge open temple doorway at night, strong backlight through fog, full moon'}
REUSE = {1:0,2:0,5:0,9:7,10:6,11:0,12:0,13:0}
def shot_plan(ep):
    plan = [panel(ep,i) for i in range(len(PANELS[ep-1]))]
    if ep == 1:
        for i,prompt in PLATES.items():
            plan[i] = ('insert',prompt+'. '+STYLE,plan[i][2])
        for i,src in REUSE.items():
            plan[i] = plan[src]
    return plan


class RejectedPanel(Exception):
    pass


def intertitle(ep, i):
    # Use only fixed, authored chapter text. No rejected pixels or prompts.
    heading = ('雨夜重生 玉印初醒 命纹再现','旧事重提 令牌藏魂 镜中之人','真假林辰 影中破绽 禁地千魂')[ep-1].split()[i//5]
    font = '/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc'
    vf = ('drawbox=x=66:y=88:w=588:h=1104:color=0xC2A46F@0.65:t=2,'
          'drawbox=x=350:y=216:w=20:h=20:color=0xBA4A38:t=fill,'
          f'drawtext=fontfile={font}:text=凡尘仙骨:fontsize=34:fontcolor=0xC2A46F:x=(w-tw)/2:y=284')
    for n,char in enumerate(heading):
        vf += f',drawtext=fontfile={font}:text={char}:fontsize=102:fontcolor=0xF5EACF:x=(w-tw)/2:y={381+n*132}'
    ff('-f','lavfi','-i','color=c=0x102D37:s=720x1280','-vf',vf,'-frames:v','1',f'{i}.png')


class FreeImages:
    """Only Cloudflare Free and on-runner inference. Never route to Ark."""
    def __init__(self):
        self.remote = bool(os.getenv('CLOUDFLARE_ACCOUNT_ID','').strip()
                           and os.getenv('CLOUDFLARE_API_TOKEN','').strip()
                           and os.getenv('LOCAL_ONLY') != 'true')
        self.pipe = None
        self.sources = {}

    def render(self, prompt, path, seed):
        if self.remote:
            try:
                picture(prompt,path)
                self.sources[path.name] = 'cloudflare-flux'
                return
            except (RuntimeError, urllib.error.URLError, TimeoutError, OSError, ValueError,
                    KeyError, TypeError) as exc:
                # Only provider-generated diagnostic labels may be logged.
                detail = str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__
                if 'category=content' in detail:
                    raise RejectedPanel from None
                print(f'::warning::{detail}. Using local SD for remaining panels.',flush=True)
                self.remote = False
        if self.pipe is None:
            self.pipe = local_pipeline()
        import torch
        with torch.inference_mode():
            result = self.pipe(local_prompt(prompt),
                negative_prompt='girl, woman, lipstick, modern fashion, streetwear, hoodie, sneakers, city, logo, letters, watermark, blurry, deformed, extra fingers, photo',
                height=576,width=384,num_inference_steps=4,guidance_scale=1.7,
                generator=torch.Generator(device='cpu').manual_seed(seed))
        if result.nsfw_content_detected and result.nsfw_content_detected[0]:
            raise RejectedPanel
        result.images[0].save(path,format='PNG')
        self.sources[path.name] = vars(self.pipe).get("art_model","local-sd15-lcm")


def local_pipeline():
    import sys
    print('Loading on-runner Stable Diffusion 1.5 + LCM, no hosted inference',flush=True)
    if os.getenv('GITHUB_ACTIONS') == 'true':
        run(sys.executable,'-m','pip','install','-q','--index-url',
            'https://download.pytorch.org/whl/cpu','torch==2.7.1+cpu')
        run(sys.executable,'-m','pip','install','-q','diffusers==0.35.1',
            'transformers==4.55.4','accelerate==1.10.1','peft==0.17.1',
            'huggingface-hub==0.34.4','safetensors==0.6.2','numpy==1.26.4')
    os.environ['HF_HUB_DISABLE_XET']='1'
    os.environ['HF_HUB_DOWNLOAD_TIMEOUT']='180'
    import torch
    from diffusers import StableDiffusionPipeline, LCMScheduler
    torch.set_num_threads(min(4,os.cpu_count() or 2))
    pipe = StableDiffusionPipeline.from_pretrained(
        'stable-diffusion-v1-5/stable-diffusion-v1-5',use_safetensors=True,
        torch_dtype=torch.float32)
    pipe.art_model = 'local-sd15-lcm'
    if (HF_DIR/'ready.json').exists():
        from diffusers import UNet2DConditionModel
        meta = json.loads((HF_DIR/'ready.json').read_text())
        try:
            pipe.unet = UNet2DConditionModel.from_pretrained(
                str(HF_DIR/'unet'),variant=meta['variant'],use_safetensors=True,
                local_files_only=True,torch_dtype=torch.float32)
            pipe.art_model = meta['model']+' + LCM'
            Path('model.json').write_text(json.dumps(meta,indent=2))
        except (OSError,RuntimeError,ValueError) as exc:
            print('::warning::Using base SD UNet:',type(exc).__name__)
    print('Active image model:',pipe.art_model,flush=True)
    pipe.scheduler = LCMScheduler.from_config(pipe.scheduler.config)
    pipe.load_lora_weights('latent-consistency/lcm-lora-sdv1-5',
                           weight_name='pytorch_lora_weights.safetensors',use_safetensors=True)
    pipe.fuse_lora()
    pipe.set_progress_bar_config(disable=True)
    return pipe


def still(i,prompt,seed,key,cache,images=None):
    if images is None:
        images = FreeImages()
    dest = Path(f'{i}.png')
    if key == 'insert':
        images.render(prompt,dest,seed)
        return
    from PIL import Image
    asset = cache / f'{key}-{seed}.png'
    if not asset.exists():
        images.render(prompt,asset,seed)
    images.sources[dest.name] = images.sources.get(asset.name,'portrait-cache')
    with Image.open(asset) as im:
        im.verify()
    dest.write_bytes(asset.read_bytes())

def request(url, token, data=None):
    req = urllib.request.Request(url, None if data is None else json.dumps(data).encode(),
        {'Authorization':'Bearer '+token,'Content-Type':'application/json'})
    with urllib.request.urlopen(req, timeout=150) as res:
        return res.read()

def run(*args):
    subprocess.run(args,check=True,timeout=240)

def ff(*args):
    run('ffmpeg','-loglevel','error','-y',*args)

def probe(path):
    return float(subprocess.check_output(['ffprobe','-v','error','-show_entries',
        'format=duration','-of','csv=p=0',path]))

def picture(prompt, path):
    from PIL import Image
    account = os.environ['CLOUDFLARE_ACCOUNT_ID'].strip()
    url = f'https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/@cf/black-forest-labs/flux-1-schnell'
    # Portrait IDs belong to our local cache only. Use the V11 request schema.
    for attempt in range(2):
        try:
            raw = request(url, os.environ['CLOUDFLARE_API_TOKEN'].strip(), {'prompt':prompt})
            break
        except urllib.error.HTTPError as exc:
            # Extract only predefined labels, never raw response text or credentials.
            code, reason = 'unknown', 'unspecified'
            try:
                data = json.loads(exc.read(8192))
                item = data['errors'][0]
                code = str(int(item['code']))
                message = str(item.get('message','')).lower()
                if any(t in message for t in ('free allocation','per day','daily','neurons','free tier')):
                    reason = 'daily-allocation'
                elif any(t in message for t in ('billing','balance','quota','upgrade','credit')):
                    reason = 'quota-or-billing'
                elif any(t in message for t in ('rate limit','too many requests','requests per','throttl')):
                    reason = 'rate-limit'
                else:
                    reason = next((word for word in ('authentication','permission','schema',
                        'validation','prompt','content','model','capacity','limit') if word in message),reason)
            except (ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError):
                pass
            detail = f'Cloudflare {path}: HTTP {exc.code}, code={code}, category={reason}'
            delay = (exc.headers or {}).get('Retry-After','30')
            if (attempt == 0 and exc.code == 429 and reason == 'rate-limit'
                    and re.fullmatch(r'[0-9]{1,3}',delay) and int(delay) <= 120):
                print(detail,'waiting before one retry',flush=True)
                time.sleep(max(5,int(delay)))
                continue
            raise RuntimeError(detail) from None
    if raw.lstrip().startswith(b'{'):
        raw = base64.b64decode(json.loads(raw)['result']['image'].split(',')[-1])
    Path(path).write_bytes(raw)
    with Image.open(path) as im:
        im.verify()

def stamp(frame):
    seconds,ms = divmod(frame*40,1000)
    return f'00:{seconds//60:02}:{seconds%60:02},{ms:03}'

def visitor_plate(i,images):
    print(f'Shot {i+1}: original visitor artwork over temple plate',flush=True)
    Path(f'{i}.png').write_bytes(Path('6.png').read_bytes())
    images.sources[f'{i}.png'] = 'visitor-art'


def main(ep,offline):
    cache = Path('.cast-v114').resolve()
    if not offline:
        cache.mkdir(exist_ok=True)
    folder = Path('offline' if offline else 'output') / f'v11-ep{ep}'
    folder.mkdir(parents=True,exist_ok=True)
    os.chdir(folder)
    shots = [s.split('|') for s in STORIES[ep-1].splitlines()]
    assert len(shots)==len(PANELS[ep-1])==15
    plan = shot_plan(ep)
    print(f'V{VERSION} episode {ep}',flush=True)
    Path('panels.json').write_text(json.dumps(plan,indent=2))
    Path('motion.json').write_text(json.dumps(dict(
        layers=motion.LAYERS if ep==1 else {},fps=25,ambient='rain',audio='synthesized'),indent=2))
    durations = []
    images = FreeImages()
    w,h = (180,320) if offline else (1080,1920)
    Path('story.txt').write_text(TITLES[ep-1]+'\n'+STORIES[ep-1])
    # Free-only pilot renders stills and voices without a video API.
    for i,(who,line,scene) in enumerate(shots):
        print('Shot',i+1,who,line,flush=True)
        if offline:
            ff('-f','lavfi','-i',f'testsrc2=size={w}x{h}','-frames:v','1',f'{i}.png')
            ff('-f','lavfi','-i',f'sine=frequency={300+i*20}:duration=0.6',f'{i}.mp3')
        else:
            key,prompt,seed = plan[i]
            try:
                if ep==1 and i==9 and images.sources.get('7.png')=='visitor-art':
                    visitor_plate(i,images)
                elif ep == 1 and i in REUSE and images.sources[f'{REUSE[i]}.png'] != 'review-card':
                    Path(f'{i}.png').write_bytes(Path(f'{REUSE[i]}.png').read_bytes())
                    images.sources[f'{i}.png'] = f'plate-{REUSE[i]+1}'
                else:
                    still(i,prompt,seed,key,cache,images)
            except RejectedPanel:
                if ep==1 and i in (7,9) and images.sources.get('6.png')!='review-card':
                    visitor_plate(i,images)
                else:
                    print(f'::warning::Shot {i+1} filtered. Using chapter card, review required.',flush=True)
                    intertitle(ep,i)
                    images.sources[f'{i}.png'] = 'review-card'
            print('Image source:',images.sources[f'{i}.png'],flush=True)
            Path('sources.json').write_text(json.dumps(images.sources,indent=2))
            for attempt in range(2):
                try:
                    run('edge-tts','--voice','zh-CN-'+CAST[who]+'Neural','--text',line,
                        '--write-media',f'{i}.mp3')
                    probe(f'{i}.mp3')
                    break
                except (subprocess.SubprocessError,ValueError):
                    if attempt: raise
                    time.sleep(3)
        durations.append(trim_voice(f'{i}.mp3',f'{i}.wav'))
    compose(ep,offline,images,durations,w,h)


def compose(ep,offline,images,durations,w,h):
    shots = [s.split('|') for s in STORIES[ep-1].splitlines()]
    plan = shot_plan(ep)
    Path('sources.json').write_text(json.dumps(images.sources,indent=2))
    pos = 0
    subtitles,files = [],[]
    for i,(_,line,_) in enumerate(shots):
        gap = 0.42 if i==len(shots)-1 else (0.24 if i==len(shots)-2 else 0.12)
        frames = math.ceil((durations[i]+gap)*25)
        duration = str(frames/25)
        scale = f'scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1'
        source = f'{i}.png'
        z = ['1+0.14*on/'+str(frames),'1.14-0.14*on/'+str(frames),'1.12'][i%3]
        x = '(iw-iw/zoom)*'+('on/'+str(frames) if i%3==2 else '0.5')
        if plan[i][0] in PORTRAITS and any(x[0]==plan[i][0] for x in plan[:i]):
            z = '0.20+('+z+')'
        vf = scale+f",zoompan=z='{z}':x='{x}':y='(ih-ih/zoom)/2':d={frames}:s={w}x{h}:fps=25"
        with tempfile.TemporaryDirectory() as folder:
            shadow = images.sources.get(f'{i}.png')=='visitor-art'
            motion.frames_svg(folder,ep,i,frames,min(w,720),min(h,1280),shadow)
            motion.foley(ep,i,frames)
            graph = (f'[0:v]{vf},setsar=1[base];[2:v]scale={w}:{h},format=rgba[fx];'
                     '[base][fx]overlay=shortest=1[v];'
                     '[1:a]aresample=48000,apad[speech];'
                     '[speech][3:a]amix=inputs=2:duration=shortest:normalize=0[a]')
            ff('-i',source,'-i',f'{i}.wav','-framerate','25','-i',folder+'/%04d.svg',
               '-i','effects.wav','-filter_complex',graph,'-map','[v]','-map','[a]',
               '-ac','1','-t',duration,'-pix_fmt','yuv420p','-c:v','libx264',
               '-preset','veryfast','-crf','19','-c:a','pcm_s16le',f'{i}.mkv')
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
    print(f'V{VERSION} {pos/25:.2f}s, {len(files)} shots, free-only')
    Path('result.json').write_text(json.dumps(dict(version=VERSION,episode=ep,seconds=pos/25,
        offline=offline,video_intro=False,shots=len(files),
        illustrated_visitor=[n+1 for n in range(len(files)) if images.sources.get(f"{n}.png")=="visitor-art"],
        review_shots=[n+1 for n in range(len(files)) if images.sources.get(f"{n}.png")=="review-card"])))
    Path('check.mp4').replace(f'EP{ep}.mp4')

if __name__=='__main__':
    import sys
    if sys.argv[1:] == ['--prepare-art']:
        try:
            prepare_art()
        except Exception as exc:
            print('::warning::UNet download not ready, using SD 1.5:',type(exc).__name__)
        sys.exit(0)
    parser = argparse.ArgumentParser()
    parser.add_argument('episode',type=int,choices=[1,2,3])
    parser.add_argument('--offline',action='store_true')
    args = parser.parse_args()
    main(args.episode,args.offline)
