import os,subprocess,sys,unittest
from pathlib import Path
class Demo(unittest.TestCase):
 def script(self,*flags):
  script=Path(__file__).resolve().parents[1]/'invariant-check'/'scripts'/'demo.py'
  env=dict(os.environ,PYTHONPATH=str(script.parent))
  return subprocess.run([sys.executable,'-B',str(script),*flags],env=env,capture_output=True,text=True)
 def test_require_z3_without_solver_flag_fails(self):
  r=self.script('--require-z3')
  self.assertNotEqual(r.returncode,0);self.assertNotIn('Demo OK',r.stdout)
  self.assertIn('not complete',r.stderr)
 def test_plain_run_stays_green_without_z3(self):
  r=self.script()
  self.assertEqual(r.returncode,0,r.stderr);self.assertIn('Z3: NOT RUN',r.stdout);self.assertIn('Demo OK',r.stdout)
if __name__=='__main__':unittest.main(verbosity=2)
