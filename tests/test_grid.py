import unittest, importlib.util,sys
from pathlib import Path
class Checks(unittest.TestCase):
 def test_coverage(self):
  self.assertIsNotNone(importlib.util.find_spec('invariants'), 'missing invariant runner')
  from invariants import grid
  ok=grid([range(3),range(2)],lambda x,y:x+y,lambda x,y:y+x)
  self.assertEqual((ok['status'],ok['count']),('EXHAUSTIVE',6))
  bad=grid([range(3),range(2)],lambda x,y:x+y,lambda x,y:x-y)
  self.assertEqual((bad['status'],bad['input'],bad['expected'],bad['actual']),('FAIL',(0,1),1,-1))
  self.assertEqual(grid([[]],abs,abs)['status'],'EMPTY')
  self.assertEqual(grid([range(3)],abs,abs,limit=2)['status'],'UNKNOWN')
  self.assertEqual(grid([[1]],abs,lambda n:1/0)['status'],'ERROR')
  self.assertEqual(grid([[1]],abs,lambda n:True)['status'],'FAIL')
 def test_limit_and_axes_are_validated(self):
  from invariants import grid
  for bad in ('10',0,-5,2.5,True,None):
   for opts in ({},{'declared_axes':[range(3)]}):
    with self.assertRaises(ValueError):grid([range(3)],abs,abs,limit=bad,**opts)
  out=grid([(i for i in range(3))],abs,abs)
  self.assertEqual((out['status'],out['stage'],out['count']),('ERROR','coverage',0))
  self.assertEqual(grid([range(3)],abs,abs,limit=3)['status'],'EXHAUSTIVE')
 def test_nan_on_both_sides_is_not_a_counterexample(self):
  from invariants import grid
  nan=float('nan')
  out=grid([[nan]],lambda _:nan,lambda _:nan)
  self.assertEqual((out['status'],out['stage'],out['input']),('ERROR','comparison',(nan,)))
  self.assertEqual(grid([[nan]],lambda _:1.0,lambda _:nan)['status'],'FAIL')
  self.assertEqual(grid([[nan]],lambda _:nan,lambda _:1)['status'],'FAIL')
if __name__=='__main__': unittest.main(verbosity=2)
