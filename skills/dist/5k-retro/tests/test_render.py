#!/usr/bin/env python3
"""Tests for render.py: the page holds the snapshot and the 5k shell, and refuses a snapshot with problems."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parent.parent
EXAMPLE = SKILL / 'examples' / 'billing-retro.json'
RENDER = SKILL / 'scripts' / 'render.py'


def render(data):
    with tempfile.TemporaryDirectory() as d:
        snap, page = Path(d, 'snap.json'), Path(d, 'page.html')
        snap.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        done = subprocess.run([sys.executable, str(RENDER), str(snap), str(page)], capture_output=True, text=True)
        return done, (page.read_text(encoding='utf-8') if page.exists() else None)


class Render(unittest.TestCase):
    def test_the_page_embeds_the_snapshot_and_the_shell(self):
        data = json.loads(EXAMPLE.read_text())
        data['feedback']['items'][0]['quote'] = 'closes early </script> and � survives'
        done, html = render(data)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(html.startswith('<title>Billing retro 2026-12-02</title>'))
        self.assertIn('font-family: "Inter"', html)
        self.assertNotIn('/* 5k-shell */', html)
        self.assertNotIn('�', html)
        payload = re.search(r'<script type="application/json" id="retro-data">(.*?)</script>', html, re.S)
        self.assertIsNotNone(payload, 'the page embeds the snapshot')
        back = json.loads(payload.group(1).replace('<\\/', '</'))
        self.assertEqual(back['feedback']['items'][0]['quote'], 'closes early </script> and � survives')
        self.assertIn('renderedAt', back)

    def test_a_snapshot_with_problems_is_not_rendered(self):
        data = json.loads(EXAMPLE.read_text())
        data['feedback']['items'][0]['verdict'] = 'meh'
        done, html = render(data)
        self.assertEqual(done.returncode, 1)
        self.assertIn('meh', done.stderr)
        self.assertIsNone(html)


if __name__ == '__main__':
    unittest.main()
