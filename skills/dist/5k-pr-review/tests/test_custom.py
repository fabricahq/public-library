#!/usr/bin/env python3
"""Tests for sections added on request: verify's checks on `custom`, and the page-change mark that started,
progress and publish keep."""
import argparse
import contextlib
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / 'scripts'))
import scan  # noqa: E402  (imported after the path is set)

EXAMPLE = json.loads((SKILL / 'examples' / 'invoice-installments.json').read_text())
HEAD = EXAMPLE['custom'][0]['head'] + 'a7b30' + '0' * 28


def run(fn, **kw):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        fn(argparse.Namespace(**kw))
    return out.getvalue()


class CustomProblems(unittest.TestCase):
    def section(self):
        return copy.deepcopy(EXAMPLE['custom'][0])

    def test_the_example_passes(self):
        self.assertEqual(scan.custom_problems(EXAMPLE['custom'], HEAD), [])

    def test_a_section_built_before_the_head_must_be_redone(self):
        bad = scan.custom_problems([self.section()], 'ffffffff' + '0' * 32)
        self.assertEqual(len(bad), 1)
        self.assertIn('custom.security.head', bad[0])

    def test_make_permanent_needs_the_request_and_a_recipe(self):
        c = self.section(); c.pop('recipe'); c['request'] = {}
        bad = '\n'.join(scan.custom_problems([c], HEAD))
        self.assertIn('custom.security.recipe', bad)
        self.assertIn('custom.security.request.text', bad)

    def test_ids_are_slugs_that_no_section_already_uses(self):
        a, b, c = self.section(), self.section(), self.section()
        c['id'] = 'database'
        bad = '\n'.join(scan.custom_problems([a, b, c], HEAD))
        self.assertIn('security is taken', bad)
        self.assertIn('database is taken', bad)
        d = self.section(); d['id'] = 'Security Posture'
        self.assertIn('lowercase slug', scan.custom_problems([d], HEAD)[0])

    def test_blocks_hold_only_what_the_page_draws(self):
        c = self.section()
        c['blocks'] = [{'type': 'html', 'html': '<script>'}, {'type': 'table', 'columns': ['A', 'B'], 'rows': [['1']]},
                       {'type': 'findings', 'items': [{'title': 'x', 'severity': 'urgent'}]},
                       {'type': 'ratings', 'items': [{'label': 'x', 'rating': 'great'}]}, {'type': 'list', 'items': []}]
        bad = '\n'.join(scan.custom_problems([c], HEAD))
        for want in ("'html' is not one of", 'one cell per column', 'a finding needs', 'a rating needs', 'a list block needs `items`'):
            self.assertIn(want, bad)

    def test_values_the_page_would_trip_on_are_refused_not_crashed_on(self):
        c = self.section()
        c['id'] = ['security']; c['recipe'] = {'commands': 'git diff'}
        c['blocks'] = [{'type': 'list', 'items': 'one'}, {'type': 'findings', 'items': [{'title': 'x', 'severity': 'low', 'open': 'backend:X'}]},
                       {'type': 'ratings', 'items': [{'label': 'x', 'rating': 'low', 'evidence': 'a'}]}, {'type': 'text', 'text': ['a']}, 'block']
        bad = '\n'.join(scan.custom_problems([c, c], HEAD))
        for want in ('lowercase slug', 'recipe: an object', 'needs `items`, a list', '.open: a list', 'evidence a list', 'a text block needs', 'is not one of'):
            self.assertIn(want, bad)


class ChangeMark(unittest.TestCase):
    def test_started_progress_and_publish_keep_a_page_change_apart_from_a_rescan(self):
        with tempfile.TemporaryDirectory() as d:
            snap = Path(d, 'snap.json'); snap.write_text(json.dumps({'pr': {}}))
            run(scan.cmd_started, snapshot=str(snap), note=None, change='Add a security posture section', id='r1')
            run(scan.cmd_progress, snapshot=str(snap), step='Reading the handlers.', change=True)
            data = json.loads(snap.read_text())
            self.assertNotIn('rescan', data)
            self.assertEqual(data['change']['status'], 'running')
            self.assertEqual(data['change']['request'], 'Add a security posture section')
            self.assertEqual([e['text'] for e in data['change']['log']], ['The agent started.', 'Reading the handlers.'])
            with self.assertRaises(SystemExit):
                run(scan.cmd_progress, snapshot=str(snap), step='x', change=False)
            out = json.loads(run(scan.cmd_handled, snapshot=str(snap), id='r1', section=None, note='Blast radius already covers it.'))
            data = json.loads(snap.read_text())
            self.assertNotIn('change', data)
            self.assertEqual(data['handled'], [out])
            with self.assertRaises(SystemExit):
                run(scan.cmd_handled, snapshot=str(snap), id='r2', section='nope', note=None)
            run(scan.cmd_started, snapshot=str(snap), note=None, change='Another', id='r3')
            Path(d, 'site').mkdir()
            run(scan.cmd_publish, root=str(Path(d, 'site')), snapshot=str(snap), dry_run=False)
            self.assertNotIn('change', json.loads(snap.read_text()))


if __name__ == '__main__':
    unittest.main()
