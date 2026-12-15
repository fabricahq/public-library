#!/usr/bin/env python3
"""Render a 5K PR review snapshot (JSON) into one self-contained HTML page, or serve it locally.

Usage: render.py SNAPSHOT.json OUT.html
       render.py serve SNAPSHOT.json [--port 8765] [--root DIR]

serve hosts the page at http://127.0.0.1:PORT/, rendered from the snapshot on every load, with the files
under DIR (the snapshot's folder by default, such as previews/ and media/). It is how any agent, not only
one on claude.ai, takes requests from the page: the page posts each request (a page change, a rescan, a
screenshot to make again) to the server, which appends it to the snapshot's inbox, SNAPSHOT.requests.jsonl;
the agent runs `scan.py wait`, which blocks until a request arrives and prints it. The page reloads when the
snapshot changes, so the agent only edits the snapshot. The server listens on 127.0.0.1 only.
"""
import argparse
import datetime
import html
import http.server
import json
import os
import pathlib
import sys
import time
import uuid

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


def inbox(snap_path):
    """The files beside a snapshot that carry the page's requests to an agent: the requests, one JSON object per
    line; how many of them an agent has taken; and, while an agent is waiting for one, its process id."""
    p = pathlib.Path(snap_path)
    base = p.with_name(p.name[:-5] if p.name.endswith(".json") else p.name)
    return {"requests": base.with_name(base.name + ".requests.jsonl"), "cursor": base.with_name(base.name + ".requests.cursor"),
            "waiting": base.with_name(base.name + ".waiting")}


def taken(files):
    try:
        return int(files["cursor"].read_text(encoding="utf-8").strip() or 0)
    except (OSError, ValueError):
        return 0


def requests(files):
    try:
        return [json.loads(l) for l in files["requests"].read_text(encoding="utf-8").splitlines() if l.strip()]
    except OSError:
        return []


def agent_waiting(files):
    """Whether an agent is in `scan.py wait` for this snapshot now: its pid file names a live process."""
    try:
        pid = int(files["waiting"].read_text(encoding="utf-8").split()[0])
        os.kill(pid, 0)
        return True
    except (OSError, ValueError, IndexError):
        return False


def check(data):
    missing = [k for k in REQUIRED if k not in data]
    if missing:
        return f"snapshot is missing {', '.join(missing)}"
    if not any(k in data for k in SECTIONS) and not data.get("custom"):
        return "snapshot has no sections"
    return None


def render_page(data, rendered_at=None):
    page_path = SKILL / "assets" / "canvas.html"
    template = with_shell(page_path.read_text(encoding='utf-8'), page_path)
    # A rescan or page change the page asked for ends when it loads a page rendered after the request.
    data["renderedAt"] = rendered_at or datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    pr = data["pr"]
    title = f"{pr['repo'].split('/')[-1].capitalize()} PR {pr['number']}"
    # Keep the embedded JSON from closing its script element early, and escape U+FFFD, which the Artifact
    # tool refuses in a page, the way JSON allows inside a string.
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/").replace("\ufffd", "\\ufffd")
    return template.replace("__PR_TITLE__", html.escape(title)).replace("__PR_DATA__", payload)


KINDS = ("change", "rescan", "update")


def serve(argv):
    ap = argparse.ArgumentParser(prog="render.py serve")
    ap.add_argument("snapshot"); ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--root", help="the folder of the page's other files, such as previews/ and media/; the snapshot's folder by default")
    o = ap.parse_args(argv)
    snap = pathlib.Path(o.snapshot).resolve()
    root = pathlib.Path(o.root or snap.parent).resolve()
    files = inbox(snap)

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=str(root), **kw)

        def log_message(self, *a):
            pass

        def send_json(self, code, body):
            raw = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json"); self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path == "/agent/status":
                reqs = requests(files)
                return self.send_json(200, {"version": snap.stat().st_mtime_ns, "waiting": agent_waiting(files),
                                            "queued": max(0, len(reqs) - taken(files)), "snapshot": str(snap)})
            if path in ("/", "/index.html"):
                data = json.loads(snap.read_text(encoding="utf-8"))
                bad = check(data)
                if bad:
                    return self.send_json(500, {"error": bad})
                # The snapshot's own time, not now, so a reload that changes nothing doesn't end a request.
                at = datetime.datetime.fromtimestamp(snap.stat().st_mtime, datetime.timezone.utc).isoformat(timespec="seconds")
                raw = render_page(data, at).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
                return
            return super().do_GET()

        def do_POST(self):
            # Only the page itself may post: a JSON body makes another site's request preflight, which this
            # server never answers, and the Origin, when sent, must be this server.
            origin = self.headers.get("Origin")
            if self.path != "/agent/request" or self.headers.get("Content-Type", "").split(";")[0] != "application/json" \
                    or (origin and origin != f"http://{self.headers.get('Host')}"):
                return self.send_json(403, {"error": "not allowed"})
            try:
                body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 64 * 1024)))
            except ValueError:
                return self.send_json(400, {"error": "not JSON"})
            if body.get("kind") not in KINDS or not str(body.get("text") or "").strip():
                return self.send_json(400, {"error": f"kind must be one of {', '.join(KINDS)}, with text"})
            req = {"id": uuid.uuid4().hex[:12], "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "kind": body["kind"], "text": str(body["text"])[:20000]}
            with files["requests"].open("a", encoding="utf-8") as f:
                f.write(json.dumps(req, ensure_ascii=False) + "\n")
            self.send_json(200, {"id": req["id"], "waiting": agent_waiting(files)})

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", o.port), Handler)
    print(f"serving {snap.name} at http://127.0.0.1:{srv.server_port}/ ; requests go to {files['requests']}; "
          f"run scan.py wait --snapshot {o.snapshot} to take them", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "serve":
        return serve(sys.argv[2:])
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    snap_path, out_path = map(pathlib.Path, sys.argv[1:])
    data = json.loads(snap_path.read_text(encoding='utf-8'))
    bad = check(data)
    if bad:
        print(bad, file=sys.stderr)
        return 1
    out_path.write_text(render_page(data), encoding='utf-8')
    print(f"wrote {out_path} ({out_path.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
