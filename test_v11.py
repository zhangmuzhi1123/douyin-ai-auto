import os
import unittest
from unittest.mock import patch
import anime_v11 as a

class PilotTests(unittest.TestCase):
    def test_storyboard(self):
        for ep,story in enumerate(a.STORIES,1):
            self.assertEqual(len(story.splitlines()),15)
            self.assertEqual(len(a.PANELS[ep-1]),15)
            for i in range(15):
                key,prompt,seed=a.panel(ep,i)
                self.assertIsInstance(seed,int)
                if key=='insert':
                    self.assertNotIn('swordsman',prompt)
                    self.assertNotIn('chest up',prompt)
        for i,word in [(2,'scar'),(3,'bell'),(10,'droplet'),(13,'spiral')]:
            self.assertIn(word,a.panel(1,i)[1])

    def test_cast(self):
        self.assertEqual(a.panel(1,4),a.panel(1,8))
        self.assertEqual(a.panel(1,4),a.panel(2,1))
        self.assertEqual(a.panel(1,7),a.panel(3,2))
        self.assertNotEqual(a.panel(1,4),a.panel(1,7))
        for actor in ('lin','shen'):
            self.assertIn('male',a.PORTRAITS[actor][0])

    def test_portrait_cache(self):
        import tempfile
        from PIL import Image
        with tempfile.TemporaryDirectory() as folder:
            root=a.Path(folder)
            Image.new('RGB',(12,12)).save(root/'lin-17161.png')
            with patch.object(a,'picture') as create, patch.object(a.Path,'write_bytes') as write:
                a.still(4,'',17161,'lin',root)
                create.assert_not_called()
                write.assert_called_once_with((root/'lin-17161.png').read_bytes())

    def test_trim(self):
        import tempfile
        import wave
        quiet = bytes(24000)
        voice = b'\x12\x20'*2400
        with tempfile.TemporaryDirectory() as folder, patch.object(a.subprocess,'check_output') as read:
            target = folder+'/voice.wav'
            read.return_value = quiet+voice+quiet+voice+quiet
            self.assertAlmostEqual(a.trim_voice('clip',target),0.90)
            with wave.open(target) as f:
                self.assertIn(voice+quiet+voice,f.readframes(f.getnframes()))
            read.return_value = quiet
            with self.assertRaises(ValueError):
                a.trim_voice('empty',target)

    @patch.dict(os.environ,{'CLOUDFLARE_ACCOUNT_ID':'demo','CLOUDFLARE_API_TOKEN':'secret'})
    def test_cloudflare_payload(self):
        import io
        import tempfile
        from PIL import Image
        out = io.BytesIO()
        Image.new('RGB',(10,10)).save(out,format='PNG')
        with tempfile.TemporaryDirectory() as folder, patch.object(a,'request',return_value=out.getvalue()) as req:
            a.picture('a bronze bell',a.Path(folder)/'bell.png')
            self.assertEqual(req.call_args.args[2],{'prompt':'a bronze bell'})

    @patch.dict(os.environ,{'CLOUDFLARE_ACCOUNT_ID':'demo','CLOUDFLARE_API_TOKEN':'secret'})
    def test_cloudflare_error(self):
        import io
        response = io.BytesIO(b'{"errors":[{"code":123,"message":"validation error secret"}]}')
        error = a.urllib.error.HTTPError('url',400,'bad',{},response)
        with patch.object(a,'request',side_effect=error), self.assertRaises(RuntimeError) as ctx:
            a.picture('x','shot.png')
        self.assertIn('HTTP 400, code=123, category=validation',str(ctx.exception))
        self.assertNotIn('secret',str(ctx.exception))

    @patch.dict(os.environ,{'CLOUDFLARE_ACCOUNT_ID':'demo','CLOUDFLARE_API_TOKEN':'secret'})
    @patch.object(a.time,'sleep')
    def test_429_policy(self,sleep):
        import io
        def failure(message):
            data=a.json.dumps({'errors':[{'code':4006,'message':message}]}).encode()
            return a.urllib.error.HTTPError('url',429,'busy',{'Retry-After':'20'},io.BytesIO(data))
        with patch.object(a,'request',side_effect=failure('Used up free allocation of neurons')) as req:
            with self.assertRaisesRegex(RuntimeError,'daily-allocation'):
                a.picture('x','shot.png')
            self.assertEqual(req.call_count,1)
            sleep.assert_not_called()
        with patch.object(a,'request',side_effect=[failure('Rate limited'),failure('Rate limited')]) as req:
            with self.assertRaisesRegex(RuntimeError,'rate-limit'):
                a.picture('x','shot.png')
            self.assertEqual(req.call_count,2)
            sleep.assert_called_once_with(20)

class FreeRouteTests(unittest.TestCase):
    @patch.dict(os.environ,dict(CLOUDFLARE_ACCOUNT_ID='x',CLOUDFLARE_API_TOKEN='y',LOCAL_ONLY='false'))
    def test_quota_switch_once(self):
        import sys
        from unittest.mock import MagicMock
        pipe = MagicMock()
        pipe.return_value.nsfw_content_detected = [False]
        images = a.FreeImages()
        with patch.object(a,'picture',side_effect=RuntimeError('daily-allocation')) as cf, \
             patch.object(a,'local_pipeline',return_value=pipe) as load, \
             patch.dict(sys.modules,{'torch':MagicMock()}):
            for i in range(2):
                images.render('rain',a.Path(str(i)+'.png'),i)
            self.assertEqual(cf.call_count,1)
            self.assertEqual(load.call_count,1)
            self.assertEqual(pipe.call_count,2)
            self.assertEqual(images.sources['1.png'],'local-sd15-lcm')

    @patch.dict(os.environ,dict(LOCAL_ONLY='true',CLOUDFLARE_ACCOUNT_ID='x',CLOUDFLARE_API_TOKEN='y'))
    def test_local_only(self):
        self.assertFalse(a.FreeImages().remote)

    @patch.dict(os.environ,dict(CLOUDFLARE_ACCOUNT_ID='x',CLOUDFLARE_API_TOKEN='y',LOCAL_ONLY='false'))
    def test_cloudflare_success(self):
        images = a.FreeImages()
        with patch.object(a,'picture'),patch.object(a,'local_pipeline') as load:
            images.render('rain',a.Path('a.png'),42)
            load.assert_not_called()
            self.assertEqual(images.sources['a.png'],'cloudflare-flux')

    def test_filtered_pixels_discarded(self):
        import sys
        from unittest.mock import MagicMock
        images=a.FreeImages()
        images.remote=False
        images.pipe=MagicMock()
        images.pipe.return_value.nsfw_content_detected=[True]
        with patch.dict(sys.modules,{'torch':MagicMock()}),self.assertRaises(a.RejectedPanel):
            images.render('rain',a.Path('a.png'),42)
        images.pipe.return_value.images[0].save.assert_not_called()

class HubTests(unittest.TestCase):
    def test_period_costumes(self):
        for actor in a.PORTRAITS.values():
            self.assertIn('hanfu',a.local_prompt(actor[0]+a.STYLE))

    def test_download_scope(self):
        import sys,tempfile
        from unittest.mock import MagicMock
        from types import SimpleNamespace
        hub=MagicMock()
        info=SimpleNamespace(card_data={'license':'creativeml-openrail-m'},sha='abc',
              siblings=[SimpleNamespace(rfilename='unet/diffusion_pytorch_model.safetensors')])
        hub.HfApi.return_value.model_info.return_value=info
        with tempfile.TemporaryDirectory() as d, patch.object(a,'HF_DIR',a.Path(d)), \
             patch.dict(sys.modules,{'huggingface_hub':hub}),patch.dict(os.environ,HF_TOKEN='test-value'):
            a.prepare_art()
            self.assertNotIn('HF_TOKEN',os.environ)
            self.assertNotIn('test-value',(a.HF_DIR/'ready.json').read_text())
            self.assertEqual(hub.hf_hub_download.call_count,2)
            for call in hub.hf_hub_download.call_args_list:
                self.assertEqual(call.kwargs['revision'],'abc')
                self.assertEqual(call.kwargs['token'],'test-value')

class MotionTests(unittest.TestCase):
    def test_continuity(self):
        plan=a.shot_plan(1)
        for dest,src in a.REUSE.items():
            self.assertLess(src,dest)
            self.assertEqual(plan[dest],plan[src])
        self.assertEqual(plan[4],plan[8])
        self.assertEqual(plan[7],plan[9])
        self.assertIn('male',plan[4][1])
        self.assertNotEqual(plan[4],plan[7])

    def test_layers(self):
        import xml.etree.ElementTree as xml
        for ep in (1,2,3):
            for i in range(15):
                f=a.motion.foreground
                layer=f(ep,i,.4,.1)
                xml.fromstring('<svg>'+layer+'</svg>')
                self.assertNotEqual(layer,f(ep,i,1,.8))

    def test_visitor_fallback(self):
        import xml.etree.ElementTree as xml
        shot=a.motion.foreground(1,7,.4,.3,True)
        xml.fromstring('<svg>'+shot+'</svg>')
        self.assertIn(a.motion.visitor(.4,False),shot)
        self.assertIn(a.motion.visitor(.4,True),a.motion.foreground(1,9,.4,.3,True))
        self.assertNotIn(a.motion.visitor(.4,True),a.motion.foreground(1,9,.4,.3))
