#!/usr/bin/env python3
"""Render a 5K PR review snapshot (JSON) into one self-contained HTML page, or serve it locally.

Usage: render.py SNAPSHOT.json OUT.html
       render.py serve SNAPSHOT.json [--port 8765] [--root DIR]

serve hosts the page at http://127.0.0.1:PORT/, rendered from the snapshot on every load, with the files
under DIR (the snapshot's folder by default, such as previews/ and media/). It is how any agent, not only
one on claude.ai, takes requests from the page: the page posts each request (a page change, a rescan, a
screenshot to make again) to the server, which appends it to the snapshot's inbox, SNAPSHOT.requests.jsonl;
the agent runs `scan.py wait`, which blocks until a request arrives and prints it. The page reloads when the
snapshot changes, so the agent only edits the snapshot. The server listens on 127.0.0.1 only, and serves live
previews, which run the PR's code, from a second port, so they can't reach the page or post a request.
"""
import argparse
import datetime
import html
import http.server
import json
import os
import pathlib
import sys
import threading
import time
import uuid

REQUIRED = ["schemaVersion", "pr"]
SKILL = pathlib.Path(__file__).resolve().parent.parent
SECTIONS = ["overview", "blastRadius", "skeptic", "database", "backend", "frontend", "architecture", "principles", "verification", "deadCode", "media"]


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
    line; how many of them agents have taken; a lock that agents take turns on; and a folder holding one file per
    agent waiting for a request, named by its process id."""
    p = pathlib.Path(snap_path)
    base = p.with_name(p.name[:-5] if p.name.endswith(".json") else p.name)
    named = lambda suffix: base.with_name(base.name + suffix)
    return {"requests": named(".requests.jsonl"), "cursor": named(".requests.cursor"), "lock": named(".requests.lock"),
            "waiting": named(".waiting")}


PRIVATE = (".requests.jsonl", ".requests.cursor", ".requests.lock", ".waiting")


def taken(files):
    try:
        return int(files["cursor"].read_text(encoding="utf-8").strip() or 0)
    except (OSError, ValueError):
        return 0


def requests(files):
    """The queued requests, oldest first. Records are written as ASCII JSON, one per line, so only a newline
    ends one; a line still being written, or one that doesn't parse, is skipped."""
    try:
        raw = files["requests"].read_text(encoding="utf-8")
    except OSError:
        return []
    out = []
    for line in raw.split("\n"):
        try:
            rec = json.loads(line) if line.strip() else None
        except ValueError:
            rec = None
        if isinstance(rec, dict):
            out.append(rec)
    return out


def agent_waiting(files):
    """Whether any agent is in `scan.py wait` for this snapshot now: a file in the waiting folder names a live
    process."""
    try:
        names = [f.name for f in files["waiting"].iterdir()]
    except OSError:
        return False
    for name in names:
        try:
            os.kill(int(name), 0)
            return True
        except (OSError, ValueError):
            continue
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
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/").replace("�", "\\ufffd")
    return template.replace("__PR_TITLE__", html.escape(title)).replace("__PR_DATA__", payload)


KINDS = ("change", "rescan", "update")
MAX_BODY, MAX_TEXT = 64 * 1024, 20000


def serve(argv):
    ap = argparse.ArgumentParser(prog="render.py serve")
    ap.add_argument("snapshot"); ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--root", help="the folder of the page's other files, such as previews/ and media/; the snapshot's folder by default")
    o = ap.parse_args(argv)
    snap = pathlib.Path(o.snapshot).resolve()
    root = pathlib.Path(o.root or snap.parent).resolve()
    files = inbox(snap)

    def hosts(port):
        return {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Files(http.server.SimpleHTTPRequestHandler):
        """The page's files, such as previews/ and media/, from root. A file must resolve inside root, symlinks
        included, and the inbox's files and dotfiles are never served."""
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=str(root), **kw)

        def log_message(self, *a):
            pass

        def host_ok(self):
            if self.headers.get("Host") not in hosts(self.server.server_port):
                # Another hostname that resolves here, as in DNS rebinding, is turned away.
                self.send_error(403, "unknown host")
                return False
            return True

        def translate_path(self, path):
            full = pathlib.Path(super().translate_path(path)).resolve()
            rel = full.relative_to(root) if full == root or root in full.parents else None
            if rel is None or any(part.startswith(".") for part in rel.parts) or full.name.endswith(PRIVATE) or full == snap:
                return str(root / ".5k-not-served")
            return str(full)

        def list_directory(self, path):
            self.send_error(404)
            return None

        def do_GET(self):
            if self.host_ok():
                super().do_GET()

        def do_HEAD(self):
            if self.host_ok():
                super().do_HEAD()

    previews = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Files)

    class Page(Files):
        """The page and its agent endpoints. The page's own files are served here too, sandboxed, so a file
        that opens as a document gets no access to this origin. Live previews, which run the PR's code, load
        from the other server, a different origin, so they can't reach the page or post a request."""
        def end_headers(self):
            if getattr(self, "sandbox", False):
                self.send_header("Content-Security-Policy", "sandbox")
            super().end_headers()

        def send_json(self, code, body):
            raw = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json"); self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)

        def do_GET(self):
            if not self.host_ok():
                return
            path = self.path.split("?", 1)[0]
            if path == "/agent/status":
                reqs = requests(files)
                return self.send_json(200, {"version": snap.stat().st_mtime_ns, "waiting": agent_waiting(files),
                                            "queued": max(0, len(reqs) - taken(files)), "snapshot": str(snap)})
            if path in ("/", "/index.html"):
                stat = snap.stat()
                data = json.loads(snap.read_text(encoding="utf-8"))
                bad = check(data)
                if bad:
                    return self.send_json(500, {"error": bad})
                # The snapshot's own time, not now, so a reload that changes nothing doesn't end a request.
                at = datetime.datetime.fromtimestamp(stat.st_mtime, datetime.timezone.utc).isoformat(timespec="seconds")
                data["local"] = {"version": stat.st_mtime_ns, "previews": f"http://127.0.0.1:{previews.server_port}"}
                raw = render_page(data, at).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
                return
            self.sandbox = True
            super().do_GET()

        def do_POST(self):
            if not self.host_ok():
                return
            # Only the page itself may post: the Origin must be this server, and a JSON body makes any other
            # site's request preflight, which this server never answers.
            if self.path != "/agent/request" or self.headers.get("Origin") != f"http://{self.headers.get('Host')}" \
                    or self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                return self.send_json(403, {"error": "not allowed"})
            try:
                length = int(self.headers.get("Content-Length") or "")
            except ValueError:
                return self.send_json(411, {"error": "Content-Length required"})
            if not 0 < length <= MAX_BODY:
                return self.send_json(413, {"error": f"the body must be 1 to {MAX_BODY} bytes"})
            try:
                body = json.loads(self.rfile.read(length))
            except ValueError:
                return self.send_json(400, {"error": "not JSON"})
            kind, text = (body.get("kind"), body.get("text")) if isinstance(body, dict) else (None, None)
            if kind not in KINDS or not isinstance(text, str) or not text.strip():
                return self.send_json(400, {"error": f"send an object whose kind is one of {', '.join(KINDS)}, with text"})
            if len(text) > MAX_TEXT:
                return self.send_json(413, {"error": f"text is over {MAX_TEXT} characters"})
            rid = body.get("id") if isinstance(body.get("id"), str) and body["id"].isalnum() and len(body["id"]) <= 32 else uuid.uuid4().hex[:12]
            req = {"id": rid, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "kind": kind, "text": text}
            # ASCII JSON: no character inside a record can be read as a line break.
            with files["requests"].open("a", encoding="utf-8") as f:
                f.write(json.dumps(req, ensure_ascii=True) + "\n")
            self.send_json(200, {"id": rid, "waiting": agent_waiting(files)})

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", o.port), Page)
    threading.Thread(target=previews.serve_forever, daemon=True).start()
    print(f"serving {snap.name} at http://127.0.0.1:{srv.server_port}/ (previews from port {previews.server_port}); "
          f"requests go to {files['requests']}; run scan.py wait --snapshot {o.snapshot} to take them", flush=True)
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
