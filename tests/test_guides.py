"""Check the installed navigation, not a second hand-written package manifest."""
from pathlib import Path
import re
import unittest


PACKAGE = Path(__file__).resolve().parents[1] / 'invariant-check'


class Guides(unittest.TestCase):
    def test_selective_loading(self):
        skill = (PACKAGE / 'SKILL.md').read_text(encoding='utf-8')
        self.assertLessEqual(len(skill), 4200, 'always-loaded instructions')
        self.assertIn('platforms: [linux, macos]', skill.split('---', 2)[1])
        refs = {p.name for p in (PACKAGE / 'references').glob('*.md')}
        links = set(re.findall(r'\]\(references/([\w-]+\.md)\)', skill))
        self.assertEqual(links, refs)
        for name in refs:
            with self.subTest(topic=name):
                path = PACKAGE / 'references' / name
                text = path.read_text(encoding='utf-8')
                self.assertTrue(text.startswith('# '))
                self.assertLessEqual(len(text), 8000, 'split long topics')
                for target in re.findall(r'\]\(([^)]+)\)', text):
                    dest = (path.parent / target).resolve()
                    self.assertIn(PACKAGE, dest.parents)
                    self.assertTrue(dest.is_file(), target)
