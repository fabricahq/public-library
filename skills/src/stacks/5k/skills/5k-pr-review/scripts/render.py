#!/usr/bin/env python3
"""Render a 5K PR review snapshot (JSON) into one self-contained HTML page.

Usage: render.py SNAPSHOT.json OUT.html
"""
import datetime
import html
import json
import pathlib
import sys
import types

REQUIRED = ["schemaVersion", "pr"]
SKILL = pathlib.Path(__file__).resolve().parent.parent
SECTIONS = ["overview", "database", "backend", "frontend", "architecture", "principles", "verification", "deadCode", "media"]


def shell():
    """The shared 5k shell: the skill's 5k-shell/ folder, or the 5k stack's shared/ folder in the library's source."""
    for folder in (SKILL / '5k-shell', SKILL.parent.parent / 'shared' / '5k-shell'):
        path = folder / 'shell.py'
        if path.is_file():
            # Run it without writing bytecode beside it, which would land in the installed skill.
            module = types.ModuleType('k5_shell')
            module.__file__ = str(path)
            exec(compile(path.read_text(), path, 'exec'), module.__dict__)
            return module
    raise FileNotFoundError(f'{SKILL} has no 5k-shell folder; reinstall the skill')


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    snap_path, out_path = map(pathlib.Path, sys.argv[1:])
    data = json.loads(snap_path.read_text())
    missing = [k for k in REQUIRED if k not in data]
    if missing:
        print(f"snapshot is missing {', '.join(missing)}", file=sys.stderr)
        return 1
    if not any(k in data for k in SECTIONS):
        print("snapshot has no sections", file=sys.stderr)
        return 1
    page_path = SKILL / "assets" / "canvas.html"
    template = shell().inline(page_path.read_text(), page_path)
    # A rescan the page asked for ends when it loads a page rendered after the request.
    data["renderedAt"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    pr = data["pr"]
    title = f"{pr['repo'].split('/')[-1].capitalize()} PR {pr['number']}"
    # Keep the embedded JSON from closing its script element early.
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    page = template.replace("__PR_TITLE__", html.escape(title)).replace("__PR_DATA__", payload)
    out_path.write_text(page)
    print(f"wrote {out_path} ({out_path.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
