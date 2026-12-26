import unittest, invariants as inv
class Fast(unittest.TestCase):
 def setUp(self):self.assertTrue(hasattr(inv,'probe'),'missing probe')
 def test_partial(self):
  out=inv.probe(range(1000),abs,abs,budget=4); self.assertEqual((out['status'],out['count']),('SAMPLE',4))
  self.assertEqual(inv.probe([1,2],abs,abs)['status'],'SAMPLE')
 def test_empty(self):
  self.assertEqual(inv.probe([],abs,abs)['status'],'EMPTY')
  self.assertRaises(ValueError,inv.probe,[1],abs,abs,budget=0)
 def test_ce(self):
  out=inv.probe([1,3,7],abs,lambda n:n if n<3 else -n)
  self.assertEqual((out['status'],out['input'],out['expected'],out['actual'],out['count']),('FAIL',(3,),3,-3,1))
 def test_adapter(self):
  out=inv.probe([1,3],abs,lambda n:1/0); self.assertEqual((out['status'],out['stage']),('ERROR','candidate'))
 def test_lazy(self):
  def cases():
   yield 1
   raise RuntimeError('invalid stream')
  self.assertEqual(inv.probe(cases(),abs,abs,budget=1)['status'],'SAMPLE')
  self.assertEqual(inv.probe(cases(),abs,abs,budget=2)['status'],'ERROR')
 def test_nan_on_both_sides_is_not_a_counterexample(self):
  nan=float('nan')
  out=inv.probe([1],lambda _:nan,lambda _:nan)
  self.assertEqual((out['status'],out['stage']),('ERROR','comparison'))
  self.assertEqual(inv.probe([1],lambda _:nan,lambda _:0)['status'],'FAIL')
if __name__=='__main__':unittest.main(verbosity=2)
