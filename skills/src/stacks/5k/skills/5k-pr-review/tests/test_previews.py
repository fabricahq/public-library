#!/usr/bin/env python3
"""Tests that scan.py verify catches a preview build a reader who opens the page as a plain file would see blank.

A file:// page has no origin, so Chrome and Safari refuse its module scripts and every request marked crossorigin,
which a default Vite build emits; walk.cjs and verify could both pass while every live preview showed a white frame.
"""
import argparse
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'scripts'))
import scan  # noqa: E402

VITE = '''<!doctype html>
<html>
  <head>
    <meta charset="utf-8">
    <script type="module" crossorigin src="./assets/index-3f2a.js"></script>
    <link rel="modulepreload" crossorigin href="./assets/vendor-91c0.js">
    <link rel="stylesheet" crossorigin href="./assets/index-77d1.css">
  </head>
  <body><div id="root"></div></body>
</html>
'''
CLASSIC = '''<!doctype html>
<html>
  <head>
    <meta charset="utf-8">
    <link rel="stylesheet" href="./assets/catalog.css">
    <script defer src="./assets/catalog.js"></script>
  </head>
  <body><div id="root"></div></body>
</html>
'''


def git(repo, *args):
    return subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def snapshot(*urls):
    return {'frontend': {'groups': [{'title': 'Parts', 'items': [
        {'id': f'C{n}', 'kind': 'component', 'status': 'new', 'preview': {'url': url}} for n, url in enumerate(urls)]}]}}


class PlainFile(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name, 'site')

    def tearDown(self):
        self.dir.cleanup()

    def page(self, rel, html):
        f = self.root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(html, encoding='utf-8')

    def test_a_default_vite_build_is_named_once_per_blocker_at_its_line(self):
        self.page('previews/catalog/index.html', VITE)
        got = scan.plain_file_previews(snapshot('previews/catalog/index.html?c=Pill&s=paid'), self.root)
        self.assertEqual([m.split(': has ')[0] for m in got], ['previews/catalog/index.html:5', 'previews/catalog/index.html:6', 'previews/catalog/index.html:5'])
        self.assertEqual([m.split(': has ')[1].split(', which')[0] for m in got],
                         ['<script type="module">', '<link rel="modulepreload">', 'a crossorigin attribute'])

    def test_a_classic_build_without_crossorigin_passes(self):
        self.page('previews/catalog/index.html', CLASSIC)
        self.page('previews/catalog/nested/frame.html', CLASSIC.replace('catalog.js', 'frame.js'))
        self.assertEqual(scan.plain_file_previews(snapshot('previews/catalog/index.html?c=Pill&s=paid#top'), self.root), [])

    def test_a_preview_whose_page_was_not_published_fails(self):
        self.page('previews/catalog/index.html', CLASSIC)
        got = scan.plain_file_previews(snapshot('previews/mine/index.html?c=Pill'), self.root)
        self.assertEqual(len(got), 1)
        self.assertTrue(got[0].startswith('frontend.C0.preview.url: '), got[0])
        self.assertIn("doesn't exist", got[0])

    def test_previews_framed_from_elsewhere_are_left_to_the_foreign_check(self):
        self.assertEqual(scan.plain_file_previews(snapshot('https://pr-1.example.com/_catalog'), self.root), [])


class Verify(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.repo = Path(self.dir.name, 'repo')
        self.repo.mkdir()
        git(self.repo, 'init', '-q', '-b', 'main')
        git(self.repo, 'config', 'user.email', 'test@example.com')
        git(self.repo, 'config', 'user.name', 'Test')
        for n in range(2):
            Path(self.repo, 'f.txt').write_text(str(n), encoding='utf-8')
            git(self.repo, 'add', '.')
            git(self.repo, 'commit', '-q', '-m', f'commit {n}')
        self.head = git(self.repo, 'rev-parse', 'HEAD')
        self.base = git(self.repo, 'rev-parse', 'HEAD~1')
        self.root = Path(self.dir.name, 'site')

    def tearDown(self):
        self.dir.cleanup()

    def verify(self, html, root):
        if html:
            f = self.root / 'previews' / 'catalog' / 'index.html'
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(html, encoding='utf-8')
        o = argparse.Namespace(repo=str(self.repo), base=self.base, head=self.head)
        snap = {'pr': {'base': self.base, 'headSha': self.head[:7]}, 'scan': {'head': self.head[:7], 'history': scan.history(o)},
                **snapshot('previews/catalog/index.html?c=Pill&s=paid')}
        path = Path(self.dir.name, 'snap.json')
        path.write_text(json.dumps(snap), encoding='utf-8')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                scan.cmd_verify(argparse.Namespace(repo=str(self.repo), base=self.base, head=self.head, snapshot=str(path), schema_diff=None,
                                                   frontend=None, props=None, root=root, generated=r"generated|\.gen\.|/bindings/"))
            except SystemExit:
                pass
        return json.loads(out.getvalue())

    def test_verify_asks_for_root_when_a_preview_frames_a_local_build(self):
        got = self.verify(None, None)
        self.assertFalse(got['ok'])
        self.assertEqual([m for m in got['mismatches'] if m.startswith('previews: ')][0].split(';')[0],
                         'previews: 1 frame a build under previews/')

    def test_verify_fails_a_module_build_and_passes_a_classic_one(self):
        self.assertFalse(self.verify(VITE, str(self.root))['ok'])
        got = self.verify(CLASSIC, str(self.root))
        self.assertTrue(got['ok'], got['mismatches'])
        self.assertIn('previews', got['checked'])


if __name__ == '__main__':
    unittest.main()
