"""Synthetic controls only. Never read a profile, logs or credentials."""
import unittest
from review_inputs import readings, complete


class ReviewInputs(unittest.TestCase):
    def test_reads(self):
        def row(i, rev='a', process='one', window=0, visible=True):
            return (process, i, 'reviewer', window, 'rule', rev, visible)
        rows = [row('1'), row('1'), row('2'), row('3', 'b'), row('4', rev=None),
                row('5', window=1, rev='b'), row('1', process='two'),
                row('6', window=1, rev='b', visible=None)]
        self.assertEqual(list(readings(rows)), [('reviewer', s) for s in (
            'first', 'repeat', 'changed', 'unknown', 'restore', 'new process', 'unknown')])
        with self.assertRaises(ValueError):
            list(readings([row('1'), row('1', 'b')]))

    def test_review(self):
        required = {'a': 'contents-1', 'b': 'contents-2'}
        self.assertTrue(complete(required, required, {}))
        self.assertTrue(complete(required, {'b': 'contents-2'}, {'a': 'contents-1'}))
        self.assertFalse(complete(required, {'b': 'contents-2'}, {}))
        self.assertFalse(complete(required, {'b': 'contents-2'}, {'a': 'old'}))
        self.assertFalse(complete(required, {'a': 'stale'}, required))
        self.assertFalse(complete({}, {}, {}))
        self.assertFalse(complete({'a': None}, {'a': None}, {}))
