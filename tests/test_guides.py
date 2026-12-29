"""Check the installed navigation, not a second hand-written package manifest."""
from pathlib import Path
import re
import unittest


PACKAGE = Path(__file__).resolve().parents[1] / 'invariant-check'


class Guides(unittest.TestCase):
    def test_selective_loading(self):
        skill = (PACKAGE / 'SKILL.md').read_text(encoding='utf-8')
        with self.subTest(topic='SKILL.md'):
            self.assertLessEqual(len(skill), 4200, 'always-loaded instructions')
        self.assertIn('platforms: [linux, macos]', skill.split('---', 2)[1])
        refs = {p.name for p in (PACKAGE / 'references').glob('*.md')}
        links = set(re.findall(r'\]\(references/([\w-]+\.md)\)', skill))
        self.assertEqual(links, refs)
        for name in sorted(refs):
            with self.subTest(topic='references/' + name):
                path = PACKAGE / 'references' / name
                text = path.read_text(encoding='utf-8')
                self.assertTrue(text.startswith('# '))
                self.assertLessEqual(len(text), 8000, 'split long topics')
                for target in re.findall(r'\]\(([^)]+)\)', text):
                    dest = (path.parent / target).resolve()
                    self.assertIn(PACKAGE.resolve(), dest.parents)
                    self.assertTrue(dest.is_file(), target)

    def test_navigation_controls(self):
        import shutil
        import tempfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / 'skill'
            shutil.copytree(PACKAGE, copy)
            with patch.dict(globals(), PACKAGE=copy):
                file = copy / 'SKILL.md'
                text = file.read_text(encoding='utf-8')
                for name in ('', 'references/not-found.md'):
                    file.write_text(text.replace('references/state.md', name), encoding='utf-8')
                    result = unittest.TestResult()
                    Guides('test_selective_loading').run(result)
                    self.assertFalse(result.errors)
                    self.assertTrue(result.failures, name)

    def test_budget_diagnostics(self):
        import shutil
        import tempfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / 'skill'
            shutil.copytree(PACKAGE, copy)
            with patch.dict(globals(), PACKAGE=copy):
                paths = ['SKILL.md', 'references/projects.md', 'references/schedules.md',
                         'references/state.md']
                for name in paths:
                    file = copy / name
                    file.write_text(file.read_text(encoding='utf-8').ljust(
                        4201 if name == 'SKILL.md' else 8001), encoding='utf-8')
                result = unittest.TestResult()
                Guides('test_selective_loading').run(result)
                self.assertFalse(result.errors)
                self.assertEqual(len(result.failures), 4, 'one failure per oversized guide')
                for name in paths:
                    self.assertTrue(any(name in str(case) for case, _ in result.failures), name)

    def test_counterexample_examples(self):
        import subprocess
        import sys
        for topic, call in [('prove', 'replay_counterexample('),
                            ('challenge-reduce', 'reduce_args(')]:
            text = (PACKAGE / 'references' / (topic + '.md')).read_text(encoding='utf-8')
            blocks = re.findall(r'```python\n(.*?)\n```', text, re.S)
            self.assertEqual(sum(call in block for block in blocks), 1, topic)
            for block in blocks:
                r = subprocess.run([sys.executable, '-B', '-'], input=block,
                                   cwd=PACKAGE / 'scripts', capture_output=True,
                                   timeout=20, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)
