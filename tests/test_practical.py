import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'examples' / 'practical.py'


class Practical(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if SCRIPT.exists():
            with tempfile.TemporaryDirectory() as work:
                result = subprocess.run([sys.executable, '-I', '-B', str(SCRIPT)],
                                        cwd=work, capture_output=True, text=True, timeout=30)
                if result.returncode:
                    raise RuntimeError(result.stderr)
                cls.data = json.loads(result.stdout)

    def test_rounding(self):
        self.assertTrue(SCRIPT.is_file(), 'missing runnable example')
        report = self.data['rounding']
        self.assertEqual(report['checked'], 10000)
        self.assertEqual(report['declared_total'], 10000)
        self.assertEqual(report['status'], 'EXHAUSTIVE')
        self.assertEqual(report['controls'], [[4, 4, 1, 0], [5, 5, 1, 2]])

    def test_supply(self):
        self.assertIn('supply', self.data)
        report = self.data['supply']
        self.assertEqual(report['checked'], 31 * 31)
        self.assertEqual(report['status'], 'EXHAUSTIVE')
        self.assertEqual(report['controls'], [[2, 3, 1, 0], [1, 3, 0, 1]])

    def test_delivery(self):
        self.assertIn('delivery', self.data)
        observed = self.data['delivery']
        self.assertEqual(observed['increments'], {'AA': [1, 0], 'A|A': [1, 0],
                                                  'AB': [1, 1], 'A|B': [1, 1]})
        self.assertEqual(observed['recovery'], {'mark_first': [1, 0, 1],
                                                'effect_first': [1, 2, 1],
                                                'atomic': [1, 1, 1, 1]})

    def test_race(self):
        self.assertIn('race', self.data)
        race = self.data['race']
        self.assertEqual(race['checked'], 12)
        self.assertEqual(race['status'], 'EXHAUSTIVE')
        self.assertEqual(race['duplicates'], ['1212', '1221', '2112', '2121'])
