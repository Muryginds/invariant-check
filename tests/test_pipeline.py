import unittest,os,tempfile
from unittest.mock import patch
from pathlib import Path
import ic_replay as m
class Pipeline(unittest.TestCase):
 def setUp(self):
  self.assertTrue(hasattr(m,'check'),'no replay pipeline')
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
  env=patch.dict(os.environ,HERMES_HOME=tmp.name,IC_NO_CACHE='0');env.start();self.addCleanup(env.stop)
  self.p=Path(tmp.name)/'.invariant-check-v1.bin'
  self.k=('app','add','v1')
  self.valid=lambda t:len(t)==1 and 0<=t[0]<=30
 def test_rare_and_replay(self):
  broken=lambda x: x[0]+(x[0]==29)
  ref=lambda x:x[0]
  full=[(i,) for i in range(31)]
  self.assertEqual(m.check(full,ref,broken,scope=self.k,valid=self.valid)['status'],'SAMPLE')
  out=m.check(full,ref,broken,scope=self.k,valid=self.valid,domain=full)
  self.assertEqual((out['status'],out['phase'],out['input']),('FAIL','full',((29,),)))
  self.assertFalse(self.p.exists())
  self.assertEqual(m.remember(*self.k,out['input'][0],synthetic=True),'SAVED')
  out=m.check(full,ref,broken,scope=self.k,valid=self.valid,domain=full)
  self.assertEqual((out['phase'],out['status'],out['checks']),('replay','FAIL',1))
  out=m.check(full,ref,ref,scope=self.k,valid=self.valid,domain=full)
  self.assertEqual((out['status'],out['count']),('EXHAUSTIVE',31))
 def test_no_shadow(self):
  for n in (25,26):m.remember(*self.k,(n,),synthetic=True)
  seen=[]
  def f(x): seen.append(x);return x
  out=m.check([(1,),(2,)],lambda x:x,f,scope=self.k,valid=self.valid,budget=2)
  self.assertEqual(seen,[(26,),(25,),(1,),(2,)])
  self.assertEqual(out['checks'],4);self.assertEqual(out['status'],'SAMPLE')
  self.assertEqual(m.check([],f,f,scope=self.k,valid=self.valid)['status'],'EMPTY')
 def test_skip(self):
  m.remember(*self.k,(-1,),synthetic=True)
  seen=[]
  def f(x): seen.append(x);return x
  self.assertEqual(m.check([(1,)],lambda x:x,f,scope=self.k,valid=self.valid)['status'],'SAMPLE');self.assertEqual(seen,[(1,)])
  m.remember(*self.k,(1,),synthetic=True)
  with patch.dict(os.environ,IC_NO_CACHE='1'):
   seen.clear();m.check([(2,)],lambda x:x,f,scope=self.k,valid=self.valid);self.assertEqual(seen,[(2,)])
 def test_unavailable(self):
  self.p.write_bytes(b'wrong format')
  out=m.check([(1,)],lambda x:x,lambda x:0,scope=self.k,valid=self.valid)
  self.assertEqual((out['status'],out['phase']),('FAIL','probe'))
  self.assertEqual(self.p.read_bytes(),b'wrong format')
 def test_no_elevation(self):
  self.assertEqual(m.check([(0,)],sum,sum,domain=[])['status'],'EMPTY')
  self.assertEqual(m.check([(0,)],sum,sum,domain=range(100001))['status'],'UNKNOWN')
  self.assertEqual(m.check([(0,)],sum,lambda t:1/0,domain=[(0,)])['status'],'ERROR')
  self.assertEqual(m.check([],sum,sum,domain=[(0,)])['status'],'EXHAUSTIVE')
  self.assertFalse(self.p.exists())
 def test_replay_error_does_not_block_fresh_checks(self):
  m.remember(*self.k,(7,),synthetic=True)
  seen=[]
  def fragile(x):
   seen.append(x)
   if x==(7,):raise RuntimeError('stale hint')
   return x[0]*2
  out=m.check([(1,),(2,)],fragile,lambda x:x[0]*2,scope=self.k,valid=self.valid,domain=[(1,),(2,)])
  self.assertEqual((out['status'],out['phase'],out['count']),('EXHAUSTIVE','full',2))
  self.assertEqual((out['replay_error']['stage'],out['replay_error']['input']),('reference',((7,),)))
  self.assertEqual(seen,[(7,),(1,),(2,),(1,),(2,)])
  clean=m.check([(1,)],fragile,lambda x:x[0]*2,scope=self.k,valid=lambda t:False)
  self.assertEqual((clean['status'],'replay_error' in clean),('SAMPLE',False))
if __name__=='__main__':unittest.main(verbosity=2)
