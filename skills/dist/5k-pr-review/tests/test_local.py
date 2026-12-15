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

    def post(self, body, headers=None, raw=None):
        req = urllib.request.Request(f'http://127.0.0.1:{self.port}/agent/request', data=raw if raw is not None else json.dumps(body).encode(),
                                     headers={'Content-Type': 'application/json', 'Origin': f'http://127.0.0.1:{self.port}', **(headers or {})}, method='POST')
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

    def test_other_sites_hosts_and_shapes_are_refused(self):
        rebound = {'Host': f'attacker.example:{self.port}', 'Origin': f'http://attacker.example:{self.port}'}
        for body, headers, raw in (({'kind': 'change', 'text': 'x'}, {'Origin': 'https://example.com'}, None), ({'kind': 'change', 'text': 'x'}, rebound, None),
                                   ({'kind': 'shell', 'text': 'x'}, None, None), ({'kind': 'change'}, None, None), (None, None, b'[]'), (None, None, b'null'),
                                   ({'kind': 'change', 'text': 'x' * 20001}, None, None)):
            with self.assertRaises(urllib.error.HTTPError):
                self.post(body, headers, raw)
        req = urllib.request.Request(f'http://127.0.0.1:{self.port}/', headers={'Host': f'attacker.example:{self.port}'})
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(req)
        self.assertEqual(json.loads(self.get('/agent/status'))['queued'], 0)

    def test_line_separators_in_a_request_dont_break_the_inbox(self):
        self.post({'kind': 'change', 'text': 'one\u2028two\u2029three\x85four'})
        self.post({'kind': 'rescan', 'text': 'next'})
        self.assertEqual(json.loads(self.get('/agent/status'))['queued'], 2)
        self.assertEqual(json.loads(self.wait().stdout)['text'], 'one\u2028two\u2029three\x85four')

    def test_only_the_pages_own_files_are_served(self):
        Path(self.dir.name, 'media').mkdir()
        Path(self.dir.name, 'media', 'a.png').write_bytes(b'png')
        outside = Path(tempfile.mkdtemp()); (outside / 'secret.txt').write_text('secret')
        Path(self.dir.name, 'media', 'link.txt').symlink_to(outside / 'secret.txt')
        self.post({'kind': 'change', 'text': 'x'})
        self.assertEqual(self.get('/media/a.png'), 'png')
        for path in ('/media/link.txt', '/snap.requests.jsonl', '/snap.requests.cursor', '/media/'):
            with self.assertRaises(urllib.error.HTTPError, msg=path):
                self.get(path)

    def test_previews_load_from_another_origin(self):
        page = self.get('/')
        local = json.loads(page.split('id="pr-data">', 1)[1].split('</script>', 1)[0].replace('<\\/', '</'))['local']
        self.assertNotEqual(local['previews'], f'http://127.0.0.1:{self.port}')
        Path(self.dir.name, 'previews').mkdir(); Path(self.dir.name, 'previews', 'index.html').write_text('hi')
        with urllib.request.urlopen(local['previews'] + '/previews/index.html') as r:
            self.assertEqual(r.read(), b'hi')
        with urllib.request.urlopen(f'http://127.0.0.1:{self.port}/previews/index.html') as r:
            self.assertEqual(r.headers['Content-Security-Policy'], 'sandbox')

    def test_two_agents_never_take_the_same_request(self):
        for k in range(4):
            self.post({'kind': 'change', 'text': f'request {k}'})
        agents = [subprocess.Popen([sys.executable, str(SCRIPTS / 'scan.py'), 'wait', '--snapshot', str(self.snap), '--timeout', '5'],
                                   stdout=subprocess.PIPE, text=True) for _ in range(4)]
        got = sorted(json.loads(a.communicate(timeout=20)[0])['text'] for a in agents)
        self.assertEqual(got, [f'request {k}' for k in range(4)])

    def test_done_ends_only_a_rescan(self):
        run = lambda *a: subprocess.run([sys.executable, str(SCRIPTS / 'scan.py'), *a, '--snapshot', str(self.snap)], capture_output=True, text=True, check=True)
        run('started', '--change', 'Add a section', '--id', 'r1'); run('started')
        self.assertEqual(json.loads(run('done').stdout)['ended'], ['rescan'])
        data = json.loads(self.snap.read_text(encoding='utf-8'))
        self.assertNotIn('rescan', data); self.assertEqual(data['change']['id'], 'r1')


if __name__ == '__main__':
    unittest.main()
