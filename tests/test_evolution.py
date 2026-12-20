import unittest
from unittest.mock import Mock, call, patch
import invariants as ic
import ic_replay as pipe


class Evolution(unittest.TestCase):
    def test_contract(self):
        seen = []
        def bad(n):
            seen.append(n)
            return 0 if n == 3 else n
        with patch.object(pipe, 'recall', return_value=[]) as hints:
            r = pipe.check([0, 1], int, bad, declared_domain=range(4),
                           domain=(0, 1, 2, 2),
                           scope=('demo', 'case', 'v1'), valid=lambda _: True)
            self.assertEqual(r['status'], 'COVERAGE_MISMATCH')
            hints.assert_not_called()
        self.assertEqual((r['phase'], r['checked'], r['checks'], seen),
                         ('coverage', 0, 0, []))
        self.assertEqual((r['total'], r['declared_total']), (4, 4))
        r = pipe.check([0, 1], int, bad, domain=range(4), declared_domain=(0, 1, 2, 3))
        self.assertEqual((r['status'], r['input'], r['checked'], r['checks']),
                         ('FAIL', (3,), 4, 6))

    def test_membership(self):
        seen = []
        def candidate(x):
            seen.append(x)
            return x
        opts = dict(domain=[(1,), (2,)], declared_domain=((2,), (1,)),
                    scope=('demo', 'membership', 'v1'), valid=lambda _: True)
        with patch.object(pipe, 'recall', return_value=[(9,), (1,)]):
            r = pipe.check([(2,)], tuple, candidate, **opts)
        self.assertEqual(seen, [(1,), (2,), (1,), (2,)])
        self.assertEqual((r['status'], r['checked'], r['checks']), ('EXHAUSTIVE', 2, 4))
        seen.clear()
        r = pipe.check([True], int, candidate, domain=[1], declared_domain=(1,))
        self.assertEqual((r['status'], r['stage'], r['checks'], seen), ('ERROR', 'cases', 0, []))
        r = pipe.check([1], int, lambda _: 0, domain=[1], declared_domain=(1,))
        self.assertEqual((r['phase'], r['checks'], r['checked']), ('probe', 1, 0))

    def test_budget(self):
        for limit in (True, 0, -1, float('nan')):
            with self.assertRaises(ValueError):
                pipe.check([], int, int, domain=[1], declared_domain=[1], limit=limit)
        with self.assertRaises(ValueError):
            pipe.check([], int, int, declared_domain=[1])
        class NoRead:
            def __len__(self): return 3
            def __iter__(self): raise AssertionError('read past budget')
        r = pipe.check([0], int, int, domain=NoRead(), declared_domain=range(3), limit=2)
        self.assertEqual((r['status'], r['checks']), ('UNKNOWN', 0))
        for n, status in [(0, 'EMPTY'), (1, 'EXHAUSTIVE'), (2, 'EXHAUSTIVE'), (3, 'UNKNOWN')]:
            r = pipe.check([], int, int, domain=range(n), declared_domain=tuple(range(n)), limit=2)
            self.assertEqual((r['status'], r['checked']), (status, n if n <= 2 else 0))
        class Once:
            reads = 0
            def __len__(self): return 2
            def __iter__(self):
                self.reads += 1
                return iter((1, 2) if self.reads == 1 else (8, 9))
        axis, seen = Once(), []
        r = pipe.check([], seen.append, lambda _: None, domain=axis, declared_domain=[2, 1])
        self.assertEqual((axis.reads, seen, r['checked']), (1, [1, 2], 2))
        r = pipe.check([1], int, int, domain=[1])
        self.assertEqual(r, dict(status='EXHAUSTIVE', phase='full', total=1, count=1, checks=2))

    def test_controls(self):
        run = getattr(ic, 'challenge', None)
        self.assertIsNotNone(run, 'missing challenge')
        def ok(a, b): return min(a // 2, b // 3)
        def zero(a, b): return 0
        def feasible(a, b, n): return 0 <= n and 2*n <= a and 3*n <= b
        def maximum(a, b, n): return feasible(a, b, n) and (2*(n+1) > a or 3*(n+1) > b)
        kw = dict(axes=[range(16), range(16)], declared_axes=[tuple(range(16)), tuple(range(16))])
        self.assertEqual(run(feasible, ok, zero, **kw)['status'], 'SURVIVED')
        r = run(maximum, ok, zero, **kw)
        self.assertEqual((r['status'], r['input'], r['checked']), ('DETECTED', (2, 3), 36))
        self.assertEqual(run(maximum, zero, ok, **kw)['status'], 'INVALID_CONTROL')
        self.assertEqual(run(maximum, ok, lambda a,b: 1/0, **kw)['status'], 'ERROR')
        self.assertEqual(run(maximum, ok, zero, limit=1, **kw)['status'], 'UNKNOWN')

    def test_faults(self):
        cases = [
            ('zero', (0, 1), lambda x: x, lambda x: 0),
            ('allow', (0, 1), lambda x: x > 0, lambda x: True),
            ('edge', (0, 1), lambda x: x < 1, lambda x: x <= 1),
            ('omit', ('', 'A'), len, lambda x: len(x[:-1])),
            ('twice', ('A', 'AA'), lambda x: len(set(x)), len),
            ('round', (0, 5), lambda x: (x+5)//10, lambda x: x//10),
        ]
        expected = [(0, 1), (False, True), (True, False), (0, 1), (1, 1), (0, 1)]
        for (name, xs, good, bad), ys in zip(cases, expected):
            with self.subTest(name=name):
                rule = lambda x, y: type(y) is type(ys[xs.index(x)]) and y == ys[xs.index(x)]
                r = ic.challenge(rule, good, bad, axes=[list(xs)], declared_axes=[xs])
                self.assertEqual((r['status'], r['control_checked']), ('DETECTED', 2))

    def test_shrink(self):
        reduce = getattr(ic, 'reduce_trace', None)
        self.assertIsNotNone(reduce, 'missing reduce_trace')
        def identify(s):
            if 'B' not in s: return 'other'
            return 'repeat' if s.count('A') > 1 else None
        original = ('X', 'A', 'B', 'A', 'Y')
        r = reduce(original, identify, valid=bool, budget=40)
        self.assertEqual((r['trace'], r['id'], r['status']), (('A', 'B', 'A'), 'repeat', 'REDUCED'))
        self.assertLessEqual(r['calls'], 40)
        self.assertEqual(reduce(original, identify, valid=bool, budget=2)['status'], 'PARTIAL')
        self.assertEqual(reduce(('A', 'B'), identify, valid=bool)['status'], 'NO_FAILURE')
        answers = iter(['repeat', None])
        self.assertEqual(reduce(original, lambda _: next(answers), valid=bool)['status'], 'UNSTABLE')

    def test_card(self):
        card = getattr(ic, 'decision_card', None)
        self.assertIsNotNone(card, 'missing decision_card')
        r = pipe.check([0], abs, abs, domain=[0, 1], declared_domain=(1, 0))
        self.assertEqual(card(dict(r, reason='private', model='private')),
                         dict(status='EXHAUSTIVE', phase='full', checked=2,
                              declared_total=2, checks=3, complete=True))
        self.assertFalse(card(ic.grid([range(2)], abs, abs))['complete'])
        self.assertFalse(card(dict(status='FAIL', checked=2, declared_total=2))['complete'])
        self.assertFalse(card(dict(status='EXHAUSTIVE', checked=0, declared_total=0))['complete'])

    def test_invalid_trace(self):
        # Check calls outside reduce_trace: it turns callback exceptions into ERROR.
        for verdict in (False, 1):
            with self.subTest(verdict=verdict):
                oracle = Mock(return_value='repeat')
                r = ic.reduce_trace((1,), oracle, valid=lambda _: verdict)
                oracle.assert_not_called()
                self.assertEqual((r['status'], r['calls']), ('ERROR', 1))
        ids = iter(['repeat', 'repeat', 0])
        r = ic.reduce_trace((1,), lambda _: next(ids), valid=lambda _: True)
        self.assertEqual((r['status'], r['calls']), ('ERROR', 3))
        oracle = Mock(return_value='x')
        r = ic.reduce_trace((1,), oracle, valid=bool)
        oracle.assert_any_call((1,))
        self.assertNotIn(call(()), oracle.call_args_list)
        self.assertEqual((r['status'], r['trace']), ('UNCHANGED', (1,)))
