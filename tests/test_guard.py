import unittest, z3 as z
from invariants import prove
x,y=z.Ints('x y')
class Guard(unittest.TestCase):
 def test_dead(self):
  self.assertEqual(prove([x],x>=0,z.Implies(x<0,x>42))['status'],'UNREACHABLE')
 def test_symbols(self):
  with self.assertRaises(ValueError): prove([x],x>=0,x>y)
 def test_number(self):
  with self.assertRaises(ValueError): prove([z.IntVal(2)],x>=0,x>=0)
 def test_active(self):
  self.assertEqual(prove([x],x>=0,z.Implies(x<1,x>0))['status'],'FAIL')
 def test_true(self):
  self.assertEqual(prove([x],x>=0,z.Implies(x<1,x==0))['status'],'PROVED_MODEL')
 def test_empty(self):
  self.assertEqual(prove([x],z.And(x<0,x>=0),z.Implies(x<1,x==0))['status'],'EMPTY')
if __name__=='__main__': unittest.main(verbosity=2)
