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
