#!/usr/bin/env python3
"""Tests for how scan.py tells the age of screenshots, recordings and preview builds: scan.py history, and the
freshness facts scan.py verify checks."""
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


class Freshness(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.repo = Path(self.dir.name, 'repo')
        self.repo.mkdir()
        git(self.repo, 'init', '-q', '-b', 'main')
        git(self.repo, 'config', 'user.email', 'test@example.com')
        git(self.repo, 'config', 'user.name', 'Test')
        self.shas = []
        for n in range(4):
            Path(self.repo, 'f.txt').write_text(str(n))
            git(self.repo, 'add', '.')
            git(self.repo, 'commit', '-q', '-m', f'commit {n}')
            self.shas.append(git(self.repo, 'rev-parse', 'HEAD'))
        self.base, self.head = self.shas[0], self.shas[-1]

    def tearDown(self):
        self.dir.cleanup()

    def opts(self, **kw):
        return argparse.Namespace(repo=str(self.repo), base=self.base, head=self.head, **kw)

    def test_history_lists_the_prs_commits_newest_first(self):
        self.assertEqual(scan.history(self.opts()), [s[:12] for s in reversed(self.shas[1:])])

    def test_behind_counts_from_the_head_and_matches_short_shas(self):
        hist = scan.history(self.opts())
        self.assertEqual(scan.behind(hist, self.head[:7]), 0)
        self.assertEqual(scan.behind(hist, self.shas[1]), 2)
        self.assertIsNone(scan.behind(hist, self.base), 'the base is not one of the PR\'s commits')
        self.assertIsNone(scan.behind(hist, 'abc'), 'too short to tell')
        self.assertIsNone(scan.behind(hist, None))

    def test_captured_finds_every_screenshot_recording_and_preview_build(self):
        snap = {
            'scan': {'previews': 'aaaaaaa'},
            'frontend': {'groups': [{'items': [
                {'id': 'Shot', 'preview': {'thumb': 't.png', 'commit': 'bbbbbbb', 'states': [{'id': 's'}]}},
                {'id': 'NoShot', 'preview': {'missing': 'Add a catalog file.'}},
            ]}]},
            'media': {'items': [
                {'kind': 'preview', 'title': 'Build', 'url': 'https://example.com'},
                {'kind': 'image', 'title': 'Phone', 'commit': 'ccccccc'},
                {'kind': 'video', 'title': 'Walkthrough'},
            ]},
        }
        self.assertEqual(scan.captured(snap), [
            ('frontend.Shot.preview.commit', 'bbbbbbb'),
            ('scan.previews', 'aaaaaaa'),
            ('media.items[1] (Phone)', 'ccccccc'),
            ('media.items[2] (Walkthrough)', None),
        ])

    def test_history_command_records_the_commits_and_lists_what_is_behind(self):
        snapshot = Path(self.dir.name, 'snap.json')
        snapshot.write_text(json.dumps({'pr': {'base': self.base}, 'scan': {'head': self.head},
                                        'media': {'items': [{'kind': 'image', 'title': 'Old', 'commit': self.shas[2]},
                                                            {'kind': 'image', 'title': 'New', 'commit': self.head}]}}))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            scan.cmd_history(argparse.Namespace(repo=str(self.repo), base=None, head=self.head, snapshot=str(snapshot)))
        got = json.loads(out.getvalue())
        self.assertEqual(json.loads(snapshot.read_text())['scan']['history'], scan.history(self.opts()))
        self.assertEqual(got['behind'], [{'where': 'media.items[0] (Old)', 'commit': self.shas[2], 'behind': 1}])


if __name__ == '__main__':
    unittest.main()
