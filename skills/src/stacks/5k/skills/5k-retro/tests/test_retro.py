#!/usr/bin/env python3
"""Tests for retro.py: the retro window, the transcript readers, turns, the snapshot check, and saving."""
import argparse
import contextlib
import copy
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / 'scripts'))
import retro  # noqa: E402

EXAMPLE = json.loads((SKILL / 'examples' / 'billing-retro.json').read_text())


def run(*argv):
    """Run retro.py's command line, returning its exit code and the JSON it printed."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = retro.main(list(argv))
    return code, json.loads(buf.getvalue())


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(json.dumps(r) + '\n' for r in rows))


class HumanText(unittest.TestCase):
    def test_plain_text_is_kept(self):
        self.assertEqual(retro.human_text('  rename it to trust  '), 'rename it to trust')

    def test_harness_blocks_are_stripped(self):
        self.assertEqual(retro.human_text('<system-reminder>be careful</system-reminder>fix the test'), 'fix the test')

    def test_harness_messages_are_not_a_person(self):
        for raw in ('<local-command-stdout>ok</local-command-stdout>', '[Request interrupted by user]',
                    '<task-notification>done</task-notification>', '<agent-message from="x">hi</agent-message>'):
            self.assertEqual(retro.human_text(raw), '', raw)

    def test_a_wake_yields_only_the_person_s_messages(self):
        raw = ('<wake reason="mention"><project><thread>'
               '<message from="claude" id="a">earlier reply</message>'
               '<message trigger="true" from="human" trust="principal" id="b">ship it &amp; tell me</message>'
               '</thread></project></wake>')
        self.assertEqual(retro.human_text(raw), 'ship it & tell me')

    def test_a_wake_without_a_trigger_keeps_every_human_message(self):
        raw = '<wake><message from="human" id="a">one</message><message from="human" id="b">two</message></wake>'
        self.assertEqual(retro.human_text(raw), 'one\n\ntwo')

    def test_a_wake_leaves_out_earlier_human_messages_carried_as_context(self):
        raw = ('<wake><message from="human" id="a">use cents</message>'
               '<message trigger="true" from="human" id="b">fix the due date</message></wake>')
        self.assertEqual(retro.human_text(raw), 'fix the due date')

    def test_a_slash_command_becomes_its_name_and_arguments(self):
        self.assertEqual(retro.human_text('<command-name>/5k-retro</command-name><command-args>since monday</command-args>'),
                         '/5k-retro since monday')


class Collect(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.repo = self.root / 'work' / 'billing'
        self.repo.mkdir(parents=True)
        self.out = self.root / 'sessions.jsonl'

    def tearDown(self):
        self.tmp.cleanup()

    def collect(self, *extra):
        code, out = run('collect', '--repo', str(self.repo), '--since', '2026-12-01T00:00:00Z', '--until', '2026-12-02T00:00:00Z',
                        '--claude-dir', str(self.root / 'claude'), '--codex-dir', str(self.root / 'codex'),
                        '--gemini-dir', str(self.root / 'gemini'), '--out', str(self.out), *extra)
        self.assertEqual(code, 0)
        events = [json.loads(l) for l in self.out.read_text().splitlines()]
        return out, events

    def test_claude_code_sessions_in_the_repo_are_read_and_others_skipped(self):
        cwd = str(self.repo)
        write_jsonl(self.root / 'claude' / 'p' / 's1.jsonl', [
            {'type': 'summary', 'summary': 'Add installments'},
            {'type': 'user', 'sessionId': 's1', 'cwd': cwd, 'timestamp': '2026-12-01T10:00:00Z',
             'message': {'role': 'user', 'content': 'add installments'}},
            {'type': 'user', 'sessionId': 's1', 'cwd': cwd, 'timestamp': '2026-12-01T10:00:01Z', 'isMeta': True,
             'message': {'role': 'user', 'content': 'meta, not a person'}},
            {'type': 'assistant', 'sessionId': 's1', 'cwd': cwd, 'timestamp': '2026-12-01T10:05:00Z',
             'message': {'role': 'assistant', 'content': [{'type': 'tool_use', 'name': 'Bash', 'input': {}},
                                                          {'type': 'text', 'text': 'Done.'}]}},
            {'type': 'attachment', 'sessionId': 's1', 'cwd': cwd, 'timestamp': '2026-12-01T10:03:00Z',
             'attachment': {'type': 'queued_command', 'prompt': 'also add a test'}},
            {'type': 'user', 'sessionId': 's1', 'cwd': cwd, 'timestamp': '2026-12-01T10:03:30Z', 'isSidechain': True,
             'message': {'role': 'user', 'content': 'a subagent prompt'}},
            {'type': 'user', 'sessionId': 's1', 'cwd': cwd, 'timestamp': '2026-12-03T10:00:00Z',
             'message': {'role': 'user', 'content': 'outside the window'}},
        ])
        write_jsonl(self.root / 'claude' / 'q' / 's2.jsonl', [
            {'type': 'user', 'sessionId': 's2', 'cwd': str(self.root / 'elsewhere'), 'timestamp': '2026-12-01T10:00:00Z',
             'message': {'role': 'user', 'content': 'another project'}},
        ])
        out, events = self.collect('--sources', 'claude')
        said = [e['text'] for e in events if e['role'] == 'human']
        self.assertEqual(said, ['add installments', 'also add a test'])
        self.assertEqual(out['sources']['claude'], {'sessions': 1, 'humanMessages': 2})
        self.assertEqual({e['title'] for e in events}, {'Add installments'})
        self.assertIn({'tool': 'Bash'}, [{'tool': e['text']} for e in events if e['kind'] == 'tool'])

    def test_a_queued_message_recorded_twice_is_kept_once(self):
        cwd = str(self.repo)
        write_jsonl(self.root / 'claude' / 'p' / 's1.jsonl', [
            {'type': 'attachment', 'sessionId': 's1', 'cwd': cwd, 'timestamp': '2026-12-01T10:00:00Z',
             'attachment': {'type': 'queued_command', 'prompt': 'use cents'}},
            {'type': 'user', 'sessionId': 's1', 'cwd': cwd, 'timestamp': '2026-12-01T10:01:00Z',
             'message': {'role': 'user', 'content': 'use cents'}}])
        out, events = self.collect('--sources', 'claude')
        self.assertEqual([e['text'] for e in events if e['role'] == 'human'], ['use cents'])
        self.assertNotIn('queued', events[0])
        self.assertEqual(out['sources']['claude']['humanMessages'], 1)

    def test_a_person_repeating_a_correction_is_kept_twice(self):
        cwd = str(self.repo)
        row = {'type': 'user', 'sessionId': 's1', 'cwd': cwd, 'message': {'role': 'user', 'content': 'use cents, not floats'}}
        reply = {'type': 'assistant', 'sessionId': 's1', 'cwd': cwd, 'message': {'role': 'assistant', 'content': [{'type': 'text', 'text': 'Done.'}]}}
        write_jsonl(self.root / 'claude' / 'p' / 's1.jsonl', [
            {**row, 'timestamp': '2026-12-01T10:00:00Z'}, {**reply, 'timestamp': '2026-12-01T10:01:00Z'},
            {**row, 'timestamp': '2026-12-01T10:03:00Z'}])
        out, events = self.collect('--sources', 'claude')
        self.assertEqual(out['sources']['claude']['humanMessages'], 2)

    def test_a_turn_started_before_the_window_keeps_its_agent_work(self):
        cwd = str(self.repo)
        write_jsonl(self.root / 'claude' / 'p' / 's1.jsonl', [
            {'type': 'user', 'sessionId': 's1', 'cwd': cwd, 'timestamp': '2026-11-30T23:55:00Z',
             'message': {'role': 'user', 'content': 'fix the invoice'}},
            {'type': 'assistant', 'sessionId': 's1', 'cwd': cwd, 'timestamp': '2026-12-01T00:05:00Z',
             'message': {'role': 'assistant', 'content': [{'type': 'text', 'text': 'Fixed.'}]}}])
        out, events = self.collect('--sources', 'claude')
        self.assertEqual([(e['role'], e['at'], e.get('context')) for e in events],
                         [('human', '2026-12-01T00:00:00Z', True), ('agent', '2026-12-01T00:05:00Z', None)])
        self.assertEqual(out['sources']['claude'], {'sessions': 1, 'humanMessages': 0})
        code, turns = run('turns', '--sessions', str(self.out))
        self.assertEqual(turns['totals'], {'agentSeconds': 300, 'waitSeconds': 0, 'humanMessages': 0, 'sessions': 1})

    def test_codex_rollouts_are_read(self):
        write_jsonl(self.root / 'codex' / '2026' / '12' / '01' / 'rollout-a.jsonl', [
            {'type': 'session_meta', 'timestamp': '2026-12-01T09:00:00Z', 'payload': {'id': 'cx1', 'cwd': str(self.repo)}},
            {'type': 'response_item', 'timestamp': '2026-12-01T09:00:01Z',
             'payload': {'type': 'message', 'role': 'user', 'content': [{'type': 'input_text', 'text': '<environment_context>x</environment_context>'}]}},
            {'type': 'event_msg', 'timestamp': '2026-12-01T09:00:02Z', 'payload': {'type': 'user_message', 'message': 'use cents, not floats'}},
            {'type': 'response_item', 'timestamp': '2026-12-01T09:01:00Z', 'payload': {'type': 'function_call', 'name': 'shell'}},
            {'type': 'event_msg', 'timestamp': '2026-12-01T09:02:00Z', 'payload': {'type': 'agent_message', 'message': 'Switched to cents.'}},
        ])
        out, events = self.collect('--sources', 'codex')
        self.assertEqual([(e['role'], e['kind'], e['text']) for e in events],
                         [('human', 'message', 'use cents, not floats'), ('agent', 'tool', 'shell'), ('agent', 'message', 'Switched to cents.')])
        self.assertEqual({e['session'] for e in events}, {'cx1'})

    def test_gemini_chats_match_by_project_hash(self):
        digest = hashlib.sha256(str(self.repo.resolve()).encode()).hexdigest()
        chats = self.root / 'gemini' / 'tmp' / digest / 'chats'
        chats.mkdir(parents=True)
        (chats / 'session-1.json').write_text(json.dumps({'sessionId': 'g1', 'projectHash': digest, 'messages': [
            {'type': 'user', 'timestamp': '2026-12-01T08:00:00Z', 'content': 'why is this slow'},
            {'type': 'gemini', 'timestamp': '2026-12-01T08:01:00Z', 'content': 'An N+1 query.', 'toolCalls': [{'name': 'read_file'}]},
        ]}))
        other = self.root / 'gemini' / 'tmp' / ('0' * 64) / 'chats'
        other.mkdir(parents=True)
        (other / 'session-2.json').write_text(json.dumps({'sessionId': 'g2', 'projectHash': '0' * 64, 'messages': [
            {'type': 'user', 'timestamp': '2026-12-01T08:00:00Z', 'content': 'not this project'}]}))
        out, events = self.collect('--sources', 'gemini')
        self.assertEqual([(e['session'], e['kind'], e['text']) for e in events],
                         [('g1', 'message', 'why is this slow'), ('g1', 'tool', 'read_file'), ('g1', 'message', 'An N+1 query.')])
        self.assertTrue(all(e['at'] for e in events))

    def test_cloud_sessions_read_saved_list_events_pages(self):
        page = {'ccr': {'data': [
            {'created_at': '2026-12-01T11:00:00Z', 'user': {'internal_anthropic_catchall': {
                'timestamp': '2026-12-01T11:00:00Z',
                'message': {'role': 'user', 'content': '<wake><message from="human" trust="principal">rename it</message></wake>'}}}},
            {'created_at': '2026-12-01T11:04:00Z', 'assistant': {'internal_anthropic_catchall': {
                'timestamp': '2026-12-01T11:04:00Z',
                'message': {'role': 'assistant', 'content': [{'type': 'tool_use', 'name': 'mcp__hearthbot__post_message',
                                                              'input': {'text': 'Renamed.'}}]}}}},
        ]}}
        events_file = self.root / 'thread-1.json'
        events_file.write_text(json.dumps(page))
        out, events = self.collect('--sources', 'claude', '--events', str(events_file))
        self.assertEqual([(e['source'], e['role'], e['text']) for e in events],
                         [('cloud', 'human', 'rename it'), ('cloud', 'agent', 'Renamed.')])
        self.assertEqual(out['sources']['cloud'], {'sessions': 1, 'humanMessages': 1})

    def test_an_unknown_source_is_refused(self):
        with self.assertRaises(SystemExit):
            self.collect('--sources', 'cursor')


class Turns(unittest.TestCase):
    def test_agent_time_and_waits_on_the_person(self):
        rows = [
            {'source': 'claude', 'session': 's', 'title': 't', 'at': '2026-12-01T10:00:00Z', 'role': 'human', 'kind': 'message', 'text': 'go'},
            {'source': 'claude', 'session': 's', 'title': 't', 'at': '2026-12-01T10:02:00Z', 'role': 'agent', 'kind': 'tool', 'text': 'Bash'},
            {'source': 'claude', 'session': 's', 'title': 't', 'at': '2026-12-01T10:10:00Z', 'role': 'agent', 'kind': 'message', 'text': 'done'},
            {'source': 'claude', 'session': 's', 'title': 't', 'at': '2026-12-01T11:10:00Z', 'role': 'human', 'kind': 'message', 'text': 'thanks'},
        ]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, 's.jsonl')
            write_jsonl(path, rows)
            code, out = run('turns', '--sessions', str(path))
        self.assertEqual(code, 0)
        first, second = out['sessions'][0]['turns']
        self.assertEqual((first['agentSeconds'], first['waitAfterSeconds'], first['tools'], first['lastReply']), (600, 3600, 1, 'done'))
        self.assertEqual((second['agentSeconds'], second['waitAfterSeconds']), (0, None))
        self.assertEqual(out['totals'], {'agentSeconds': 600, 'waitSeconds': 3600, 'humanMessages': 2, 'sessions': 1})


class Verify(unittest.TestCase):
    def test_the_example_is_valid(self):
        self.assertEqual(retro.verify_snapshot(copy.deepcopy(EXAMPLE)), [])

    def test_a_fix_below_the_codebase_layer_must_say_why_not_higher(self):
        d = copy.deepcopy(EXAMPLE)
        item = next(t for t in d['trust']['items'] if t['layer'] != 'codebase')
        item.pop('whyNotHigher', None)
        self.assertTrue(any('whyNotHigher' in p for p in retro.verify_snapshot(d)))

    def test_an_unknown_layer_and_verdict_are_problems(self):
        d = copy.deepcopy(EXAMPLE)
        d['trust']['items'][0]['layer'] = 'vibes'
        d['feedback']['items'][0]['verdict'] = 'meh'
        problems = retro.verify_snapshot(d)
        self.assertTrue(any('vibes' in p for p in problems), problems)
        self.assertTrue(any('meh' in p for p in problems), problems)

    def test_a_finding_must_come_from_a_known_item(self):
        d = copy.deepcopy(EXAMPLE)
        d['findings'][0]['from'] = ['NOPE']
        self.assertTrue(any('NOPE' in p for p in retro.verify_snapshot(d)))

    def test_wait_thresholds_must_read_as_spans_with_yellow_before_red(self):
        d = copy.deepcopy(EXAMPLE)
        d['settings']['waitThresholds'] = {'yellow': '8h', 'red': '2h'}
        self.assertTrue(any('yellow must be shorter' in p for p in retro.verify_snapshot(d)))
        d['settings']['waitThresholds'] = {'yellow': 'soon', 'red': '2h'}
        self.assertTrue(any('soon' in p for p in retro.verify_snapshot(d)))

    def test_finding_ids_must_be_unique(self):
        d = copy.deepcopy(EXAMPLE)
        d['findings'][1]['id'] = d['findings'][0]['id']
        self.assertTrue(any('used twice' in p for p in retro.verify_snapshot(d)))
        d = copy.deepcopy(EXAMPLE)
        d['findings'][0]['id'] = d['feedback']['items'][0]['id']
        self.assertTrue(any('used twice' in p for p in retro.verify_snapshot(d)))

    def test_a_rated_nuance_point_needs_evidence(self):
        d = copy.deepcopy(EXAMPLE)
        point = next(n for n in d['nuance']['items'] if n.get('blastRadius', 'unrated') != 'unrated')
        point['evidence'] = []
        self.assertTrue(any('evidence' in p for p in retro.verify_snapshot(d)))


class WindowAndSave(unittest.TestCase):
    def test_the_first_retro_looks_back_over_first_window_and_later_ones_since_the_last(self):
        with tempfile.TemporaryDirectory() as repo:
            code, first = run('window', '--repo', repo, '--until', '2026-12-02T17:00:00Z', '--first-window', '36h')
            self.assertEqual((code, first['first'], first['since']), (0, True, '2026-12-01T05:00:00Z'))
            snap = Path(repo, 'snap.json')
            snap.write_text(json.dumps({**EXAMPLE, 'renderedAt': '2026-12-02T17:05:00Z'}))
            code, saved = run('save', '--repo', repo, '--snapshot', str(snap))
            self.assertEqual(code, 0)
            self.assertTrue(saved['saved'].endswith('.fabrica/5k-retro/retros/2026-12-02T1700Z.json'))
            self.assertNotIn('renderedAt', json.loads(Path(saved['saved']).read_text()))
            code, again = run('save', '--repo', repo, '--snapshot', str(snap))
            self.assertEqual(code, 1)
            self.assertIn('--force', again['problems'][0])
            code, later = run('window', '--repo', repo, '--until', '2026-12-04T12:00:00Z')
            self.assertEqual((later['first'], later['since']), (False, '2026-12-02T17:00:00Z'))
            self.assertEqual(later['previous'], '.fabrica/5k-retro/retros/2026-12-02T1700Z.json')

    def test_a_snapshot_with_problems_is_not_saved(self):
        with tempfile.TemporaryDirectory() as repo:
            d = copy.deepcopy(EXAMPLE)
            d['feedback']['items'][0]['verdict'] = 'meh'
            snap = Path(repo, 'snap.json')
            snap.write_text(json.dumps(d))
            code, out = run('save', '--repo', repo, '--snapshot', str(snap))
            self.assertEqual((code, out['ok']), (1, False))
            self.assertFalse(Path(repo, '.fabrica').exists())


if __name__ == '__main__':
    unittest.main()
