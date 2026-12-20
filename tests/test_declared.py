"""A grid is not proof of coverage unless the independent contract matches."""
import unittest
from inspect import signature

from invariants import grid


class DeclaredCoverage(unittest.TestCase):
    def test_short_coupon_generator_is_not_the_contract(self):
        rates = (5, 10, 15, 20, 25, 50)
        axis = range(1, 101)
        spec = (range(1, 201), range(1, 201), rates)
        seen = []
        self.assertIn('declared_axes', signature(grid).parameters)
        result = grid((axis, axis, rates), lambda *x: seen.append(x), lambda *x: None,
                      declared_axes=spec)
        self.assertEqual((result['status'], result['total'], result['declared_total'],
                          result['count'], result['axis']),
                         ('COVERAGE_MISMATCH', 60000, 240000, 0, 0))
        self.assertEqual(seen, [])

    def test_exact_axis_membership_not_just_totals(self):
        for supplied, declared in [([1, 2], [2, 3]), ([1, 1], [1, 2]),
                                   ([1, 1], [1, 1]), ([True], [1]),
                                   ([(0, False)], [(0, 0)]), ([1], [1.0])]:
            with self.subTest(supplied=supplied, declared=declared):
                result = grid([supplied], str, str, declared_axes=[declared])
                self.assertEqual((result['status'], result['count']), ('COVERAGE_MISMATCH', 0))

    def test_order_does_not_change_membership_or_execution_order(self):
        seen = []
        result = grid([[(2, 1), (1, 2)]], seen.append, lambda x: None,
                      declared_axes=[[(1, 2), (2, 1)]])
        self.assertEqual(seen, [(2, 1), (1, 2)])
        self.assertEqual((result['status'], result['count']), ('EXHAUSTIVE', 2))

    def test_unknown_types_never_certify_coverage(self):
        for item in ([], object(), float('nan')):
            with self.subTest(item=item):
                result = grid([[item]], str, str, declared_axes=[[item]])
                self.assertEqual((result['status'], result['stage']), ('ERROR', 'coverage'))

    def test_report_distinguishes_matches_from_comparisons(self):
        def stop(n):
            if n == 1:
                raise ValueError('bad input')
            return n

        for fn, status, passed, compared in [(abs, 'EXHAUSTIVE', 3, 3),
                                              (lambda n: -n, 'FAIL', 1, 2),
                                              (stop, 'ERROR', 1, 1)]:
            result = grid([range(3)], abs, fn, declared_axes=[[0, 1, 2]])
            self.assertEqual((result['status'], result['count'], result['checked']),
                             (status, passed, compared))
        self.assertEqual(grid([range(3)], abs, abs),
                         dict(total=3, count=3, status='EXHAUSTIVE'))

    def test_limit_empty_and_shape(self):
        for axes, spec, status in [([], [], 'EMPTY'), ([[]], [[]], 'EMPTY'),
                                    ([[1]], [[1], [1]], 'COVERAGE_MISMATCH'),
                                    ([range(3)], [range(3)], 'UNKNOWN'),
                                    ([range(2)], [range(2)], 'EXHAUSTIVE')]:
            result = grid(axes, abs, abs, limit=2, declared_axes=spec)
            self.assertEqual(result['status'], status)
            self.assertEqual(result['checked'], 2 if status == 'EXHAUSTIVE' else 0)

    def test_validate_once_and_run_the_validated_snapshot(self):
        class ChangingAxis:
            calls = 0

            def __len__(self):
                return 2

            def __iter__(self):
                self.calls += 1
                return iter((1, 2) if self.calls == 1 else (8, 9))

        axis, seen = ChangingAxis(), []
        result = grid([axis], seen.append, lambda x: None, declared_axes=[[1, 2]])
        self.assertEqual((result['status'], axis.calls, seen), ('EXHAUSTIVE', 1, [1, 2]))

    def test_inconsistent_axis_iterator_is_bounded(self):
        class BadAxis:
            def __len__(self):
                return 1

            def __iter__(self):
                yield 1
                yield 2
                raise AssertionError('read beyond length + 1')

        result = grid([BadAxis()], abs, abs, declared_axes=[[1]])
        self.assertEqual((result['status'], result['count']), ('COVERAGE_MISMATCH', 0))
