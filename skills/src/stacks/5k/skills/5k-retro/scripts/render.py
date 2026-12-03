#!/usr/bin/env python3
"""Render a 5k retro snapshot (JSON) into one self-contained HTML page.

Usage: render.py SNAPSHOT.json OUT.html

The snapshot is checked first, the same way `retro.py verify` checks it; a snapshot with problems is not rendered.
"""
import datetime
import html
import json
import pathlib
import sys

SKILL = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / 'scripts'))
from retro import verify_snapshot  # noqa: E402


def with_shell(page, where):
    """Put the shared 5k shell where page writes its 5k-shell comment.

    The shell is 5k-shell.css, beside SKILL.md in the installed skill, or in the 5k stack's shared/5k-shell/ folder in
    the library's source.
    """
    mark = '/* 5k-shell */'
    if page.count(mark) != 1:
        raise ValueError(f'{where} must mark the 5k shell with exactly one {mark}')
    for css in (SKILL / '5k-shell.css', SKILL.parent.parent / 'shared' / '5k-shell' / '5k-shell.css'):
        if css.is_file():
            return page.replace(mark, css.read_text().rstrip())
    raise FileNotFoundError(f'{SKILL} has no 5k-shell.css; reinstall the skill')


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    snap_path, out_path = map(pathlib.Path, sys.argv[1:])
    data = json.loads(snap_path.read_text())
    problems = verify_snapshot(data)
    if problems:
        print('the snapshot has problems:\n' + '\n'.join(f'- {p}' for p in problems), file=sys.stderr)
        return 1
    page_path = SKILL / 'assets' / 'canvas.html'
    template = with_shell(page_path.read_text(), page_path)
    data['renderedAt'] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    r = data['retro']
    title = f"{r['repo'].split('/')[-1].capitalize()} retro {r['until'][:10]}"
    # Keep the embedded JSON from closing its script element early, and escape U+FFFD, which the Artifact
    # tool refuses in a page, the way JSON allows inside a string.
    payload = json.dumps(data, ensure_ascii=False).replace('</', '<\\/').replace('�', '\\ufffd')
    page = template.replace('__RETRO_TITLE__', html.escape(title)).replace('__RETRO_DATA__', payload)
    out_path.write_text(page)
    print(f'wrote {out_path} ({out_path.stat().st_size:,} bytes)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
