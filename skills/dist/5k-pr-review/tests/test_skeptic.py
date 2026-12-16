#!/usr/bin/env python3
"""Tests for the skeptic: verify's checks on the `skeptic` section, and skeptic.py's sessions, with fake `claude`,
`codex` and `agy` commands standing in for real ones."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / 'scripts'))
import scan  # noqa: E402  (imported after the path is set)
import skeptic  # noqa: E402

EXAMPLE = json.loads((SKILL / 'examples' / 'invoice-installments.json').read_text())
REPLY = {'problem': 'A client pays one invoice in parts.', 'sketch': 'Dated rows under the invoice.',
         'holdsUp': [{'title': 'Derived status', 'why': 'One place decides.'}],
         'insights': [{'title': 'Remind from installments', 'strength': 'recommend', 'problem': 'Dates are copied.',
                       'recommendation': 'Read the installment dates.', 'removes': ['reminder_schedules'], 'cost': 'None today.',
                       'today': ['Job', 'reads copy'], 'simpler': ['Job', 'reads installments'], 'files': []}]}
# Each fake logs its argv and the prompt it got, then answers with REPLY in its CLI's own format.
FAKE = textwrap.dedent('''\
    #!/usr/bin/env python3
    import json, os, sys
    name = os.path.basename(sys.argv[0])
    prompt = sys.argv[-1] if name == 'agy' else sys.stdin.read()
    with open(os.environ['FAKE_LOG'], 'a') as log:
        log.write(json.dumps({'cmd': name, 'argv': sys.argv[1:], 'prompt': prompt, 'cwd': os.getcwd()}) + '\\n')
    text = '```json\\n' + os.environ['FAKE_REPLY'] + '\\n```'
    if name == 'codex':
        open(sys.argv[sys.argv.index('-o') + 1], 'w').write(text)
    elif name == 'agy':
        print(json.dumps({'conversation_id': 'c-1', 'status': os.environ.get('FAKE_AGY_STATUS', 'SUCCESS'), 'response': text, 'error': 'quota'}))
    else:
        print(json.dumps({'type': 'result', 'is_error': False, 'result': text}))
''')


class SkepticProblems(unittest.TestCase):
    def test_the_example_passes(self):
        self.assertEqual(scan.skeptic_problems(EXAMPLE['skeptic']), [])

    def test_an_insight_needs_its_problem_kind_and_reviewers(self):
        sk = copy.deepcopy(EXAMPLE['skeptic'])
        it = sk['insights'][0]
        del it['problem']
        it['kind'] = 'maybe'
        it['raisedBy'] = ['Someone else']
        it['illustration'] = {'before': [['A']]}
        bad = scan.skeptic_problems(sk)
        for text in ('K1.problem: missing', 'K1.kind', "Someone else didn't run", 'K1.illustration'):
            self.assertTrue(any(text in b for b in bad), (text, bad))

    def test_a_reviewer_that_did_not_run_cannot_raise_an_insight(self):
        sk = copy.deepcopy(EXAMPLE['skeptic'])
        sk['models'][0]['ran'] = False
        self.assertTrue(any("Gemini 4 Carbon didn't run" in b for b in scan.skeptic_problems(sk)))


class Sessions(unittest.TestCase):
    def test_the_contract_example_passes_and_a_bad_reply_is_explained(self):
        self.assertEqual(skeptic.problems(REPLY), [])
        bad = copy.deepcopy(REPLY)
        bad['insights'][0]['strength'] = 'must'
        del bad['sketch']
        self.assertEqual(skeptic.problems(bad), ['sketch must be a non-empty string', 'insights[0].strength must be recommend or consider'])

    def test_extract_json_takes_the_last_block(self):
        self.assertEqual(skeptic.extract_json('x\n```json\n{"a": 1}\n```\n```json\n{"b": 2}\n```'), {'b': 2})
        self.assertEqual(skeptic.extract_json('Here: {"a": 1}'), {'a': 1})
        with self.assertRaises(ValueError):
            skeptic.extract_json('nothing')

    def test_sessions_are_read_only(self):
        claude, stdin = skeptic.command(skeptic.REVIEWERS['fable'], Path('/t'), Path('/o'), 'P', None)
        self.assertEqual((stdin, claude[claude.index('--tools') + 1]), ('P', 'Read,Grep,Glob'))
        self.assertIn('Bash', claude[claude.index('--disallowedTools') + 1:])
        codex, _ = skeptic.command(skeptic.REVIEWERS['astra'], Path('/t'), Path('/o'), 'P', Path('/o/l.txt'))
        self.assertEqual(codex[codex.index('-s') + 1], 'read-only')
        agy, stdin = skeptic.command(skeptic.REVIEWERS['carbon'], Path('/t'), Path('/o'), 'P', None)
        self.assertEqual((stdin, agy[agy.index('--mode') + 1], agy[-2:]), (None, 'plan', ['-p', skeptic.AGY_PREAMBLE + 'P']))


class Run(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.repo, self.bin, self.log = root / 'repo', root / 'bin', root / 'log.jsonl'
        self.repo.mkdir(); self.bin.mkdir()
        git = lambda *a: subprocess.run(['git', *a], cwd=self.repo, check=True, capture_output=True)
        git('init', '-q', '-b', 'main'); git('config', 'user.email', 't@t'); git('config', 'user.name', 't')
        (self.repo / 'app.py').write_text('a = 1\n'); git('add', '.'); git('commit', '-qm', 'base')
        git('checkout', '-qb', 'feature'); (self.repo / 'app.py').write_text('a = 2\n'); git('commit', '-qam', 'change')
        (root / 'brief.md').write_text('# Make a two\n\nUsers need a two.')

    def tearDown(self):
        self.temp.cleanup()

    def run_skeptic(self, *tools, **env):
        for tool in tools:
            path = self.bin / tool
            path.write_text(FAKE); path.chmod(0o755)
        environment = {**os.environ, 'PATH': f'{self.bin}:{os.path.dirname(sys.executable)}:/usr/bin:/bin',
                       'FAKE_LOG': str(self.log), 'FAKE_REPLY': json.dumps(REPLY), **env}
        out = Path(self.temp.name) / 'out'
        done = subprocess.run([sys.executable, str(SKILL / 'scripts' / 'skeptic.py'), '--tree', str(self.repo), '--base', 'main',
                               '--brief', str(Path(self.temp.name) / 'brief.md'), '--out', str(out)],
                              env=environment, capture_output=True, text=True, timeout=60)
        return done, json.loads((out / 'summary.json').read_text()), out

    def test_each_family_reviews_alone_from_the_brief_and_code(self):
        done, summary, out = self.run_skeptic('claude', 'codex', 'agy')
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(sorted(summary['results']), ['astra', 'carbon', 'fable'])
        self.assertIn('+a = 2', (out / 'diff.patch').read_text())
        calls = [json.loads(line) for line in self.log.read_text().splitlines()]
        self.assertEqual(sorted(c['cmd'] for c in calls), ['agy', 'claude', 'codex'])
        for call in calls:
            self.assertIn('Users need a two.', call['prompt'])
            self.assertIn(str(out / 'diff.patch'), call['prompt'])
            self.assertEqual(Path(call['cwd']).resolve(), self.repo.resolve())

    def test_a_missing_or_failed_cli_is_reported_and_the_rest_still_run(self):
        done, summary, _ = self.run_skeptic('claude', 'agy', FAKE_AGY_STATUS='ERROR')
        self.assertEqual(done.returncode, 0, done.stderr)
        by = {r['key']: r for r in summary['reviewers']}
        self.assertEqual(by['astra']['error'], 'codex is not installed')
        self.assertIn('agy ended with ERROR: quota', by['carbon']['error'])
        self.assertEqual(list(summary['results']), ['fable'])


if __name__ == '__main__':
    unittest.main()
