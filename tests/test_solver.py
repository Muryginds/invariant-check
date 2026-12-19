import unittest, z3, invariants as inv
class TestSolver(unittest.TestCase):
 def test_model(self):
  self.assertTrue(hasattr(inv,'prove'), 'solver interface missing')
  x=z3.Int('x')
  self.assertEqual(inv.prove([x],x>=0,x+1>x)['status'],'PROVED_MODEL')
  fail=inv.prove([x],x>=0,x>0)
  self.assertEqual((fail['status'],fail['input']),('FAIL',{'x':'0'}))
  self.assertEqual(inv.prove([x],z3.And(x>0,x<0),x>1)['status'],'EMPTY')
  self.assertRaises(ValueError,inv.prove,[x],x>=0,True)
  self.assertRaises(ValueError,inv.prove,[x],x>=0,x>1,timeout_ms=0)
 def test_booking(self):
  self.assertTrue(hasattr(inv,'prove'), 'solver interface missing')
  a,b,c,d,t=z3.Ints('a b c d t'); inputs=[a,b,c,d]
  valid=z3.And(a>=0,a<b,b<=1440,c>=0,c<d,d<=1440)
  rule=z3.Exists(t,z3.And(a<=t,t<b,c<=t,t<d))
  self.assertEqual(inv.prove(inputs,valid,z3.And(a<=d,c<=b)==rule)['status'],'FAIL')
  self.assertEqual(inv.prove(inputs,valid,z3.And(a<d,c<b)==rule)['status'],'PROVED_MODEL')
if __name__=='__main__': print(z3.get_version_string());unittest.main(verbosity=2)
