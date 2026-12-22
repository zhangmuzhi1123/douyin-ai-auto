import os
import unittest
from unittest.mock import patch
import anime_v11 as a

class BudgetTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ,dict(PAID='true',ARK_API_KEY='test',VIDEO_MODEL='demo',
            VIDEO_MAX_FEN='450',OTHER_MAX_FEN='50',GITHUB_REF='refs/heads/main',
            GITHUB_REPOSITORY='a/b',GITHUB_SHA='abc',GH_TOKEN='test'),clear=True)
        env.start()
        self.addCleanup(env.stop)

    def test_default(self):
        os.environ.pop('PAID')
        with patch.object(a,'request') as req:
            self.assertIsNone(a.action(1,'demo'))
            req.assert_not_called()

    def test_limits(self):
        self.assertEqual(a.budget(),500)
        with patch.object(a,'request') as req:
            for cost in ('451','-1','0',''):
                os.environ['VIDEO_MAX_FEN']=cost
                with self.assertRaises(ValueError):
                    a.action(1,'demo')
            req.assert_not_called()

    def test_duplicate(self):
        with patch.object(a,'request',side_effect=RuntimeError) as req:
            with self.assertRaises(RuntimeError):
                a.action(1,'demo')
            self.assertEqual(req.call_count,1)
            self.assertIn('api.github.com',req.call_args.args[0])

    def test_timeout(self):
        with patch.object(a,'request',side_effect=[b'{}', TimeoutError]) as req:
            with self.assertRaises(TimeoutError):
                a.action(1,'demo')
            self.assertEqual(req.call_count,2)
            self.assertEqual(req.call_args.args[0],a.ARK)

    def test_recovery(self):
        os.environ['RECOVER_TASK']='task-1'
        with patch.object(a,'request',side_effect=TimeoutError) as req, patch.object(a.Path,'write_text'):
            with self.assertRaises(TimeoutError):
                a.action(1,'demo')
            req.assert_called_once_with(a.ARK+'/task-1','test')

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
