#!/usr/bin/env python3
"""Tests for render.py: the page it writes holds the snapshot, and nothing the Artifact tool refuses."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parent.parent
EXAMPLE = SKILL / 'examples' / 'invoice-installments.json'


class Render(unittest.TestCase):
    def test_a_replacement_character_in_the_snapshot_is_escaped_and_survives(self):
        data = json.loads(EXAMPLE.read_text())
        data['principles']['duplicates'][0]['value'] = 'Could not decode: �'
        with tempfile.TemporaryDirectory() as d:
            snap, page = Path(d, 'snap.json'), Path(d, 'page.html')
            snap.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
            subprocess.run([sys.executable, str(SKILL / 'scripts' / 'render.py'), str(snap), str(page)], check=True, capture_output=True)
            html = page.read_text(encoding='utf-8')
        self.assertNotIn('�', html)
        payload = re.search(r'<script type="application/json" id="pr-data">(.*?)</script>', html, re.S)
        self.assertIsNotNone(payload, 'the page embeds the snapshot')
        back = json.loads(payload.group(1).replace('<\\/', '</'))
        self.assertEqual(back['principles']['duplicates'][0]['value'], 'Could not decode: �')


if __name__ == '__main__':
    unittest.main()
