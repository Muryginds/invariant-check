import json
import math
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import regression_case as case


# Trusted bindings: round down the signed total, not toward zero.
def old(count, enabled, rate):
    return int(count * rate) if enabled else 0


def fixed(count, enabled, rate):
    return math.floor(count * rate) if enabled else 0


def valid(args):
    count, enabled, rate = args
    return 1 <= count <= 10 and abs(rate) <= 1


def observe(fn, args):
    count, enabled, rate = args
    total = count * rate if enabled else 0
    result = fn(*args)
    if type(result) is int and result <= total < result + 1:
        return 'PASS'
    if type(result) is int and total < 0 and result - 1 < total < result:
        return 'NEGATIVE_ROUNDED_UP'
    return 'OTHER'


class Regression(unittest.TestCase):
    def test_concurrent_export(self):
        with TemporaryDirectory() as tmp:
            barrier = Barrier(2, timeout=10)
            root = Path(tmp)

            def publish():
                barrier.wait()
                return case.save(root, case.FIXTURE, valid=valid, observe=lambda a: observe(old, a))

            with ThreadPoolExecutor(max_workers=2) as workers:
                jobs = [workers.submit(publish) for _ in range(2)]
                self.assertCountEqual([j.result(timeout=15) for j in jobs], [True, False])
            path, = root.iterdir()
            self.assertEqual(path.read_bytes(), case.FIXTURE)

    def test_interrupted_write(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(case.os, 'fsync', side_effect=InterruptedError), self.assertRaises(InterruptedError):
                case.save(root, case.FIXTURE, valid=valid, observe=lambda a: observe(old, a))
            self.assertEqual(list(root.iterdir()), [])

    def test_signed_total(self):
        draft = case.export(case.FIXTURE, valid=valid, observe=lambda a: observe(old, a))
        original, reduced = case.load(draft, valid=valid)
        self.assertEqual((original, reduced), ((7, True, Fraction(-1, 3)),
                                               (1, True, Fraction(-1, 3))))
        for args in (original, reduced):
            self.assertEqual(tuple(map(type, args)), (int, bool, Fraction))
            self.assertEqual(observe(old, args), 'NEGATIVE_ROUNDED_UP')
            self.assertEqual(observe(fixed, args), 'PASS')
        for args in ((3, True, Fraction(-1, 3)), (1, False, Fraction(-1, 3)),
                     (7, True, Fraction(1, 3))):
            self.assertTrue(valid(args))
            for fn in (old, fixed):
                self.assertEqual(observe(fn, args), 'PASS')

    def test_refuse_before_replay(self):
        target = Mock(return_value='NEGATIVE_ROUNDED_UP')
        for field, value in [('status','PASS'), ('status','TIMEOUT'), ('rule','other'),
                             ('version','other'), ('schema',True), ('extra','private'),
                             ('reduced',[True,True,[-1,3]]), ('original',[7,1,[-1,3]]),
                             ('reduced',[1,True,[-1,0]]), ('original',[7,True,'expression']),
                             ('reduced',[1,True,[-1,True]]), ('original',[7.0,True,[-1,3]])]:
            data = json.loads(case.FIXTURE)
            data[field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                case.export(json.dumps(data, sort_keys=True, separators=(',',':')).encode(),
                            valid=valid, observe=target)
        for answer in (False, 1):
            with self.assertRaises(ValueError):
                case.export(case.FIXTURE, valid=lambda a: True if a[0]==7 else answer, observe=target)
        target.assert_not_called()

    def test_wrong_failure(self):
        for outcome in ('PASS', 'OTHER', None):
            observer = Mock(side_effect=['NEGATIVE_ROUNDED_UP', outcome])
            with self.assertRaises(ValueError):
                case.export(case.FIXTURE, valid=valid, observe=observer)
            self.assertEqual(observer.call_count, 2)
        with self.assertRaisesRegex(RuntimeError, 'unrelated'):
            case.export(case.FIXTURE, valid=valid, observe=Mock(side_effect=RuntimeError('unrelated')))
        with self.assertRaises(ValueError):
            case.export(case.FIXTURE, valid=valid, observe=lambda a: observe(fixed, a))

    def test_publication(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            def save():
                return case.save(root, case.FIXTURE, valid=valid, observe=lambda a: observe(old,a))
            with patch.object(case.os, 'link', side_effect=InterruptedError), self.assertRaises(InterruptedError):
                save()
            self.assertEqual(list(root.iterdir()), [])
            with self.assertRaises(ValueError):
                case.save(root, case.FIXTURE, valid=valid, observe=lambda a: 'PASS')
            self.assertEqual(list(root.iterdir()), [])
            self.assertTrue(save())
            path, = root.iterdir()
            self.assertEqual(path.read_bytes(), case.FIXTURE)
            self.assertFalse(save())
            path.write_bytes(b'old')
            with self.assertRaises(FileExistsError):
                save()
            self.assertEqual(path.read_bytes(), b'old')
            self.assertEqual(list(root.iterdir()), [path])
            path.unlink()
            path.symlink_to(root / 'missing')
            with self.assertRaises(FileExistsError):
                save()
            self.assertTrue(path.is_symlink())
            self.assertEqual(list(root.iterdir()), [path])
