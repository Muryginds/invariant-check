import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class Doctor(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'test skill'
        self.home = Path(tmp.name) / 'profile'
        self.home.mkdir()
        source = Path(__file__).resolve().parents[1] / 'invariant-check'
        shutil.copytree(source, self.root, ignore=shutil.ignore_patterns('__pycache__'))
        self.script = self.root / 'scripts/doctor.py'
        self.assertTrue(self.script.is_file(), 'missing diagnostic command')

    def doctor(self, *args, status=0, disabled=False):
        env = dict(os.environ, HERMES_HOME=str(self.home), IC_NO_CACHE=str(int(disabled)))
        result = subprocess.run([sys.executable, '-I', '-B', str(self.script), *args], env=env,
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, status, result)
        self.assertNotIn(str(self.home), result.stdout)
        self.assertEqual(result.stderr, '')
        return json.loads(result.stdout)

    def test_digest(self):
        result = self.doctor()
        self.assertEqual(result['version'], '0.8.0')
        self.assertIn('invariants.grid', result['functions'])
        self.assertIn('ic_replay.check', result['functions'])
        self.assertIsInstance(result['z3_detected'], bool)
        digest = result['sha256']
        self.assertRegex(digest, '^[a-f0-9]{64}$')
        self.assertTrue(self.doctor('--expect', digest)['matches'])
        helper = self.root / 'scripts/invariants.py'
        with helper.open('a', encoding='utf-8') as stream:
            stream.write("\nraise RuntimeError('must not execute')\n")
        self.assertFalse(self.doctor('--expect', digest, status=1)['matches'])
        helper.unlink()
        self.assertEqual(self.doctor(status=2)['status'], 'invalid_package')

    def test_cache_is_read_only(self):
        self.assertEqual(self.doctor(disabled=True)['cache'], 'disabled')
        self.assertEqual(list(self.home.iterdir()), [])
        marker = self.home / '.invariant-check-client'
        marker.touch()
        self.assertEqual(self.doctor()['cache'], 'client')
        self.assertEqual(list(self.home.iterdir()), [marker])

    def test_same_version_different_guide(self):
        original = self.doctor()
        with (self.root / 'references/state.md').open('a', encoding='utf-8') as stream:
            stream.write('!')
        changed = self.doctor('--expect', original['sha256'], status=1)
        self.assertEqual(changed['version'], original['version'])
        self.assertFalse(changed['matches'])

    def test_opt_out_matches_the_cache(self):
        for value, mode in [('true', 'disabled'), ('0', 'local_supported'), ('', 'local_supported')]:
            env = dict(os.environ, HERMES_HOME=str(self.home), IC_NO_CACHE=value)
            result = subprocess.run([sys.executable, '-I', '-B', str(self.script)], env=env,
                                    capture_output=True, text=True, timeout=15)
            self.assertEqual(json.loads(result.stdout)['cache'], mode, value)

    def test_names_the_difference(self):
        (self.root / '.DS_Store').touch()
        (self.root / 'references/grid.md').unlink()
        self.assertEqual(self.doctor(status=2), dict(
            status='invalid_package', missing=['references/grid.md'], unexpected=['.DS_Store']))
        (self.root / '.DS_Store').unlink()
        (self.root / 'references/grid.md').symlink_to(self.root / 'SKILL.md')
        self.assertEqual(self.doctor(status=2), dict(
            status='invalid_package', missing=[], unexpected=['references/grid.md']))

    def test_extra_code(self):
        (self.root / 'scripts/extra.py').write_text('pass')
        self.assertEqual(self.doctor(status=2)['status'], 'invalid_package')
    def test_reference_inventory(self):
        refs = self.root / 'references'
        self.doctor()
        for guide in refs.glob('*.md'):
            with self.subTest(missing=guide.name):
                data = guide.read_bytes()
                guide.unlink()
                try:
                    self.assertEqual(self.doctor(status=2)['status'], 'invalid_package')
                finally:
                    guide.write_bytes(data)
        (refs / 'unlisted.md').write_text('# Unexpected', encoding='utf-8')
        self.assertEqual(self.doctor(status=2)['status'], 'invalid_package')
