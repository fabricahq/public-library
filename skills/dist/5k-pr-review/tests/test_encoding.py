#!/usr/bin/env python3
"""Tests that the page's non-ASCII characters, such as ↗, → and ·, reach the reader intact.

A browser reads a page served without a charset as windows-1252, which turns ↗ into "â†—", so the page must declare
UTF-8 itself, and the scripts must read and write UTF-8 whatever the machine's locale.
"""
import ast
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parent.parent
EXAMPLE = SKILL / 'examples' / 'invoice-installments.json'


def render(snapshot, env=None):
    with tempfile.TemporaryDirectory() as d:
        snap, page = Path(d, 'snap.json'), Path(d, 'page.html')
        snap.write_text(json.dumps(snapshot, ensure_ascii=False), encoding='utf-8')
        subprocess.run([sys.executable, str(SKILL / 'scripts' / 'render.py'), str(snap), str(page)],
                       check=True, capture_output=True, env=env)
        return page.read_bytes()


class Encoding(unittest.TestCase):
    def test_the_page_declares_utf8_before_anything_else(self):
        page = render(json.loads(EXAMPLE.read_text(encoding='utf-8')))
        head = page[:1024].decode('ascii', errors='replace')
        self.assertTrue(head.lower().startswith('<!doctype html>'), 'the Artifact tool wants a page that begins with <!DOCTYPE html>')
        # Browsers only honor a charset declared in the first 1024 bytes.
        self.assertRegex(head.lower(), r'<meta charset="?utf-8"?>')
        self.assertIn('Open on GitHub ↗'.encode('utf-8'), page)
        self.assertNotIn('â†'.encode('utf-8'), page)

    def test_render_writes_utf8_under_an_ascii_locale(self):
        data = json.loads(EXAMPLE.read_text(encoding='utf-8'))
        data['pr']['title'] = 'Pay invoices in installments → monthly · ↗ ✓'
        env = {**os.environ, 'LC_ALL': 'C', 'LANG': 'C', 'PYTHONUTF8': '0', 'PYTHONIOENCODING': 'ascii'}
        page = render(data, env).decode('utf-8')
        payload = re.search(r'<script type="application/json" id="pr-data">(.*?)</script>', page, re.S)
        back = json.loads(payload.group(1).replace('<\\/', '</'))
        self.assertEqual(back['pr']['title'], data['pr']['title'])

    def test_every_text_read_and_write_in_the_scripts_names_utf8(self):
        for script in sorted((SKILL / 'scripts').glob('*.py')):
            for node in ast.walk(ast.parse(script.read_text(encoding='utf-8'))):
                if not isinstance(node, ast.Call):
                    continue
                name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, 'id', '')
                if name not in ('read_text', 'write_text', 'open'):
                    continue
                if name == 'open' and any(isinstance(a, ast.Constant) and 'b' in str(a.value) for a in node.args[1:]):
                    continue
                kw = {k.arg: k.value for k in node.keywords}
                with self.subTest(script=script.name, line=node.lineno):
                    self.assertIn('encoding', kw, f'{script.name}:{node.lineno} {name}() uses the locale encoding')
                    self.assertEqual(getattr(kw['encoding'], 'value', '').lower().replace('-', ''), 'utf8')


if __name__ == '__main__':
    unittest.main()
