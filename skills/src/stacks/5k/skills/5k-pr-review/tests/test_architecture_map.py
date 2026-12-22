#!/usr/bin/env python3
"""Tests for architecture.map validation, scan.py arch-diff, and canvas rendering."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / 'scripts'))
import scan  # noqa: E402

EXAMPLE = SKILL / 'examples' / 'invoice-installments.json'


class ArchMapValidation(unittest.TestCase):
    def test_example_map_passes_validation(self):
        data = json.loads(EXAMPLE.read_text(encoding='utf-8'))
        self.assertIn('map', data['architecture'])
        self.assertEqual(scan.arch_map_problems(data['architecture']['map']), [])

    def test_catches_broken_links_groups_machines_and_submaps(self):
        bad_map = {
            'maps': {
                '': {
                    'name': 'App',
                    'groups': [{'name': 'Web', 'why': 'Browser'}],
                    'layers': [{'name': 'Domain', 'why': 'Pure rules'}],
                    'parts': [
                        {'name': 'ui', 'path': 'web/ui', 'group': 'MissingGroup', 'layer': 'MissingLayer'},
                    ],
                    'links': [{'from': 'ui', 'to': 'ghost', 'why': 'calls'}],
                    'machines': [{
                        'name': 'order',
                        'in': 'ghost',
                        'states': ['open'],
                        'moves': [{'from': 'open', 'to': 'closed', 'why': 'finish', 'by': 'nobody'}],
                    }],
                },
                'orphan/folder': {
                    'name': 'Orphan',
                    'parts': [{'name': 'x', 'path': 'orphan/folder/x'}],
                },
            },
            'compare': [{'label': 'PR', 'files': [['bad-entry']]}],
        }
        probs = scan.arch_map_problems(bad_map)
        joined = '\n'.join(probs)
        self.assertIn('unknown group MissingGroup', joined)
        self.assertIn('unknown layer MissingLayer', joined)
        self.assertIn('ghost is not a part or outside box', joined)
        self.assertIn('needs `in` to name a part', joined)
        self.assertIn('at least two named states', joined)
        self.assertIn("not a part's folder on a map above it", joined)
        self.assertIn('compare[0].files', joined)

    def test_arch_diff_reads_git_files_counts_and_architecture_json(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            git = lambda *a: subprocess.run(['git', '-C', str(repo), *a], check=True, capture_output=True, text=True)
            git('init', '-b', 'main')
            git('config', 'user.email', 't@example.com')
            git('config', 'user.name', 'Test')
            (repo / 'web').mkdir()
            (repo / 'web' / 'app.ts').write_text('export const a = 1;\nexport const b = 2;\n')
            (repo / '.architecture.json').write_text(json.dumps({
                'name': 'Demo', 'parts': [{'name': 'web', 'path': 'web'}]
            }))
            git('add', '.')
            git('commit', '-m', 'base')
            git('checkout', '-b', 'feat')
            (repo / 'api').mkdir()
            (repo / 'api' / 'server.go').write_text('package api\nfunc Run() {}\n')
            (repo / 'web' / 'app.ts').write_text('export const a = 1;\nexport const b = 3;\nexport const c = 4;\n')
            (repo / '.architecture.json').write_text(json.dumps({
                'name': 'Demo',
                'parts': [{'name': 'web', 'path': 'web'}, {'name': 'api', 'path': 'api'}],
                'links': [{'from': 'web', 'to': 'api', 'why': 'calls'}],
            }))
            git('add', '.')
            git('commit', '-m', 'feat')

            res = subprocess.run(
                [sys.executable, str(SKILL / 'scripts' / 'scan.py'), 'arch-diff',
                 '--repo', str(repo), '--base', 'main', '--head', 'HEAD', '--paths', 'web', 'api'],
                check=True, capture_output=True, text=True,
            )
            out = json.loads(res.stdout)
            files_by_path = {f[0]: f for f in out['files']}
            self.assertEqual(files_by_path['api/server.go'][1], '+')
            self.assertEqual(files_by_path['web/app.ts'][1], '~')
            self.assertEqual(out['counts']['web']['files'], 1)
            self.assertEqual(out['counts']['web']['lines'], 3)
            self.assertEqual(out['counts']['api']['files'], 1)
            self.assertIn('', out['maps'])
            self.assertIn('', out['was'])
            self.assertEqual(len(out['was']['']['parts']), 1)

    def test_render_embeds_architecture_map(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d, 'page.html')
            subprocess.run(
                [sys.executable, str(SKILL / 'scripts' / 'render.py'), str(EXAMPLE), str(out)],
                check=True, capture_output=True,
            )
            html = out.read_text(encoding='utf-8')
            self.assertIn('function mountArchMap', html)
            self.assertIn('Layers and data flows', html)
            self.assertIn('"an invoice"', html)


if __name__ == '__main__':
    unittest.main()
