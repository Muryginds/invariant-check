"""Nested results follow the same type and NaN rules as scalar ones."""
from collections import OrderedDict, namedtuple
from decimal import Decimal
import unittest

from invariants import decision_card, grid, probe

NAN = float('nan')
Pair = namedtuple('Pair', 'left right')


class Nested(unittest.TestCase):
    def outcomes(self, expected, actual):
        g = grid([(0,)], lambda _: expected, lambda _: actual, declared_axes=[(0,)])
        p = probe([0], lambda _: expected, lambda _: actual)
        return g, p

    def test_type_difference_is_a_failure(self):
        for expected, actual in [
            ((1, True), (1, 1)), ([1, 2], [1, 2.0]), ({'paid': True}, {'paid': 1.0}),
            ({1: 'a'}, {True: 'a'}), ({(1,): 'a'}, {(True,): 'a'}), ({1}, {True}),
            (frozenset({1}), frozenset({1.0})), ((1, [2, {'x': 3}]), (1, [2, {'x': 3.0}])),
            (((1,),), ([1],)), (Pair(1, True), Pair(1, 1)),
        ]:
            with self.subTest(expected=expected, actual=actual):
                g, p = self.outcomes(expected, actual)
                self.assertEqual((g['status'], p['status']), ('FAIL', 'FAIL'))
                self.assertFalse(decision_card(g)['complete'])

    def test_value_and_shape_differences_still_fail(self):
        for expected, actual in [
            ((1, 2), (1, 3)), ((1,), (1, 2)), ((1, 2), (1,)), ({'a': 1}, {'b': 1}),
            ({'a': 1}, {'a': 1, 'b': 2}), ({1, 2}, {1}), ((NAN, 1), (NAN, 2)), ((NAN,), (1.0,)),
            (OrderedDict(a=1, b=2), OrderedDict(b=2, a=1)),
        ]:
            with self.subTest(expected=expected, actual=actual):
                g, p = self.outcomes(expected, actual)
                self.assertEqual((g['status'], p['status']), ('FAIL', 'FAIL'))

    def test_nan_on_both_sides_has_no_verdict(self):
        for expected, actual in [
            ((NAN,), (NAN,)), ((float('nan'),), (float('nan'),)), ({'x': [NAN]}, {'x': [NAN]}),
            ((Decimal('NaN'),), (Decimal('NaN'),)), ((Decimal('sNaN'),), (Decimal('sNaN'),)),
        ]:
            with self.subTest(expected=expected):
                for out in self.outcomes(expected, actual):
                    self.assertEqual((out['status'], out['stage']), ('ERROR', 'comparison'))

    def test_equal_results_pass(self):
        for value in [(), [], {}, set(), (1, True, 'x', None), {'a': [1, (2.0, False)]},
                      {1, 2}, Pair(1, True), (-0.0,)]:
            with self.subTest(value=value):
                g, p = self.outcomes(value, value)
                self.assertEqual((g['status'], p['status']), ('EXHAUSTIVE', 'SAMPLE'))
        self.assertEqual(self.outcomes({'a': 1, 'b': 2}, {'b': 2, 'a': 1})[0]['status'], 'EXHAUSTIVE')
        self.assertEqual(self.outcomes((0.0,), (-0.0,))[0]['status'], 'EXHAUSTIVE')


if __name__ == '__main__':
    unittest.main()
