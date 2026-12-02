#!/usr/bin/env python3
"""Tests for scan.py publish: which files a republish sends, and the U+FFFD escapes it writes first."""
import argparse
import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent.parent / 'scripts' / 'scan.py'
sys.path.insert(0, str(SCRIPT.parent))
import scan  # noqa: E402  (imported after the path is set)

BAD = '�'


def publish(root, snapshot, dry_run=False):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        scan.cmd_publish(argparse.Namespace(root=str(root), snapshot=str(snapshot), dry_run=dry_run))
    return json.loads(out.getvalue())


class Publish(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name, 'site')
        (self.root / 'previews/assets').mkdir(parents=True)
        self.snapshot = Path(self.dir.name, 'snap.json')
        self.snapshot.write_text('{}')

    def tearDown(self):
        self.dir.cleanup()

    def test_each_replacement_character_becomes_an_escape_that_means_the_same(self):
        js = self.root / 'previews/assets/index.js'
        js.write_text(f'const a = `bad: {BAD}`; const b = /[{BAD}]/; const c = "{BAD}";', encoding='utf-8')
        css = self.root / 'previews/assets/index.css'
        css.write_text(f'.x::after {{ content: "{BAD}"; }}', encoding='utf-8')
        data = self.root / 'previews/states.json'
        data.write_text(json.dumps({'mark': BAD}, ensure_ascii=False), encoding='utf-8')
        res = publish(self.root, self.snapshot)
        self.assertEqual(res['escaped'], {'previews/assets/index.css': 1, 'previews/assets/index.js': 3, 'previews/states.json': 1})
        for f in (js, css, data):
            self.assertNotIn(BAD, f.read_text(encoding='utf-8'))
        self.assertEqual(js.read_text(), 'const a = `bad: \\uFFFD`; const b = /[\\uFFFD]/; const c = "\\uFFFD";')
        self.assertEqual(css.read_text(), '.x::after { content: "\\FFFD "; }')
        self.assertEqual(json.loads(data.read_text())['mark'], BAD)
        self.assertEqual(res['send'], 3)

    def test_other_files_are_left_alone_and_a_clean_publish_says_nothing(self):
        img = self.root / 'previews/shot.png'
        img.write_bytes(b'\x89PNG' + BAD.encode())
        (self.root / 'previews/assets/index.js').write_text('const ok = 1;')
        res = publish(self.root, self.snapshot)
        self.assertNotIn('escaped', res)
        self.assertEqual(img.read_bytes(), b'\x89PNG' + BAD.encode())

    def test_an_escaped_file_counts_as_unchanged_on_the_next_publish(self):
        (self.root / 'previews/assets/index.js').write_text(f'"{BAD}"', encoding='utf-8')
        publish(self.root, self.snapshot)
        self.assertEqual(publish(self.root, self.snapshot)['send'], 0)

    @unittest.skipUnless(shutil.which('node'), 'needs node')
    def test_the_escaped_script_computes_the_same_values(self):
        source = (f'const s = "{BAD}", t = `a{BAD}b${{1}}`, r = /[{BAD}]/.test("{BAD}"), j = JSON.parse(\'"{BAD}"\');'
                  ' console.log(JSON.stringify([s, t, r, j]));')
        js = self.root / 'previews/assets/index.js'
        js.write_text(source, encoding='utf-8')
        run = lambda: subprocess.run(['node', str(js)], capture_output=True, text=True, check=True).stdout
        before = run()
        publish(self.root, self.snapshot)
        self.assertNotIn(BAD, js.read_text(encoding='utf-8'))
        self.assertEqual(run(), before)

    def test_a_dry_run_counts_but_writes_nothing_and_predicts_the_send_list(self):
        js = self.root / 'previews/assets/index.js'
        js.write_text(f'"{BAD}"', encoding='utf-8')
        publish(self.root, self.snapshot)
        # A rebuild brings the character back: the escaped file is what was published, so nothing needs sending.
        js.write_text(f'"{BAD}"', encoding='utf-8')
        res = publish(self.root, self.snapshot, dry_run=True)
        self.assertEqual((res['escaped'], res['send']), ({'previews/assets/index.js': 1}, 0))
        self.assertIn(BAD, js.read_text(encoding='utf-8'))

    def test_a_character_it_cannot_escape_safely_is_reported(self):
        after_backslash = self.root / 'previews/assets/odd.js'
        after_backslash.write_text(f'const a = "\\{BAD}";', encoding='utf-8')
        other = self.root / 'previews/assets/index.js.map'
        other.write_text(f'{{"mappings": "{BAD}"}}', encoding='utf-8')
        res = publish(self.root, self.snapshot)
        self.assertNotIn('escaped', res)
        self.assertEqual(res['unescaped'], {'previews/assets/index.js.map': 1, 'previews/assets/odd.js': 1})
        self.assertIn(BAD, after_backslash.read_text(encoding='utf-8'))

if __name__ == '__main__':
    unittest.main()
