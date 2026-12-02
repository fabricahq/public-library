#!/usr/bin/env python3
"""Tests for scan.py duplicates and its rescan routing, in temporary Git repositories."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent.parent / 'scripts' / 'scan.py'
sys.path.insert(0, str(SCRIPT.parent))
import scan  # noqa: E402  (imported after the path is set)

STYLE = 'rounded-md border border-input bg-surface px-3 py-2 text-sm text-primary placeholder:text-muted'


def git(repo, *args):
    return subprocess.run(['git', '-C', repo, *args], check=True, capture_output=True, text=True).stdout


class Repo:
    def __init__(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = self.dir.name
        git(self.path, 'init', '-q', '-b', 'main')
        git(self.path, 'config', 'user.email', 'test@example.com')
        git(self.path, 'config', 'user.name', 'Test')

    def write(self, files):
        for name, text in files.items():
            f = Path(self.path, name)
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text)
        git(self.path, 'add', '-A')
        git(self.path, 'commit', '-q', '-m', 'change')
        return git(self.path, 'rev-parse', 'HEAD').strip()


def field(name, classes):
    return f'export function {name}() {{\n  return <input className="{classes}" />;\n}}\n'


def run(repo, base, head, **kw):
    o = argparse.Namespace(repo=repo, base=base, head=head, within=['src'], tree=None, min_tokens=40, similarity=0.6,
                           min_classes=5, max_hits=25, max_places=12, generated=r'generated|\.gen\.|/bindings/')
    for k, v in kw.items():
        setattr(o, k, v)
    return scan.duplicates(o)


class Duplicates(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        filler = {f'src/other{i}.tsx': field(f'Other{i}', f'flex items-center gap-{i} p-{i}') for i in range(6)}
        self.base = self.repo.write({'src/text-field.tsx': field('TextField', STYLE), **filler})

    def tearDown(self):
        self.repo.dir.cleanup()

    def test_an_added_copy_of_a_style_is_an_exact_hit(self):
        head = self.repo.write({'src/phone-field.tsx': field('PhoneField', STYLE)})
        res = run(self.repo.path, self.base, head)
        self.assertEqual([h['value'] for h in res['exact']], [STYLE])
        places = res['exact'][0]['places']
        self.assertTrue(places[0]['added'], 'the place the PR adds comes first')
        self.assertEqual(res['exact'][0]['placesTotal'], 2)

    def test_a_short_layout_list_is_an_idiom(self):
        head = self.repo.write({'src/a.tsx': field('A', 'flex items-center gap-2 p-1'), 'src/b.tsx': field('B', 'flex items-center gap-2 p-1')})
        self.assertEqual(run(self.repo.path, self.base, head)['exact'], [])

    def test_a_copy_on_unchanged_lines_only_is_not_reported(self):
        head = self.repo.write({'src/notes.md': 'nothing here\n'})
        res = run(self.repo.path, self.base, head)
        self.assertEqual((res['exact'], res['similar']), ([], []))

    def test_copies_that_drift_in_different_directions_still_group(self):
        toks = STYLE.split()
        head = self.repo.write({
            'src/a.tsx': field('A', ' '.join(t for t in toks if t not in ('rounded-md', 'border'))),
            'src/b.tsx': field('B', ' '.join(t for t in toks if t not in ('px-3', 'py-2'))),
            'src/c.tsx': field('C', ' '.join(t for t in toks if t not in ('text-sm', 'text-primary'))),
        })
        res = run(self.repo.path, self.base, head)
        self.assertEqual(len(res['similar']), 1, json.dumps(res['similar'], indent=1))
        group = res['similar'][0]
        self.assertEqual(group['variants'], 4)
        self.assertEqual(group['files'], 4)
        self.assertTrue(any(p['missing'] for p in group['places']))

    def test_a_cut_list_says_how_many_places_there_are(self):
        head = self.repo.write({f'src/copy{i}.tsx': field(f'Copy{i}', STYLE) for i in range(5)})
        hit = run(self.repo.path, self.base, head, max_places=3)['exact'][0]
        self.assertEqual((len(hit['places']), hit['placesTotal']), (3, 6))
        self.assertTrue(all(p['added'] for p in hit['places']))

    def test_a_within_folder_that_matches_nothing_is_an_error(self):
        head = self.repo.write({'src/x.tsx': field('X', STYLE)})
        with self.assertRaises(SystemExit):
            run(self.repo.path, self.base, head, within=['./frontend'])
        self.assertEqual(run(self.repo.path, self.base, head, within=['./src'])['filesScanned'], 8)

    def test_a_tree_at_another_commit_is_refused(self):
        head = self.repo.write({'src/x.tsx': field('X', STYLE)})
        git(self.repo.path, 'checkout', '-q', self.base)
        res = run(self.repo.path, self.base, head, tree=self.repo.path)
        self.assertIn('scan.py checkout', res['blocks']['error'])


class RescanRouting(unittest.TestCase):
    def test_a_code_change_sends_principles_a_duplicates_rerun(self):
        repo = Repo()
        try:
            base = repo.write({'src/a.tsx': field('A', STYLE)})
            head = repo.write({'src/b.css': '.b { color: red; }\n'})
            o = argparse.Namespace(repo=repo.path, base=base, head=head, since=base, migrations='**/migrations/*.sql', catalog='',
                                   generated=r'generated|\.gen\.|/bindings/')
            self.assertTrue(scan.changes(o)['redo']['duplicates'])
        finally:
            repo.dir.cleanup()


if __name__ == '__main__':
    unittest.main()
