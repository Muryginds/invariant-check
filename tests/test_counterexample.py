import inspect
import json
import unittest
from fractions import Fraction
from unittest.mock import Mock

import invariants as ic


class Counterexample(unittest.TestCase):
    def test_exact(self):
        import z3 as z
        ctx = z.Context()
        x, b, q = z.Int('x', ctx), z.Bool('b', ctx), z.Real('q', ctx)
        terms = [q, x, b]
        domain = z.And(x == -7, b, q * 3 == -1)
        rule = z.Implies(b, x > 0)
        old = ic.prove(terms, domain, rule)
        self.assertEqual(old['input']['x'], '-7')
        self.assertFalse(any(k.startswith('typed_') for k in old))
        json.dumps(old)
        self.assertIn('typed', inspect.signature(ic.prove).parameters)
        r = ic.prove(terms, domain, rule, typed=True)
        self.assertEqual(r['status'], 'FAIL')
        for name in ('witness', 'guard_witness', 'input'):
            self.assertEqual(r[name], old[name])
            args = r['typed_' + name]
            self.assertEqual(args, (Fraction(-1, 3), -7, True))
            self.assertEqual(tuple(map(type, args)), (Fraction, int, bool))
        with self.assertRaises(ValueError):
            ic.prove(terms, domain, rule, typed=1)

    def test_unsupported(self):
        import z3 as z
        x, bits = z.Int('x'), z.BitVec('bits', 8)
        try:
            r = ic.prove([x, bits], z.And(x == 2, bits == 5), x == 3, typed=True)
        except TypeError as exc:
            self.fail('conversion hid the verdict: ' + str(exc))
        self.assertEqual((r['status'], r['input']['x']), ('FAIL', '2'))
        self.assertIsNone(r['typed_input'])
        self.assertIsNone(r['typed_witness'])
        self.assertNotIn('typed_guard_witness', r)
        a = z.Real('a')
        irrational = ic.prove([a], z.And(a > 0, a*a == 2), a < 0, typed=True)
        self.assertIsNone(irrational['typed_input'])
        for rule, status in ((x >= 0, 'PROVED_MODEL'),
                             (z.Implies(x < 0, x == 0), 'UNREACHABLE')):
            out = ic.prove([x], x == 2, rule, typed=True)
            self.assertEqual(out['status'], status)
            self.assertNotIn('typed_input', out)
        empty = ic.prove([x], z.And(x > 0, x < 0), x > 1, typed=True)
        self.assertEqual(empty['status'], 'EMPTY')
        self.assertFalse(any(k.startswith('typed_') for k in empty))

    def test_replay(self):
        import z3 as z
        replay = getattr(ic, 'replay_counterexample', None)
        self.assertTrue(callable(replay), 'missing replay_counterexample')
        x, y = z.Ints('x y')
        r = ic.prove([y, x], z.And(x == 3, y == 8), y < x, typed=True)
        r['typed_witness'] = (99, 99)
        r['typed_guard_witness'] = (77, 77)
        fn = Mock(side_effect=lambda a, b: a - b)
        self.assertEqual(replay(r, fn, valid=lambda t: t == (8, 3)), 5)
        fn.assert_called_once_with(8, 3)
        fn.reset_mock()
        for other in ('EMPTY', 'PROVED_MODEL', 'UNREACHABLE', 'UNKNOWN', 'ERROR'):
            with self.assertRaises(ValueError):
                replay(dict(r, status=other), fn, valid=bool)
        for bad in (None, (), (8,), ('8', 3), (8, 3.0)):
            with self.assertRaises(ValueError):
                replay(dict(r, typed_input=bad), fn, valid=bool)
        for answer in (False, 1):
            with self.assertRaises(ValueError):
                replay(r, fn, valid=lambda t: answer)
        with self.assertRaises(ValueError):
            replay(ic.prove([y, x], z.And(x == 3, y == 8), y < x), fn, valid=bool)
        fn.assert_not_called()
        with self.assertRaises(ZeroDivisionError):
            replay(r, lambda a, b: 1 / 0, valid=bool)
        for detailed in (False, True):
            card = ic.decision_card(r, detailed=detailed)
            changed = dict(r, typed_input=(2, 1), input={'x': '1', 'y': '2'}, model='other')
            self.assertEqual(card, ic.decision_card(changed, detailed=detailed))
            self.assertFalse(card['complete'])

    def test_flow(self):
        import z3 as z
        x = z.Int('x')
        valid = lambda t: len(t) == 1 and type(t[0]) is int and 0 <= t[0] <= 40
        reference = lambda n: n > 0
        broken = lambda n: n < 0
        fixed = lambda n: n >= 1
        model = ic.prove([x], x == 40, (x > 0) == (x < 0), typed=True)
        self.assertEqual(model['status'], 'FAIL')
        self.assertIs(ic.replay_counterexample(model, broken, valid=valid), False)
        self.assertIs(ic.replay_counterexample(model, reference, valid=valid), True)
        sample = ic.probe([40], reference, broken)
        grid = ic.grid([[40]], reference, broken, declared_axes=[(40,)])
        for result in (sample, grid):
            self.assertEqual(result['status'], 'FAIL')
            self.assertIs(result['expected'], True)
            self.assertIs(result['actual'], False)
        def failure(t):
            return 'positive' if reference(*t) and not broken(*t) else None
        self.assertIs(reference(0), broken(0))
        for args in (model['typed_input'], sample['input'], grid['input']):
            self.assertEqual(args, (40,))
            self.assertIs(reference(*args), True)
            self.assertIs(broken(*args), False)
            r = ic.reduce_args(args, failure, valid=valid)
            self.assertEqual((r['status'], r['input']), ('REDUCED', (1,)))
            self.assertIs(reference(*r['input']), True)
            self.assertIs(broken(*r['input']), False)
            self.assertIs(fixed(*r['input']), reference(*r['input']))
        def check(fn):
            return ic.grid([range(41)], reference, fn, declared_axes=[tuple(range(41))])
        mismatch = check(broken)
        self.assertEqual((mismatch['status'], mismatch['input']), ('FAIL', (1,)))
        ok = check(fixed)
        self.assertEqual((ok['status'], ok['checked'], ok['declared_total']),
                         ('EXHAUSTIVE', 41, 41))

    def test_solver_calls(self):
        import z3 as z
        from unittest.mock import patch
        x = z.Int('x')
        check = z.Solver.check
        for rule, expected in ((x == 0, 2), (z.Implies(x >= 1, x == 0), 3)):
            for opts in ({}, {'typed': True}):
                with patch.object(z.Solver, 'check', autospec=True, side_effect=check) as spy:
                    r = ic.prove([x], x == 1, rule, **opts)
                self.assertEqual((r['status'], spy.call_count), ('FAIL', expected))

    def test_no_early_call(self):
        fn = Mock()
        r = {'status': 'FAIL', 'input': {'x': '1'}, 'typed_input': (1,)}
        with self.assertRaises(ValueError):
            ic.replay_counterexample(r, fn, valid=lambda t: False)
        self.assertEqual(fn.call_count, 0, 'called before validation')

    def test_public_projection(self):
        import z3 as z
        x = z.Int('x')
        r = ic.prove([x], x == 1, z.Implies(x == 1, x == 2), typed=True)
        for field in ('witness', 'guard_witness', 'input', 'typed_witness',
                      'typed_guard_witness', 'typed_input', 'model'):
            self.assertIn(field, r)
            for detailed in (False, True):
                with self.subTest(field=field, detailed=detailed):
                    changed = dict(r)
                    changed[field] = (123,) if field.startswith('typed_') else (
                        'different' if field == 'model' else {'x': '123'})
                    self.assertEqual(ic.decision_card(r, detailed=detailed),
                                     ic.decision_card(changed, detailed=detailed))
