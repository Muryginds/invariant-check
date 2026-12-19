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
if __name__=='__main__': unittest.main(verbosity=2)
