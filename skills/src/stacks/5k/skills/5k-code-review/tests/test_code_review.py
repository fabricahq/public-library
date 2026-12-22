#!/usr/bin/env python3
"""Tests for code_review.py, with fake `claude` and `codex` commands standing in for real sessions."""
import base64
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from unittest import mock
import urllib.error
import urllib.request

SKILL = Path(__file__).resolve().parent.parent
SCRIPT = SKILL / 'scripts' / 'code_review.py'
sys.path.insert(0, str(SCRIPT.parent))
import code_review  # noqa: E402  (imported after the path is set)

REVIEW = {
    'verdict': 'blocking', 'summary': 'Checked the parser.',
    'findings': [{'id': 'F1', 'impact': 'significant', 'likelihood': 'common', 'severity_reason': 'Every list loses its last item: significant and common.', 'category': 'defect', 'title': 'Off by one',
                  'file': 'app.py', 'line': '2', 'body': 'Drops the last item.', 'fix': 'Use <=.'}],
    'unverified': [],
    'checks': [{'check': 'AC1: prints every item', 'result': 'not-met', 'evidence': 'The loop stops one short (F1).'}],
}

# The fake commands read their instructions from environment variables the tests set:
# FAKE_LOG (append each invocation's argv), FAKE_BAD_FIRST (reply without JSON until told the
# contract), FAKE_CODEX_FAIL (exit 1), FAKE_CODEX_OLD (the folder whose codex is an
# old version, which OpenAI refuses every model).
FAKE_CLAUDE = textwrap.dedent('''\
    #!/usr/bin/env python3
    import json, os, re, sys
    if sys.argv[1:] == ['--help']:
        print('  --restricted  Restricted mode\\n  --tools <tools...>\\n  choices: "dontAsk"')
        sys.exit(0)
    if sys.argv[1:] == ['auth', 'status']:
        print(json.dumps({'loggedIn': not os.environ.get('FAKE_SIGNED_OUT')}))
        sys.exit(0)
    prompt = sys.stdin.read()
    with open(os.environ['FAKE_LOG'], 'a') as log:
        log.write(json.dumps(['claude'] + sys.argv[1:]) + '\\n')
    print(json.dumps({'type': 'assistant', 'session_id': 'sess-1', 'message': {'content': [
        {'type': 'tool_use', 'name': 'Read', 'input': {'file_path': 'app.py'}}]}}))
    if os.environ.get('FAKE_SEEN') and 'You are the synthesis step' not in prompt:
        with open(os.environ['FAKE_SEEN'], 'a') as seen:
            seen.write(json.dumps({'cwd': os.getcwd(), 'app': open('app.py').read()}) + '\\n')
    failing = os.environ.get('FAKE_FAIL_REVIEWER')
    if failing and f'You are **{failing}**' in prompt:
        print('rate limited', flush=True)
        sys.exit(1)
    if 'You record a video walkthrough' in prompt:
        out = re.search(r'Save every file you produce for the person in `([^`]+)`', prompt).group(1)
        with open(os.path.join(out, 'walkthrough.webm'), 'wb') as video:
            video.write(b'webm')
        value = {'outcome': 'reproduced', 'summary': 'The last item is missing.', 'steps': ['Open the list'], 'video': 'walkthrough.webm'}
        print(json.dumps({'type': 'result', 'subtype': 'success', 'session_id': 'sess-w', 'result': '```json\\n' + json.dumps(value) + '\\n```',
                          'usage': {'input_tokens': 10, 'output_tokens': 5}}))
        sys.exit(0)
    if 'You are the synthesis step' in prompt and os.environ.get('FAKE_SYNTH_FAIL'):
        print('overloaded', flush=True)
        sys.exit(1)
    if 'You are the synthesis step' in prompt:
        merges = []
        for name, body in re.findall(r'^## (check-[a-z-]+)\\n+```json\\n(.*?)\\n```', prompt, re.M | re.S):
            for f in json.loads(body).get('findings', []):
                merges.append(f"{name}:{f['id']}")
        value = {'verdict': 'fix-first', 'summary': 'One blocking defect.',
            'conclusions': [{'kind': 'fix', 'headline': 'Loop drops the last item', 'detail': None, 'findings': ['S1']}], 'findings': [
            {'id': 'S1', 'impact': 'significant', 'likelihood': 'common', 'severity_reason': 'Every list loses its last item: significant and common.', 'category': 'defect', 'title': 'Off by one', 'file': 'app.py',
             'line': '2', 'body': 'Confirmed.', 'fix': 'Use <=.', 'merges': merges}],
            'dropped': [], 'questions': [{'question': 'Keep the old format?', 'why': 'Clients parse it.', 'blocking': True}]}
        text = 'Done.\\n```json\\n' + json.dumps(value) + '\\n```'
    elif os.environ.get('FAKE_BAD_FIRST') and 'did not meet the output contract' not in prompt:
        text = 'I looked and it seems fine.'
    else:
        text = '```json\\n' + os.environ['FAKE_REVIEW'] + '\\n```'
    print(json.dumps({'type': 'result', 'subtype': 'success', 'session_id': 'sess-1', 'result': text, 'total_cost_usd': 0.25,
                      'usage': {'input_tokens': 1000, 'output_tokens': 200}}))
''')

FAKE_CODEX = textwrap.dedent('''\
    #!/usr/bin/env python3
    import json, os, sys
    old = os.path.dirname(os.path.abspath(__file__)) == os.environ.get('FAKE_CODEX_OLD')
    if sys.argv[1:] == ['--version']:
        print('codex-cli 0.159.3' if old else 'codex-cli 0.178.0')
        sys.exit(0)
    sys.stdin.read()
    with open(os.environ['FAKE_LOG'], 'a') as log:
        log.write(json.dumps(['codex'] + sys.argv[1:]) + '\\n')
    if old:
        model = sys.argv[sys.argv.index('-m') + 1]
        print(json.dumps({'type': 'error', 'status': 400, 'error': {
            'type': 'invalid_request_error', 'code': 'model_not_found', 'subreason': 'model_not_in_accessible_catalog',
            'message': f"The '{model}' model is not supported when using Codex with a ChatGPT account."}}), flush=True)
        sys.exit(1)
    if os.environ.get('FAKE_CODEX_FAIL'):
        print('codex: not signed in', flush=True)
        sys.exit(1)
    out = sys.argv[sys.argv.index('-o') + 1]
    print(json.dumps({'type': 'thread.started', 'thread_id': 't-1'}))
    print(json.dumps({'type': 'item.started', 'item': {'type': 'command_execution', 'command': 'git diff'}}))
    print(json.dumps({'type': 'turn.completed', 'usage': {'input_tokens': 500, 'cached_input_tokens': 100, 'output_tokens': 50}}))
    with open(out, 'w') as f:
        f.write('```json\\n' + os.environ['FAKE_REVIEW'] + '\\n```')
''')

FAKE_AGY = textwrap.dedent('''\
    #!/usr/bin/env python3
    import json, os, sys
    if sys.argv[1:] == ['login', '--status']:
        if os.environ.get('FAKE_AGY_SIGNED_OUT') or (os.environ.get('FAKE_AGY_REJECT_SANDBOX_ENV') and os.environ.get('GEMINI_HOME')):
            print("Error: not signed in; run 'antigravity login' to sign in", file=sys.stderr)
            sys.exit(1)
        sys.exit(0)
    if os.environ.get('FAKE_AGY_REJECT_SANDBOX_ENV') and os.environ.get('GEMINI_HOME'):
        print(json.dumps({'event': 'result', 'result': {'conversation_id': 'c-1', 'status': 'ERROR', 'error': 'not signed in'}}))
        sys.exit(1)
    raw = sys.stdin.read()
    with open(os.environ['FAKE_LOG'], 'a') as log:
        log.write(json.dumps(['agy'] + sys.argv[1:]) + '\\n')
    if os.environ.get('FAKE_AGY_FAIL'):
        print(json.dumps({'event': 'result', 'result': {'conversation_id': 'c-1', 'status': 'ERROR', 'error': 'quota exceeded'}}))
        sys.exit(1)
    model = sys.argv[sys.argv.index('--model') + 1] if '--model' in sys.argv else 'gemini-4-carbon-high'
    print(json.dumps({'event': 'init', 'conversation_id': 'c-1', 'init': {'model': model}}))
    print(json.dumps({'event': 'step_update', 'step_update': {
        'conversation_id': 'c-1', 'step_index': 1, 'state': 'DONE', 'step_type': 'tool',
        'tool_name': 'read_file', 'tool_info': {'name': 'read_file', 'parameters': {'Path': 'app.py'}}}}))
    review = os.environ.get('FAKE_AGY_REVIEW') or os.environ['FAKE_REVIEW']
    print(json.dumps({'event': 'result', 'result': {
        'conversation_id': 'c-1', 'status': 'SUCCESS', 'response': '```json\\n' + review + '\\n```',
        'usage': {'input_tokens': 800, 'cache_read_tokens': 200, 'output_tokens': 150, 'thinking_tokens': 80}}}))
''')


class PureHelpers(unittest.TestCase):
    def test_extract_json_takes_the_last_fenced_object(self):
        text = 'first\n```json\n{"a": 1}\n```\nthen\n```json\n{"b": 2}\n```'
        self.assertEqual(code_review.extract_json(text), {'b': 2})

    def test_extract_json_falls_back_to_a_bare_object(self):
        self.assertEqual(code_review.extract_json('Here: {"verdict": "pass"} done'), {'verdict': 'pass'})

    def test_extract_json_rejects_a_reply_without_an_object(self):
        with self.assertRaises(ValueError):
            code_review.extract_json('looks fine to me')

    def test_validate_review_accepts_the_contract_example(self):
        self.assertEqual(code_review.validate_review(REVIEW), [])

    def test_validate_review_rejects_a_long_summary_and_an_unknown_check_result(self):
        bad = dict(REVIEW, summary='x' * 401, checks=[{'check': 'AC1', 'result': 'mostly'}])
        problems = code_review.validate_review(bad)
        self.assertIn('summary must be under 400 characters; put the detail in checks and findings', problems)
        self.assertIn('checks[0].result must be one of met, not-met, partly, unverified', problems)

    def test_validate_review_reports_an_unknown_severity(self):
        bad = json.loads(json.dumps(REVIEW))
        bad['findings'][0]['impact'] = 'blocking'
        self.assertIn('findings[0].impact must be one of severe, significant, minor, cosmetic', code_review.validate_review(bad))

    def synthesis(self, **changes):
        value = {'verdict': 'fix-first', 'summary': 's', 'conclusions': [{'kind': 'fix', 'headline': 'Off by one', 'detail': 'Use <=.', 'findings': ['S1']}], 'findings': [
            {'id': 'S1', 'impact': 'significant', 'likelihood': 'common', 'severity_reason': 'Every list loses its last item: significant and common.', 'category': 'defect', 'title': 't', 'body': 'b',
             'merges': ['check-docs:F1', 'check-rules:F1']}]}
        value.update(changes)
        return value

    def test_validate_synthesis_accepts_merged_duplicates(self):
        self.assertEqual(code_review.validate_synthesis(self.synthesis(), {'check-docs': REVIEW, 'check-rules': REVIEW}), [])

    def test_validate_synthesis_rejects_a_merge_of_a_finding_no_reviewer_raised(self):
        value = self.synthesis()
        value['findings'][0]['merges'] = ['check-made-up:F1', 'check-docs:F1']
        problems = code_review.validate_synthesis(value, {'check-docs': REVIEW})
        self.assertTrue(any('check-made-up:F1' in p for p in problems), problems)

    def test_validate_synthesis_rejects_a_reviewer_finding_left_unaccounted(self):
        value = self.synthesis()
        value['findings'][0]['merges'] = ['check-docs:F1']
        problems = code_review.validate_synthesis(value, {'check-docs': REVIEW, 'check-rules': REVIEW})
        self.assertTrue(any('missing: check-rules:F1' in p for p in problems), problems)
        value['dropped'] = [{'reviewer': 'check-rules', 'finding': 'F1', 'reason': 'Already handled.'}]
        self.assertEqual(code_review.validate_synthesis(value, {'check-docs': REVIEW, 'check-rules': REVIEW}), [])

    def test_validate_review_rejects_repeated_finding_ids(self):
        bad = json.loads(json.dumps(REVIEW))
        bad['findings'].append(dict(bad['findings'][0]))
        self.assertIn('finding ids must be unique; repeated: F1', code_review.validate_review(bad))

    def test_validate_synthesis_rejects_a_finding_both_merged_and_dropped(self):
        value = self.synthesis(dropped=[{'reviewer': 'check-docs', 'finding': 'F1', 'reason': 'Duplicate.'}])
        problems = code_review.validate_synthesis(value, {'check-docs': REVIEW, 'check-rules': REVIEW})
        self.assertTrue(any('listed more than once: check-docs:F1' in p for p in problems), problems)

    def test_validate_synthesis_rejects_a_drop_of_a_finding_no_reviewer_raised(self):
        value = self.synthesis(dropped=[{'reviewer': 'check-docs', 'finding': 'F9', 'reason': 'Wrong.'}])
        problems = code_review.validate_synthesis(value, {'check-docs': REVIEW, 'check-rules': REVIEW})
        self.assertTrue(any("dropped names 'check-docs:F9'" in p for p in problems), problems)

    def test_validate_synthesis_ties_the_verdict_to_blocking_questions(self):
        reviews = {'check-docs': REVIEW, 'check-rules': REVIEW}
        merged = self.synthesis()['findings'][0]
        advisory = dict(merged, impact='minor', likelihood='rare')
        ready = self.synthesis(verdict='ready', findings=[advisory], questions=[{'question': 'Q?', 'blocking': True}])
        self.assertIn("verdict can't be 'ready' while a question is blocking", code_review.validate_synthesis(ready, reviews))
        decide = self.synthesis(verdict='needs-decision', findings=[advisory], questions=[{'question': 'Q?', 'blocking': False}])
        self.assertIn("verdict 'needs-decision' needs at least one blocking question", code_review.validate_synthesis(decide, reviews))
        missing = self.synthesis(verdict='ready', findings=[advisory], questions=[{'question': 'Q?'}])
        self.assertIn('questions[0].blocking must be true or false', code_review.validate_synthesis(missing, reviews))

    def test_report_lists_dropped_findings_blocking_first(self):
        advisory = dict(REVIEW['findings'][0], id='F2', severity='low', title='Minor')
        blocking = dict(REVIEW['findings'][0], severity='high', title='Major')
        state = {'target': {'label': 'x'}, 'reviewers': {'check-docs': {'status': 'done', 'result': {'findings': [blocking, advisory]}}},
                 'synthesis': {'result': {'verdict': 'ready', 'summary': 's', 'conclusions': ['c'], 'findings': [], 'questions': [],
                                          'dropped': [{'reviewer': 'check-docs', 'finding': 'F2', 'reason': 'Style only.'},
                                                      {'reviewer': 'check-docs', 'finding': 'F1', 'reason': 'Handled in tests.'}]}}}
        report = code_review.report_markdown(state)
        self.assertIn('## Dropped by the synthesis', report)
        self.assertLess(report.index('check-docs:F1 [high] Major: Handled in tests.'), report.index('check-docs:F2 [low] Minor'))

    def test_live_server_needs_the_token_and_serves_the_fallback_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            (run_dir / 'reviewers' / 'check-docs' / 'fallback').mkdir(parents=True)
            (run_dir / 'reviewers' / 'check-docs' / 'events.jsonl').write_text('codex failed')
            (run_dir / 'reviewers' / 'check-docs' / 'fallback' / 'events.jsonl').write_text('claude ran')
            state = code_review.State(run_dir / 'state.json', {'status': 'running'})
            server = code_review.serve(state, run_dir, 0, 'tok')
            try:
                base = f'http://127.0.0.1:{server.server_address[1]}'
                get = lambda path: urllib.request.urlopen(base + path, timeout=5)
                self.assertEqual(get('/tok/').status, 200)
                self.assertEqual(json.loads(get('/tok/state.json').read())['status'], 'running')
                self.assertEqual(get('/tok/log/check-docs').read(), b'claude ran')
                for path in ('/wrong/', '/wrong/state.json', '/tok/log/..', '/tok/log/check-none'):
                    with self.assertRaises(urllib.error.HTTPError, msg=path) as caught:
                        get(path)
                    self.assertEqual(caught.exception.code, 404)
            finally:
                server.shutdown()
                server.server_close()

    def test_the_page_can_stop_a_running_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = code_review.State(Path(tmp) / 'state.json', {'status': 'running'})
            server = code_review.serve(state, Path(tmp), 0, 'tok')
            try:
                def post(path):
                    request = urllib.request.Request(f'http://127.0.0.1:{server.server_address[1]}{path}', data=b'{}',
                                                     headers={'Content-Type': 'application/json'}, method='POST')
                    return urllib.request.urlopen(request, timeout=5)
                with self.assertRaises(urllib.error.HTTPError) as caught:  # No run attached to this server.
                    post('/tok/cancel')
                self.assertEqual(caught.exception.code, 400)
                stopped = []
                server.cancel_run = lambda: stopped.append(True)
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    post('/wrong/cancel')
                self.assertEqual(caught.exception.code, 404)
                self.assertEqual(json.loads(post('/tok/cancel').read()), {'ok': True})
                self.assertEqual(stopped, [True])
                state.update(lambda data: data.update(status='cancelled'))
                with self.assertRaises(urllib.error.HTTPError):  # Already over.
                    post('/tok/cancel')
                self.assertEqual(stopped, [True])
            finally:
                server.shutdown()
                server.server_close()

    def test_line_ranges_reads_the_shapes_reviewers_write(self):
        self.assertEqual(code_review.line_ranges('42'), [(42, 42)])
        self.assertEqual(code_review.line_ranges('472-484, 528'), [(472, 484), (528, 528)])
        self.assertEqual(code_review.line_ranges(None), [])
        self.assertEqual(code_review.line_ranges('1-500'), [(1, code_review.SNIPPET_MAX_LINES)])

    def test_code_snippets_stay_inside_the_checkout(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'code'
            root.mkdir()
            (root / 'a.py').write_text(''.join(f'line {n}\n' for n in range(1, 11)))
            (Path(folder) / 'secret.txt').write_text('no')
            found = code_review.code_snippets(root, [{'file': 'a.py', 'line': '5'}, {'file': '../secret.txt', 'line': '1'},
                                                      {'file': 'missing.py', 'line': '1'}])
        self.assertEqual(list(found), ['a.py:5'])
        self.assertEqual(found['a.py:5'][0]['lines'], ['line 3', 'line 4', 'line 5', 'line 6', 'line 7'])

    def test_parse_yaml_reads_scalars_lists_and_maps(self):
        text = 'reviewers:   # in order\n  - check-security\n  - "check-payments"\nsynthesis:\n  model: opus\n  effort: high\nflag: true\nsummary: "Checks #1: payments"\n'
        self.assertEqual(code_review.parse_yaml(text, 'panel.yaml'),
                         {'reviewers': ['check-security', 'check-payments'], 'synthesis': {'model': 'opus', 'effort': 'high'}, 'flag': True,
                          'summary': 'Checks #1: payments'})

    def test_parse_yaml_names_the_line_it_cannot_read(self):
        with self.assertRaisesRegex(code_review.PanelError, 'panel.yaml:2'):
            code_review.parse_yaml('reviewers:\n  just text\n', 'panel.yaml')

    def roster(self):
        return {'reviewers': {'check-docs': {'summary': 'Docs', 'agent': {'harness': 'codex', 'model': 'm', 'effort': 'high'},
                                             'focus_text': 'Built-in docs focus.', 'source': 'built-in'},
                              'check-rules': {'summary': 'Rules', 'agent': {'harness': 'claude-code', 'model': 'opus', 'effort': 'default'},
                                              'focus_text': 'Built-in rules focus.', 'source': 'built-in'}},
                'synthesize': {'agent': {'harness': 'claude-code', 'model': 'opus', 'effort': 'high'}},
                'codex_fallback': {'harness': 'claude-code', 'model': 'opus', 'effort': 'high'}}

    def config_folder(self, files):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(['rm', '-rf', str(folder)]))
        for name, text in files.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(text)
        return folder

    def test_repo_config_replaces_extends_adds_and_orders_reviewers(self):
        roster = self.roster()
        folder = self.config_folder({
            'panel.yaml': 'reviewers:\n  - check-payments\n  - check-docs\n  - check-rules\nsynthesis:\n  effort: max\n',
            'reviewers/check-docs.md': '---\nmodel: gpt-x\n---\nOur docs focus.\n',
            'reviewers/check-rules.md': '---\nmode: append\n---\nAlso check our ADRs.\n',
            'reviewers/check-payments.md': '---\nsummary: Checks payment flows\n---\nLook for double charges.\n',
        })
        chosen, added = code_review.apply_repo_config(roster, folder, '.fabrica/5k-code-review')
        reviewers = roster['reviewers']
        self.assertEqual(chosen, ['check-payments', 'check-docs', 'check-rules'])
        self.assertEqual(added, ['check-payments'])
        self.assertEqual(reviewers['check-docs']['focus_text'], 'Our docs focus.')
        self.assertEqual(reviewers['check-docs']['agent'], {'harness': 'codex', 'model': 'gpt-x', 'effort': 'high'})
        self.assertEqual(reviewers['check-docs']['source'], 'replaced by .fabrica/5k-code-review/reviewers/check-docs.md')
        self.assertIn('Built-in rules focus.', reviewers['check-rules']['focus_text'])
        self.assertIn('Also check our ADRs.', reviewers['check-rules']['focus_text'])
        self.assertEqual(reviewers['check-payments']['summary'], 'Checks payment flows')
        self.assertEqual(reviewers['check-payments']['agent']['harness'], 'claude-code')
        self.assertEqual(roster['synthesize']['agent']['effort'], 'max')

    def test_organization_settings_sit_between_the_built_in_roster_and_the_repository(self):
        org = self.config_folder({
            'panel.yaml': 'reviewers:\n  - check-security\n  - check-docs\n  - check-payments\nsynthesis:\n  effort: max\n',
            'reviewers/check-docs.md': '---\nmodel: sonnet\n---\nOrg docs focus.\n',
            'reviewers/check-payments.md': '---\nsummary: Checks payment flows\n---\nLook for double charges.\n',
        })
        repo = self.config_folder({
            '.fabrica/5k-code-review/reviewers/check-docs.md': '---\nmode: append\n---\nAlso our ADRs.\n',
            '.fabrica/5k-code-review/reviewers/check-local.md': '---\nsummary: Local\n---\nOnly here.\n',
        })
        where = {'status': 'found', 'repo': 'acme/.fabrica', 'commit': 'a' * 40, 'folder': str(org)}
        roster, reviewers = code_review.load_roster(None, False, repo, settings_only=True, org=where)
        # The organization's list, plus what the repository adds without a list of its own.
        self.assertEqual(list(reviewers), ['check-security', 'check-docs', 'check-payments', 'check-local'])
        docs = reviewers['check-docs']
        self.assertEqual(docs['focus_text'], 'Org docs focus.\n\n## Added by this repository\n\nAlso our ADRs.')
        self.assertEqual(docs['agent']['model'], 'sonnet')
        self.assertEqual(docs['source'], 'organization, extended by .fabrica/5k-code-review/reviewers/check-docs.md')
        self.assertEqual(roster['synthesize']['agent']['effort'], 'max')
        # The settings window sees the organization's settings as inherited, and the repository's as its own.
        summary = roster['all']
        self.assertTrue(summary['reviewers']['check-payments']['builtin'])
        self.assertEqual(summary['reviewers']['check-payments']['org_file'], 'acme/.fabrica/5k-code-review/reviewers/check-payments.md')
        self.assertIsNone(summary['reviewers']['check-payments']['file'])
        self.assertEqual(summary['reviewers']['check-docs']['builtin_text'], 'Org docs focus.')
        self.assertEqual(summary['builtin_synthesis']['effort'], 'max')
        self.assertFalse(summary['reviewers']['check-rules']['included'])
        self.assertEqual(roster['config']['org']['repo'], 'acme/.fabrica')
        self.assertNotIn('folder', roster['config']['org'])

    def test_organization_settings_come_from_one_repository_cached_by_commit(self):
        cache = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(['rm', '-rf', str(cache)]))
        commit = 'b' * 40
        replies = {
            'repos/acme/.fabrica/commits/HEAD': {'sha': commit},
            f'repos/acme/.fabrica/git/trees/{commit}?recursive=1': {'tree': [
                {'type': 'blob', 'path': '5k-code-review/panel.yaml', 'sha': 'p1'},
                {'type': 'blob', 'path': '5k-code-review/reviewers/check-docs.md', 'sha': 'd1'},
                {'type': 'blob', 'path': '5k-code-review/notes.txt', 'sha': 'n1'},
                {'type': 'blob', 'path': 'README.md', 'sha': 'r1'}]},
            'repos/acme/.fabrica/git/blobs/p1': {'content': base64.b64encode(b'synthesis:\n  effort: max\n').decode()},
            'repos/acme/.fabrica/git/blobs/d1': {'content': base64.b64encode(b'Docs.\n').decode()},
        }
        calls = []
        def fake(path):
            calls.append(path)
            return (replies[path], None) if path in replies else (None, 'missing')
        with mock.patch.object(code_review, 'ORG_CACHE', cache), mock.patch.object(code_review, 'gh_api', fake):
            folder, got, status, note = code_review.fetch_org_folder('acme/.fabrica')
            self.assertEqual((got, status, note), (commit, 'found', None))
            self.assertEqual(sorted(str(p.relative_to(folder)) for p in folder.rglob('*') if p.is_file() and p.name != '.complete'),
                             ['panel.yaml', 'reviewers/check-docs.md'])
            calls.clear()
            code_review.fetch_org_folder('acme/.fabrica')
            self.assertEqual(len(calls), 1)  # Same head commit: nothing downloaded again.
            with mock.patch.object(code_review, 'gh_api', lambda path: (None, 'network down')):
                again, got, status, note = code_review.fetch_org_folder('acme/.fabrica')
                self.assertEqual((again, status), (folder, 'cached'))
                self.assertIn('network down', note)
            self.assertEqual(code_review.fetch_org_folder('acme/other')[2], 'missing')

    def test_the_organization_repository_is_a_per_person_choice(self):
        home = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(['rm', '-rf', str(home)]))
        with mock.patch.object(code_review, 'USER_SETTINGS', home / 'settings.json'):
            self.assertEqual(code_review.org_repo_choice('acme'), ('acme/.fabrica', False))
            code_review.set_org_repo('acme', 'acme/settings')
            self.assertEqual(code_review.org_repo_choice('acme'), ('acme/settings', True))
            code_review.set_org_repo('acme', '')
            self.assertEqual(code_review.org_repo_choice('acme'), (None, True))
            code_review.set_org_repo('acme', None)
            self.assertEqual(code_review.org_repo_choice('acme'), ('acme/.fabrica', False))
            with self.assertRaisesRegex(code_review.PanelError, 'owner/name'):
                code_review.set_org_repo('acme', 'https://example.com/x')

    def test_walkthroughs_need_instructions_and_a_known_record_setting(self):
        roster = self.roster()
        folder = self.config_folder({'panel.yaml': 'walkthroughs:\n  record: blocking\n'})
        with self.assertRaisesRegex(code_review.PanelError, 'needs .fabrica/5k-code-review/walkthroughs.md'):
            code_review.apply_repo_config(roster, folder, '.fabrica/5k-code-review')
        roster = self.roster()
        folder = self.config_folder({'panel.yaml': 'walkthroughs:\n  record: all\n  effort: high\n', 'walkthroughs.md': 'Run bun dev.\n'})
        code_review.apply_repo_config(roster, folder, '.fabrica/5k-code-review')
        self.assertEqual(roster['walkthroughs']['record'], 'all')
        self.assertEqual(roster['walkthroughs']['instructions'], 'Run bun dev.')
        self.assertEqual(roster['walkthroughs']['agent']['effort'], 'high')
        roster = self.roster()
        folder = self.config_folder({'panel.yaml': 'walkthroughs:\n  record: sometimes\n', 'walkthroughs.md': 'x\n'})
        with self.assertRaisesRegex(code_review.PanelError, 'record must be one of'):
            code_review.apply_repo_config(roster, folder, '.fabrica/5k-code-review')

    def test_a_walkthrough_must_save_the_video_it_names(self):
        with tempfile.TemporaryDirectory() as folder:
            value = {'outcome': 'reproduced', 'summary': 'Shown.', 'steps': [], 'video': 'walkthrough.webm'}
            self.assertIn('video walkthrough.webm is not in the output folder', ' '.join(code_review.validate_walkthrough(value, Path(folder))))
            Path(folder, 'walkthrough.webm').write_bytes(b'x')
            self.assertEqual(code_review.validate_walkthrough(value, Path(folder)), [])
            self.assertIn('a reproduced finding needs its video',
                          code_review.validate_walkthrough({**value, 'video': None}, Path(folder)))
            self.assertEqual(code_review.validate_walkthrough({**value, 'outcome': 'not-reachable', 'video': None}, Path(folder)), [])

    def test_repo_config_errors_name_the_problem(self):
        cases = {
            'no reviewer named check-nope': {'panel.yaml': 'reviewers:\n  - check-nope\n'},
            'a new reviewer needs a summary': {'reviewers/check-new.md': 'Prompt only.\n'},
            'harness must be one of': {'reviewers/check-docs.md': '---\nharness: gemini\n---\nX\n'},
            'unknown setting colour': {'panel.yaml': 'colour: blue\n'},
            'mode append needs a built-in': {'reviewers/check-new.md': '---\nsummary: S\nmode: append\n---\nX\n'},
        }
        for message, files in cases.items():
            with self.subTest(message), self.assertRaisesRegex(code_review.PanelError, message):
                code_review.apply_repo_config(self.roster(), self.config_folder(files), '.fabrica/5k-code-review')

    def test_save_settings_writes_only_a_folder_the_next_run_accepts(self):
        repo = Path(tempfile.mkdtemp())
        folder = repo / '.fabrica' / '5k-code-review'
        roster = code_review.save_settings(repo, None, {'reviewers/check-docs.md': '---\nmodel: sonnet\n---\nOur docs.\n'}, [])
        self.assertTrue((folder / 'reviewers' / 'check-docs.md').exists())
        docs = roster['all']['reviewers']['check-docs']
        self.assertEqual((docs['file'], docs['agent']['model'], docs['file_body']), ('.fabrica/5k-code-review/reviewers/check-docs.md', 'sonnet', 'Our docs.'))
        self.assertTrue(docs['builtin'])
        with self.assertRaisesRegex(code_review.PanelError, 'a new reviewer needs a summary'):
            code_review.save_settings(repo, None, {'reviewers/check-new.md': 'Prompt only.\n'}, [])
        self.assertFalse((folder / 'reviewers' / 'check-new.md').exists())
        with self.assertRaisesRegex(code_review.PanelError, 'can only write'):
            code_review.save_settings(repo, None, {'../escape.md': 'x'}, [])
        roster = code_review.save_settings(repo, None, {}, ['reviewers/check-docs.md'])
        self.assertFalse((folder / 'reviewers' / 'check-docs.md').exists())
        self.assertEqual(roster['all']['reviewers']['check-docs']['source'], 'built-in')

    def test_front_matter_only_keeps_the_built_in_prompt(self):
        roster = self.roster()
        code_review.apply_repo_config(roster, self.config_folder({'reviewers/check-docs.md': '---\nmodel: sonnet\n---\n'}), '.fabrica/5k-code-review')
        self.assertEqual(roster['reviewers']['check-docs']['agent']['model'], 'sonnet')
        self.assertIn('Built-in docs focus.', roster['reviewers']['check-docs']['focus_text'])
        with self.assertRaisesRegex(code_review.PanelError, 'a new reviewer needs a prompt'):
            code_review.apply_repo_config(self.roster(), self.config_folder({'reviewers/check-new.md': '---\nsummary: S\n---\n'}), '.fabrica/5k-code-review')

    def test_roster_summary_keeps_reviewers_panel_yaml_leaves_out(self):
        repo = Path(tempfile.mkdtemp())
        roster = code_review.save_settings(repo, None, {'panel.yaml': 'reviewers:\n  - check-docs\n'}, [])
        everyone = roster['all']['reviewers']
        self.assertEqual(list(everyone)[0], 'check-docs')
        self.assertTrue(everyone['check-docs']['included'])
        self.assertFalse(everyone['check-security']['included'])
        self.assertEqual(list(roster['reviewers']), ['check-docs'])

    def test_settings_endpoint_needs_its_token_and_a_json_body(self):
        repo = Path(tempfile.mkdtemp())
        state = code_review.State(repo / 'state.json', {'roster': None, 'config': None})
        server = code_review.serve(state, repo, 0, 'tok', repo, None)
        self.addCleanup(server.shutdown)
        base = f'http://127.0.0.1:{server.server_address[1]}'
        def post(path, body, kind='application/json'):
            request = urllib.request.Request(base + path, data=json.dumps(body).encode(), headers={'Content-Type': kind}, method='POST')
            try:
                with urllib.request.urlopen(request) as response:
                    return response.status, json.loads(response.read())
            except urllib.error.HTTPError as error:
                return error.code, None
        self.assertEqual(post('/wrong/settings', {})[0], 404)
        self.assertEqual(post('/tok/settings', {}, 'text/plain')[0], 415)
        status, reply = post('/tok/settings', {'files': {'reviewers/check-docs.md': '---\neffort: max\n---\nDocs.\n'}})
        self.assertEqual(status, 200)
        self.assertEqual(reply['roster']['reviewers']['check-docs']['agent']['effort'], 'max')
        self.assertTrue(reply['config']['found'])
        self.assertTrue((repo / '.fabrica' / '5k-code-review' / 'reviewers' / 'check-docs.md').exists())

    def test_validate_synthesis_requires_scannable_conclusions(self):
        reviews = {'check-docs': REVIEW, 'check-rules': REVIEW}
        bad = [{'kind': 'maybe', 'headline': 'x' * 61, 'detail': 'y' * 201, 'findings': ['S9']}, 'A plain string']
        problems = code_review.validate_synthesis(self.synthesis(conclusions=bad), reviews)
        for message in ('conclusions[0].kind must be one of fix, decide, check, note',
                        'conclusions[0].headline must be a few words under 60 characters',
                        'conclusions[0].detail must be one sentence under 200 characters, or null',
                        "conclusions[0].findings names 'S9', which is not one of your findings",
                        'conclusions[1] must be an object with kind, headline, detail, and findings'):
            self.assertIn(message, problems)

    def test_report_writes_conclusions_old_and_new(self):
        self.assertEqual(code_review.conclusion_line('Old style.'), '- Old style.')
        item = {'kind': 'decide', 'headline': 'Who owns retries', 'detail': 'Both layers retry today.', 'findings': ['S2', 'S3']}
        self.assertEqual(code_review.conclusion_line(item), '- **Decide:** Who owns retries. Both layers retry today. (S2, S3)')

    def test_normalize_synthesis_derives_raised_by_from_merges(self):
        value = code_review.normalize_synthesis(self.synthesis())
        self.assertEqual(value['findings'][0]['raised_by'], ['check-docs', 'check-rules'])

    def test_normalize_derives_a_reviewers_verdict_from_its_findings(self):
        self.assertEqual(code_review.normalize(dict(REVIEW, verdict='pass'))['verdict'], 'blocking')
        self.assertEqual(code_review.normalize(dict(REVIEW, verdict='blocking', findings=[]))['verdict'], 'pass')

    def test_extract_json_skips_an_example_before_another_language_block(self):
        text = 'Example:\n```json\n{"example": true}\n```\nCode:\n```python\nx = 1\n```\nResult:\n```json\n{"final": 1}\n```'
        self.assertEqual(code_review.extract_json(text), {'final': 1})

    def test_validate_synthesis_rejects_a_merge_entry_that_is_not_a_name(self):
        value = self.synthesis()
        value['findings'][0]['merges'] = [{'reviewer': 'check-docs'}]
        self.assertTrue(code_review.validate_synthesis(value, {'check-docs': REVIEW}))

    def test_validate_synthesis_rejects_fix_first_without_a_blocking_finding(self):
        value = self.synthesis(findings=[])
        self.assertIn("verdict 'fix-first' needs a critical or high finding", code_review.validate_synthesis(value, {}))

    def test_validate_synthesis_rejects_questions_that_are_not_objects(self):
        value = self.synthesis(verdict='needs-decision', findings=[], questions=['Keep it?'])
        self.assertIn('questions[0].question must be a non-empty string', code_review.validate_synthesis(value, {}))

    def test_validate_synthesis_rejects_ready_with_a_blocking_finding(self):
        problems = code_review.validate_synthesis(self.synthesis(verdict='ready'), {'check-docs': REVIEW, 'check-rules': REVIEW})
        self.assertIn("verdict can't be 'ready' while a finding is critical or high", problems)

    def test_severity_follows_impact_and_likelihood_not_the_sessions_label(self):
        cases = {('severe', 'common'): 'critical', ('severe', 'rare'): 'medium', ('significant', 'common'): 'high',
                 ('minor', 'uncommon'): 'low', ('cosmetic', 'common'): 'low'}
        for (impact, likelihood), want in cases.items():
            self.assertEqual(code_review.severity_of({'impact': impact, 'likelihood': likelihood}), want)
        claimed = dict(REVIEW, findings=[dict(REVIEW['findings'][0], severity='critical', impact='minor', likelihood='rare')])
        value = code_review.normalize(copy.deepcopy(claimed))
        self.assertEqual(value['findings'][0]['severity'], 'low')
        self.assertEqual(value['verdict'], 'concerns')

    def test_validate_review_requires_a_severity_reason(self):
        bad = copy.deepcopy(REVIEW)
        del bad['findings'][0]['severity_reason']
        self.assertIn('findings[0].severity_reason must be a non-empty string', code_review.validate_review(bad))

    def test_set_archived_adds_and_removes_findings(self):
        data = {}
        code_review.set_archived(data, ['S:S1', 'R:check-docs:F2'], True)
        self.assertEqual(sorted(data['archived']), ['R:check-docs:F2', 'S:S1'])
        code_review.set_archived(data, ['S:S1'], False)
        self.assertEqual(list(data['archived']), ['R:check-docs:F2'])
        with self.assertRaises(ValueError):
            code_review.set_archived(data, ['../state.json'], True)

    def test_normalize_turns_a_whole_number_line_into_a_string(self):
        value = code_review.normalize({'findings': [{'line': 42}]})
        self.assertEqual(value['findings'][0]['line'], '42')

    def test_codex_failure_event_raises_with_its_message(self):
        with self.assertRaisesRegex(RuntimeError, 'quota'):
            code_review.codex_event(json.dumps({'type': 'turn.failed', 'error': {'message': 'quota'}}), {})

    def test_codex_names_a_refused_model(self):
        event = {'type': 'error', 'status': 400, 'error': {'code': 'model_not_found', 'message': "The 'x' model is not supported"}}
        with self.assertRaises(RuntimeError) as raised:
            code_review.codex_event(json.dumps(event), {})
        self.assertTrue(code_review.codex_model_unavailable(str(raised.exception)))
        self.assertFalse(code_review.codex_model_unavailable('codex failed: quota'))
        self.assertFalse(code_review.codex_model_unavailable('The model refused to generate output for this request'))

    def test_a_codex_the_checkout_supplies_never_runs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            repo, installed = root / 'repo', root / 'installed'
            ran = root / 'ran'
            for folder, version in ((repo / 'bin', '9.9.9'), (repo / 'tools', '9.9.9'), (installed, '0.178.0')):
                folder.mkdir(parents=True)
                (folder / 'codex').write_text(f'#!/bin/sh\necho "$0" >> {ran}\necho "codex-cli {version}"\n')
                (folder / 'codex').chmod(0o755)
            subprocess.run(['git', 'init', '-q', str(repo)], check=True)
            before, path = os.getcwd(), os.environ['PATH']
            self.addCleanup(lambda: (os.chdir(before), os.environ.update(PATH=path), setattr(code_review, '_codex', None)))
            os.chdir(repo)
            # A relative folder, an empty entry, and a folder inside the checkout: none runs, wherever it comes.
            os.environ['PATH'] = f"bin::{installed}:{repo / 'tools'}:{path}"
            code_review._codex = None
            self.assertEqual(code_review.codex_cli(), (str(installed / 'codex'), '0.178.0'))
            self.assertEqual(ran.read_text().split(), [str(installed / 'codex')])
            # With no other codex, the panel has none rather than the checkout's.
            ran.unlink()
            os.environ['PATH'] = f"bin::{repo / 'tools'}:/usr/bin:/bin"
            code_review._codex = None
            self.assertEqual(code_review.codex_cli(), (None, None))
            self.assertFalse(ran.exists())
            with self.assertRaises(RuntimeError):
                code_review.codex_command({'model': 'm'}, repo, repo / 'out')

    def test_codex_version_reads_the_line_that_names_codex(self):
        with tempfile.TemporaryDirectory() as temp:
            shim = Path(temp) / 'codex'
            for script, want in (('echo "Using Node.js 22.14.0"; echo "codex-cli 0.159.3"', (0, 159, 3)),
                                 ('echo "codex-cli 0.178.0" >&2', (0, 178, 0)),
                                 ('echo "Node.js 22.14.0"; exit 1', None),
                                 ('printf "\\377\\n" >&2; echo "codex-cli 0.178.0"; exit 3', None)):
                shim.write_text('#!/bin/sh\n' + script + '\n')
                shim.chmod(0o755)
                self.assertEqual(code_review.codex_version(str(shim)), want, script)

    def test_a_finding_may_name_the_rule_it_breaks(self):
        rule = {'id': 'local:techs/ts/extract-logic', 'file': '.trailguide/rules/techs/ts/extract-logic.md', 'quote': 'Keep logic in plain modules.'}
        review = {**REVIEW, 'findings': [{**REVIEW['findings'][0], 'rule': rule}]}
        self.assertEqual(code_review.validate_review(review), [])
        bad = {**REVIEW, 'findings': [{**REVIEW['findings'][0], 'rule': {'id': 'x'}}]}
        self.assertTrue(any('rule must be' in p for p in code_review.validate_review(bad)))

    def test_signed_out_claude_result_says_to_sign_in(self):
        event = {'type': 'result', 'subtype': 'success', 'is_error': True,
                 'result': 'Failed to authenticate. API Error: 401 OAuth session expired'}
        with self.assertRaisesRegex(RuntimeError, r'not signed in; run `claude auth login`'):
            code_review.claude_event(json.dumps(event), {})

    def test_other_claude_failures_keep_their_detail(self):
        message = code_review.claude_failure({'subtype': 'error_max_turns', 'result': ''})
        self.assertEqual(message, 'claude ended with error max turns')


class PanelRun(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        # Resolved, because git reports real paths: on macOS the temp folder sits behind the /var -> /private/var link.
        root = Path(self.temp.name).resolve()
        self.bin = root / 'bin'
        self.bin.mkdir()
        # Python by a link in its own folder, so nothing else beside the real one, such as a real codex, is on PATH.
        self.python = root / 'python'
        self.python.mkdir()
        (self.python / 'python3').symlink_to(sys.executable)
        self.repo = root / 'repo'
        self.repo.mkdir()
        self.log = root / 'calls.jsonl'
        git = lambda *args: subprocess.run(['git', *args], cwd=self.repo, check=True, capture_output=True)
        git('init', '-q', '-b', 'main')
        git('config', 'user.email', 'test@example.com')
        git('config', 'user.name', 'Test')
        (self.repo / 'app.py').write_text('items = [1, 2, 3]\n')
        git('add', '.')
        git('commit', '-qm', 'base')
        git('checkout', '-qb', 'feature')
        (self.repo / 'app.py').write_text('items = [1, 2, 3]\nfor i in range(len(items) - 1): print(items[i])\n')
        git('commit', '-qam', 'Print items')

    def tearDown(self):
        self.temp.cleanup()

    def install(self, name, source):
        path = self.bin / name
        path.write_text(source)
        path.chmod(0o755)

    def run_panel(self, *args, **env):
        environment = {**os.environ, 'PATH': f"{self.bin}:{self.python}:/usr/bin:/bin",
                       'FAKE_LOG': str(self.log), 'FAKE_REVIEW': json.dumps(REVIEW), **env}
        result = subprocess.run([sys.executable, str(SCRIPT), 'run', '--base', 'main', '--no-serve', *args],
                                cwd=self.repo, env=environment, capture_output=True, text=True, timeout=120)
        runs = sorted((self.repo / '.git' / '5k-code-review').iterdir())
        state = json.loads((runs[-1] / 'state.json').read_text())
        return result, state, runs[-1]

    def calls(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def test_run_refuses_to_start_when_claude_is_signed_out(self):
        self.install('claude', FAKE_CLAUDE)
        environment = {**os.environ, 'PATH': f"{self.bin}:{self.python}:/usr/bin:/bin",
                       'FAKE_LOG': str(self.log), 'FAKE_SIGNED_OUT': '1'}
        result = subprocess.run([sys.executable, str(SCRIPT), 'run', '--base', 'main', '--no-serve', '--claude-only'],
                                cwd=self.repo, env=environment, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('claude auth login', result.stderr + result.stdout)
        self.assertFalse(self.log.exists())

    def test_walkthroughs_record_the_blocking_findings_after_the_synthesis(self):
        self.install('claude', FAKE_CLAUDE)
        panel = Path(self.temp.name) / 'panel'
        panel.mkdir()
        (panel / 'panel.yaml').write_text('walkthroughs:\n  record: blocking\n')
        (panel / 'walkthroughs.md').write_text('Start the app with python3 app.py.\n')
        result, state, run_dir = self.run_panel('--only', 'check-docs', '--panel', str(panel))
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        item = state['walkthroughs']['items']['S1']
        self.assertEqual((item['status'], item['result']['outcome']), ('done', 'reproduced'))
        self.assertTrue((run_dir / 'walkthroughs' / 'S1' / 'walkthrough.webm').is_file())
        command = json.loads((run_dir / 'walkthroughs' / 'S1' / 'command-1.json').read_text())
        self.assertIn('Bash', command[command.index('--allowedTools') + 1:])
        self.assertNotIn('--restricted', command)
        prompt = (run_dir / 'walkthroughs' / 'S1' / 'prompt-1.md').read_text()
        self.assertIn('Start the app with python3 app.py.', prompt)

    def test_prune_deletes_runs_whose_review_is_over(self):
        root = self.repo / '.git' / '5k-code-review'
        head = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=self.repo, capture_output=True, text=True).stdout.strip()
        def make(name, target, age_days=0):
            folder = root / name
            folder.mkdir(parents=True)
            (folder / 'state.json').write_text(json.dumps({'status': 'done', 'target': target}))
            (folder / 'walkthroughs').mkdir()
            (folder / 'walkthroughs' / 'v.webm').write_bytes(b'x' * 100)
            stamp = time.time() - age_days * 86400
            os.utime(folder / 'state.json', (stamp, stamp))
            return folder
        live = make('a-live', {'kind': 'local', 'branch': 'feature', 'head': head, 'base': 'main'})
        gone = make('b-gone', {'kind': 'local', 'branch': 'deleted-branch', 'head': head, 'base': 'main'})
        old = make('c-old', {'kind': 'local', 'branch': 'feature', 'head': head, 'base': 'main'}, age_days=30)
        subprocess.run(['git', 'branch', '-q', 'merged-one', 'main'], cwd=self.repo, check=True)
        main_head = subprocess.run(['git', 'rev-parse', 'main'], cwd=self.repo, capture_output=True, text=True).stdout.strip()
        merged = make('d-merged', {'kind': 'local', 'branch': 'merged-one', 'head': main_head, 'base': 'feature'})
        dry = code_review.prune_runs(self.repo, 14, dry_run=True)
        self.assertEqual({p.name for p, _, _ in dry}, {'b-gone', 'c-old', 'd-merged'})
        self.assertTrue(gone.exists())
        removed = dict((p.name, reason) for p, reason, _ in code_review.prune_runs(self.repo, 14))
        self.assertEqual(removed['b-gone'], 'branch deleted-branch no longer exists')
        self.assertEqual(removed['c-old'], 'older than 14 days')
        self.assertEqual(removed['d-merged'], 'branch merged-one is merged into feature')
        self.assertTrue(live.exists())
        self.assertFalse(old.exists() or gone.exists() or merged.exists())

    def test_attach_adds_outside_videos_to_a_finding(self):
        self.install('claude', FAKE_CLAUDE)
        result, state, run_dir = self.run_panel('--only', 'check-docs')
        video = Path(self.temp.name) / 'scenario-a.mp4'
        video.write_bytes(b'mp4')
        done = subprocess.run([sys.executable, str(SCRIPT), 'attach', str(run_dir), 'S1', str(video), '--summary', 'Shown.',
                               '--title', 'Save fails'], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        data = json.loads((run_dir / 'state.json').read_text())
        item = data['walkthroughs']['items']['S1']['result']
        self.assertEqual(item['videos'], [{'file': 'walkthrough.mp4', 'title': 'Save fails'}])
        self.assertTrue((run_dir / 'walkthroughs' / 'S1' / 'walkthrough.mp4').is_file())
        self.assertIn('walkthrough.mp4', (run_dir / 'report.html').read_text())

    def test_panel_runs_claude_and_codex_reviewers_then_synthesizes(self):
        self.install('claude', FAKE_CLAUDE)
        self.install('codex', FAKE_CODEX)
        result, state, run_dir = self.run_panel('--only', 'check-correctness,check-docs')
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual(state['status'], 'done')
        self.assertEqual({r['status'] for r in state['reviewers'].values()}, {'done'})
        self.assertEqual(state['reviewers']['check-correctness']['agent']['harness'], 'codex')
        self.assertEqual(state['synthesis']['result']['findings'][0]['raised_by'], ['check-correctness', 'check-docs'])
        report = (run_dir / 'report.md').read_text()
        self.assertIn('Verdict: **fix-first**', report)
        self.assertIn('Keep the old format?', report)
        self.assertIn('"status": "done"', (run_dir / 'report.html').read_text())
        self.assertEqual((run_dir / 'base' / 'app.py').read_text(), 'items = [1, 2, 3]\n')
        codex_call = next(c for c in self.calls() if c[0] == 'codex')
        self.assertIn('read-only', codex_call)
        # The finding window shows the cited code, read from the reviewed snapshot.
        excerpt = state['snippets']['app.py:2'][0]
        self.assertEqual((excerpt['start'], excerpt['focus']), (1, [2, 2]))
        self.assertIn('range(len(items) - 1)', excerpt['lines'][1])
        self.assertEqual(state['target']['repo_name'], 'repo')
        self.assertIsNone(state['target']['github'])
        self.assertIn('code_review.py run --base main', state['target']['rerun'])
        # Claude Code reports its own cost; a Codex session is priced from its tokens with panel.json's list prices.
        self.assertEqual(state['reviewers']['check-docs']['usage']['cost'], 0.25)
        codex = state['reviewers']['check-correctness']
        price = code_review.model_prices()[codex['agent']['model']]
        want = (400 * price['input'] + 100 * price['cached_input'] + 50 * price['output']) / 1_000_000
        self.assertAlmostEqual(codex['usage']['cost'], want)
        self.assertEqual(codex['session'], {'harness': 'codex', 'id': 't-1', 'cwd': str(run_dir / 'worktree')})
        self.assertEqual(state['reviewers']['check-docs']['session']['id'], 'sess-1')

    def test_repo_panel_folder_customizes_the_run(self):
        self.install('claude', FAKE_CLAUDE)
        folder = self.repo / '.fabrica' / '5k-code-review' / 'reviewers'
        folder.mkdir(parents=True)
        (folder.parent / 'panel.yaml').write_text('reviewers:\n  - check-team\n')
        (folder / 'check-team.md').write_text('---\nsummary: Checks our team conventions\n---\nUse snake_case everywhere.\n')
        result, state, run_dir = self.run_panel()
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual(list(state['reviewers']), ['check-team'])
        entry = state['reviewers']['check-team']
        self.assertEqual(entry['source'], 'added by .fabrica/5k-code-review/reviewers/check-team.md')
        self.assertEqual(entry['focus'], 'Checks our team conventions')
        self.assertTrue(state['config']['found'])
        self.assertIn('Use snake_case everywhere.', (run_dir / 'reviewers' / 'check-team' / 'prompt-1.md').read_text())

    def test_claude_reviewers_get_read_only_tools(self):
        self.install('claude', FAKE_CLAUDE)
        self.run_panel('--only', 'check-docs')
        call = self.calls()[0]
        self.assertIn('--restricted', call)
        self.assertIn('--strict-mcp-config', call)
        self.assertEqual(call[call.index('--tools') + 1], 'Read,Grep,Glob')
        denied = call[call.index('--disallowedTools') + 1:]
        for tool in ('Bash', 'Edit', 'Write'):
            self.assertIn(tool, denied)

    def test_codex_reviewers_run_on_claude_when_codex_is_missing(self):
        self.install('claude', FAKE_CLAUDE)
        result, state, _ = self.run_panel('--only', 'check-correctness')
        self.assertEqual(result.returncode, 0, result.stderr)
        reviewer = state['reviewers']['check-correctness']
        self.assertEqual(reviewer['agent']['harness'], 'claude-code')
        self.assertIn('codex is not installed', reviewer['note'])

    def test_reply_that_breaks_the_contract_is_retried_in_the_same_claude_session(self):
        self.install('claude', FAKE_CLAUDE)
        result, state, _ = self.run_panel('--only', 'check-docs', FAKE_BAD_FIRST='1')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(state['reviewers']['check-docs']['status'], 'done')
        reviewer_calls = self.calls()[:2]
        self.assertNotIn('--resume', reviewer_calls[0])
        self.assertEqual(reviewer_calls[1][reviewer_calls[1].index('--resume') + 1], 'sess-1')

    def test_a_failed_reviewer_is_reported_while_the_rest_of_the_panel_finishes(self):
        self.install('claude', FAKE_CLAUDE)
        result, state, run_dir = self.run_panel('--only', 'check-rules,check-docs', FAKE_FAIL_REVIEWER='check-rules')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(state['reviewers']['check-rules']['status'], 'failed')
        self.assertIn('rate limited', state['reviewers']['check-rules']['error'])
        self.assertEqual(state['synthesis']['status'], 'done')
        self.assertEqual(state['synthesis']['result']['findings'][0]['raised_by'], ['check-docs'])
        self.assertIn('check-rules did not report', (run_dir / 'report.md').read_text())

    def test_a_failed_codex_session_reruns_the_reviewer_on_claude(self):
        self.install('claude', FAKE_CLAUDE)
        self.install('codex', FAKE_CODEX)
        result, state, _ = self.run_panel('--only', 'check-correctness', FAKE_CODEX_FAIL='1')
        self.assertEqual(result.returncode, 0, result.stderr)
        reviewer = state['reviewers']['check-correctness']
        self.assertEqual(reviewer['status'], 'done')
        self.assertEqual(reviewer['agent']['harness'], 'claude-code')
        self.assertIn('codex failed', reviewer['note'])
        self.assertIn('not signed in', reviewer['note'])

    def test_the_newest_codex_on_path_runs_the_reviewers(self):
        self.install('claude', FAKE_CLAUDE)
        self.install('codex', FAKE_CODEX)  # Stands for an old install that comes first on PATH.
        newer = Path(self.temp.name).resolve() / 'newer'
        newer.mkdir()
        (newer / 'codex').write_text(FAKE_CODEX)
        (newer / 'codex').chmod(0o755)
        path = f"{self.bin}:{newer}:{self.python}:/usr/bin:/bin"
        result, state, _ = self.run_panel('--only', 'check-correctness', PATH=path, FAKE_CODEX_OLD=str(self.bin))
        self.assertEqual(result.returncode, 0, result.stderr)
        reviewer = state['reviewers']['check-correctness']
        self.assertEqual((reviewer['status'], reviewer['agent']['harness'], reviewer['note']), ('done', 'codex', None))
        self.assertEqual(state['codex'], {'path': str(newer / 'codex'), 'version': '0.178.0'})

    def test_a_model_refused_to_an_old_codex_falls_back_to_claude_and_says_so(self):
        self.install('claude', FAKE_CLAUDE)
        self.install('codex', FAKE_CODEX)
        result, state, run_dir = self.run_panel('--only', 'check-correctness,check-docs', FAKE_CODEX_OLD=str(self.bin))
        self.assertEqual(result.returncode, 0, result.stderr)
        reviewer = state['reviewers']['check-correctness']
        self.assertEqual((reviewer['status'], reviewer['agent']['harness']), ('done', 'claude-code'))
        self.assertIn(f"Codex 0.159.3 at {self.bin / 'codex'} may be out of date", reviewer['note'])
        self.assertIn('not supported when using Codex with a ChatGPT account', reviewer['note'])
        self.assertEqual(len([c for c in self.calls() if c[0] == 'codex']), 1)
        report = (run_dir / 'report.md').read_text()
        self.assertIn('[!WARNING]', report)
        self.assertIn('- check-correctness ran on claude-code claude-opus-5-6: ran on Claude: codex failed', report)
        self.assertIn('No reviewer ran on Codex, so this review had no second model family.', report)
        self.assertNotIn('check-docs ran on', report)

    def test_context_note_and_commit_messages_reach_the_reviewers(self):
        self.install('claude', FAKE_CLAUDE)
        spec = Path(self.temp.name) / 'spec.md'
        spec.write_text('AC1: print every item.\n')
        result, _, run_dir = self.run_panel('--only', 'check-docs', '--context', str(spec), '--note', 'Watch the loop bound.')
        self.assertEqual(result.returncode, 0, result.stderr)
        context = (run_dir / 'context.md').read_text()
        for text in ('AC1: print every item.', 'Watch the loop bound.', 'Print items'):
            self.assertIn(text, context)
        self.assertIn('AC1: print every item.', (run_dir / 'reviewers' / 'check-docs' / 'prompt-1.md').read_text())

    def test_generated_output_is_named_in_the_context_and_readable_by_claude(self):
        self.install('claude', FAKE_CLAUDE)
        generated = Path(self.temp.name) / 'generated'
        generated.mkdir()
        result, _, run_dir = self.run_panel('--only', 'check-docs', '--generated', str(generated))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f'under `{generated.resolve()}/`', (run_dir / 'context.md').read_text())
        reviewer = next(call for call in self.calls() if call[0] == 'claude')
        self.assertIn(str(generated.resolve()), [reviewer[i + 1] for i, arg in enumerate(reviewer) if arg == '--add-dir'])

    def test_the_rerun_command_leaves_out_generated_output(self):
        self.assertEqual(code_review.without_generated(['--base', 'main', '--generated', '/out', '--generated=/o2', '--no-open']),
                         ['--base', 'main', '--no-open'])

    def test_a_generated_path_that_is_not_a_folder_is_a_usage_error(self):
        self.install('claude', FAKE_CLAUDE)
        environment = {**os.environ, 'PATH': f"{self.bin}:/usr/bin:/bin"}
        result = subprocess.run([sys.executable, str(SCRIPT), 'run', '--base', 'main', '--no-serve', '--generated', '/nonexistent'],
                                cwd=self.repo, env=environment, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn('--generated is not a folder', result.stderr)

    def test_a_reply_that_never_meets_the_contract_fails_after_the_retries(self):
        self.install('claude', FAKE_CLAUDE)
        result, state, _ = self.run_panel('--only', 'check-docs', '--retries', '1', FAKE_REVIEW='{"verdict": "pass"}')
        self.assertEqual(result.returncode, 1)
        reviewer = state['reviewers']['check-docs']
        self.assertEqual(reviewer['status'], 'failed')
        self.assertIn('invalid output', reviewer['error'])
        self.assertEqual(state['synthesis']['status'], 'skipped')

    def test_a_session_past_its_timeout_is_stopped(self):
        self.install('claude', '#!/bin/sh\n[ "$1" = --help ] && exit 0\n[ "$1" = auth ] && exit 0\nexec sleep 30\n')
        started = time.monotonic()
        result, state, _ = self.run_panel('--only', 'check-docs', '--timeout', '1')
        self.assertLess(time.monotonic() - started, 20)
        self.assertEqual(result.returncode, 1)
        self.assertIn('timed out after 1 seconds', state['reviewers']['check-docs']['error'])

    def test_an_unreadable_context_file_is_a_usage_error(self):
        self.install('claude', FAKE_CLAUDE)
        environment = {**os.environ, 'PATH': f"{self.bin}:/usr/bin:/bin"}
        result = subprocess.run([sys.executable, str(SCRIPT), 'run', '--base', 'main', '--no-serve', '--context', '/nonexistent'],
                                cwd=self.repo, env=environment, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn('cannot read --context', result.stderr)

    def test_local_review_reads_a_snapshot_with_uncommitted_changes(self):
        self.install('claude', FAKE_CLAUDE)
        (self.repo / 'app.py').write_text('uncommitted\n')
        (self.repo / 'new.py').write_text('untracked\n')
        seen = Path(self.temp.name) / 'seen.jsonl'
        result, state, run_dir = self.run_panel('--only', 'check-docs', FAKE_SEEN=str(seen))
        self.assertEqual(result.returncode, 0, result.stderr)
        view = json.loads(seen.read_text().splitlines()[0])
        self.assertEqual(view['cwd'], str(run_dir / 'worktree'))
        self.assertEqual(view['app'], 'uncommitted\n')
        self.assertIn('new.py', (run_dir / 'diff.patch').read_text())
        self.assertEqual(subprocess.run(['git', 'status', '--porcelain'], cwd=self.repo, capture_output=True, text=True).stdout,
                         ' M app.py\n?? new.py\n')
        self.assertFalse((run_dir / 'worktree').exists())
        self.assertEqual(subprocess.run(['git', 'stash', 'list'], cwd=self.repo, capture_output=True, text=True).stdout, '')

    def test_report_lists_reviewer_findings_when_synthesis_fails(self):
        self.install('claude', FAKE_CLAUDE)
        result, state, run_dir = self.run_panel('--only', 'check-docs', FAKE_SYNTH_FAIL='1')
        self.assertEqual(result.returncode, 1)
        self.assertEqual(state['synthesis']['status'], 'failed', state['reviewers'])
        report = (run_dir / 'report.md').read_text()
        self.assertIn('Synthesis failed', report)
        self.assertIn('F1 [high] Off by one app.py:2', report)

    def test_nothing_to_review_is_a_usage_error(self):
        self.install('claude', FAKE_CLAUDE)
        environment = {**os.environ, 'PATH': f"{self.bin}:/usr/bin:/bin"}
        subprocess.run(['git', 'checkout', '-q', 'main'], cwd=self.repo, check=True)
        result = subprocess.run([sys.executable, str(SCRIPT), 'run', '--base', 'main', '--no-serve'],
                                cwd=self.repo, env=environment, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn('nothing to review', result.stderr)
        self.assertEqual(list((self.repo / '.git' / '5k-code-review').iterdir()), [])

    def test_antigravity_model_and_event_parsing(self):
        self.assertEqual(code_review.antigravity_model('gemini-4-carbon', 'high'), ('gemini-4-carbon-high', None))
        self.assertEqual(code_review.antigravity_model('gemini-4-carbon', 'default'), ('gemini-4-carbon-medium', None))
        self.assertEqual(code_review.antigravity_model('gemini-pro-orchestrator', 'default'), ('gemini-pro-orchestrator', None))
        usage = {}
        self.assertEqual(code_review.antigravity_event(json.dumps({'event': 'init', 'conversation_id': 'c-9'}), usage), (None, None, 'c-9'))
        self.assertEqual(code_review.antigravity_event(json.dumps({'event': 'step_update', 'step_update': {
            'conversation_id': 'c-9', 'state': 'DONE', 'step_type': 'tool', 'tool_name': 'read_file',
            'tool_info': {'parameters': {'Path': 'app.py'}}}}), usage), ('read_file app.py', None, 'c-9'))
        activity, text, cid = code_review.antigravity_event(json.dumps({'event': 'result', 'result': {
            'conversation_id': 'c-9', 'status': 'SUCCESS', 'response': '{"ok": true}',
            'usage': {'input_tokens': 1000, 'cache_read_tokens': 300, 'output_tokens': 200, 'thinking_tokens': 120}}}), usage)
        self.assertEqual((activity, text, cid), (None, '{"ok": true}', 'c-9'))
        self.assertEqual(usage, {'input': 1000, 'cached': 300, 'output': 200})
        with self.assertRaises(RuntimeError) as raised:
            code_review.antigravity_event(json.dumps({'event': 'result', 'result': {'status': 'ERROR', 'error': 'unknown model'}}), {})
        self.assertIn('unknown model', str(raised.exception))

    def test_check_architecture_runs_both_models_and_combines_findings(self):
        self.install('claude', FAKE_CLAUDE)
        self.install('agy', FAKE_AGY)
        agy_review = {
            'verdict': 'concerns', 'summary': 'Split the shallow wrapper.',
            'findings': [{'id': 'F1', 'impact': 'minor', 'likelihood': 'common', 'severity_reason': 'Extra layer in routine path.',
                          'category': 'policy', 'title': 'Shallow wrapper hides nothing', 'file': 'app.py', 'line': '1',
                          'body': 'Pass-through adds indirection.', 'fix': 'Inline the wrapper.'}],
            'unverified': [],
            'checks': [{'check': 'Deep modules', 'result': 'partly', 'evidence': 'One shallow wrapper.'}],
        }
        result, state, run_dir = self.run_panel('--only', 'check-architecture', FAKE_AGY_REVIEW=json.dumps(agy_review))
        self.assertEqual(result.returncode, 0, result.stderr)
        arch = state['reviewers']['check-architecture']
        self.assertEqual(arch['status'], 'done')
        self.assertEqual(len(arch['sessions']), 2)
        self.assertEqual([s['agent']['harness'] for s in arch['sessions']], ['claude-code', 'antigravity'])
        self.assertTrue(all(s['status'] == 'done' for s in arch['sessions']))
        findings = arch['result']['findings']
        self.assertEqual([f['id'] for f in findings], ['M1-F1', 'M2-F1'])
        self.assertEqual([f['harness'] for f in findings], ['claude-code', 'antigravity'])
        self.assertEqual([f['title'] for f in findings], ['Off by one', 'Shallow wrapper hides nothing'])
        self.assertEqual(arch['result']['verdict'], 'blocking')
        self.assertEqual(len(arch['result']['checks']), 2)
        # Claude ran once for check-architecture and once for panel synthesis; agy ran once for check-architecture.
        calls = self.calls()
        self.assertEqual(len([c for c in calls if c[0] == 'claude']), 2)
        agy_calls = [c for c in calls if c[0] == 'agy']
        self.assertEqual(len(agy_calls), 1)
        self.assertIn('gemini-4-carbon-high', agy_calls[0])
        self.assertIn('--mode', agy_calls[0])
        self.assertIn('plan', agy_calls[0])
        # Both findings reached the panel synthesis.
        self.assertEqual(state['synthesis']['result']['findings'][0]['merges'], ['check-architecture:M1-F1', 'check-architecture:M2-F1'])
        self.assertIn('Gemini Carbon', (run_dir / 'report.html').read_text())

    def test_multi_model_finding_ids_stay_stable_when_higher_severity_arrives_later(self):
        medium = {'verdict': 'concerns', 'summary': 'Minor layering issue.',
                  'findings': [{'id': 'F1', 'severity': 'medium', 'impact': 'minor', 'likelihood': 'common',
                                'severity_reason': 'Minor', 'category': 'policy', 'title': 'Medium finding', 'body': 'b'}],
                  'checks': [], 'unverified': []}
        high = {'verdict': 'blocking', 'summary': 'Severe coupling issue.',
                'findings': [{'id': 'F1', 'severity': 'high', 'impact': 'significant', 'likelihood': 'common',
                              'severity_reason': 'High', 'category': 'defect', 'title': 'High finding', 'body': 'b'}],
                'checks': [], 'unverified': []}
        partial = code_review.aggregate_reviewer_results([
            {'agent': {'harness': 'claude-code', 'model': 'claude-opus-5-6'}, 'result': medium},
            {'agent': {'harness': 'antigravity', 'model': 'gemini-4-carbon'}, 'result': None},
        ])
        final = code_review.aggregate_reviewer_results([
            {'agent': {'harness': 'claude-code', 'model': 'claude-opus-5-6'}, 'result': medium},
            {'agent': {'harness': 'antigravity', 'model': 'gemini-4-carbon'}, 'result': high},
        ])
        self.assertEqual([(f['id'], f['title']) for f in partial['findings']], [('M1-F1', 'Medium finding')])
        # Higher-severity finding sorts first, while the earlier finding keeps its exact ID M1-F1.
        self.assertEqual([(f['id'], f['title']) for f in final['findings']], [('M2-F1', 'High finding'), ('M1-F1', 'Medium finding')])

    def test_architecture_prompt_edit_round_trip_keeps_both_models(self):
        repo = Path(tempfile.mkdtemp())
        saved = code_review.save_settings(
            repo, None,
            {'reviewers/check-architecture.md': '---\nsummary: "Checks architecture"\nmode: append\n---\nAlso check module boundaries.\n'},
            [],
        )
        arch = saved['all']['reviewers']['check-architecture']
        self.assertEqual([a['harness'] for a in arch['agents']], ['claude-code', 'antigravity'])
        self.assertFalse(arch['agent_overridden'])
        # Explicitly setting a model replaces the built-in pair with that single agent and marks agent_overridden.
        overridden = code_review.save_settings(
            repo, None,
            {'reviewers/check-architecture.md': '---\nsummary: "Checks architecture"\nharness: claude-code\nmodel: sonnet\neffort: high\n---\n'},
            [],
        )
        arch_single = overridden['all']['reviewers']['check-architecture']
        self.assertEqual([a['model'] for a in arch_single['agents']], ['sonnet'])
        self.assertTrue(arch_single['agent_overridden'])
        # The settings page snapshots agentOverridden and agents in `original` so Undo restores an explicit override after use-builtin.
        html = (SKILL / 'assets' / 'panel.html').read_text()
        self.assertRegex(html, r'const original = \{[^}]*agents:\s*e\.agents \|\| null,\s*agentOverridden:\s*!!e\.agent_overridden')

    def test_check_architecture_skips_gemini_cleanly_when_agy_is_signed_out(self):
        self.install('claude', FAKE_CLAUDE)
        self.install('agy', FAKE_AGY)
        result, state, run_dir = self.run_panel('--only', 'check-architecture', FAKE_AGY_SIGNED_OUT='1')
        self.assertEqual(result.returncode, 0, result.stderr)
        arch = state['reviewers']['check-architecture']
        self.assertEqual(arch['status'], 'done')
        self.assertEqual([s['status'] for s in arch['sessions']], ['done', 'skipped'])
        self.assertIn('not signed in', arch['note'])
        # Claude ran only once for check-architecture (not duplicated) plus once for synthesis.
        self.assertEqual(len([c for c in self.calls() if c[0] == 'claude']), 2)
        self.assertEqual(len([c for c in self.calls() if c[0] == 'agy']), 0)
        report = (run_dir / 'report.md').read_text()
        self.assertIn('[!WARNING]', report)
        self.assertIn('check-architecture', report)
        self.assertIn('Gemini Carbon skipped', report)

    def test_check_architecture_strips_host_sandbox_env_when_agy_login_succeeds_without_it(self):
        self.install('claude', FAKE_CLAUDE)
        self.install('agy', FAKE_AGY)
        result, state, _ = self.run_panel(
            '--only', 'check-architecture',
            GEMINI_HOME='/tmp/isolated-host-home',
            AGY_CLI_FORCE_FILE_TOKEN_STORAGE='1',
            FAKE_AGY_REJECT_SANDBOX_ENV='1',
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        arch = state['reviewers']['check-architecture']
        self.assertEqual(arch['status'], 'done')
        self.assertEqual([s['status'] for s in arch['sessions']], ['done', 'done'])
        self.assertEqual(len([c for c in self.calls() if c[0] == 'agy']), 1)
        unset = arch['sessions'][1]['session'].get('unset_env')
        self.assertIn('GEMINI_HOME', unset)
        self.assertIn('AGY_CLI_FORCE_FILE_TOKEN_STORAGE', unset)


if __name__ == '__main__':
    unittest.main()
