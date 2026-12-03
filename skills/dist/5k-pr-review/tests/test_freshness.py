#!/usr/bin/env python3
"""Tests for how scan.py tells the age of screenshots, recordings and preview builds: scan.py history, and the
freshness facts scan.py verify checks."""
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

    def test_history_lists_the_prs_commits_newest_first_with_how_far_behind_each_is(self):
        self.assertEqual(scan.history(self.opts()), [[s[:12], n] for n, s in enumerate(reversed(self.shas[1:]))])

    def test_behind_counts_from_the_head_and_matches_short_shas(self):
        hist = scan.history(self.opts())
        self.assertEqual(scan.behind(hist, self.head[:7]), 0)
        self.assertEqual(scan.behind(hist, self.shas[1]), 2)
        self.assertIsNone(scan.behind(hist, self.base), 'the base is not one of the PR\'s commits')
        self.assertIsNone(scan.behind(hist, 'abc'), 'too short to tell')
        self.assertIsNone(scan.behind(hist, 'unknown'), 'the word for an unrecorded commit is not a sha')
        self.assertIsNone(scan.behind(hist, None))

    def test_behind_counts_commits_after_a_merge_not_places_in_the_list(self):
        git(self.repo, 'checkout', '-q', '-b', 'side', self.shas[1])
        Path(self.repo, 'side.txt').write_text('side')
        git(self.repo, 'add', '.')
        git(self.repo, 'commit', '-q', '-m', 'side')
        side = git(self.repo, 'rev-parse', 'HEAD')
        git(self.repo, 'checkout', '-q', 'main')
        git(self.repo, 'merge', '-q', '--no-edit', 'side')
        self.head = git(self.repo, 'rev-parse', 'HEAD')
        hist = scan.history(self.opts())
        want = int(git(self.repo, 'rev-list', '--count', f'{side}..{self.head}'))
        self.assertEqual(scan.behind(hist, side), want)
        self.assertEqual(scan.behind(hist, self.shas[1]), int(git(self.repo, 'rev-list', '--count', f'{self.shas[1]}..{self.head}')))

    def test_captured_finds_every_screenshot_recording_and_preview_build(self):
        snap = {
            'scan': {'previews': 'aaaaaaa'},
            'frontend': {'groups': [{'items': [
                {'id': 'Shot', 'preview': {'thumb': 't.png', 'commit': 'bbbbbbb', 'states': [{'id': 's'}]}},
                {'id': 'NoShot', 'preview': {'missing': 'Add a catalog file.'}},
            ]}]},
            'media': {'items': [
                {'kind': 'preview', 'title': 'Build', 'url': 'https://example.com', 'commit': 'ddddddd'},
                {'kind': 'link', 'title': 'Notes', 'url': 'https://example.com/notes'},
                {'kind': 'image', 'title': 'Phone', 'commit': 'ccccccc'},
                {'kind': 'video', 'title': 'Walkthrough'},
            ]},
        }
        self.assertEqual(scan.captured(snap), [
            ('frontend.Shot.preview.commit', 'bbbbbbb'),
            ('scan.previews', 'aaaaaaa'),
            ('media.items[0] (Build)', 'ddddddd'),
            ('media.items[2] (Phone)', 'ccccccc'),
            ('media.items[3] (Walkthrough)', None),
        ])

    def test_previews_must_frame_the_build_published_beside_the_page(self):
        snap = {'frontend': {'groups': [{'items': [
            {'id': 'Bundled', 'preview': {'url': 'previews/catalog/index.html', 'live': 'https://pr-1.example.com/_catalog'}},
            {'id': 'Deployed', 'preview': {'url': 'https://pr-1.example.com/_catalog'}},
            {'id': 'Relative', 'preview': {'url': '../catalog/index.html'}},
            {'id': 'Missing', 'preview': {'missing': 'Add a catalog file.'}},
        ]}]}}
        got = scan.foreign_previews(snap)
        self.assertEqual([m.split(':')[0] for m in got], ['frontend.Deployed.preview.url', 'frontend.Relative.preview.url'])

    def test_history_command_records_the_commits_and_lists_what_is_behind(self):
        snapshot = Path(self.dir.name, 'snap.json')
        snapshot.write_text(json.dumps({'pr': {'base': self.base}, 'scan': {'head': self.head},
                                        'media': {'items': [{'kind': 'image', 'title': 'Old', 'commit': self.shas[2]},
                                                            {'kind': 'image', 'title': 'New', 'commit': self.head},
                                                            {'kind': 'video', 'title': 'Unrecorded', 'commit': 'unknown'}]}}))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            scan.cmd_history(argparse.Namespace(repo=str(self.repo), base=None, head=self.head, snapshot=str(snapshot)))
        got = json.loads(out.getvalue())
        self.assertEqual(json.loads(snapshot.read_text())['scan']['history'], scan.history(self.opts()))
        self.assertEqual(got['behind'], [{'where': 'media.items[0] (Old)', 'commit': self.shas[2], 'behind': 1}])


CANVAS = SCRIPT.parent.parent / 'assets' / 'canvas.html'


@unittest.skipUnless(shutil.which('node'), 'needs node')
class PageFreshness(unittest.TestCase):
    """The page's own freshness words, run in node from the canvas's source with a made-up snapshot."""

    def words(self, scan_block, commits):
        src = CANVAS.read_text()
        start, end = src.index('function behindBy('), src.index('function freshHtml(')
        js = ('const esc = s => String(s);\n'
              f'const D = {{ scan: {json.dumps(scan_block)}, pr: {{ headSha: "aaaaaaa" }} }};\n'
              + src[start:end]
              + f'\nconsole.log(JSON.stringify({json.dumps(commits)}.map(c => [behindBy(c), freshWords(c).html.replace(/<[^>]+>/g, "")])));')
        with tempfile.TemporaryDirectory() as d:
            f = Path(d, 'fresh.js'); f.write_text(js)
            return json.loads(subprocess.run(['node', str(f)], capture_output=True, text=True, check=True).stdout)

    def test_head_behind_rebased_base_and_unrecorded_each_say_so(self):
        got = self.words({'base': 'eeeeeee', 'head': 'aaaaaaa', 'history': [['aaaaaaa00000', 0], ['bbbbbbb00000', 3]]},
                         ['aaaaaaa', 'bbbbbbb', 'ccccccc', 'eeeeeee', 'unknown', None])
        self.assertEqual(got, [
            [0, 'Based on latest commit'],
            [3, '3 commits behind'],
            [-1, 'From an earlier version of the PR'],
            ['base', 'Before this PR'],
            [None, 'Commit not recorded'],
            [None, 'Commit not recorded'],
        ])


if __name__ == '__main__':
    unittest.main()
