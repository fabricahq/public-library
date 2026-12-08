#!/usr/bin/env python3
"""Tests for scan.py relativize: a preview build's paths into the app's public folder resolve once the build is
published under previews/ rather than at the site root."""
import argparse
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent.parent / 'scripts' / 'scan.py'
sys.path.insert(0, str(SCRIPT.parent))
import scan  # noqa: E402  (imported after the path is set)


class Relativize(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.public = Path(self.dir.name, 'public')
        self.build = Path(self.dir.name, 'build')
        for f in ('vendor/icons/smile.svg', 'vendor/icons/frown.svg', 'logo.svg', 'docs/guide.pdf'):
            self.write(self.public / f, '<svg/>')
        # A bundler copies the public folder into the build; this one left out a file, as a custom entry can.
        for f in ('vendor/icons/smile.svg', 'logo.svg', 'docs/guide.pdf'):
            self.write(self.build / f, '<svg/>')

    def tearDown(self):
        self.dir.cleanup()

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def run_it(self, entry='index.html'):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            scan.cmd_relativize(argparse.Namespace(build=str(self.build), public=str(self.public), entry=entry))
        return json.loads(out.getvalue())

    def test_a_script_path_resolves_against_the_page_that_loads_it(self):
        js = self.build / 'assets/index-abc.js'
        self.write(js, 'const icon=e=>({src:`/vendor/icons/${e}.svg`});const logo="/logo.svg";const one=\'/vendor/icons/smile.svg\';')
        res = self.run_it()
        self.assertEqual(js.read_text(), 'const icon=e=>({src:`./vendor/icons/${e}.svg`});const logo="./logo.svg";const one=\'./vendor/icons/smile.svg\';')
        self.assertEqual(res['rewrote'], {'assets/index-abc.js': 3})
        self.assertEqual(res['paths'], ['/logo.svg', '/vendor/icons/', '/vendor/icons/smile.svg'])

    def test_a_stylesheet_or_page_path_resolves_against_its_own_folder(self):
        css = self.build / 'assets/index-abc.css'
        self.write(css, '.a{background:url(/logo.svg)}.b{background:url( "/vendor/icons/smile.svg" )}')
        page = self.build / 'index.html'
        self.write(page, '<link rel="icon" href="/logo.svg"><img src="/vendor/icons/smile.svg?v=2">')
        self.run_it()
        self.assertEqual(css.read_text(), '.a{background:url(../logo.svg)}.b{background:url( "../vendor/icons/smile.svg" )}')
        self.assertEqual(page.read_text(), '<link rel="icon" href="./logo.svg"><img src="./vendor/icons/smile.svg?v=2">')

    def test_a_script_follows_an_entry_page_in_a_subfolder(self):
        js = self.build / 'assets/index-abc.js'
        self.write(js, 'const logo="/logo.svg";')
        self.run_it(entry='catalog/index.html')
        self.assertEqual(js.read_text(), 'const logo="../logo.svg";')

    def test_routes_api_calls_and_other_sites_are_left_alone(self):
        js = self.build / 'assets/index-abc.js'
        text = ('navigate("/docs");fetch("/api/tasks");const cdn="//cdn.example.com/logo.svg";'
                'const site="https://example.com/logo.svg";const gone="/vendor/icons/missing.svg";const dir="/vendor"')
        self.write(js, text)
        res = self.run_it()
        self.assertEqual(js.read_text(), text)
        self.assertEqual(res['rewrote'], {})

    def test_it_copies_in_public_files_the_build_lacks_and_a_second_run_changes_nothing(self):
        js = self.build / 'assets/index-abc.js'
        self.write(js, 'const a="/vendor/icons/frown.svg";')
        first = self.run_it()
        self.assertEqual(first['copied'], 1)
        self.assertTrue((self.build / 'vendor/icons/frown.svg').is_file())
        self.assertEqual(js.read_text(), 'const a="./vendor/icons/frown.svg";')
        second = self.run_it()
        self.assertEqual((second['copied'], second['rewrote']), (0, {}))
        self.assertEqual(js.read_text(), 'const a="./vendor/icons/frown.svg";')


if __name__ == '__main__':
    unittest.main()
