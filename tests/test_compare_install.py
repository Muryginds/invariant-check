import importlib.util
import itertools
import unittest


class Drift(unittest.TestCase):
    def test_table(self):
        self.assertIsNotNone(importlib.util.find_spec('compare_install'), 'missing comparison')
        import compare_install as ci
        table = ['same', 'update', 'local', 'parallel',
                 'parallel', 'local', 'update', 'same']
        for args, expected in zip(itertools.product('01', repeat=3), table):
            self.assertEqual(ci.classify(*args), expected, args)
        self.assertEqual(ci.classify('a', 'b', 'c'), 'conflict')
        self.assertEqual(ci.classify(None, 'b', 'c'), 'different')
        self.assertEqual(ci.classify(None, 'b', 'b'), 'same')
    def test_inventory(self):
        import compare_install as ci
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import shutil
        import runpy
        from unittest.mock import patch

        source = Path(__file__).resolve().parents[1] / 'invariant-check'
        digest = runpy.run_path(str(source / 'scripts/doctor.py'))['inventory'](source)['sha256']
        self.assertTrue(hasattr(ci, 'compare'), 'missing snapshot reader')
        with TemporaryDirectory() as tmp:
            local = Path(tmp).resolve() / 'copy'
            shutil.copytree(source, local, ignore=shutil.ignore_patterns('__pycache__'))
            args = (local, source, source, digest)
            result = ci.compare(*args)
            self.assertTrue(result['matches'])
            self.assertEqual(result['digests'], dict(base=digest, local=digest, target=digest))
            self.assertEqual(set(result['rows']), ci.FILES)
            with self.assertRaises(ValueError):
                ci.compare(local, source, source, '0' * 64)
            path = local / 'references/grid.md'
            data = path.read_bytes()
            path.write_bytes(data + b'new rule')
            self.assertEqual(ci.compare(*args)['rows']['references/grid.md'], 'local')
            self.assertEqual(ci.compare(local, source)['rows']['references/grid.md'], 'different')
            path.write_bytes(data)
            extra = local / 'extra'
            extra.touch()
            with self.assertRaises(ValueError):
                ci.compare(*args)
            path.unlink()
            with self.assertRaisesRegex(ValueError, 'missing: references/grid.md'):
                ci.compare(*args)
            extra.unlink()
            other = local / 'SKILL.md'
            other.unlink()
            other.symlink_to(source / 'SKILL.md')
            with patch.object(ci.os, 'fdopen', wraps=ci.os.fdopen) as opened:
                with self.assertRaisesRegex(ValueError, 'missing: references/grid.md'):
                    ci.compare(*args)
                opened.assert_not_called()
            other.unlink()
            shutil.copyfile(source / 'SKILL.md', other)
            with self.assertRaises(ValueError):
                ci.compare(*args)
            with self.assertRaisesRegex(ValueError, 'missing: references/grid.md'):
                ci.compare(*args)
            path.symlink_to(source / 'references/grid.md')
            with patch.object(ci.os, 'fdopen', wraps=ci.os.fdopen) as opened:
                with self.assertRaises(ValueError):
                    ci.compare(*args)
                self.assertEqual(opened.call_count, sorted(ci.FILES).index('references/grid.md'))
            path.unlink()
            path.write_bytes(data)
            original = ci.snapshot

            def change(root):
                result = original(root)
                if root == local:
                    path.write_bytes(data + b'changed')
                return result

            with patch.object(ci, 'snapshot', change), self.assertRaises(ValueError):
                ci.compare(*args)
    def test_decisions(self):
        import compare_install as ci
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import shutil

        source = Path(__file__).resolve().parents[1] / 'invariant-check'
        self.assertTrue(hasattr(ci, 'review'), 'missing review list')
        with TemporaryDirectory() as tmp:
            local, target = [Path(tmp).resolve() / n for n in ('local', 'target')]
            for folder in (local, target):
                shutil.copytree(source, folder, ignore=shutil.ignore_patterns('__pycache__'))
            a, b, c = ['references/' + n + '.md' for n in ('grid', 'state', 'results')]
            for name in (a, b, c):
                (local / name).write_text('stop on missing evidence')
            (target / b).write_text('missing evidence blocks approval')
            (target / c).write_text('approval allowed')
            def inventory():
                return [(p, p.read_bytes()) for root in (local, target)
                        for p in sorted(root.rglob('*')) if p.is_file()]
            before = inventory()
            args = (local, target, source, ci.snapshot(source)[0])
            report = ci.compare(*args)
            choices = {a: ('preserve', 'new guard'), b: ('covered', 'same refusal condition')}
            expected = {**choices, c: ('review', 'conflict')}
            for _ in range(2):
                self.assertEqual(ci.review(ci.compare(*args), choices), expected)
            self.assertEqual(inventory(), before)
            self.assertEqual(ci.compare(*args), report)
            with self.assertRaises(ValueError):
                ci.review(report, {b: ('covered', '')})
    def test_cli(self):
        from pathlib import Path
        import json
        import subprocess
        import sys
        root = Path(__file__).resolve().parents[1]
        cmd = [sys.executable, '-IB', str(root / 'tests/compare_install.py'),
               str(root / 'invariant-check')]
        for path, code in [(cmd[-1], 0), (str(root / 'absent'), 2)]:
            result = subprocess.run(cmd + [path], capture_output=True, text=True)
            self.assertTrue(result.stdout, 'missing CLI report')
            self.assertEqual(result.returncode, code)
            self.assertNotIn(str(root), result.stdout + result.stderr)
            self.assertIs(json.loads(result.stdout)['matches'], True if code == 0 else None)
