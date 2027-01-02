import unittest
from unittest.mock import Mock
import invariants as ic


class Reduction(unittest.TestCase):
    def test_same_bug(self):
        reduce = getattr(ic, 'reduce_args', None)
        self.assertTrue(callable(reduce), 'missing reduce_args')
        def identify(t):
            if t[0] == 0:
                return 'other'
            return 'boundary' if t[0] <= -3 and t[1] >= 2 else None
        r = reduce((-20, 10), identify, valid=lambda t: t[1] > 0)
        self.assertEqual((r['status'], r['input'], r['id']),
                         ('REDUCED', (-3, 2), 'boundary'), 'wrong failure identity')
        self.assertLessEqual(r['calls'], 64)
        self.assertEqual(identify(r['input']), 'boundary')
        self.assertNotIn('trace', r)
        for bad in ((), [1], (True,), (1.0,), ((1, 2),)):
            with self.assertRaises(ValueError):
                reduce(bad, identify, valid=bool)

    def test_budgets(self):
        axes = [range(-5, 6), range(2, 17)]
        # Independent complete sequences of candidate magnitudes. Zero changes
        # the failure ID, every nonzero trial keeps it and becomes the new best.
        trials = {0: (), 1: (0,), 2: (0, 1, 0), 3: (0, 1, 0),
                  4: (0, 2, 0, 1, 0), 5: (0, 2, 0, 1, 0)}
        def expected(n, b):
            moves = trials[abs(n)]
            # Two initial validations and (unless b == 2) a final replay.
            taken = moves[:max(0, b - 3)]
            attempts = [(n,), (n,)] + [(m if n >= 0 else -m,) for m in taken]
            best = next((t for t in reversed(attempts) if t != (0,)), (0,))
            if b > 2:
                attempts.append(best)
            status = 'UNCHANGED' if best == (n,) else 'REDUCED'
            if len(taken) < len(moves):
                status = 'PARTIAL'
            return (status, best, 'nonzero' if n else 'zero', len(attempts), attempts)
        def actual(n, b):
            seen = []
            def valid(t):
                seen.append(t)
                return len(t) == 1 and type(t[0]) is int
            def bug(t):
                return 'zero' if t[0] == 0 else 'nonzero'
            r = ic.reduce_args((n,), bug, valid=valid, budget=b)
            return r['status'], r['input'], r['id'], r['calls'], seen
        r = ic.grid(axes, expected, actual,
                    declared_axes=[tuple(range(-5, 6)), tuple(range(2, 17))])
        self.assertEqual((r['status'], r['checked'], r['declared_total']),
                         ('EXHAUSTIVE', 165, 165), r)

    def test_error_reason(self):
        def broken(_):
            raise LookupError('broken check')
        for run, field in ((ic.reduce_args, 'input'), (ic.reduce_trace, 'trace')):
            r = run((3, 2), broken, valid=lambda t: True)
            self.assertEqual((r['status'], r['reason'], r[field]),
                             ('ERROR', "LookupError('broken check')", (3, 2)))
            r = run((3, 2), lambda t: 'same', valid=lambda t: 1)
            self.assertIn('invalid case or predicate', r['reason'])
            self.assertNotIn('reason', run((3, 2), lambda t: None, valid=lambda t: True))

    def test_validation(self):
        oracle = Mock(return_value='same')
        for answer in (False, 1):
            r = ic.reduce_args((3,), oracle, valid=lambda t: answer)
            self.assertEqual((r['status'], r['calls']), ('ERROR', 1))
        oracle.assert_not_called()
        r = ic.reduce_args((3,), oracle, valid=lambda t: t[0] > 0)
        self.assertEqual(r['input'], (1,))
        self.assertTrue(all(c.args[0][0] > 0 for c in oracle.call_args_list))
        for b in (True, 1, 2.5):
            with self.assertRaises(ValueError):
                ic.reduce_args((1,), oracle, valid=bool, budget=b)
        for values, expected in [([None], 'NO_FAILURE'), (['a', 'b'], 'UNSTABLE'),
                                 (['a', 'a', 'a', None], 'UNSTABLE'), ([''], 'ERROR')]:
            it = iter(values)
            r = ic.reduce_args((1,), lambda t: next(it), valid=bool)
            self.assertEqual(r['status'], expected)
        self.assertEqual(ic.reduce_args((1,), lambda t: 'a', valid=bool,
                                        budget=2)['status'], 'PARTIAL')

    def test_local_not_global(self):
        r = ic.reduce_args((10,), lambda t: 'hole' if t[0] in (3, 10) else None,
                           valid=bool)
        self.assertEqual((r['status'], r['input']), ('UNCHANGED', (10,)))

    def test_joint_control(self):
        # Distinguish the two faults even when both mutations are present.
        for n, cap, target, max_calls in [(2, 3, 2, 3), (2, 12, 1, 12)]:
            with self.subTest(cap=cap):
                r = ic.reduce_args((n,), lambda t: 'other' if t == (0,) else 'bug',
                                   valid=bool, budget=cap)
                self.assertLessEqual(r['calls'], max_calls, 'exceeded budget')
                self.assertEqual(r['input'], (target,), 'wrong failure identity')
