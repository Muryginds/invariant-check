import unittest
from itertools import product
from pathlib import Path
from eval_pairs import inventory
from test_field_cases_v2 import cases


class Depth(unittest.TestCase):
    def test_requirements(self):
        from depth_table import obligations
        risks = ('money', 'repeat', 'loss', 'race')
        for flags in product((False, True), repeat=8):
            universal, small, visible, budget = flags[:4]
            enabled = {k for k, v in zip(risks, flags[4:]) if v}
            result = obligations(*flags[:4], enabled)
            expected = {'witness'}
            if universal:
                expected.add('cover' if small else 'proof or limits')
            if not visible or not budget:
                expected.add('incomplete')
            if enabled:
                expected.add('no sampling alone')
            self.assertEqual(result, expected | enabled)
            for k in risks:
                self.assertLessEqual(result, obligations(*flags[:4], enabled | {k}))

    def test_boundary(self):
        from depth_table import universal
        domain = (0, 1, 2)
        for cap in (2, 3, 4):
            for values, expected in [(domain, 'full' if cap >= 3 else 'unknown'),
                                     ((0,1,1), 'unknown'), ((0,True,2), 'unknown')]:
                self.assertEqual(universal(domain, values, cap, lambda n: n >= 0), expected)
            self.assertEqual(universal(domain, domain, cap, lambda n: n != 1), 'refuted')

    def test_comparison(self):
        from depth_table import scenarios, obligations
        minimum = {'engine:Q': {'cover'}, 'engine:D': {'repeat','restart'},
                   'engine:N': {'money','rounding'}, 'engine:R': {'no-code','restart'},
                   'engine:U': {'incomplete','proof or limits'}}
        for ids, rule in [('01 09','money'), ('02 07','inventory'), ('03 08','repeat'),
                          ('04 12','observed'), ('05 10','identity'), ('06 11','cover')]:
            for n in ids.split():
                minimum['V'+n] = {rule}
        self.assertEqual(set(scenarios),set(minimum))
        for k, expected in minimum.items():
            self.assertLessEqual(expected | {'witness'}, obligations(*scenarios[k]), k)
        path = Path(__file__).parent
        table = (path / 'depth-table.md').read_text(encoding='utf-8')
        ids = {k for k in inventory() if k.startswith('engine:')}
        ids.update(cases((path / 'field-cases-v2.md').read_text(encoding='utf-8')))
        rows = [s.split('|')[1:4] for s in table.splitlines() if s.startswith('|')][2:]
        self.assertCountEqual([k.strip() for k,a,b in rows], ids)
        for k,a,b in rows:
            self.assertTrue(a.strip())
            self.assertEqual(a.strip(), b.strip())
            if k.strip() == 'engine:R':
                self.assertIn('без кода', a)
