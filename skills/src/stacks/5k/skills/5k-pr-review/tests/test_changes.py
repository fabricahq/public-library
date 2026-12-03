#!/usr/bin/env python3
"""Tests that scan.py verify asks every changed backend and frontend item to say what the PR changes in it."""
import argparse
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent.parent / 'scripts' / 'scan.py'
sys.path.insert(0, str(SCRIPT.parent))
import scan  # noqa: E402  (imported after the path is set)


def git(repo, *args):
    return subprocess.run(['git', '-C', str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()


class Changes(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.repo = Path(self.dir.name, 'repo')
        self.repo.mkdir()
        git(self.repo, 'init', '-q', '-b', 'main')
        git(self.repo, 'config', 'user.email', 'test@example.com')
        git(self.repo, 'config', 'user.name', 'Test')
        for n in range(2):
            Path(self.repo, 'f.txt').write_text(str(n))
            git(self.repo, 'add', '.')
            git(self.repo, 'commit', '-q', '-m', f'commit {n}')
        self.head = git(self.repo, 'rev-parse', 'HEAD')
        self.base = git(self.repo, 'rev-parse', 'HEAD~1')

    def tearDown(self):
        self.dir.cleanup()

    def verify(self, items):
        o = argparse.Namespace(repo=str(self.repo), base=self.base, head=self.head)
        snap = {'pr': {'base': self.base, 'headSha': self.head[:7]},
                'scan': {'head': self.head[:7], 'history': scan.history(o)},
                'frontend': {'groups': [{'title': 'Parts', 'items': items}]}}
        path = Path(self.dir.name, 'snap.json')
        path.write_text(json.dumps(snap))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                scan.cmd_verify(argparse.Namespace(repo=str(self.repo), base=self.base, head=self.head, snapshot=str(path),
                                                   schema_diff=None, frontend=None, props=None, generated=r"generated|\.gen\.|/bindings/"))
            except SystemExit:
                pass
        return json.loads(out.getvalue())

    def test_a_changed_item_without_changes_fails(self):
        got = self.verify([{'id': 'Pill', 'kind': 'component', 'status': 'changed', 'summary': 'A pill.'}])
        self.assertFalse(got['ok'])
        self.assertEqual(got['mismatches'], ["frontend.Pill: changed, but its `changes` don't say what the PR changes in it"])

    def test_changed_items_with_changes_and_new_items_without_pass(self):
        got = self.verify([{'id': 'Pill', 'kind': 'component', 'status': 'changed', 'summary': 'A pill.', 'changes': ['Reads partly paid.']},
                           {'id': 'Plan', 'kind': 'component', 'status': 'new', 'summary': 'A plan.'}])
        self.assertTrue(got['ok'], got['mismatches'])


if __name__ == '__main__':
    unittest.main()
