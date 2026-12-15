#!/usr/bin/env python3
"""Tests for the local agent connection: render.py serve takes the page's requests into the snapshot's inbox,
and scan.py wait hands them, one at a time, to whichever agent runs it."""
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request

SKILL = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL / 'scripts'
EXAMPLE = SKILL / 'examples' / 'invoice-installments.json'


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class Local(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.snap = Path(self.dir.name, 'snap.json')
        self.snap.write_text(EXAMPLE.read_text(encoding='utf-8'), encoding='utf-8')
        self.port = free_port()
        self.server = subprocess.Popen([sys.executable, str(SCRIPTS / 'render.py'), 'serve', str(self.snap), '--port', str(self.port)],
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        for _ in range(50):
            try:
                self.get('/agent/status'); break
            except OSError:
                time.sleep(0.1)

    def tearDown(self):
        self.server.terminate(); self.server.wait(); self.server.stdout.close()
        self.dir.cleanup()

    def get(self, path):
        with urllib.request.urlopen(f'http://127.0.0.1:{self.port}{path}') as r:
            return r.read().decode('utf-8')

    def post(self, body, headers=None):
        req = urllib.request.Request(f'http://127.0.0.1:{self.port}/agent/request', data=json.dumps(body).encode(),
                                     headers={'Content-Type': 'application/json', **(headers or {})}, method='POST')
        with urllib.request.urlopen(req) as r:
            return json.loads(r.read())

    def wait(self, timeout='5'):
        return subprocess.run([sys.executable, str(SCRIPTS / 'scan.py'), 'wait', '--snapshot', str(self.snap), '--timeout', timeout],
                              capture_output=True, text=True)

    def test_the_page_is_rendered_from_the_snapshot_on_each_load(self):
        page = self.get('/')
        self.assertIn('id="pr-data"', page)
        data = json.loads(self.snap.read_text(encoding='utf-8')); data['pr']['title'] = 'A new title'
        self.snap.write_text(json.dumps(data), encoding='utf-8')
        self.assertIn('A new title', self.get('/'))

    def test_requests_reach_a_waiting_agent_in_order_once_each(self):
        self.assertFalse(json.loads(self.get('/agent/status'))['waiting'])
        self.post({'kind': 'change', 'text': 'Add a security posture section'})
        self.post({'kind': 'rescan', 'text': 'Rescan #128'})
        self.assertEqual(json.loads(self.get('/agent/status'))['queued'], 2)
        first, second = self.wait(), self.wait()
        self.assertEqual((json.loads(first.stdout)['kind'], json.loads(first.stdout)['stillQueued']), ('change', 1))
        self.assertEqual(json.loads(second.stdout)['text'], 'Rescan #128')
        none = self.wait('0.6')
        self.assertEqual(none.returncode, 3)
        self.assertTrue(json.loads(none.stdout)['timeout'])

    def test_the_status_says_when_an_agent_is_waiting(self):
        agent = subprocess.Popen([sys.executable, str(SCRIPTS / 'scan.py'), 'wait', '--snapshot', str(self.snap), '--timeout', '10'],
                                 stdout=subprocess.PIPE, text=True)
        try:
            for _ in range(50):
                if json.loads(self.get('/agent/status'))['waiting']:
                    break
                time.sleep(0.1)
            self.assertTrue(json.loads(self.get('/agent/status'))['waiting'])
            self.assertTrue(self.post({'kind': 'update', 'text': 'Make media/board.png again'})['waiting'])
            out, _ = agent.communicate(timeout=10)
            self.assertEqual(json.loads(out)['kind'], 'update')
        finally:
            agent.kill() if agent.poll() is None else None
        self.assertFalse(json.loads(self.get('/agent/status'))['waiting'])

    def test_other_sites_and_other_kinds_are_refused(self):
        for body, headers in (({'kind': 'change', 'text': 'x'}, {'Origin': 'https://example.com'}), ({'kind': 'shell', 'text': 'x'}, None), ({'kind': 'change'}, None)):
            with self.assertRaises(urllib.error.HTTPError):
                self.post(body, headers)
        self.assertEqual(json.loads(self.get('/agent/status'))['queued'], 0)

    def test_done_clears_a_local_change_mark(self):
        run = lambda *a: subprocess.run([sys.executable, str(SCRIPTS / 'scan.py'), *a, '--snapshot', str(self.snap)], capture_output=True, text=True, check=True)
        run('started', '--change', 'Add a section')
        self.assertIn('change', json.loads(self.snap.read_text(encoding='utf-8')))
        self.assertEqual(json.loads(run('done').stdout)['ended'], ['change'])
        self.assertNotIn('change', json.loads(self.snap.read_text(encoding='utf-8')))


if __name__ == '__main__':
    unittest.main()
