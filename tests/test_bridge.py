import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ic_replay as replay


class Desktop(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.owner, self.client = (self.root / x for x in ('owner', 'client'))
        for p in (self.owner, self.client):
            p.mkdir(mode=0o700)
        (self.client / '.invariant-check-client').touch()
        env = patch.dict(os.environ, HERMES_HOME=str(self.client), IC_NO_CACHE='0', IC_REPLAY_REPLY='')
        env.start()
        self.addCleanup(env.stop)
        self.scope = ('demo-stock', 'craft.max', 'v1')
        self.file = '.invariant-check-v1.bin'

    def test_disconnect(self):
        self.assertEqual(replay.remember(*self.scope, (6,9), synthetic=True), 'UNAVAILABLE')
        self.assertFalse((self.client / self.file).exists())
        self.assertEqual(replay.recall(*self.scope), [])
        result = replay.check([(1,)], sum, lambda v: 0, scope=self.scope, valid=lambda x: True)
        self.assertEqual((result['phase'],result['status']), ('probe','FAIL'))

    def owner_call(self, *args):
        bridge = Path(replay.__file__).with_name('ic_bridge.py')
        self.assertTrue(bridge.exists(), 'owner CLI missing')
        return subprocess.run([sys.executable,'-B',str(bridge),*args], text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5,
                              env={'HERMES_HOME': str(self.owner), 'IC_NO_CACHE': '0'})

    def test_child_environment(self):
        # A real invocation, but the launcher may only pass two public settings.
        with patch.object(subprocess, 'run', wraps=subprocess.run) as call:
            self.assertEqual(self.owner_call('recall', *self.scope).returncode, 0)
            self.assertEqual(set(call.call_args.kwargs['env']), {'HERMES_HOME', 'IC_NO_CACHE'})

    def test_maximum_packet_and_wrong_role(self):
        rows = [(-2147483648,) * 32, (2147483647,) * 32]
        for row in rows:
            self.assertEqual(self.owner_call('remember', *self.scope, '--synthetic',
                                             *map(str, row)).stdout.strip(), 'SAVED')
        packet = self.owner_call('recall', *self.scope).stdout.strip()
        self.assertLessEqual(len(packet.encode()), 1024)
        with patch.dict(os.environ, IC_REPLAY_REPLY=packet):
            self.assertEqual(replay.recall(*self.scope), rows[::-1])
        (self.owner / '.invariant-check-client').touch()
        self.assertNotEqual(self.owner_call('recall', *self.scope).returncode, 0)
        self.assertNotEqual(self.owner_call('remember', *self.scope, '--synthetic', '1').returncode, 0)

    def test_invalid_queries(self):
        for args in [('remember',*self.scope,'6','9'), ('remember',*self.scope,'--synthetic','true'),
                     ('remember',*self.scope,'--synthetic','2147483648'), ('recall','../x','y','z'),
                     ('remember',*self.scope,'--synthetic',*['0']*33), ('recall',*self.scope,'x')]:
            self.assertNotEqual(self.owner_call(*args).returncode,0)
        self.assertFalse((self.owner/self.file).exists())

    def test_bad_reply(self):
        import json
        packet = self.owner_call('recall',*self.scope).stdout
        version,key,rows = json.loads(packet)
        self.assertEqual(rows,[])
        for invalid in [[[True]],[[2**31]],[[1],[2],[3]],[[1]*33],[[]],[[0.5]],['x'],{}]:
            os.environ['IC_REPLAY_REPLY'] = json.dumps([version,key,invalid])
            self.assertEqual(replay.recall(*self.scope),[])
        for raw in ['?'*1025,'[',json.dumps([version,key,[[4]]])+' '*1100]:
            os.environ['IC_REPLAY_REPLY'] = raw
            self.assertEqual(replay.recall(*self.scope),[])
        os.environ['IC_REPLAY_REPLY']=json.dumps([version,key,[[4]]])
        self.assertEqual(replay.recall(*self.scope),[(4,)])
        self.assertEqual(replay.check([(0,)],sum,sum,scope=self.scope, valid=lambda x: False)['checks'],1)

    def test_old_local_cache(self):
        local = self.client/self.file
        self.assertEqual(replay.remember(*self.scope,(5,),path=local,synthetic=True),'SAVED')
        before = local.read_bytes()
        self.assertEqual(replay.recall(*self.scope),[])
        self.assertEqual(replay.remember(*self.scope,(1,),synthetic=True),'UNAVAILABLE')
        self.assertEqual(local.read_bytes(),before)

    def test_roundtrip(self):
        def save():
            return self.owner_call('remember',*self.scope,'--synthetic','6','9').stdout.strip()
        self.assertEqual(save(),'SAVED')
        self.assertEqual(save(),'DUPLICATE')
        self.assertEqual(replay.recall(*self.scope, path=self.owner/self.file),[(6,9)])
        packet = self.owner_call('recall',*self.scope).stdout.strip()
        self.assertTrue(packet)
        os.environ['IC_REPLAY_REPLY'] = packet
        self.assertEqual(replay.recall(*self.scope),[(6,9)])
        self.assertEqual(replay.recall('other',*self.scope[1:]),[])
        self.assertEqual(replay.recall(*self.scope[:2],'v2'),[])
        ref = lambda v: min(v[0]//2,v[1]//3)
        bad = lambda v: min(2,ref(v))
        kwargs = dict(scope=self.scope, valid=lambda v: len(v)==2 and min(v)>=0)
        out = replay.check([(0,0)],ref,bad,**kwargs)
        self.assertEqual((out['status'],out['phase'],out['expected'],out['actual']),('FAIL','replay',3,2))
        out = replay.check([(0,0)],ref,ref,domain=[(0,0),(6,9)],**kwargs)
        self.assertEqual((out['status'],out['checks']),('EXHAUSTIVE',4))
        self.assertFalse((self.client/self.file).exists())
        os.environ['IC_NO_CACHE']='1'
        self.assertEqual(replay.recall(*self.scope),[])
