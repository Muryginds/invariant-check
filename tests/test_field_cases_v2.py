import unittest
import hashlib
from pathlib import Path
from eval_pairs import parse, inventory


def cases(text):
    rows = parse(text, {f'V{i:02}' for i in range(1, 13)})
    if any('вердикт' in s.lower() for s in rows.values()):
        raise ValueError('hint')
    return rows


class Revised(unittest.TestCase):
    def test_control(self):
        self.assertEqual(len(inventory()), 38)
        raw = Path(__file__).with_name('field-cases-v2.md').read_bytes()
        text = raw.decode()
        cases(text)
        self.assertEqual(text.count('Код однозначно определяет дефект и наоборот.'), 2)
        for bad in [text.split('## V12')[0], text.replace('V12', 'V01'), text + 'Вердикт: да']:
            with self.assertRaises(ValueError):
                cases(bad)
        self.assertEqual(hashlib.sha256(raw).hexdigest(), '272d3af61eec4b9cd20f24403a2b2e0b0321a82039e15d17a0485d1c010b0022')