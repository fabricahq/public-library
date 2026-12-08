#!/usr/bin/env python3
"""Tests for the blast radius: the rule that turns factor ratings into a level, verify's check that the snapshot's
level matches its factors, and the facts scan.py blast gathers from a repository."""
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

GENERATED = r"generated|\.gen\.|/bindings/"


def rated(**ratings):
    every = dict.fromkeys(scan.BLAST_IMPACT + scan.BLAST_LIKELIHOOD, 'none')
    every.update(ratings)
    return {k: {'rating': v} for k, v in every.items()}


def git(repo, *args):
    return subprocess.run(['git', '-C', str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()


class Level(unittest.TestCase):
    def test_a_simple_well_tested_bug_fix_needs_no_review(self):
        level, rule = scan.blast_level(rated(reach='low', complexity='low', gaps='low'))
        self.assertEqual(level, 'minimal')
        self.assertEqual([r['step'] for r in rule], ['start', 'down'])

    def test_it_starts_at_the_worst_impact_factor(self):
        level, rule = scan.blast_level(rated(reach='low', contracts='medium', complexity='medium'))
        self.assertEqual(level, 'moderate')
        self.assertEqual(rule, [{'step': 'start', 'level': 'moderate', 'rating': 'medium', 'factors': ['contracts']}])

    def test_two_high_impact_factors_are_critical_however_well_tested(self):
        level, rule = scan.blast_level(rated(permanence='high', data='high', complexity='low', gaps='none'))
        self.assertEqual(level, 'critical')
        self.assertEqual(rule[-1], {'step': 'compound', 'level': 'critical', 'factors': ['permanence', 'data']})

    def test_complex_and_thinly_verified_goes_up_one(self):
        level, _ = scan.blast_level(rated(reach='medium', complexity='high', gaps='high'))
        self.assertEqual(level, 'high')

    def test_tests_never_lower_a_change_a_revert_cant_undo(self):
        level, rule = scan.blast_level(rated(permanence='high', complexity='low', gaps='low'))
        self.assertEqual(level, 'high')
        self.assertEqual(rule[-1]['step'], 'held')

    def test_a_contract_change_that_is_simple_and_well_tested_goes_down_one(self):
        level, _ = scan.blast_level(rated(contracts='high', complexity='low', gaps='low'))
        self.assertEqual(level, 'moderate')

    def test_an_unrated_factor_is_refused(self):
        factors = rated(reach='low')
        del factors['gaps']
        with self.assertRaisesRegex(ValueError, 'gaps'):
            scan.blast_level(factors)


class Repo(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.repo = Path(self.dir.name, 'repo')
        self.repo.mkdir()
        git(self.repo, 'init', '-q', '-b', 'main')
        git(self.repo, 'config', 'user.email', 'test@example.com')
        git(self.repo, 'config', 'user.name', 'Test')

    def tearDown(self):
        self.dir.cleanup()

    def write(self, files):
        for name, text in files.items():
            p = Path(self.repo, name)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        git(self.repo, 'add', '.')
        git(self.repo, 'commit', '-q', '-m', 'commit')
        return git(self.repo, 'rev-parse', 'HEAD')


class Verify(Repo):
    def test_a_stale_level_fails_and_a_fresh_one_passes(self):
        base = self.write({'f.txt': '0'})
        head = self.write({'f.txt': '1'})
        o = argparse.Namespace(repo=str(self.repo), base=base, head=head)
        factors = rated(reach='low', complexity='low', gaps='low')
        level, rule = scan.blast_level(factors)
        for given, ok in (('high', False), (level, True)):
            snap = {'pr': {'base': base, 'headSha': head[:7]}, 'scan': {'head': head[:7], 'history': scan.history(o)},
                    'blastRadius': {'level': given, 'rule': rule, 'factors': factors}}
            path = Path(self.dir.name, 'snap.json')
            path.write_text(json.dumps(snap))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                try:
                    scan.cmd_verify(argparse.Namespace(repo=str(self.repo), base=base, head=head, snapshot=str(path),
                                                       schema_diff=None, frontend=None, props=None, generated=GENERATED))
                except SystemExit:
                    pass
            got = json.loads(out.getvalue())
            self.assertEqual(got['ok'], ok, got['mismatches'])
            self.assertIn('blastRadius', got['checked'])


class Signals(Repo):
    def blast(self, base, head):
        o = argparse.Namespace(repo=str(self.repo), base=base, head=head, migrations='**/migrations/*.sql', catalog='',
                               generated=GENERATED, max_files=15)
        return scan.blast(o)

    def test_it_finds_risky_migrations_sensitive_paths_and_dependents(self):
        base = self.write({
            'web/lib/money.ts': 'export const cents = (n: number) => Math.round(n * 100);\n',
            'web/pages/invoice.tsx': "import { cents } from '../lib/money';\nexport const A = () => cents(1);\n",
            'web/pages/pay.tsx': "import { cents } from '@/lib/money';\nexport const B = () => cents(2);\n",
            'web/lib/money.test.ts': "import { cents } from './money';\n",
            'web/lib/other.ts': "import { cents } from './elsewhere/money';\n",
        })
        head = self.write({
            'web/lib/money.ts': 'export const cents = (n: number) => Math.round(n * 100) | 0;\n',
            'db/migrations/002_drop_paid.sql': '-- +goose Up\nalter table invoices drop column paid;\nupdate invoices set status = \'paid\';\n'
                                               '-- +goose Down\nalter table invoices drop column status;\n',
            'web/auth/session.ts': 'export const s = 1;\n',
            'web/auth/session.test.ts': 'test("s", () => {});\n',
        })
        got = self.blast(base, head)
        mig = got['migrations'][0]
        self.assertEqual([r['what'] for r in mig['risky']], ['drops', 'rewrites existing rows'], 'the down half never runs going forward')
        self.assertEqual(got['floors']['permanence']['atLeast'], 'high')
        self.assertEqual(got['sensitive'], [{'file': 'web/auth/session.ts', 'topics': ['auth']}], 'tests of an area are not changes to it')
        money = next(f for f in got['fanIn'] if f['file'] == 'web/lib/money.ts')
        self.assertEqual(money['dependents'], 2, 'a relative and an aliased import, but not ./elsewhere/money')
        self.assertEqual(money['testDependents'], 1)
        self.assertFalse(got['docsAndTestsOnly'])

    def test_docs_and_tests_only(self):
        base = self.write({'README.md': 'a\n'})
        head = self.write({'README.md': 'b\n', 'x.test.ts': 'test("x", () => {});\n'})
        got = self.blast(base, head)
        self.assertTrue(got['docsAndTestsOnly'])
        self.assertEqual(got['floors'], {})


if __name__ == '__main__':
    unittest.main()
