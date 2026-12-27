import contextvars
import unittest
from unittest.mock import patch

import invariants as ic


class Review(unittest.TestCase):
    def test_unending_novelty(self):
        calls = []

        def more(key, remaining_ms):
            calls.append(key)
            if len(calls) > 3:
                raise AssertionError('unexpected fourth pass')
            return key + 'x'

        result = ic.review_chain('a', more, timeout_ms=1000)
        self.assertEqual(calls, ['a', 'ax', 'axx'])
        self.assertEqual(result, {'status': 'LIMIT', 'calls': 3})

    def test_prior_basis(self):
        for stream, expected in [('aa', 'a'), ('aba', 'ab'), ('abcb', 'abc')]:
            with self.subTest(stream=stream):
                calls = []
                def step(key, ms):
                    calls.append(key)
                    return stream[len(calls)] if len(calls) < len(stream) else None
                result = ic.review_chain(stream[0], step, timeout_ms=1000)
                self.assertEqual(''.join(calls), expected)
                self.assertEqual(result, dict(status='REPEAT', calls=len(expected)))

    def test_deadline(self):
        for elapsed, status in [(9_999_999, 'STOP'), (10_000_000, 'TIMEOUT'),
                                (10_000_001, 'TIMEOUT')]:
            clock = [0]
            def finish(key, ms):
                clock[0] = elapsed
            with patch('time.monotonic_ns', side_effect=lambda: clock[0]):
                result = ic.review_chain('a', finish, timeout_ms=10)
            self.assertEqual(result, dict(status=status, calls=1))
        seen = []
        def progress(key, ms):
            seen.append(ms)
            clock[0] += 4_000_000
            return key + '!'
        clock[0] = 0
        with patch('time.monotonic_ns', side_effect=lambda: clock[0]):
            result = ic.review_chain('a', progress, timeout_ms=10)
        self.assertEqual(seen, [10, 6, 2])
        self.assertEqual(result, dict(status='TIMEOUT', calls=3))
        with patch('time.monotonic_ns', side_effect=[0, 10_000_000]):
            result = ic.review_chain('a', progress, timeout_ms=10)
        self.assertEqual(seen, [10, 6, 2])
        self.assertEqual(result, dict(status='TIMEOUT', calls=0))

    def test_bad_inputs(self):
        calls = []
        for ms in (True, 0, -1, 600001, 1.0, float('inf'), float('nan')):
            with self.assertRaises(ValueError):
                ic.review_chain('a', lambda *args: calls.append(args), timeout_ms=ms)
        for bad in (None, '', '  ', 1, [], True):
            with self.assertRaises(ValueError):
                ic.review_chain(bad, lambda *args: calls.append(args), timeout_ms=1000)
        self.assertEqual(calls, [])
        for output in ([], 1, True, '', '  '):
            result = ic.review_chain('a', lambda *args: output, timeout_ms=1000)
            self.assertEqual(result, dict(status='ERROR', calls=1))
        def fault(*args):
            calls.append(args)
            raise RuntimeError('private')
        self.assertEqual(ic.review_chain('a', fault, timeout_ms=1000),
                         dict(status='ERROR', calls=1))
        self.assertEqual(len(calls), 1)

    def test_nested_review(self):
        calls, nested = [], []
        def finish(key, ms):
            calls.append(key)
        def parent(key, ms):
            nested.append(ic.review_chain('child', finish, timeout_ms=1000))
            return 'more'
        result = ic.review_chain('parent', parent, timeout_ms=1000)
        self.assertEqual(calls, [])
        self.assertEqual(nested, [dict(status='NESTED', calls=0)])
        self.assertEqual(result, dict(status='NESTED', calls=1))
        self.assertEqual(ic.review_chain('next', finish, timeout_ms=1000),
                         dict(status='STOP', calls=1))
        self.assertEqual(calls, ['next'])
    def test_separate_contexts(self):
        # Thread defaults vary. Select the execution context explicitly.
        for make_context, status in [(contextvars.Context, 'STOP'),
                                     (contextvars.copy_context, 'NESTED')]:
            with self.subTest(context=make_context):
                called, nested = [], []

                def step(key, remaining):
                    def finish(basis, ms):
                        called.append(basis)
                    nested.append(make_context().run(ic.review_chain, 'child', finish,
                                                     timeout_ms=1000))

                parent = ic.review_chain('parent', step, timeout_ms=1000)
                self.assertEqual(parent, dict(status='STOP', calls=1))
                self.assertEqual(called, ['child'] if status == 'STOP' else [])
                self.assertEqual(nested, [dict(status=status, calls=len(called))])
