"""Check availability of independent prompts, not the quality of model replies."""
from pathlib import Path
import re
import unittest


class FieldCases(unittest.TestCase):
    def test_prompts(self):
        doc = Path(__file__).with_name('field-cases.md')
        self.assertTrue(doc.is_file(), 'missing paired prompts')
        blocks = re.split(r'^## (Q[0-9]+)\n', doc.read_text(encoding='utf-8'), flags=re.M)
        self.assertCountEqual(blocks[1::2], [f'Q{i:02}' for i in range(1, 19)])
        prompts = [text.strip() for text in blocks[2::2]]
        self.assertEqual(len(set(prompts)), 18)
        self.assertTrue(all(prompts))
