import contextlib
import io
import itertools
import unittest
from unittest.mock import patch

import demo
import ic_replay as replay
import invariants as ic


class Release(unittest.TestCase):
    def test_bad_hint_cannot_hide_a_failure(self):
        def reference(x):
            return float('nan') if x == (2,) else x[0]

        def candidate(x):
            return float('nan') if x == (2,) else 0

        for order in [[(2,), (1,)], [(1,), (2,)], [(0,), (1,)]]:
            for opts in [{}, dict(domain=[(0,), (1,), (2,)], declared_domain=[(2,), (1,), (0,)])]:
                with self.subTest(order=order, strict=bool(opts)), patch.object(replay, 'recall', return_value=order):
                    out = replay.check([(0,)], reference, candidate, scope=('example', 'rule', 'v1'),
                                       valid=lambda v: v in order, **opts)
                    self.assertEqual((out['status'], out['phase']), ('FAIL', 'replay'))
                    self.assertEqual(out['input'], ((1,),))
                    self.assertEqual(out['count'], int(order[0] == (0,)))
                    self.assertEqual(out['checks'], out['count'] + 1)
                    self.assertEqual('replay_error' in out, order[0] == (2,))
                    if opts:
                        self.assertEqual(out['checked'], 0)

    def test_two_errors_still_run_fresh_sample(self):
        calls = []

        def ref(v):
            calls.append(v)
            if v[0]:
                raise ValueError('synthetic')
            return 0

        with patch.object(replay, 'recall', return_value=[(2,), (1,)]):
            out = replay.check([(0,)], ref, sum, scope=('example', 'rule', 'v1'), valid=lambda v: True)
        self.assertEqual(calls, [(2,), (1,), (0,)])
        self.assertEqual((out['status'], out['checks'], out['replay_error']['input']), ('SAMPLE', 1, ((2,),)))

    def test_demo_checks_actual_histories(self):
        for letters in ('ABB', 'ABD', 'AB', 'CBA'):
            def generate(_, repeat):
                return itertools.product(letters, repeat=repeat)

            with self.subTest(letters=letters), patch.object(demo, 'product', generate), contextlib.redirect_stdout(io.StringIO()):
                if letters == 'CBA':
                    demo.events()
                else:
                    with self.assertRaisesRegex(RuntimeError, 'coverage'):
                        demo.events()

    def test_interrupted_axis(self):
        class Interrupted:
            def __len__(self):
                return 2

            def __iter__(self):
                yield 1
                raise ValueError('synthetic read failure')

        for required in (None, [(1, 2)]):
            seen = []
            result = ic.grid([Interrupted()], seen.append, seen.append, declared_axes=required)
            self.assertEqual((result['status'], result['stage'], result['count'], seen), ('ERROR', 'coverage', 0, []))

    def test_explicit_context(self):
        import z3
        x = z3.Int('x', ctx=z3.Context())
        self.assertEqual(ic.prove([x], x >= 0, x > 0)['input'], {'x': '0'})
        self.assertEqual(ic.prove([x], x >= 0, z3.Implies(x < 0, x > 0))['status'], 'UNREACHABLE')
        self.assertEqual(ic.prove([x], x > 0, x >= 0)['status'], 'PROVED_MODEL')
        y = z3.Int('x')
        for args in [([x], x > 0, y > 0), ([y], x > 0, x > 0)]:
            with self.assertRaisesRegex(ValueError, 'context'):
                ic.prove(*args)

    def test_decimal_nan(self):
        from decimal import Decimal
        for fn, cases in [(ic.grid, [[1]]), (ic.probe, [1])]:
            for kind in ('NaN', 'sNaN'):
                value = Decimal(kind)
                both = fn(cases, lambda _: value, lambda _: Decimal('NaN'))
                self.assertEqual(both['status'], 'ERROR')
                self.assertEqual(both['stage'], 'comparison')
                self.assertEqual(fn(cases, lambda _: Decimal(1), lambda _: value)['status'], 'FAIL')
                self.assertEqual(fn(cases, lambda _: value, lambda _: float('nan'))['status'], 'FAIL')

    def test_card_reports_error_without_payload(self):
        data = dict(status='SAMPLE', phase='probe', count=1, checks=1,
                    replay_error={'input': (927,), 'reason': 'private'})
        card = ic.decision_card(data)
        self.assertEqual(card.get('warnings'), ['replay_error'])
        self.assertNotIn('private', str(card))
        self.assertNotIn('927', str(card))
        full = ic.decision_card(data, detailed=True)
        self.assertEqual(full['coverage'], {'count': 1, 'checks': 1})
        self.assertEqual(full['warnings'], ['replay_error'])
        self.assertNotIn('private', str(full))
        self.assertNotIn('927', str(full))

    def test_card_distinguishes_evidence(self):
        for result, verdict, action in [
            (ic.probe([1], abs, abs), 'inconclusive', 'expand_coverage'),
            (ic.grid([[1]], abs, abs), 'supplied_only', 'declare_domain'),
            (ic.grid([[1]], abs, abs, declared_axes=[[1]]), 'exhaustive', 'report_scope'),
            (ic.grid([[1]], abs, abs, declared_axes=[[2]]), 'inconclusive', 'fix_coverage'),
            (ic.probe([1], abs, lambda x: 0), 'violation', 'reproduce'),
            (dict(status='PROVED_MODEL'), 'model_only', 'check_implementation'),
            (dict(status='ERROR'), 'inconclusive', 'inspect_error'),
        ]:
            with self.subTest(result=result):
                card = ic.decision_card(result, detailed=True)
                self.assertEqual((card['verdict'], card['next_action']), (verdict, action))
                self.assertEqual(card['complete'], verdict == 'exhaustive')
                self.assertEqual(card['warnings'], [])
