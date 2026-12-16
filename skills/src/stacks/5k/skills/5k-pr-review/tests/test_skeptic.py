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

EXAMPLE = json.loads((SKILL / 'examples' / 'invoice-installments.json').read_text(encoding='utf-8'))
REPLY = {'problem': 'A client pays one invoice in parts.', 'sketch': 'Dated rows under the invoice.',
         'holdsUp': [{'title': 'Derived status', 'why': 'One place decides.'}],
         'insights': [{'title': 'Remind from installments', 'kind': 'recommend', 'problem': 'Dates are copied.',
                       'recommendation': 'Read the installment dates.', 'removes': ['reminder_schedules'], 'cost': 'None today.',
                       'illustration': {'before': [['Job', '→ reads', 'copy']], 'after': [['Job', '→ reads', 'installments']]}, 'details': []}]}
# Each fake logs its argv and the prompt it got, then answers with REPLY in its CLI's own format.
FAKE = textwrap.dedent('''\
    #!/usr/bin/env python3
    import json, os, sys
    name = os.path.basename(sys.argv[0])
    if sys.argv[1:] == ['--help']:
        print('--tools --permission-mode dontAsk')
        sys.exit(0)
    prompt = sys.argv[-1] if name == 'agy' else sys.stdin.read()
    with open(os.environ['FAKE_LOG'], 'a') as log:
        log.write(json.dumps({'cmd': name, 'argv': sys.argv[1:], 'prompt': prompt, 'cwd': os.getcwd()}) + '\\n')
    replies = json.loads(os.environ['FAKE_REPLIES']) if 'FAKE_REPLIES' in os.environ else [os.environ['FAKE_REPLY']]
    count_file = os.environ['FAKE_LOG'] + '.' + name
    n = int(open(count_file).read()) if os.path.exists(count_file) else 0
    open(count_file, 'w').write(str(n + 1))
    text = '```json\\n' + replies[min(n, len(replies) - 1)] + '\\n```'
    if os.environ.get('FAKE_SLEEP'):
        import time; time.sleep(float(os.environ['FAKE_SLEEP']))
    if name == 'codex':
        if not os.environ.get('FAKE_NO_WRITE'):
            open(sys.argv[sys.argv.index('-o') + 1], 'w').write(text)
        sys.exit(int(os.environ.get('FAKE_EXIT', '0')))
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

    def test_a_reviewer_that_did_not_run_cannot_raise_an_insight_and_says_why(self):
        sk = copy.deepcopy(EXAMPLE['skeptic'])
        sk['models'][0]['ran'] = False
        bad = scan.skeptic_problems(sk)
        self.assertTrue(any("Gemini 4 Carbon didn't run" in b for b in bad), bad)
        self.assertTrue(any('Gemini 4 Carbon.note' in b for b in bad), bad)

    def test_wrong_types_are_reported_not_crashed_on(self):
        sk = copy.deepcopy(EXAMPLE['skeptic'])
        it = sk['insights'][0]
        it['id'] = ['K1']
        it['removes'] = 'the table'
        it['details'] = [1]
        it['raisedBy'] = [{'name': 'Fable 5.2'}]
        sk['insights'][1]['illustration'] = {'before': ['Daily job', 'reads dates'], 'after': [['Daily job']]}
        sk['holdsUp'] = [{'title': 'x'}]
        del sk['head']
        bad = scan.skeptic_problems(sk)
        for text in ('.id: missing', '.removes: a list of strings', '.details: a list of strings', '.raisedBy: list the reviewers',
                     'K2.illustration', 'holdsUp[0]', 'skeptic.head'):
            self.assertTrue(any(text in b for b in bad), (text, bad))

    def test_at_most_five_insights(self):
        sk = copy.deepcopy(EXAMPLE['skeptic'])
        sk['insights'] = [dict(sk['insights'][0], id=f'K{n}') for n in range(6)]
        self.assertTrue(any('at most 5' in b for b in scan.skeptic_problems(sk)))

    def test_a_page_with_only_the_skeptic_renders(self):
        snap = {k: EXAMPLE[k] for k in ('schemaVersion', 'pr', 'skeptic')}
        with tempfile.TemporaryDirectory() as d:
            path, page = Path(d) / 's.json', Path(d) / 'p.html'
            path.write_text(json.dumps(snap), encoding='utf-8')
            done = subprocess.run([sys.executable, str(SKILL / 'scripts' / 'render.py'), str(path), str(page)], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertTrue(page.exists())


class Sessions(unittest.TestCase):
    def test_the_contract_example_passes_and_a_bad_reply_is_explained(self):
        self.assertEqual(skeptic.problems(REPLY), [])
        bad = copy.deepcopy(REPLY)
        bad['insights'][0]['kind'] = 'must'
        del bad['sketch']
        self.assertEqual(skeptic.problems(bad), ['sketch must be a non-empty string', 'insights[0].kind must be recommend or consider'])

    def test_the_contract_is_strict_about_types_keys_and_count(self):
        bad = copy.deepcopy(REPLY)
        bad['extra'] = 1
        bad['holdsUp'] = ['x']
        it = bad['insights'][0]
        it.update(cost=5, removes=[1], files=[], illustration={'before': ['flat'], 'after': [['ok']]})
        bad['insights'] += [copy.deepcopy(REPLY['insights'][0])] * 3
        found = skeptic.problems(bad)
        for text in ('unknown key extra', 'holdsUp must be', 'unknown key files', 'cost must be a string', 'removes must be a list of strings',
                     'illustration must be', 'at most 3'):
            self.assertTrue(any(text in b for b in found), (text, found))

    def test_a_reviewer_key_is_never_a_path(self):
        import argparse
        for key in ('../x', 'a/b', 'A', ''):
            with self.assertRaises(argparse.ArgumentTypeError):
                skeptic.parse_reviewer(f'{key}=Name,codex,m')
        self.assertEqual(skeptic.parse_reviewer('my-one=Gemini, big,antigravity,g-4,high'),
                         ('my-one', {'name': 'Gemini, big', 'harness': 'antigravity', 'model': 'g-4', 'effort': 'high'}))
        self.assertEqual(skeptic.parse_reviewer('x=X,codex,m')[1]['effort'], 'default')

    def test_extract_json_takes_the_last_block(self):
        self.assertEqual(skeptic.extract_json('x\n```json\n{"a": 1}\n```\n```json\n{"b": 2}\n```'), {'b': 2})
        self.assertEqual(skeptic.extract_json('Here: {"a": 1}'), {'a': 1})
        self.assertEqual(skeptic.extract_json('```json\n{"a": oops}\n```\nThen {"b": 2}'), {'b': 2})
        self.assertEqual(skeptic.reply_text('claude-code', '[1, 2]', None), '[1, 2]')
        with self.assertRaises(ValueError):
            skeptic.extract_json('nothing')

    def test_sessions_are_read_only(self):
        skeptic._claude_help = '--tools --permission-mode dontAsk'
        claude, stdin = skeptic.command(skeptic.REVIEWERS['fable'], Path('/t'), Path('/o'), 'P', None)
        self.assertEqual((stdin, claude[claude.index('--tools') + 1]), ('P', 'Read,Grep,Glob'))
        self.assertEqual(claude[claude.index('--add-dir') + 1], '/o')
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

    def run_skeptic(self, *tools, args=(), **env):
        for tool in tools:
            path = self.bin / tool
            path.write_text(FAKE); path.chmod(0o755)
        environment = {**os.environ, 'PATH': f'{self.bin}:{os.path.dirname(sys.executable)}:/usr/bin:/bin',
                       'FAKE_LOG': str(self.log), 'FAKE_REPLY': json.dumps(REPLY), **env}
        out = Path(self.temp.name) / 'out'
        done = subprocess.run([sys.executable, str(SKILL / 'scripts' / 'skeptic.py'), '--tree', str(self.repo), '--base', 'main',
                               '--brief', str(Path(self.temp.name) / 'brief.md'), '--out', str(out), *args],
                              env=environment, capture_output=True, text=True, timeout=60)
        return done, json.loads((out / 'summary.json').read_text()), out

    def test_each_family_reviews_alone_from_the_brief_and_code(self):
        done, summary, out = self.run_skeptic('claude', 'codex', 'agy')
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(sorted(summary['results']), ['astra', 'carbon', 'fable'])
        self.assertIn('+a = 2', (out / 'input' / 'diff.patch').read_text(encoding='utf-8'))
        self.assertEqual(sorted(p.name for p in (out / 'input').iterdir()), ['diff.patch'])
        calls = [json.loads(line) for line in self.log.read_text(encoding='utf-8').splitlines()]
        self.assertEqual(sorted(c['cmd'] for c in calls), ['agy', 'claude', 'codex'])
        for call in calls:
            self.assertIn('=====\n# Make a two\n\nUsers need a two.\n=====', call['prompt'])
            self.assertIn(str(out / 'input' / 'diff.patch'), call['prompt'])
            self.assertEqual(Path(call['cwd']).resolve(), self.repo.resolve())
            if call['cmd'] != 'codex':  # the only folder a session is given holds the diff alone
                self.assertEqual(Path(call['argv'][call['argv'].index('--add-dir') + 1]).resolve(), (out / 'input').resolve())

    def test_a_missing_or_failed_cli_is_reported_and_the_rest_still_run(self):
        done, summary, _ = self.run_skeptic('claude', 'agy', FAKE_AGY_STATUS='ERROR')
        self.assertEqual(done.returncode, 0, done.stderr)
        by = {r['key']: r for r in summary['reviewers']}
        self.assertEqual(by['astra']['error'], 'codex is not installed')
        self.assertIn('agy ended with ERROR: quota', by['carbon']['error'])
        self.assertEqual(list(summary['results']), ['fable'])

    def test_a_broken_reply_is_retried_with_only_the_reply_and_the_contract(self):
        broken = copy.deepcopy(REPLY); broken['insights'][0]['kind'] = 'must'
        done, summary, out = self.run_skeptic('claude', args=('--only', 'fable'), FAKE_REPLIES=json.dumps([json.dumps(broken), json.dumps(REPLY)]))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(list(summary['results']), ['fable'])
        second = [json.loads(line) for line in self.log.read_text(encoding='utf-8').splitlines()][1]['prompt']
        self.assertIn('kind must be recommend or consider', second)
        self.assertIn('## Output contract', second)
        self.assertNotIn('Users need a two.', second)

    def test_a_reply_still_broken_after_the_retry_is_an_error(self):
        broken = copy.deepcopy(REPLY); del broken['problem']
        done, summary, _ = self.run_skeptic('claude', args=('--only', 'fable'), FAKE_REPLY=json.dumps(broken))
        self.assertEqual(done.returncode, 1)
        self.assertIn('invalid output: problem must be', summary['reviewers'][0]['error'])

    def test_a_session_that_runs_too_long_is_stopped(self):
        done, summary, _ = self.run_skeptic('claude', args=('--only', 'fable', '--timeout', '1'), FAKE_SLEEP='5')
        self.assertEqual(summary['reviewers'][0]['error'], 'timed out after 1 seconds')

    def test_a_failed_codex_never_reuses_an_earlier_answer(self):
        done, summary, out = self.run_skeptic('codex', args=('--only', 'astra'))
        self.assertEqual(list(summary['results']), ['astra'])
        done, summary, _ = self.run_skeptic('codex', args=('--only', 'astra'), FAKE_NO_WRITE='1', FAKE_EXIT='1')
        self.assertEqual(summary['results'], {})
        self.assertIn('codex exited with status 1', summary['reviewers'][0]['error'])

    def test_an_empty_diff_or_missing_brief_stops_before_any_session(self):
        empty = subprocess.run([sys.executable, str(SKILL / 'scripts' / 'skeptic.py'), '--tree', str(self.repo), '--base', 'feature',
                                '--brief', str(Path(self.temp.name) / 'brief.md'), '--out', str(Path(self.temp.name) / 'o2')], capture_output=True, text=True)
        self.assertEqual(empty.returncode, 2); self.assertIn('no changes to review', empty.stderr)
        missing = subprocess.run([sys.executable, str(SKILL / 'scripts' / 'skeptic.py'), '--tree', str(self.repo), '--base', 'main',
                                  '--brief', str(Path(self.temp.name) / 'nope.md'), '--out', str(Path(self.temp.name) / 'o3')], capture_output=True, text=True)
        self.assertEqual(missing.returncode, 2); self.assertIn('is not a file', missing.stderr)


if __name__ == '__main__':
    unittest.main()
