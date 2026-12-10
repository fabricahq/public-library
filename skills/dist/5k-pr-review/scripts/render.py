#!/usr/bin/env python3
"""Render a 5K PR review snapshot (JSON) into one self-contained HTML page.

Usage: render.py SNAPSHOT.json OUT.html
"""
import datetime
import html
import json
import pathlib
import sys

REQUIRED = ["schemaVersion", "pr"]
SKILL = pathlib.Path(__file__).resolve().parent.parent
SECTIONS = ["overview", "blastRadius", "database", "backend", "frontend", "architecture", "principles", "verification", "deadCode", "media"]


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
            return page.replace(mark, css.read_text(encoding='utf-8').rstrip())
    raise FileNotFoundError(f'{SKILL} has no 5k-shell.css; reinstall the skill')


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    snap_path, out_path = map(pathlib.Path, sys.argv[1:])
    data = json.loads(snap_path.read_text(encoding='utf-8'))
    missing = [k for k in REQUIRED if k not in data]
    if missing:
        print(f"snapshot is missing {', '.join(missing)}", file=sys.stderr)
        return 1
    if not any(k in data for k in SECTIONS):
        print("snapshot has no sections", file=sys.stderr)
        return 1
    page_path = SKILL / "assets" / "canvas.html"
    template = with_shell(page_path.read_text(encoding='utf-8'), page_path)
    # A rescan the page asked for ends when it loads a page rendered after the request.
    data["renderedAt"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    pr = data["pr"]
    title = f"{pr['repo'].split('/')[-1].capitalize()} PR {pr['number']}"
    # Keep the embedded JSON from closing its script element early, and escape U+FFFD, which the Artifact
    # tool refuses in a page, the way JSON allows inside a string.
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/").replace("\ufffd", "\\ufffd")
    page = template.replace("__PR_TITLE__", html.escape(title)).replace("__PR_DATA__", payload)
    out_path.write_text(page, encoding='utf-8')
    print(f"wrote {out_path} ({out_path.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
