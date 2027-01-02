"""A checked function must not end the process with a successful exit code."""
import sys
import unittest

from invariants import challenge, grid, probe, reduce_args, reduce_trace


def leave(*_):
    sys.exit(0)


def interrupt(*_):
    raise KeyboardInterrupt


class Exit(unittest.TestCase):
    def test_exit_is_an_error(self):
        for reference, candidate, stage in [(abs, leave, 'candidate'), (leave, abs, 'reference')]:
            for out in (grid([(1, 2)], reference, candidate), probe([1, 2], reference, candidate)):
                with self.subTest(stage=stage):
                    self.assertEqual((out['status'], out['stage'], out['input'], out['count']),
                                     ('ERROR', stage, (1,), 0))
                    self.assertIn('SystemExit', out['reason'])
        out = challenge(lambda x, y: x == y, abs, leave, axes=[(1,)], declared_axes=[(1,)])
        self.assertEqual((out['status'], out['phase']), ('ERROR', 'mutant'))

    def test_exit_during_reduction(self):
        for run in (reduce_trace, reduce_args):
            self.assertEqual(run((1, 2), leave, valid=lambda _: True)['status'], 'ERROR')

    def test_interrupt_is_not_hidden(self):
        for call in (lambda: grid([(1,)], abs, interrupt), lambda: probe([1], abs, interrupt),
                     lambda: reduce_trace((1,), interrupt, valid=lambda _: True)):
            self.assertRaises(KeyboardInterrupt, call)


if __name__ == '__main__':
    unittest.main()
