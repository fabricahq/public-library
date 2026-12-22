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
        self.assertEqual(scan.arch_map_problems(data['architecture']['map'], head='4c1d9e2a7b30deadbeef'), [])

    def test_catches_missing_or_stale_head(self):
        m = {
            'maps': {'': {'name': 'App', 'parts': [{'name': 'web', 'path': 'web'}]}},
        }
        self.assertIn('architecture.map.head', '\n'.join(scan.arch_map_problems(m, head='abcdef1234567890')))
        m['head'] = '1111111'
        self.assertIn('built at 1111111', '\n'.join(scan.arch_map_problems(m, head='abcdef1234567890')))
        m['head'] = 'abcdef1'
        self.assertEqual(scan.arch_map_problems(m, head='abcdef1234567890'), [])

    def test_arch_diff_handles_edited_renames_non_checkout_head_and_symlinks(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as outside:
            repo = Path(d)
            secret = Path(outside) / 'secret.txt'
            secret.write_text('line1\nline2\nline3\nline4\nline5\n')
            git = lambda *a: subprocess.run(['git', '-C', str(repo), *a], check=True, capture_output=True, text=True)
            git('init', '-b', 'main')
            git('config', 'user.email', 't@example.com')
            git('config', 'user.name', 'Test')
            (repo / 'api').mkdir()
            (repo / 'api' / 'orders.py').write_text('a = 1\nb = 2\nc = 3\nd = 4\ne = 5\nf = 6\n')
            git('add', '.')
            git('commit', '-m', 'base')

            git('checkout', '-b', 'feat')
            # Rename with edits (stays high-similarity so git -M detects R)
            (repo / 'api' / 'orders.py').unlink()
            (repo / 'api' / 'invoices.py').write_text('a = 1\nb = 2\nc = 3\nd = 4\ne = 5\nf = 99\ng = 100\n')
            # New file only on feat branch
            (repo / 'web').mkdir()
            (repo / 'web' / 'only_on_feat.ts').write_text('export const x = 1;\nexport const y = 2;\nexport const z = 3;\n')
            # Out-of-repo symlink inside mapped folder
            (repo / 'web' / 'leak.txt').symlink_to(secret)
            git('add', '.')
            git('commit', '-m', 'feat')
            feat_sha = git('rev-parse', 'HEAD').stdout.strip()

            # Check out main so the working tree does NOT match --head feat
            git('checkout', 'main')
            out = scan.arch_diff(str(repo), 'main', feat_sha, paths=['api', 'web'])
            by_path = {f[0]: f for f in out['files']}
            # Rename preserves line counts on destination without double-counting source
            self.assertEqual(by_path['api/orders.py'], ['api/orders.py', '-', 0, 0])
            self.assertEqual(by_path['api/invoices.py'][1], '+')
            self.assertEqual(by_path['api/invoices.py'][2], 2)
            self.assertEqual(by_path['api/invoices.py'][3], 1)
            # Counts read from feat_sha tree, not main checkout, and skip the out-of-repo symlink
            self.assertEqual(out['counts']['web'], {'files': 1, 'lines': 3})
            self.assertEqual(out['counts']['api'], {'files': 1, 'lines': 7})

    def test_rescan_refreshes_architecture_map_and_flags_todo(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d) / 'repo'
            repo.mkdir()
            out_dir = Path(d) / 'out'
            snap_path = Path(d) / 'snapshot.json'
            git = lambda *a: subprocess.run(['git', '-C', str(repo), *a], check=True, capture_output=True, text=True)
            git('init', '-b', 'main')
            git('config', 'user.email', 't@example.com')
            git('config', 'user.name', 'Test')
            (repo / 'api').mkdir()
            (repo / 'api' / 'a.go').write_text('package api\nfunc A() {}\n')
            git('add', '.')
            git('commit', '-m', 'base')

            git('checkout', '-b', 'feat')
            (repo / 'api' / 'b.go').write_text('package api\nfunc B() {}\n')
            git('add', '.')
            git('commit', '-m', 'first')
            first_sha = git('rev-parse', 'HEAD').stdout.strip()

            snap = {
                'pr': {'base': 'main', 'head': 'feat', 'headSha': first_sha[:7], 'stats': {}},
                'scan': {'base': 'main', 'head': first_sha},
                'architecture': {
                    'summary': 's',
                    'map': {
                        'head': first_sha,
                        'maps': {'': {'name': 'Demo', 'parts': [{'name': 'api', 'path': 'api'}]}},
                        'counts': {'api': {'files': 2, 'lines': 4}},
                        'compare': [{'label': 'PR', 'files': [['api/b.go', '+', 2, 0]]}],
                    },
                },
            }
            snap_path.write_text(json.dumps(snap), encoding='utf-8')

            # Second commit adds another file under api
            (repo / 'api' / 'c.go').write_text('package api\nfunc C() {}\nfunc D() {}\n')
            git('add', '.')
            git('commit', '-m', 'second')
            second_sha = git('rev-parse', 'HEAD').stdout.strip()

            res = subprocess.run(
                [sys.executable, str(SKILL / 'scripts' / 'scan.py'), 'rescan',
                 '--repo', str(repo), '--snapshot', str(snap_path), '--out', str(out_dir)],
                check=True, capture_output=True, text=True,
            )
            report = json.loads(res.stdout)
            self.assertIn('architecture', report['todo'])
            self.assertIn('api/c.go', report['todo']['architecture']['mappedFilesChanged'])

            updated = json.loads(snap_path.read_text(encoding='utf-8'))
            am = updated['architecture']['map']
            self.assertEqual(am['counts']['api'], {'files': 3, 'lines': 7})
            self.assertIn('api/c.go', {f[0] for f in am['compare'][0]['files']})
            # head stays at first_sha until agent reviews map, so verify catches stale map
            probs = scan.arch_map_problems(am, head=second_sha)
            self.assertTrue(any('architecture.map.head' in p for p in probs))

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
