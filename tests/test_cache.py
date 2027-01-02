import os, tempfile, unittest, importlib.util, time, sys
from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

class CacheTests(unittest.TestCase):
 def setUp(self):
  self.assertIsNotNone(importlib.util.find_spec('ic_replay'),'missing bounded replay')
  import ic_replay as m
  self.m=m
  tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
  self.root=Path(tmp.name); self.p=self.root/'cases.bin'
  self.key=('project-one','stock','v1')
 def save(self,x,key=None): return self.m.remember(*(key or self.key),x,synthetic=True,path=self.p)
 def load(self,key=None): return self.m.recall(*(key or self.key),path=self.p)
 def test_single(self):
  self.assertEqual(self.load(),[]); self.assertFalse(self.p.exists())
  self.assertEqual(self.save((6,9)),'SAVED'); self.assertEqual(self.load(),[(6,9)])
  stamp=self.p.stat().st_mtime_ns
  self.assertEqual(self.save((6,9)),'DUPLICATE');self.assertEqual(stamp,self.p.stat().st_mtime_ns)
  for key in [('project-two','stock','v1'),('project-one','cost','v1'),('project-one','stock','v2')]: self.assertEqual(self.load(key),[])
  self.assertEqual(self.p.stat().st_mode & 0o777,0o600)
  data=self.p.read_bytes();self.assertNotIn(b'project-one',data)
 def test_privacy(self):
  self.assertEqual(self.m.remember(*self.key,(7,),path=self.p),'SKIP')
  for bad in [(),(True,),('name',),[1],(1.0,),(10**50,),tuple(range(33))]: self.assertEqual(self.save(bad),'SKIP')
  self.assertFalse(self.p.exists())
 def test_expiry(self):
  self.save((1,)); self.assertEqual(self.load(),[(1,)])
  with patch.object(self.m.time,'time',return_value=time.time()+31*86400):
   self.assertEqual(self.load(),[]); self.assertEqual(self.save((1,)),'SAVED'); self.assertEqual(self.load(),[(1,)])
 def test_per_rule(self):
  for i in range(10): self.assertEqual(self.save((i,)),'SAVED')
  self.assertEqual(self.load(),[(9,),(8,)])
 def test_project_quota(self):
  self.save((17,),('other','r','v'))
  keys=[('big',str(i),'v') for i in range(50)]
  for i,k in enumerate(keys): self.assertEqual(self.save((i,),k),'SAVED')
  self.assertEqual(sum(len(self.load(k)) for k in keys),16)
  self.assertEqual(self.load(('other','r','v')),[(17,)])
 def test_overflow(self):
  keys=[(str(i),'r','v1') for i in range(512)]
  for i,k in enumerate(keys):self.assertEqual(self.save((i,),k),'SAVED')
  self.assertEqual(sum(len(self.load(k)) for k in keys),128)
  self.assertEqual(self.load(keys[0]),[]);self.assertEqual(self.load(keys[-1]),[(511,)])
  self.assertLessEqual(self.p.stat().st_size,32768);self.assertEqual(len(list(self.root.iterdir())),1)
 def test_corruption(self):
  self.save((1,)); self.p.write_bytes(b'?'*32768);self.assertEqual(self.load(),[])
  self.p.write_bytes(b'?'*32769);self.assertEqual(self.save((2,)),'UNAVAILABLE'); self.assertEqual(self.load(),[])
 def test_damage_does_not_disable_other_records(self):
  for i in range(3): self.save((i,),('p%d'%i,'r','v'))
  good=self.p.read_bytes(); size=self.m.SIZE
  for name,data in [('torn tail',good+good[:100]),('foreign tail',good+b'?'*100),('first record',b'????'+good[4:]),
                    ('first checksum',good[:60]+b'????'+good[64:])]:
   with self.subTest(name):
    self.p.write_bytes(data)
    self.assertEqual(self.load(('p1','r','v')),[(1,)]); self.assertEqual(self.load(('p2','r','v')),[(2,)])
    self.assertEqual(self.save((9,)),'SAVED'); self.assertEqual(self.load(),[(9,)])
    self.assertEqual(self.load(('p1','r','v')),[(1,)]); self.assertEqual(self.load(('p2','r','v')),[(2,)])
    self.assertEqual(self.save((8,),('next','r','v')),'SAVED'); self.assertEqual(self.p.stat().st_size%size,0)
  self.p.write_bytes(good[:100]); self.assertEqual(self.load(),[]); self.assertEqual(self.save((5,)),'SAVED'); self.assertEqual(self.load(),[(5,)])
  self.p.write_bytes(b'????'+good[4:])
  with patch.object(self.m.time,'time',return_value=time.time()+31*86400):
   self.assertEqual(self.load(('p1','r','v')),[]); self.assertEqual(self.save((6,)),'SAVED'); self.assertEqual(self.load(),[(6,)])
 def test_foreign_file_is_kept(self):
  for data in (b'keep',b'?'*self.m.SIZE,b'?'*(3*self.m.SIZE+1)):
   self.p.write_bytes(data); self.p.chmod(0o600)
   self.assertEqual(self.load(),[]); self.assertEqual(self.save((1,)),'UNAVAILABLE'); self.assertEqual(self.p.read_bytes(),data)
 def test_shared_file_is_refused(self):
  self.save((1,))
  for mode in (0o640,0o604,0o620):
   self.p.chmod(mode); self.assertEqual(self.load(),[]); self.assertEqual(self.save((2,)),'UNAVAILABLE')
  self.p.chmod(0o600); self.assertEqual(self.load(),[(1,)])
  os.link(self.p,self.root/'second'); self.assertEqual(self.load(),[]); self.assertEqual(self.save((2,)),'UNAVAILABLE')
 def test_opt_out_values(self):
  import ic_bridge
  for value in ('1','true','yes','false',' '):
   with self.subTest(value), patch.dict(os.environ,IC_NO_CACHE=value,HERMES_HOME=str(self.root)):
    self.assertEqual(ic_bridge.main(['recall',*self.key]),3)
    self.assertEqual(self.save((1,)),'UNAVAILABLE'); self.assertFalse(self.p.exists())
  for value in ('','0'):
   with self.subTest(value), patch.dict(os.environ,IC_NO_CACHE=value):
    self.assertIn(self.save((1,)),('SAVED','DUPLICATE')); self.assertEqual(self.load(),[(1,)])
 def test_contention(self):
  import fcntl
  self.save((1,))
  with self.p.open('rb') as f:
   fcntl.flock(f,fcntl.LOCK_EX); self.assertEqual(self.load(),[]);self.assertEqual(self.save((2,)),'UNAVAILABLE')
  self.assertEqual(self.load(),[(1,)])
 def test_symlink(self):
  external=self.root/'not-cache';external.write_bytes(b'keep');self.p.symlink_to(external)
  self.assertEqual(self.load(),[]);self.assertEqual(self.save((1,)),'UNAVAILABLE');self.assertEqual(external.read_bytes(),b'keep')
 def test_parallel(self):
  with ThreadPoolExecutor(max_workers=8) as pool: statuses=list(pool.map(lambda i:self.save((i,)),range(300)))
  self.assertIn('SAVED',statuses);self.assertLessEqual(set(statuses),{'SAVED','UNAVAILABLE'})
  self.assertTrue(self.load()); self.assertLessEqual(len(self.load()),2)
if __name__=='__main__':unittest.main(verbosity=2)
