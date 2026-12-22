#!/usr/bin/env python3
"""The mechanical half of a 5K PR review scan, so a rescan redoes only what changed and the agent's own time goes to
writing about it. Each subcommand prints JSON; the agent turns it into the snapshot's prose.

  changes   What changed between base and head, by kind, and with --since the last scanned head, which
            steps a rescan must redo.
  checkout  Make or move a scratch worktree to a commit, installing JavaScript dependencies only when the
            lockfile changed since the tree's last install.
  schema    Apply the migrations at base and head to fresh Postgres databases, read straight from git, dump
            both schemas and diff them by table, column, constraint, index and policy.
  stats     Files, lines, commits, and the lines in tests and generated files.
  components  The frontend components the PR adds or changes, each with the PR's components it draws (by JSX
            use, its file's own helpers included), those that draw it, and its level from the bottom up.
  deadcode  Run knip (and, for Go, deadcode and staticcheck) in two checked-out trees and diff the findings.
  duplicates  Definitions the PR adds that already live elsewhere: string literals repeated across files, class
            lists that nearly match one another (copies that drifted), and, given a checked-out tree, copied
            blocks found by jscpd. Each hit touches a line the PR adds; the agent checks it by hand.
  blast     Facts that bear on a PR's blast radius: lines of logic apart from tests and generated files, risky
            migration statements, paths in sensitive areas (auth, permissions, secrets, money, deploy), and
            how many files depend on each changed file, with the lowest rating each fact suggests per factor.
  blast-level  Turn the snapshot's blastRadius factor ratings into its level, with the steps that got there.
  rescan    Do a rescan's mechanical steps in one go: what changed since the snapshot's scan.head, then the
            stats, schema and component steps that need redoing, and update the snapshot's head, stats and
            scan.history.
            Prints what still needs writing, by section; when that list is empty, render and publish.
  verify    Check the snapshot's facts against the head, recomputed from scratch: head, stats, scan.history,
            each shown table's columns, which components are new or changed, and their properties, the shape
            of each section added on request and that it was built at the head, and that every screenshot, recording and preview build records the commit it was made at. Run it before
            every publish; it exits non-zero and lists each mismatch, and lists under `behind` what was made
            before the head.
  history   Record the PR's commits, each with how many commits behind the head it is, in scan.history, so
            the page can say how old each screenshot, recording and preview build is.
  started   Mark the snapshot as being rescanned, or with --change as making a page change a reader asked for,
            so a page rendered from it tells viewers an agent has started.
  progress  Add a step to that mark's log, which the page's Rescan dropdown, or its chat, shows.
  wait      Take the next request a page served by `render.py serve` posted: block until one arrives, print it,
            and mark it taken; exit 3 after --timeout seconds with none, to be run again.
  done      End a rescan on a locally served page, where no publish clears its mark.
  handled   Record how a page change ended, by its request id: the section it added or changed, or why nothing
            changed. The page reads it to tell the reader; it also ends the change's running mark.
  snapshot  Take the snapshot back out of a page render.py wrote, such as the published one, to rescan from.
  publish   Say which files under a folder a republish must send: the ones new or changed since the snapshot's
            last publish, and the ones gone, recorded by hash in the snapshot's scan.published. It first
            rewrites each U+FFFD in .js, .mjs, .cjs, .json and .css files as an escape, which the Artifact
            tool needs; --dry-run writes nothing.

Postgres is reached with the command in PR_REVIEW_PSQL (default `psql`) and PR_REVIEW_PG_DUMP (default `pg_dump`),
for example `runuser -u postgres -- psql`.
"""
import argparse, fnmatch, hashlib, json, math, os, re, shlex, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def git(repo, *args, check=True):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, check=check).stdout


def git_bytes(repo, *args, check=True):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, check=check).stdout


def changed(repo, a, b):
    return [l for l in git(repo, "diff", "--name-only", f"{a}..{b}").splitlines() if l]


KINDS = [
    ("migration", lambda f, o: fnmatch.fnmatch(f, o.migrations)),
    ("catalog", lambda f, o: ".catalog." in f or (o.catalog and f.startswith(o.catalog.rstrip("/") + "/"))),
    ("generated", lambda f, o: re.search(o.generated, f) is not None),
    ("test", lambda f, o: re.search(r"(_test\.go|\.test\.[jt]sx?|\.spec\.[jt]sx?)$", f) is not None),
    ("go", lambda f, o: f.endswith(".go")),
    ("component", lambda f, o: f.endswith(".tsx")),
    ("ts", lambda f, o: re.search(r"\.[cm]?[jt]sx?$", f) is not None),
    ("css", lambda f, o: f.endswith(".css")),
    ("lockfile", lambda f, o: Path(f).name in LOCKFILES),
    ("docs", lambda f, o: f.endswith(".md")),
]
LOCKFILES = {"bun.lock", "bun.lockb", "package-lock.json", "pnpm-lock.yaml", "yarn.lock"}


def classify(files, o):
    out = {}
    for f in files:
        kind = next((k for k, test in KINDS if test(f, o)), "other")
        out.setdefault(kind, []).append(f)
    return out


def cmd_changes(o):
    print(json.dumps(changes(o), indent=1))


def changes(o):
    files = changed(o.repo, o.base, o.head)
    res = {"base": o.base, "head": git(o.repo, "rev-parse", "--short", o.head).strip(), "byKind": {k: len(v) for k, v in classify(files, o).items()}}
    if o.since:
        delta = changed(o.repo, o.since, o.head)
        kinds = classify(delta, o)
        res["since"] = o.since
        res["sinceCommits"] = git(o.repo, "log", "--format=%h %s", f"{o.since}..{o.head}").splitlines()
        res["sinceByKind"] = kinds
        has = lambda *k: any(kinds.get(x) for x in k)
        res["redo"] = {
            "schema": has("migration"),
            "backend": has("go"),
            "goDeadcode": has("go"),
            "frontend": has("component", "ts"),
            "props": sorted(f for f in kinds.get("component", []) if ".catalog." not in f),
            "catalog": has("catalog", "component", "lockfile"),
            "knip": has("component", "ts", "lockfile"),
            "duplicates": has("component", "ts", "go", "css"),
            "install": has("lockfile"),
            "evidence": has("test"),
            "stats": bool(delta),
        }
        # Nothing moved: re-render and republish the page alone, so the Rescan button sees a newer version.
        res["redo"]["nothing"] = not delta
    return res


def lock_digest(tree):
    for name in sorted(LOCKFILES):
        p = Path(tree) / name
        if p.exists():
            return name, hashlib.sha256(p.read_bytes()).hexdigest()
    return None, None


def cmd_checkout(o):
    tree = Path(o.dir)
    if not tree.exists():
        git(o.repo, "worktree", "add", "--detach", str(tree), o.ref)
    else:
        subprocess.run(["git", "-C", str(tree), "checkout", "-q", "--detach", o.ref], check=True)
    name, digest = lock_digest(tree)
    stamp = tree / ".5k-pr-review-installed"
    installed = False
    if name and (not stamp.exists() or stamp.read_text(encoding='utf-8') != digest) and not o.no_install:
        tool = {"bun.lock": ["bun", "install", "--frozen-lockfile"], "bun.lockb": ["bun", "install", "--frozen-lockfile"],
                "package-lock.json": ["npm", "ci"], "pnpm-lock.yaml": ["pnpm", "install", "--frozen-lockfile"],
                "yarn.lock": ["yarn", "install", "--frozen-lockfile"]}[name]
        subprocess.run(tool, cwd=tree, check=True, capture_output=True)
        stamp.write_text(digest, encoding='utf-8')
        installed = True
    print(json.dumps({"tree": str(tree), "ref": git(str(tree), "rev-parse", "--short", "HEAD").strip(), "installed": installed}))


# ---- schema ---------------------------------------------------------------------------------------------

def migration_sql(text, fmt):
    if fmt == "goose":
        up = text.split("-- +goose Down")[0]
        return "\n".join(l for l in up.splitlines() if not l.startswith("-- +goose"))
    return text


def run_psql(args, sql=None):
    cmd = shlex.split(os.environ.get("PR_REVIEW_PSQL", "psql")) + ["-q", "-v", "ON_ERROR_STOP=1", *args]
    r = subprocess.run(cmd, input=sql, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"psql failed: {r.stderr.strip()[:2000]}")
    return r.stdout


def read_blobs(repo, ref, files):
    """Every file's text at ref, read through one git process instead of one per file."""
    if not files:
        return {}
    req = "".join(f"{ref}:{f}\n" for f in files).encode()
    out = subprocess.run(["git", "-C", repo, "cat-file", "--batch"], input=req, capture_output=True, check=True).stdout
    blobs, i = {}, 0
    for f in files:
        nl = out.index(b"\n", i)
        size = int(out[i:nl].split()[2])
        # A vendored file in another encoding shouldn't stop the scan; its odd characters match nothing.
        blobs[f] = out[nl + 1:nl + 1 + size].decode(errors="replace")
        i = nl + 2 + size
    return blobs


def build_db(o, ref, name):
    files = sorted(f for f in git(o.repo, "ls-tree", "-r", "--name-only", ref).splitlines() if fnmatch.fnmatch(f, o.migrations))
    blobs = read_blobs(o.repo, ref, files)
    sqls = [migration_sql(blobs[f], o.format) for f in files]
    # A database built from the same migrations is the same database: keep it and its dump, so a rescan after
    # the head moved rebuilds the head alone, and one whose migrations didn't change rebuilds neither.
    digest = hashlib.sha256(json.dumps([Path(o.setup).read_text(encoding='utf-8') if o.setup else "", files, sqls]).encode()).hexdigest()
    cache = Path(o.out) / f".{name}.digest"; dump_file = Path(o.out) / f".{name}.sql"
    exists = run_psql(["-d", "postgres", "-At", "-c", f"SELECT 1 FROM pg_database WHERE datname = '{name}'"]).strip() == "1"
    if not o.rebuild and exists and cache.exists() and cache.read_text(encoding='utf-8') == digest and dump_file.exists():
        return files, dump_file.read_text(encoding='utf-8'), True
    run_psql(["-d", "postgres", "-c", f'DROP DATABASE IF EXISTS "{name}"'])
    run_psql(["-d", "postgres", "-c", f'CREATE DATABASE "{name}"'])
    if o.setup:
        run_psql(["-d", name], Path(o.setup).read_text(encoding='utf-8'))
    # One psql for every migration; when one fails, find which on a fresh database, one file at a time.
    try:
        run_psql(["-d", name], "\n;\n".join(sqls))
    except SystemExit:
        run_psql(["-d", "postgres", "-c", f'DROP DATABASE IF EXISTS "{name}"'])
        run_psql(["-d", "postgres", "-c", f'CREATE DATABASE "{name}"'])
        if o.setup:
            run_psql(["-d", name], Path(o.setup).read_text(encoding='utf-8'))
        for f, sql in zip(files, sqls):
            try:
                run_psql(["-d", name], sql)
            except SystemExit as e:
                raise SystemExit(f"{ref}:{f}: {e}")
    dump = subprocess.run(shlex.split(os.environ.get("PR_REVIEW_PG_DUMP", "pg_dump")) + ["-s", "-O", "-x", "-d", name], capture_output=True, text=True, check=True).stdout
    dump_file.write_text(dump, encoding='utf-8'); cache.write_text(digest, encoding='utf-8')
    return files, dump, False


def parse_functions(dump):
    """Each function's signature and body, from pg_dump -s output."""
    out = {}
    for m in re.finditer(r"CREATE FUNCTION ([\w.\"]+)\((.*?)\) RETURNS (.*?)\n(.*?)\$(\w*)\$(.*?)\$\5\$", dump, re.S):
        out[f"{m.group(1).replace('public.', '')}({m.group(2)})"] = re.sub(r"\s+", " ", f"returns {m.group(3)} {m.group(4)} {m.group(6)}").strip()
    return out


def parse_dump(dump):
    """Tables with their columns, constraints, indexes and policies, from pg_dump -s output."""
    tables = {}
    body = "\n".join(l for l in dump.splitlines() if not l.startswith("--"))
    for st in re.split(r";\s*\n", body):
        st = st.strip()
        m = re.match(r"CREATE TABLE (?:ONLY )?([\w.\"]+) \((.*)\)\s*$", st, re.S)
        if m:
            t = tables.setdefault(m.group(1).replace("public.", "").strip('"'), {"columns": {}, "constraints": {}, "indexes": {}, "policies": {}, "rls": False})
            for line in re.split(r",\n", m.group(2)):
                line = line.strip()
                if not line:
                    continue
                if line.startswith("CONSTRAINT "):
                    n, d = line[11:].split(" ", 1); t["constraints"][n.strip('"')] = d
                    continue
                cm = re.match(r'("?[\w]+"?) (.+)$', line, re.S)
                if cm:
                    t["columns"][cm.group(1).strip('"')] = re.sub(r"\s+", " ", cm.group(2))
            continue
        m = re.match(r"ALTER TABLE (?:ONLY )?([\w.\"]+)\s+ADD CONSTRAINT (\S+) (.*)$", st, re.S)
        if m:
            tables.setdefault(m.group(1).replace("public.", "").strip('"'), {"columns": {}, "constraints": {}, "indexes": {}, "policies": {}, "rls": False})["constraints"][m.group(2).strip('"')] = re.sub(r"\s+", " ", m.group(3))
            continue
        m = re.match(r"CREATE (?:UNIQUE )?INDEX (\S+) ON (?:ONLY )?([\w.\"]+) (.*)$", st, re.S)
        if m:
            tables.setdefault(m.group(2).replace("public.", "").strip('"'), {"columns": {}, "constraints": {}, "indexes": {}, "policies": {}, "rls": False})["indexes"][m.group(1)] = re.sub(r"\s+", " ", st)
            continue
        m = re.match(r'CREATE POLICY (\S+) ON ([\w.\"]+)(.*)$', st, re.S)
        if m:
            tables.setdefault(m.group(2).replace("public.", "").strip('"'), {"columns": {}, "constraints": {}, "indexes": {}, "policies": {}, "rls": False})["policies"][m.group(1).strip('"')] = re.sub(r"\s+", " ", m.group(3)).strip()
            continue
        m = re.match(r"ALTER TABLE ([\w.\"]+) ENABLE ROW LEVEL SECURITY", st)
        if m:
            tables.setdefault(m.group(1).replace("public.", "").strip('"'), {"columns": {}, "constraints": {}, "indexes": {}, "policies": {}, "rls": False})["rls"] = True
    return tables


def diff_dicts(a, b):
    out = {}
    for k in sorted(set(a) | set(b)):
        if k not in a: out[k] = {"status": "new", "def": b[k]}
        elif k not in b: out[k] = {"status": "removed", "def": a[k]}
        elif a[k] != b[k]: out[k] = {"status": "changed", "def": b[k], "was": a[k]}
        else: out[k] = {"status": "same", "def": b[k]}
    return out


def schema(o):
    tag = re.sub(r"\W", "", o.prefix)
    out = Path(o.out); out.mkdir(parents=True, exist_ok=True)
    # Base and head build on separate databases, so build them at once.
    with ThreadPoolExecutor(2) as ex:
        fb, fh = ex.submit(build_db, o, o.base, f"{tag}_base"), ex.submit(build_db, o, o.head, f"{tag}_head")
        (bf, bd, base_kept), (hf, hd, head_kept) = fb.result(), fh.result()
    (out / "schema-base.sql").write_text(bd, encoding='utf-8'); (out / "schema-head.sql").write_text(hd, encoding='utf-8')
    a, b = parse_dump(bd), parse_dump(hd)
    tables = {}
    for name in sorted(set(a) | set(b)):
        ta, tb = a.get(name), b.get(name)
        if ta is None: status = "new"
        elif tb is None: status = "removed"
        else: status = "changed" if json.dumps(ta, sort_keys=True) != json.dumps(tb, sort_keys=True) else "same"
        if status == "same" and not o.all:
            continue
        empty = {"columns": {}, "constraints": {}, "indexes": {}, "policies": {}, "rls": False}
        ta, tb = ta or empty, tb or empty
        tables[name] = {"status": status, "rls": tb["rls"], **{k: diff_dicts(ta[k], tb[k]) for k in ("columns", "constraints", "indexes", "policies")}}
    res = {"base": o.base, "head": o.head, "databases": {"base": f"{tag}_base", "head": f"{tag}_head"}, "kept": {"base": base_kept, "head": head_kept},
           "migrations": {"new": [f for f in hf if f not in bf], "removed": [f for f in bf if f not in hf],
                          "changed": [f for f in hf if f in bf and subprocess.run(["git", "-C", o.repo, "diff", "--quiet", o.base, o.head, "--", f]).returncode]},
           "tables": tables,
           "functions": {k: v for k, v in diff_dicts(parse_functions(bd), parse_functions(hd)).items() if v["status"] != "same"}}
    (out / "schema-diff.json").write_text(json.dumps(res, indent=1), encoding='utf-8')
    return res


def cmd_schema(o):
    res = schema(o)
    print(json.dumps({k: (v if k not in ("tables", "functions") else {t: d["status"] for t, d in v.items()}) for k, v in res.items()}, indent=1))


# ---- stats and dead code --------------------------------------------------------------------------------

def cmd_stats(o):
    print(json.dumps(stats(o)))


def stats(o):
    files = adds = dels = tests = gen = 0
    for line in git(o.repo, "diff", "--numstat", f"{o.base}..{o.head}").splitlines():
        a, d, f = line.split("\t", 2)
        files += 1
        if a == "-": continue
        adds += int(a); dels += int(d)
        if re.search(r"(_test\.go|\.test\.[jt]sx?|\.spec\.[jt]sx?)$", f): tests += int(a)
        if re.search(o.generated, f): gen += int(a)
    commits = int(git(o.repo, "rev-list", "--count", f"{o.base}..{o.head}"))
    return {"files": files, "additions": adds, "deletions": dels, "commits": commits, "tests": tests, "generated": gen}


def knip_findings(tree, config):
    if config:
        Path(tree, "knip.json").write_text(Path(config).read_text(encoding='utf-8'), encoding='utf-8')
    r = subprocess.run(["bunx", "knip@5", "--reporter", "json"], cwd=tree, capture_output=True, text=True)
    if config:
        Path(tree, "knip.json").unlink()
    data = json.loads(r.stdout or "{}")
    out = {"files": sorted(data.get("files", []))}
    for issue in data.get("issues", []):
        for k in ("exports", "types", "dependencies", "devDependencies", "unlisted", "enumMembers", "duplicates"):
            v = issue.get(k) or []
            if isinstance(v, dict): v = [x for xs in v.values() for x in xs]
            for x in v:
                name = x["name"] if isinstance(x, dict) else str(x)
                out.setdefault(k, []).append({"file": issue["file"], "name": name, "line": x.get("line") if isinstance(x, dict) else None})
    return out


def go_findings(tree, go_dir, tags, goos):
    env = {**os.environ, **({"GOOS": goos} if goos else {})}
    gp = subprocess.run(["go", "env", "GOPATH"], capture_output=True, text=True).stdout.strip()
    tag = ["-tags", tags] if tags else []
    run = lambda *a: subprocess.run(list(a), cwd=Path(tree, go_dir), capture_output=True, text=True, env=env).stdout.splitlines()
    with ThreadPoolExecutor(3) as ex:
        dc = ex.submit(run, f"{gp}/bin/deadcode", *tag, "./...")
        dct = ex.submit(run, f"{gp}/bin/deadcode", *tag, "-test", "./...")
        sc = ex.submit(run, f"{gp}/bin/staticcheck", *tag, "-checks", "U1000", "./...")
        return {"deadcode": sorted(dc.result()), "deadcodeTest": sorted(dct.result()),
                "staticcheck": sorted(re.sub(r":\d+:\d+:", ":", l) for l in sc.result())}


def cached(cache, tree, key, fn):
    """fn's findings for tree, kept in cache by the commit the tree is at and key, so a rescan whose base
    didn't move skips the base's run."""
    if not cache:
        return fn()
    sha = git(str(tree), "rev-parse", "HEAD").strip()
    dirty = git(str(tree), "status", "--porcelain", "--untracked-files=no")
    f = Path(cache) / f"{hashlib.sha256((sha + key).encode()).hexdigest()[:20]}.json"
    if f.exists() and not dirty:
        return json.loads(f.read_text(encoding='utf-8'))
    res = fn()
    if not dirty:
        Path(cache).mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(res), encoding='utf-8')
    return res


def cmd_deadcode(o):
    res = {}
    cfg = Path(o.knip_config).read_text(encoding='utf-8') if o.knip_config else ""
    jobs = {}
    # Base and head, and knip and the Go tools, run at once; each tree's findings come from the cache when
    # that tree's commit was run before with the same options.
    with ThreadPoolExecutor(4) as ex:
        if not o.skip_knip:
            for side, tree in (("base", o.base_dir), ("head", o.head_dir)):
                jobs[("knip", side)] = ex.submit(cached, o.cache, tree, "knip" + cfg, lambda t=tree: knip_findings(t, o.knip_config))
        if o.go_dir and not o.skip_go:
            for side, tree in (("base", o.base_dir), ("head", o.head_dir)):
                jobs[("go", side)] = ex.submit(cached, o.cache, tree, f"go|{o.go_dir}|{o.go_tags}|{o.goos}", lambda t=tree: go_findings(t, o.go_dir, o.go_tags, o.goos))
        got = {k: v.result() for k, v in jobs.items()}
    if not o.skip_knip:
        kb, kh = got[("knip", "base")], got[("knip", "head")]
        key = lambda x: x if isinstance(x, str) else (x["file"], x["name"])
        res["knip"] = {}
        for k in sorted(set(kb) | set(kh)):
            b = {key(x): x for x in kb.get(k, [])}; h = {key(x): x for x in kh.get(k, [])}
            res["knip"][k] = {"base": len(b), "head": len(h), "new": [h[x] for x in h if x not in b], "gone": [b[x] for x in b if x not in h]}
    if o.go_dir and not o.skip_go:
        gb, gh = got[("go", "base")], got[("go", "head")]
        strip = lambda l: re.sub(r":\d+:\d+", "", l)
        res["go"] = {k: {"base": len(gb[k]), "head": len(gh[k]), "new": [l for l in gh[k] if strip(l) not in {strip(x) for x in gb[k]}],
                         "gone": [l for l in gb[k] if strip(l) not in {strip(x) for x in gh[k]}], "headAll": gh[k]} for k in gb}
    print(json.dumps(res, indent=1))


# ---- rescan ---------------------------------------------------------------------------------------------

def items(snap, section):
    """Every item of one of the snapshot's sections, keyed by its name: a table by `name`, anything else by
    `id`. The one place that knows how sections hold their items (a flat `items` or `tables` list, or
    `groups` of items), so rescan and verify read them the same way."""
    sec = snap.get(section)
    if not isinstance(sec, dict):
        return {}
    out = list(sec.get("items") or []) + list(sec.get("tables") or [])
    for g in sec.get("groups") or []:
        out += g.get("items") or []
    return {i.get("name") or i.get("id") if section == "database" else i.get("id"): i for i in out}


SOURCE_RE = re.compile(r"\.[cm]?[jt]sx?$")
# A quoted literal on one line: "...", '...' or a `...` with no ${}. Escaped quotes stay inside.
LITERAL_RE = re.compile(r'"((?:[^"\\\n]|\\.){12,})"|\'((?:[^\'\\\n]|\\.){12,})\'|`([^`$\\\n]{12,})`')
CLASS_TOKEN_RE = re.compile(r"^!?-?[a-z@\[][\w:/.\[\]%#()&>~*=,'-]*$")


def added_lines(repo, base, head, files):
    """The line numbers at head that the PR adds or changes, by file."""
    out, cur = {}, None
    for line in git(repo, "diff", "-U0", "--no-color", f"{base}..{head}", "--", *files).splitlines():
        if line.startswith("+++ "):
            cur = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("@@") and cur:
            m = re.search(r"\+(\d+)(?:,(\d+))?", line)
            start, n = int(m.group(1)), int(m.group(2) or 1)
            out.setdefault(cur, set()).update(range(start, start + n))
    return out


def literals_in(text):
    """Each literal worth comparing, with its line: long text, never an import path or a URL."""
    for no, line in enumerate(text.splitlines(), 1):
        if re.match(r"\s*(import|export .* from|\} from|from )", line) or "require(" in line:
            continue
        for m in LITERAL_RE.finditer(line):
            v = " ".join(next(g for g in m.groups() if g is not None).split())
            if len(v) < 12 or re.match(r"^(\.{0,2}/|@/|https?:|[\w.-]+/[\w./-]+$)", v):
                continue
            yield no, v


def class_tokens(v, least=4):
    """The literal's tokens when it reads as a list of utility classes (`least` or more, each class-shaped and
    most with a dash or a variant), else None."""
    toks = v.split()
    if len(toks) < least or not all(CLASS_TOKEN_RE.match(t) for t in toks):
        return None
    if sum(("-" in t or ":" in t) for t in toks) * 2 < len(toks):
        return None
    return frozenset(toks)


# Files the copied-block scan reads; literals come from SOURCE_RE files only.
BLOCK_RE = re.compile(r"\.([cm]?[jt]sx?|go|css)$")


def out_of_scope(f, o):
    """Files no duplicate is reported in: generated, tests, catalog entries, type declarations and dependencies.
    One rule for both scans, so a copied block and a repeated literal are judged by the same files."""
    return bool(re.search(o.generated, f) or ".catalog." in f or re.search(r"(_test\.go|\.test\.[jt]sx?|\.spec\.[jt]sx?|\.d\.ts)$", f)
                or "/node_modules/" in f or f.startswith("node_modules/"))


def first_added(places, limit, keep=()):
    """Places with the ones the PR adds first, then one of each `keep` group, cut to `limit`."""
    order = sorted(range(len(places)), key=lambda i: not places[i]["added"])
    picked, groups = [], set()
    for i in order:
        if places[i]["added"]:
            picked.append(i)
            groups.add(places[i].get("value"))
    for i in order:
        if keep and i not in picked and places[i].get("value") not in groups:
            picked.append(i)
            groups.add(places[i].get("value"))
    picked += [i for i in order if i not in picked]
    return [places[i] for i in picked[:limit]]


def duplicates(o):
    if not o.base:
        sys.exit("scan.py duplicates: --base is required, so it knows which lines the PR adds")
    o.head = o.head or "HEAD"
    within = [w.strip().removeprefix("./").rstrip("/") for w in (o.within or [])]
    tree_files = [f for f in git(o.repo, "ls-tree", "-r", "--name-only", o.head).splitlines() if not out_of_scope(f, o)]
    if within:
        empty = [w for w in within if not any(f.startswith(w + "/") for f in tree_files)]
        if empty:
            sys.exit(f"scan.py duplicates: no files under {', '.join(empty)} at {o.head}; give --within folders relative to the repository")
        tree_files = [f for f in tree_files if any(f.startswith(w + "/") for w in within)]
    files = [f for f in tree_files if SOURCE_RE.search(f)]
    in_tree = set(tree_files)
    touched = [f for f in changed(o.repo, o.base, o.head) if f in in_tree and BLOCK_RE.search(f)]
    added = added_lines(o.repo, o.base, o.head, touched) if touched else {}
    blobs = read_blobs(o.repo, o.head, files)
    seen = {}  # literal -> [(file, line)]
    for f, text in blobs.items():
        for no, v in literals_in(text):
            seen.setdefault(v, []).append((f, no))
    place = lambda f, no: {"file": f, "line": no, "added": no in added.get(f, ())}

    # The same literal in two or more files, where the PR adds at least one of them.
    exact = []
    for v, at in seen.items():
        if len({f for f, _ in at}) < 2 or not any(no in added.get(f, ()) for f, no in at):
            continue
        toks = class_tokens(v, 1)
        # A short class list such as `flex items-center gap-2` is an idiom, not a definition worth sharing.
        if (toks is not None and len(toks) < o.min_classes) or (toks is None and (len(v) < 24 or " " not in v)):
            continue
        places = [place(f, no) for f, no in at]
        exact.append({"value": v, "classes": toks is not None, "files": len({f for f, _ in at}),
                      "placesTotal": len(places), "places": first_added(places, o.max_places)})
    exact.sort(key=lambda d: (-d["classes"], -d["files"], -len(d["value"])))

    # Class lists the PR adds that nearly match lists in other files: copies of one style that drifted.
    classes = [(v, t) for v in seen if (t := class_tokens(v, o.min_classes))]
    # How rare each class is across the files, so lists that share only common layout classes don't match.
    df = {}
    for v, t in classes:
        for c in t:
            df[c] = df.get(c, 0) + len(seen[v])
    total = sum(len(seen[v]) for v, _ in classes) or 1
    weight = lambda t: sum(math.log(total / df[c]) for c in t)
    similar, used = [], set()
    for v, toks in classes:
        if v in used or not any(no in added.get(f, ()) for f, no in seen[v]):
            continue
        # A group is the lists close enough to a seed. Copies that drifted in different directions can be too
        # far from one another, so the seed is whichever nearby list has the most neighbors, usually the
        # original they all came from, and each copy is told against it.
        near = lambda t: [(w, u) for w, u in classes if u is not t and w not in used and weight(t & u) >= o.similarity * weight(t | u)]
        group = near(toks)
        if not group:
            continue
        seed, toks = max([(v, toks)] + group, key=lambda m: len(near(m[1])) if m[0] != v else len(group))
        if seed != v:
            group = near(toks)
            if all(w != v for w, _ in group):
                seed, toks, group = v, dict(classes)[v], near(dict(classes)[v])
        members = [(seed, toks)] + group
        if len({f for w, _ in members for f, _ in seen[w]}) < 2:
            continue
        used.update(w for w, _ in members)
        rows = []
        for w, u in members:
            for f, no in seen[w]:
                rows.append({**place(f, no), "value": w, "extra": sorted(u - toks), "missing": sorted(toks - u)})
        similar.append({"seed": seed, "shared": sorted(frozenset.intersection(*(u for _, u in members))), "variants": len(members),
                        "files": len({r["file"] for r in rows}), "placesTotal": len(rows),
                        "places": first_added(rows, o.max_places, keep=True)})
    similar.sort(key=lambda d: (-d["files"], -d["variants"]))

    res = {"head": git(o.repo, "rev-parse", "--short", o.head).strip(), "filesScanned": len(files), "filesTouched": len(touched),
           "exactTotal": len(exact), "exact": exact[:o.max_hits], "similarTotal": len(similar), "similar": similar[:o.max_hits],
           "limits": ("Literals come from JavaScript and TypeScript files only, one line at a time: a style split across a template or "
                      "built from variables isn't seen. Go and CSS are covered only by the copied-block scan, given --tree. A list "
                      "whose total is larger than what it shows was cut: rerun with a larger --max-hits or --max-places. "
                      "Matches are candidates: check each by hand.")}
    if o.tree:
        res["blocks"] = jscpd_blocks(o, added)
    return res


def jscpd_blocks(o, added):
    """Copied blocks at least one of whose copies the PR adds, from jscpd run over the checked-out tree."""
    tree = os.path.abspath(o.tree)
    want = git(o.repo, "rev-parse", o.head).strip()
    have = subprocess.run(["git", "-C", tree, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    if have != want:
        return {"error": f"--tree is at {have[:8] or 'no commit'}, not the head {want[:8]}: move it with scan.py checkout --ref {want[:8]}"}
    targets = [w.strip().removeprefix("./").rstrip("/") for w in o.within] if o.within else ["."]
    # The report goes in a folder of its own outside the checkout, so nothing the PR holds is read or removed.
    out = tempfile.mkdtemp(prefix="pr-review-jscpd-")
    try:
        try:
            r = subprocess.run(["bunx", "jscpd@4", "--silent", "--reporters", "json", "--output", out, "--min-tokens", str(o.min_tokens),
                                "--ignore", "**/node_modules/**,**/*.generated.*,**/*.gen.*,**/*.test.*,**/*.spec.*,**/*_test.go,**/*.catalog.*",
                                "--format", "typescript,tsx,javascript,jsx,go,css", *targets], cwd=tree, capture_output=True, text=True)
        except FileNotFoundError:
            return {"error": "bunx isn't installed, so copied blocks weren't scanned"}
        report = Path(out, "jscpd-report.json")
        if r.returncode != 0 or not report.exists():
            return {"error": f"jscpd exited {r.returncode}: " + ((r.stderr or r.stdout).strip()[-400:] or "no output")}
        data = json.loads(report.read_text(encoding='utf-8'))
    finally:
        shutil.rmtree(out, ignore_errors=True)
    hits = []
    for d in data.get("duplicates", []):
        side = lambda x: {"file": os.path.relpath(os.path.join(tree, x["name"]), tree), "start": x["start"], "end": x["end"]}
        sa, sb = side(d["firstFile"]), side(d["secondFile"])
        if out_of_scope(sa["file"], o) or out_of_scope(sb["file"], o):
            continue
        for s_ in (sa, sb):
            s_["added"] = any(n in added.get(s_["file"], ()) for n in range(s_["start"], s_["end"] + 1))
        if sa["added"] or sb["added"]:
            hits.append({"lines": d["lines"], "tokens": d.get("tokens"), "a": sa, "b": sb})
    hits.sort(key=lambda h: -h["lines"])
    return {"total": len(hits), "hits": hits[:o.max_hits]}


def cmd_duplicates(o):
    print(json.dumps(duplicates(o), indent=1))



# ---- freshness of screenshots, recordings and previews -------------------------------------------------

def history(o):
    """The PR's commits, newest first, as 12-character shas, each with how many commits behind the head it is:
    the commits reachable from the head that aren't reachable from it (`git rev-list --count C..HEAD`), so a
    commit a merge brought in counts right too. The canvas reads it to say how old each screenshot, recording
    and preview build is."""
    out = []
    for c in git(o.repo, "rev-list", f"{o.base}..{o.head}").split():
        out.append([c[:12], int(git(o.repo, "rev-list", "--count", f"{c}..{o.head}"))])
    return out


def captured(snap):
    """Every screenshot, recording and preview build the snapshot shows, with the commit it was made at:
    (where, commit or None). A component's card screenshots carry theirs on `preview.commit`, the catalog
    build its live frames load on `scan.previews`, and each image, video and preview build under media on its own
    `commit`."""
    out = []
    for n, i in items(snap, "frontend").items():
        pv = i.get("preview") or {}
        if pv.get("thumb"):
            out.append((f"frontend.{n}.preview.commit", pv.get("commit")))
    if any((i.get("preview") or {}).get("states") for i in items(snap, "frontend").values()):
        out.append(("scan.previews", (snap.get("scan") or {}).get("previews")))
    for k, i in enumerate((snap.get("media") or {}).get("items") or []):
        if i.get("kind") in ("image", "video", "preview"):
            out.append((f"media.items[{k}] ({i.get('title')})", i.get("commit")))
    return out


def behind(hist, commit):
    """How many commits behind the head `commit` is: 0 at the head, None when it isn't one of the PR's
    commits (a rebase dropped it, it is the base, or it was never recorded, as "unknown")."""
    c = str(commit or "").lower()
    if not re.fullmatch(r"[0-9a-f]{7,40}", c):
        return None
    return next((n for h, n in hist if h.startswith(c) or c.startswith(h)), None)


def cmd_history(o):
    """Record the PR's commits on the snapshot (`scan.history`), so the page can say how far behind the head
    each screenshot, recording and preview build is. A scan runs it once; scan.py rescan does it itself."""
    snap = json.loads(Path(o.snapshot).read_text(encoding='utf-8'))
    scan = snap.setdefault("scan", {})
    o.head = o.head or "HEAD"
    o.base = o.base or scan.get("base") or snap["pr"]["base"]
    scan["history"] = history(o)
    write_snapshot(Path(o.snapshot), snap)
    stale = [(w, c, behind(scan["history"], c)) for w, c in captured(snap) if c != "unknown"]
    print(json.dumps({"history": len(scan["history"]), "head": scan["history"][:1],
                      "behind": [{"where": w, "commit": c, "behind": b if b is not None else "not in the PR"}
                                 for w, c, b in stale if b != 0]}, indent=1))


def cmd_rescan(o):
    """A rescan's mechanical half in one command. It moves the snapshot to the new head, refreshes what needs
    no judgment (head, stats), runs the schema and component steps when the commits call for them, and lists
    for each section what changed under it, so the agent writes only that. Prose stays the agent's: nothing
    here rewrites a description."""
    snap_path = Path(o.snapshot)
    snap = json.loads(snap_path.read_text(encoding='utf-8'))
    scan = snap.setdefault("scan", {})
    if not scan.get("head"):
        raise SystemExit("the snapshot has no scan.head; scan the PR in full")
    o.head = o.head or "HEAD"
    o.base = o.base or scan.get("base") or snap["pr"]["base"]
    o.since = scan["head"]
    ch = changes(o)
    redo = ch["redo"]
    todo = {}
    head_full = git(o.repo, "rev-parse", o.head).strip()
    scan["history"] = history(o)
    if redo["nothing"]:
        # Nothing to rewrite, but the head can still have moved, as when a commit message is amended: keep the
        # snapshot's head with its history.
        messages_moved = head_full != git(o.repo, "rev-parse", o.since).strip()
        snap["pr"]["headSha"] = ch["head"]
        scan["head"] = head_full
        # No file changed, so a section added on request holds at the new head as it is.
        for c in snap.get("custom") or []:
            if isinstance(c, dict):
                c["head"] = head_full
        am = (snap.get("architecture") or {}).get("map")
        if isinstance(am, dict):
            am["head"] = head_full
        if messages_moved and snap.get("skeptic"):
            # The skeptic's brief holds the commit messages, so a new message can settle an insight, such as one
            # saying the description never states the problem.
            todo["skeptic"] = {"recheck": "the commit messages changed but no file did: reread the brief, revise or drop the insights it settles, and set skeptic.head; rerun skeptic.py only if the stated goal changed",
                               "builtAt": snap["skeptic"].get("head"), "commits": ch["sinceCommits"]}
        write_snapshot(snap_path, snap)
        print(json.dumps({"head": ch["head"], "moved": False, "todo": todo, "next": "do what todo lists, then render and republish the page alone" if todo else "render and republish the page alone"}, indent=1))
        return
    snap["pr"]["headSha"] = ch["head"]
    snap["pr"]["stats"] = {**snap["pr"].get("stats", {}), **stats(o)}
    out = Path(o.out); out.mkdir(parents=True, exist_ok=True)
    if redo["schema"] and o.migrations_format:
        o.format = o.migrations_format
        res = schema(o)
        shown = items(snap, "database")
        tables = []
        for name, t in res["tables"].items():
            mine = shown.get(name)
            if mine is None:
                tables.append({"table": name, "status": t["status"], "why": "not on the canvas"})
                continue
            have = {c["name"]: c for c in mine.get("columns", [])}
            cols = {c: d for c, d in t["columns"].items()}
            added = [c for c in cols if c not in have and cols[c]["status"] != "removed"]
            gone = [c for c in have if c not in cols and have[c].get("status") != "removed"]
            if added or gone or mine.get("status") != t["status"]:
                tables.append({"table": name, "status": t["status"], "canvasStatus": mine.get("status"), "columnsNotOnCanvas": added, "canvasColumnsGone": gone})
        gone_tables = [n for n, t in shown.items() if n not in res["tables"] and t.get("status") not in ("same", "context")]
        if tables or gone_tables:
            todo["database"] = {"tables": tables, "canvasTablesGone": gone_tables, "diff": str(out / "schema-diff.json")}
        todo.setdefault("database", {})["migrationsChanged"] = ch["sinceByKind"].get("migration", [])
    elif redo["schema"]:
        todo["database"] = {"migrationsChanged": ch["sinceByKind"].get("migration", []), "note": "pass --migrations-format to diff the schema here"}
    if redo["frontend"] and o.frontend:
        comps = components(o)
        (out / "components.json").write_text(json.dumps(comps, indent=1), encoding='utf-8')
        shown = items(snap, "frontend")
        since = set(ch["sinceByKind"].get("component", []))
        root = o.frontend.rstrip("/") + "/"
        todo["frontend"] = {
            "notOnCanvas": sorted(n for n in comps["components"] if n not in shown),
            "onCanvasNoLongerChanged": sorted(n for n, i in shown.items() if i.get("kind") == "component" and n not in comps["components"]),
            "changedSinceLastScan": sorted(n for n, c in comps["components"].items() if root + c["file"] in since),
            "readProps": redo["props"],
            "catalog": redo["catalog"],
        }
    for key, kinds in (("backend", ("go",)), ("verification", ("test",)), ("deadCode", ("go", "component", "ts"))):
        files = sorted(f for k in kinds for f in ch["sinceByKind"].get(k, []))
        if files:
            todo[key] = {"filesChanged": files}
    if redo["duplicates"]:
        # A copy the commits added, or one they folded into a shared home, changes the duplicate cards and the
        # Repetition red flag.
        todo["principles"] = {"rerun": "scan.py duplicates", "filesChanged": sorted(f for k in ("component", "ts", "go", "css") for f in ch["sinceByKind"].get(k, []))}
    if snap.get("blastRadius"):
        # New commits can widen or narrow what a mistake would reach, so the ratings are checked every time.
        todo["blastRadius"] = {"rerun": "scan.py blast, then scan.py blast-level", "commits": ch["sinceCommits"]}
    if snap.get("skeptic"):
        # The skeptic costs three sessions, so the agent reruns it only when the commits change the approach.
        todo["skeptic"] = {"rerun": "skeptic.py, only if these commits change the approach, then set skeptic.head; otherwise check each insight still holds",
                           "builtAt": snap["skeptic"].get("head"), "commits": ch["sinceCommits"]}
    if snap.get("custom"):
        # A section added on request was built from the code at its own head; redo it with its recipe.
        todo["custom"] = [{"id": c.get("id"), "title": c.get("title"), "builtAt": c.get("head"), "recipe": c.get("recipe")} for c in snap["custom"]]
    am = (snap.get("architecture") or {}).get("map")
    if isinstance(am, dict):
        paths = arch_map_paths(am)
        ad = arch_diff(o.repo, o.base, o.head, paths=paths)
        if ad["counts"]:
            am["counts"] = {**(am.get("counts") or {}), **ad["counts"]}
        if isinstance(am.get("compare"), list) and am["compare"] and isinstance(am["compare"][0], dict):
            am["compare"][0]["files"] = ad["files"]
        since_files = sorted(f for fs in ch["sinceByKind"].values() for f in fs)
        mapped_changed = [f for f in since_files if f == ".architecture.json" or f.endswith("/.architecture.json") or any(f == p or f.startswith(p + "/") for p in paths)]
        todo["architecture"] = {
            "builtAt": am.get("head"),
            "refreshed": "architecture.map.counts and architecture.map.compare[0].files were updated from arch-diff",
            "mappedFilesChanged": mapped_changed,
            "filesChanged": since_files,
            "next": "review whether parts, layers, groups, links, or state machines changed, update architecture.map.maps and compare[0].was if needed, and set architecture.map.head to scan.head",
        }
    scan["head"] = head_full
    write_snapshot(snap_path, snap)
    print(json.dumps({"head": ch["head"], "moved": True, "commits": ch["sinceCommits"],
                      "redo": redo, "todo": todo}, indent=1))


PG_ALIASES = [(r"\btimestamptz\b", "timestamp with time zone"), (r"\btimestamp\b(?! with)", "timestamp without time zone"),
              (r"\btimetz\b", "time with time zone"), (r"\bint8\b|\bbigserial\b", "bigint"), (r"\bint4\b|\bint\b|\bserial\b", "integer"),
              (r"\bint2\b", "smallint"), (r"\bbool\b", "boolean"), (r"\bvarchar\b", "character varying"), (r"\bfloat8\b", "double precision"),
              (r"\bfloat4\b", "real"), (r"\bdecimal\b", "numeric"), (r"\bchar\b", "character")]


def pg_type(t):
    """A column type as pg_dump spells it, so `timestamptz` on the canvas matches `timestamp with time zone`."""
    t = re.sub(r"\s+", " ", t).strip().lower()
    for a, b in PG_ALIASES:
        t = re.sub(a, b, t)
    return t


def foreign_previews(snap):
    """Previews whose frames load another site, such as the PR's deployed preview or catalog. The canvas can't
    show those: the site may refuse framing, ask for a sign-in, or be reachable only on a private network, so the
    frame shows a broken page. A preview frames the build published beside the page, under previews/; the window
    links the deployed one through `live`."""
    bad = []
    for n, i in items(snap, "frontend").items():
        url = str((i.get("preview") or {}).get("url") or "")
        if url and (re.match(r"[a-z][a-z0-9+.-]*:", url, re.I) or url.startswith("//") or not url.startswith("previews/")):
            bad.append(f"frontend.{n}.preview.url: frames {url}, which the canvas can't load; publish the build under "
                       "previews/ beside the page, point url there, and link the deployed one with live")
    return bad


CUSTOM_BLOCKS = {"text": "text", "list": "items", "table": "rows", "findings": "items", "ratings": "items"}
SEVERITIES = ("high", "medium", "low", "info")
BUILT_IN = {"overview", "blastRadius", "skeptic", "database", "backend", "frontend", "architecture", "principles", "verification", "deadCode", "media"}


SKEPTIC_KINDS = ("recommend", "consider")
SKEPTIC_MAX = 5


def arch_map_paths(m):
    """Sorted unique folder paths referenced by an architecture.map's parts and counts."""
    paths = set()
    for mf in (m.get("maps") or {}).values():
        if isinstance(mf, dict):
            for p in mf.get("parts") or []:
                if isinstance(p, dict) and isinstance(p.get("path"), str) and p["path"].strip():
                    paths.add(p["path"].strip().rstrip("/"))
    for k in (m.get("counts") or {}):
        if isinstance(k, str) and k.strip():
            paths.add(k.strip().rstrip("/"))
    return sorted(paths)


def arch_map_problems(m, head=None):
    """The interactive architecture map (`architecture.map`): map files keyed by folder, optional counts, and
    optional comparisons. Checks every reference between parts, groups, links, state machines and sub-maps so
    broken names never reach the rendered canvas."""
    if not isinstance(m, dict):
        return ["architecture.map: must be an object with `maps`"]
    maps = m.get("maps")
    if not isinstance(maps, dict) or not maps:
        return ["architecture.map.maps: give at least one map file keyed by its folder (\"\" for the top)"]
    text = lambda v: isinstance(v, str) and bool(v.strip())
    bad = []
    if head:
        mh = m.get("head")
        if not isinstance(mh, str) or not mh:
            bad.append("architecture.map.head: set the commit the architecture map was built at")
        elif len(mh) < 7 or not head.startswith(mh):
            bad.append(f"architecture.map.head: built at {mh}, the PR is at {head[:7]}; refresh with scan.py arch-diff and update architecture.map.head")
    root_key = "" if "" in maps else sorted(maps.keys(), key=len)[0]
    by_path, mach_names, all_opens = {}, set(), []
    inside = lambda path, folder: not folder or path == folder or path.startswith(folder + "/")
    for folder, mf in maps.items():
        where = f"{folder}/.architecture.json" if folder else ".architecture.json"
        if not isinstance(mf, dict):
            bad.append(f"architecture.map.maps[{folder!r}]: must be an object"); continue
        if not text(mf.get("name")):
            bad.append(f"{where}: missing name")
        groups, layers = {}, {}
        for k, g in enumerate(mf.get("groups") or []):
            if not isinstance(g, dict) or not text(g.get("name")) or not text(g.get("why")):
                bad.append(f"{where}.groups[{k}]: give name and why"); continue
            groups[g["name"]] = g
        for k, y in enumerate(mf.get("layers") or []):
            if not isinstance(y, dict) or not text(y.get("name")) or not text(y.get("why")):
                bad.append(f"{where}.layers[{k}]: give name and why"); continue
            layers[y["name"]] = y
        names = {}
        parts = mf.get("parts")
        if not isinstance(parts, list) or not parts:
            bad.append(f"{where}.parts: give at least one part"); parts = []
        for k, p in enumerate(parts):
            if not isinstance(p, dict) or not text(p.get("name")) or not text(p.get("path")):
                bad.append(f"{where}.parts[{k}]: give name and folder path"); continue
            if p["name"] in names:
                bad.append(f"{where}: names {p['name']} twice")
            if not inside(p["path"], folder) or p["path"] == folder:
                bad.append(f"{where}: part {p['name']} path {p['path']} must be a subfolder inside {folder or 'the project'}")
            if p.get("group") and p["group"] not in groups:
                bad.append(f"{where}: part {p['name']} names unknown group {p['group']}")
            if p.get("layer") and p["layer"] not in layers:
                bad.append(f"{where}: part {p['name']} names unknown layer {p['layer']}")
            names[p["name"]] = "part"
            by_path[p["path"]] = p["name"]
        for k, o in enumerate(mf.get("outside") or []):
            if not isinstance(o, dict) or not text(o.get("name")):
                bad.append(f"{where}.outside[{k}]: give name"); continue
            if o["name"] in names:
                bad.append(f"{where}: names {o['name']} twice")
            names[o["name"]] = "out"
        for k, l in enumerate(mf.get("links") or []):
            if not isinstance(l, dict) or not text(l.get("from")) or not text(l.get("to")) or not text(l.get("why")):
                bad.append(f"{where}.links[{k}]: give from, to, and why"); continue
            for end in ("from", "to"):
                if l[end] not in names:
                    bad.append(f"{where}.links[{k}]: {l[end]} is not a part or outside box there")
        for k, mc in enumerate(mf.get("machines") or []):
            if not isinstance(mc, dict) or not text(mc.get("name")) or not text(mc.get("in")):
                bad.append(f"{where}.machines[{k}]: give name and `in`"); continue
            if mc["name"] in mach_names:
                bad.append(f"{where}: two machines are named {mc['name']}")
            mach_names.add(mc["name"])
            if names.get(mc["in"]) != "part":
                bad.append(f"{where}: machine {mc['name']} needs `in` to name a part there")
            states = mc.get("states")
            if not isinstance(states, list) or len(states) < 2 or not all(text(s) for s in states):
                bad.append(f"{where}: machine {mc['name']} needs at least two named states"); states = []
            for j, mv in enumerate(mc.get("moves") or []):
                if not isinstance(mv, dict) or mv.get("from") not in states or mv.get("to") not in states or not text(mv.get("why")):
                    bad.append(f"{where}: machine {mc['name']}.moves[{j}] needs valid from/to states and why"); continue
                if mv.get("by") and mv["by"] not in names:
                    bad.append(f"{where}: machine {mc['name']}.moves[{j}] names unknown maker {mv['by']}")
            for st_name, target in (mc.get("opens") or {}).items():
                if st_name not in states:
                    bad.append(f"{where}: machine {mc['name']}.opens names unknown state {st_name}")
                all_opens.append((mc["name"], target))
    for folder in maps:
        if folder != root_key and folder not in by_path:
            bad.append(f"architecture.map.maps[{folder!r}]: not a part's folder on a map above it")
    for src_m, tgt_m in all_opens:
        if tgt_m not in mach_names:
            bad.append(f"architecture.map: machine {src_m} opens {tgt_m}, which is not a machine on the map")
    for k, c in enumerate(m.get("compare") or []):
        if not isinstance(c, dict) or not text(c.get("label")):
            bad.append(f"architecture.map.compare[{k}]: give a label"); continue
        files = c.get("files")
        if files is not None:
            if not isinstance(files, list) or any(not (isinstance(f, list) and len(f) == 4 and isinstance(f[0], str) and f[1] in ("+", "-", "~")) for f in files):
                bad.append(f"architecture.map.compare[{k}].files: list of [path, '+'|'-'|'~', added, removed]")
    return bad


def _parse_ls_tree(raw):
    """Parse `git ls-tree -r -z` output into (mode, obj_type, sha, path) tuples."""
    entries = []
    for rec in raw.split(b"\x00"):
        if not rec or b"\t" not in rec:
            continue
        meta, path_b = rec.split(b"\t", 1)
        parts = meta.decode("ascii", "replace").split()
        if len(parts) < 3:
            continue
        entries.append((parts[0], parts[1], parts[2], path_b.decode("utf-8", "surrogateescape")))
    return entries


def _blob_bytes_batch(repo, shas):
    """Read raw blob bytes for unique object SHAs in a single `git cat-file --batch` call."""
    uniq = sorted(set(shas))
    if not uniq:
        return {}
    req = "".join(f"{s}\n" for s in uniq).encode()
    out = subprocess.run(["git", "-C", repo, "cat-file", "--batch"], input=req, capture_output=True, check=True).stdout
    blobs, i = {}, 0
    for s in uniq:
        nl = out.index(b"\n", i)
        header = out[i:nl].split()
        if len(header) >= 3 and header[1] == b"blob":
            size = int(header[2])
            blobs[s] = out[nl + 1:nl + 1 + size]
            i = nl + 2 + size
        else:
            blobs[s] = b""
            i = nl + 1
    return blobs


def arch_diff(repo, base, head, paths=None):
    """Mechanical inputs for `architecture.map`: git file diff entries (`[[path, '+'|'-'|'~', add, del]]`),
    folder file/line counts (`counts`) read directly from Git blobs at `head` (skipping symlinks/submodules),
    and any `.architecture.json` files present at base and head."""
    head = head or "HEAD"
    base = base or default_base(repo)
    mb = git(repo, "merge-base", base, head).strip()
    head_full = git(repo, "rev-parse", head).strip()

    # Parse `git diff --numstat -z -M` as structured NUL-delimited records so edited renames keep line totals.
    num, num_renames = {}, {}
    tokens = git_bytes(repo, "diff", "--numstat", "-z", "-M", f"{mb}..{head}").split(b"\x00")
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if not tok:
            i += 1
            continue
        parts = tok.split(b"\t", 2)
        if len(parts) < 3:
            i += 1
            continue
        add = 0 if parts[0] == b"-" else int(parts[0])
        rem = 0 if parts[1] == b"-" else int(parts[1])
        if parts[2] == b"" and i + 2 < len(tokens):
            old_p = tokens[i + 1].decode("utf-8", "surrogateescape")
            new_p = tokens[i + 2].decode("utf-8", "surrogateescape")
            num_renames[(old_p, new_p)] = (add, rem)
            i += 3
        else:
            p = parts[2].decode("utf-8", "surrogateescape")
            num[p] = (add, rem)
            i += 1

    # Parse `git diff --name-status -z -M` as structured NUL-delimited records.
    files = []
    tokens = git_bytes(repo, "diff", "--name-status", "-z", "-M", f"{mb}..{head}").split(b"\x00")
    i = 0
    while i < len(tokens):
        code_b = tokens[i]
        if not code_b:
            i += 1
            continue
        code = code_b.decode("ascii", "replace")
        if code.startswith(("R", "C")) and i + 2 < len(tokens):
            old_p = tokens[i + 1].decode("utf-8", "surrogateescape")
            new_p = tokens[i + 2].decode("utf-8", "surrogateescape")
            add, rem = num_renames.get((old_p, new_p), num.get(new_p, (0, 0)))
            if code.startswith("R"):
                files.append([old_p, "-", 0, 0])
            files.append([new_p, "+", add, rem])
            i += 3
        elif i + 1 < len(tokens):
            p = tokens[i + 1].decode("utf-8", "surrogateescape")
            add, rem = num.get(p, (0, 0))
            st = "+" if code == "A" else "-" if code == "D" else "~"
            files.append([p, st, add, rem])
            i += 2
        else:
            i += 1

    # Read regular-file entries from Git at `head` (skipping symlinks 120000 and submodules 160000).
    head_entries = _parse_ls_tree(git_bytes(repo, "ls-tree", "-r", "-z", head))
    regular_head = [(sha, p) for mode, otype, sha, p in head_entries if otype == "blob" and mode.startswith("100")]

    counts = {}
    if paths:
        prefixes = [folder.rstrip("/") for folder in paths]
        matched_by_prefix = {}
        needed_shas = []
        for prefix in prefixes:
            matched = [(sha, p) for sha, p in regular_head if p == prefix or p.startswith(prefix + "/")]
            matched_by_prefix[prefix] = matched
            needed_shas.extend(sha for sha, _ in matched)
        blobs = _blob_bytes_batch(repo, needed_shas)
        line_counts = {
            sha: (raw.count(b"\n") + (1 if raw and not raw.endswith(b"\n") else 0)) if b"\x00" not in raw[:8192] else 0
            for sha, raw in blobs.items()
        }
        for prefix in prefixes:
            matched = matched_by_prefix[prefix]
            counts[prefix] = {"files": len(matched), "lines": sum(line_counts[sha] for sha, _ in matched)}

    maps_head, maps_base = {}, {}
    base_entries = _parse_ls_tree(git_bytes(repo, "ls-tree", "-r", "-z", mb))
    for entries, dst in ((head_entries, maps_head), (base_entries, maps_base)):
        arch_files = [(sha, p) for mode, otype, sha, p in entries
                      if otype == "blob" and mode.startswith("100") and (p == ".architecture.json" or p.endswith("/.architecture.json"))]
        blobs = _blob_bytes_batch(repo, [sha for sha, _ in arch_files])
        for sha, rel in arch_files:
            folder = "" if rel == ".architecture.json" else rel[:-len("/.architecture.json")]
            try:
                dst[folder] = json.loads(blobs[sha].decode("utf-8", "replace"))
            except ValueError:
                pass
    was = {k: maps_base.get(k) for k in set(maps_head) | set(maps_base) if maps_head.get(k) != maps_base.get(k)}
    return {"base": mb[:12], "head": head_full[:12], "files": files, "counts": counts, "maps": maps_head, "was": was}


def cmd_arch_diff(o):
    print(json.dumps(arch_diff(o.repo, o.base, o.head, paths=o.paths), indent=1))


def skeptic_problems(sk):
    """The skeptic's cards: each insight needs the problem first, then what to do instead, a kind the page groups
    by, and reviewers that ran; lists hold strings, and an illustration has both sides as rows."""
    if not isinstance(sk, dict) or not isinstance(sk.get("insights"), list):
        return ["skeptic: an object with an insights list"]
    text = lambda v: isinstance(v, str) and bool(v.strip())
    texts = lambda v: isinstance(v, list) and all(text(x) for x in v)
    # A diagram cell is a string, a box {"label", "tone", "sub"} or a {"stack"} of cells, as dgItem draws them.
    cell = lambda c: text(c) or (isinstance(c, dict) and (text(c.get("label")) if "stack" not in c
                                                          else isinstance(c["stack"], list) and bool(c["stack"]) and all(cell(x) for x in c["stack"])))
    rows = lambda v: isinstance(v, list) and bool(v) and all(isinstance(r, list) and r and all(cell(c) for c in r) for r in v)
    models = [m for m in sk.get("models") or [] if isinstance(m, dict)]
    ran = {m.get("name") for m in models if m.get("ran", True) is not False and text(m.get("name"))}
    bad, seen = [], set()
    if not models or not all(text(m.get("name")) for m in models):
        bad.append("skeptic.models: name each reviewer the skeptic ran or tried to run")
    if not ran:
        bad.append("skeptic.models: no reviewer ran; leave the section out and say why")
    for m in models:
        if m.get("ran") is False and not text(m.get("note")):
            bad.append(f"skeptic.models.{m.get('name')}.note: say why it didn't run, from summary.json's error")
    if not text(sk.get("head")):
        bad.append("skeptic.head: the commit the reviewers read")
    if not text(sk.get("problem")):
        bad.append("skeptic.problem: the problem the PR solves, as the reviewers stated it")
    if len(sk["insights"]) > SKEPTIC_MAX:
        bad.append(f"skeptic.insights: at most {SKEPTIC_MAX}, strongest first")

    def by(where, names, required):
        if not isinstance(names, list) or not all(isinstance(r, str) for r in names) or (required and not names):
            bad.append(f"{where}.raisedBy: list the reviewers that raised it, by their names in skeptic.models")
            return
        unknown = [r for r in names if r not in ran]
        if unknown:
            bad.append(f"{where}.raisedBy: {', '.join(unknown)} didn't run")

    for k, it in enumerate(sk["insights"]):
        if not isinstance(it, dict):
            bad.append(f"skeptic.insights[{k}]: must be an object"); continue
        iid = it.get("id")
        where = f"skeptic.{iid if text(iid) else k}"
        if not text(iid) or iid in seen:
            bad.append(f"{where}.id: missing or repeated")
        if text(iid):
            seen.add(iid)
        if it.get("kind") not in SKEPTIC_KINDS:
            bad.append(f"{where}.kind: one of {', '.join(SKEPTIC_KINDS)}")
        for f in ("title", "problem", "recommendation"):
            if not text(it.get(f)):
                bad.append(f"{where}.{f}: missing")
        for f in ("cost", "handoff"):
            if f in it and not isinstance(it[f], str):
                bad.append(f"{where}.{f}: a string")
        for f in ("removes", "details"):
            if f in it and not texts(it[f]):
                bad.append(f"{where}.{f}: a list of strings")
        by(where, it.get("raisedBy"), True)
        ill = it.get("illustration")
        if ill is not None and not (isinstance(ill, dict) and rows(ill.get("before")) and rows(ill.get("after"))):
            bad.append(f"{where}.illustration: give before and after, each a list of rows, each row a list of cells: a string, a box with a label, or a stack of them")
    holds = sk.get("holdsUp", [])
    if not isinstance(holds, list):
        bad.append("skeptic.holdsUp: a list")
        holds = []
    for k, h in enumerate(holds):
        if not isinstance(h, dict) or not text(h.get("title")) or not text(h.get("why")):
            bad.append(f"skeptic.holdsUp[{k}]: give title and why"); continue
        by(f"skeptic.holdsUp[{k}]", h.get("raisedBy", []), False)
    return bad


def custom_problems(custom, head):
    """Sections the agent added on request (`custom`): each needs the shape the page draws, with the types it
    expects, the request it answers, the recipe Make permanent hands on, and the head it was built at, which
    must be the PR's."""
    if not isinstance(custom, list):
        return ["custom: must be a list of sections"]
    strs = lambda v: isinstance(v, list) and all(isinstance(x, str) for x in v)
    text = lambda v: isinstance(v, str) and v.strip()
    bad, seen = [], set()
    for k, c in enumerate(custom):
        where = f"custom[{k}]"
        if not isinstance(c, dict):
            bad.append(f"{where}: must be an object"); continue
        cid = c.get("id")
        if not isinstance(cid, str) or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", cid):
            bad.append(f"{where}.id: give a lowercase slug such as security-posture")
        elif cid in seen or cid in BUILT_IN:
            bad.append(f"{where}.id: {cid} is taken")
        else:
            where = f"custom.{cid}"
        if isinstance(cid, str):
            seen.add(cid)
        for f in ("title", "summary"):
            if not text(c.get(f)):
                bad.append(f"{where}.{f}: missing")
        req = c.get("request")
        if not isinstance(req, dict) or not text(req.get("text")):
            bad.append(f"{where}.request.text: quote the reader's request")
        rec = c.get("recipe")
        if not isinstance(rec, dict) or any(f in rec and not strs(rec[f]) for f in ("gather", "judge", "commands")):
            bad.append(f"{where}.recipe: an object whose gather, judge and commands are lists of strings")
        elif not any(rec.get(f) for f in ("gather", "judge", "commands")):
            bad.append(f"{where}.recipe: record what you read or ran and how you judged it, for Make permanent")
        if not isinstance(c.get("head"), str) or not c["head"]:
            bad.append(f"{where}.head: set the commit you built it at")
        elif len(c["head"]) < 7 or not head.startswith(c["head"]):
            bad.append(f"{where}.head: built at {c['head']}, the PR is at {head[:7]}; redo it with its recipe at the head")
        blocks = c.get("blocks")
        if not isinstance(blocks, list) or not blocks:
            bad.append(f"{where}.blocks: give at least one block"); continue
        for n, b in enumerate(blocks):
            at = f"{where}.blocks[{n}]"
            t = b.get("type") if isinstance(b, dict) else None
            if t not in CUSTOM_BLOCKS:
                bad.append(f"{at}.type: {t!r} is not one of {', '.join(CUSTOM_BLOCKS)}"); continue
            for f in ("title", "note"):
                if f in b and not isinstance(b[f], str):
                    bad.append(f"{at}.{f}: must be a string")
            if t == "text":
                if not text(b.get("text")):
                    bad.append(f"{at}: a text block needs `text`, a string")
                continue
            if t == "table":
                cols, rows = b.get("columns"), b.get("rows")
                if not strs(cols) or not cols or not isinstance(rows, list) or not rows \
                        or any(not strs(r) or len(r) != len(cols) for r in rows):
                    bad.append(f"{at}: a table needs `columns` and `rows`, strings with one cell per column")
                continue
            items = b.get("items")
            if not isinstance(items, list) or not items:
                bad.append(f"{at}: a {t} block needs `items`, a list"); continue
            for i, it in enumerate(items):
                ia = f"{at}.items[{i}]"
                if t == "list" and isinstance(it, str):
                    continue
                if not isinstance(it, dict):
                    bad.append(f"{ia}: must be {'a string or ' if t == 'list' else ''}an object"); continue
                if "open" in it and not strs(it["open"]):
                    bad.append(f"{ia}.open: a list of window ids")
                if t == "list" and not text(it.get("text")):
                    bad.append(f"{ia}: a list item needs `text`")
                if t == "findings" and (it.get("severity") not in SEVERITIES or not text(it.get("title"))
                                        or any(f in it and not isinstance(it[f], str) for f in ("detail", "file"))):
                    bad.append(f"{ia}: a finding needs a title and a severity ({', '.join(SEVERITIES)}); detail and file are strings")
                if t == "ratings" and (it.get("rating") not in ("none", "low", "medium", "high") or not text(it.get("label"))
                                       or ("summary" in it and not isinstance(it["summary"], str)) or ("evidence" in it and not strs(it["evidence"]))):
                    bad.append(f"{ia}: a rating needs a label and a rating (none, low, medium, high); summary is a string and evidence a list of strings")
    return bad


def write_snapshot(path, snap):
    """Write the snapshot whole or not at all: to a temporary file beside it, then renamed over it, so a page
    that `render.py serve` renders while it is written never reads half of it."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(snap, ensure_ascii=False, indent=1))
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def cmd_verify(o):
    """Facts the snapshot states that a script can recompute, checked at the head from scratch rather than from
    the last scan, so an incremental rescan can't leave a stale fact on the page unnoticed. Prose is not
    checked; the agent rereads the items rescan lists."""
    snap = json.loads(Path(o.snapshot).read_text(encoding='utf-8'))
    o.head = o.head or "HEAD"
    scan = snap.get("scan") or {}
    o.base = o.base or scan.get("base") or snap["pr"]["base"]
    bad, checked = [], []
    head = git(o.repo, "rev-parse", o.head).strip()
    if not (head.startswith(str(snap["pr"].get("headSha") or "?")) and head.startswith(str(scan.get("head") or "?")[:7])):
        bad.append(f"head: the snapshot shows {snap['pr'].get('headSha')} (scan.head {scan.get('head')}), the PR is at {head[:7]}")
    checked.append("head")
    st, want = snap["pr"].get("stats") or {}, stats(o)
    for k, v in want.items():
        if k in st and st[k] != v:
            bad.append(f"stats.{k}: the snapshot says {st[k]}, the diff says {v}")
    checked.append("stats")
    if o.schema_diff:
        diff = json.loads(Path(o.schema_diff).read_text(encoding='utf-8'))
        if not str(diff.get("head", "")) or git(o.repo, "rev-parse", diff["head"]).strip() != head:
            bad.append(f"database: {o.schema_diff} was built at {diff.get('head')}, not the head; run scan.py schema --all again")
        tables = diff["tables"]
        for name, t in items(snap, "database").items():
            d = tables.get(name)
            if d is None:
                if t.get("status") not in ("context", "same", "removed"):
                    bad.append(f"database.{name}: on the canvas as {t.get('status')}, but the head's schema has no such table, or the diff left it out (make it with --all)")
                continue
            if t.get("status") in ("new", "removed") and t["status"] != d["status"]:
                bad.append(f"database.{name}: the canvas says {t['status']}, the schema says {d['status']}")
            if d["status"] == "removed" and t.get("status") != "removed":
                bad.append(f"database.{name}: the head drops this table")
            have = {c["name"]: c for c in t.get("columns", [])}
            for c, cd in d["columns"].items():
                mine = have.get(c)
                if mine is None:
                    if not any(x.get("from") == c and x.get("status") == "renamed" for x in have.values()):
                        bad.append(f"database.{name}.{c}: in the schema ({cd['status']}) but not on the canvas")
                    continue
                if cd["status"] == "removed" and mine.get("status") != "removed":
                    bad.append(f"database.{name}.{c}: the head drops it, the canvas shows it as {mine.get('status')}")
                if cd["status"] == "new" and mine.get("status") not in ("new", "renamed"):
                    bad.append(f"database.{name}.{c}: new in the schema, {mine.get('status')} on the canvas")
                if cd["status"] != "removed" and mine.get("type") and not pg_type(cd["def"]).startswith(pg_type(mine["type"])):
                    bad.append(f"database.{name}.{c}: the canvas says {mine['type']}, the schema says {cd['def']}")
            for c, mine in have.items():
                if c not in d["columns"] and mine.get("status") != "removed":
                    bad.append(f"database.{name}.{c}: on the canvas, not in the schema")
        checked.append("database")
    if o.frontend:
        comps = components(o)["components"]
        shown = {n: i for n, i in items(snap, "frontend").items() if i.get("kind") == "component"}
        for n, c in comps.items():
            if n not in shown:
                bad.append(f"frontend.{n}: {c['status']} in {c['file']}, not on the canvas")
            elif shown[n].get("status") != c["status"]:
                bad.append(f"frontend.{n}: the canvas says {shown[n].get('status')}, the source says {c['status']}")
        for n, i in shown.items():
            if n not in comps and i.get("status") in ("new", "changed"):
                bad.append(f"frontend.{n}: on the canvas as {i.get('status')}, but its source doesn't change in the PR")
        checked.append("frontend")
    if o.props:
        props = json.loads(Path(o.props).read_text(encoding='utf-8'))
        every = {**items(snap, "backend"), **items(snap, "frontend")}
        for n, got in props.items():
            i = every.get(n)
            if i is None or got is None:
                continue
            listed = [x for x in i.get("properties") or [] if x.get("status") != "removed"]
            names = {x["name"].rstrip("?") for x in listed if not x["name"].startswith("...")}
            real = {x["name"] for x in got}
            for x in sorted(names - real):
                bad.append(f"props.{n}.{x}: on the canvas, not in the source")
            if not any(x["name"].startswith("...") for x in listed):
                for x in sorted(real - names):
                    bad.append(f"props.{n}.{x}: in the source, not on the canvas")
        checked.append("props")
    bad += foreign_previews(snap)
    checked.append("previews")
    for sec in ("backend", "frontend"):
        for n, i in items(snap, sec).items():
            if i.get("status") == "changed" and not i.get("changes"):
                bad.append(f"{sec}.{n}: changed, but its `changes` don't say what the PR changes in it")
    checked.append("changes")
    br = snap.get("blastRadius")
    if br:
        try:
            level, rule = blast_level(br.get("factors") or {})
            if (br.get("level"), br.get("rule")) != (level, rule):
                bad.append(f"blastRadius.level: the factors give {level}, the snapshot says {br.get('level')}; run scan.py blast-level")
        except ValueError as e:
            bad.append(f"blastRadius: {e}")
        checked.append("blastRadius")
    if "skeptic" in snap:
        bad += skeptic_problems(snap.get("skeptic"))
        checked.append("skeptic")
    arch = snap.get("architecture")
    if isinstance(arch, dict) and "map" in arch and arch["map"] is not None:
        bad += arch_map_problems(arch["map"], head)
        checked.append("architecture.map")
    if "custom" in snap:
        bad += custom_problems(snap.get("custom"), head)
        checked.append("custom")
    hist = history(o)
    if scan.get("history") != hist:
        mine = scan.get("history") or []
        first = next((k for k, (a, b) in enumerate(zip(mine, hist)) if a != b), min(len(mine), len(hist)))
        bad.append(f"scan.history: differs from the PR's commits at entry {first} (the snapshot has "
                   f"{mine[first] if first < len(mine) else 'nothing'}, the PR {hist[first] if first < len(hist) else 'nothing'}); run scan.py history")
    stale = []
    for where, commit in captured(snap):
        if not commit:
            bad.append(f"{where}: no commit recorded; set the commit it was made at, or \"unknown\"")
        elif commit != "unknown" and behind(hist, commit) != 0:
            b = behind(hist, commit)
            stale.append({"where": where, "commit": commit, "behind": b if b is not None else "not in the PR"})
    checked.append("freshness")
    print(json.dumps({"ok": not bad, "checked": checked, "mismatches": bad, "behind": stale}, indent=1))
    if bad:
        sys.exit(1)


# ---- blast radius ---------------------------------------------------------------------------------------

# What getting the PR wrong would cost, rated per factor by the agent and turned into one level by blast_level.
# Impact factors say how far a mistake would spread; likelihood factors say how likely one is to get through.
BLAST_IMPACT = ("reach", "permanence", "data", "contracts")
BLAST_LIKELIHOOD = ("complexity", "gaps")
BLAST_RATINGS = ("none", "low", "medium", "high")
BLAST_LEVELS = ("minimal", "low", "moderate", "high", "critical")


def blast_level(factors):
    """The level a PR's factor ratings give, and the steps that got there, so the page can show its working.

    1. Start at the worst impact factor: none is minimal, low is low, medium is moderate, high is high.
    2. Two or more impact factors rated high make it critical.
    3. Below critical, likelihood moves it one step: up when complexity and verification gaps are both high,
       down when both are low or none. Never down while permanence or data and security is high, since a
       test doesn't bring back lost data or undo a leak.
    """
    missing = [k for k in BLAST_IMPACT + BLAST_LIKELIHOOD if (factors.get(k) or {}).get("rating") not in BLAST_RATINGS]
    if missing:
        raise ValueError(f"rate each factor {', '.join(BLAST_RATINGS)}: {', '.join(missing)} not rated")
    r = {k: BLAST_RATINGS.index(factors[k]["rating"]) for k in BLAST_IMPACT + BLAST_LIKELIHOOD}
    worst = max(r[k] for k in BLAST_IMPACT)
    level = worst
    rule = [{"step": "start", "level": BLAST_LEVELS[level], "rating": BLAST_RATINGS[worst], "factors": [k for k in BLAST_IMPACT if r[k] == worst]}]
    high = [k for k in BLAST_IMPACT if r[k] == 3]
    if len(high) >= 2:
        level = 4
        rule.append({"step": "compound", "level": BLAST_LEVELS[level], "factors": high})
    else:
        both = (r["complexity"], r["gaps"])
        if min(both) == 3:
            level += 1
            rule.append({"step": "up", "level": BLAST_LEVELS[level], "factors": list(BLAST_LIKELIHOOD)})
        elif max(both) <= 1 and level > 0:
            held = [k for k in ("permanence", "data") if r[k] == 3]
            if held:
                rule.append({"step": "held", "level": BLAST_LEVELS[level], "factors": held})
            else:
                level -= 1
                rule.append({"step": "down", "level": BLAST_LEVELS[level], "factors": list(BLAST_LIKELIHOOD)})
    return BLAST_LEVELS[level], rule


def cmd_blast_level(o):
    """Write the level the snapshot's blastRadius factors give, with its steps, into the snapshot."""
    snap = json.loads(Path(o.snapshot).read_text(encoding='utf-8'))
    br = snap.get("blastRadius")
    if not br:
        raise SystemExit("the snapshot has no blastRadius; rate its factors first")
    try:
        br["level"], br["rule"] = blast_level(br.get("factors") or {})
    except ValueError as e:
        raise SystemExit(f"blastRadius: {e}")
    write_snapshot(Path(o.snapshot), snap)
    print(json.dumps({"level": br["level"], "rule": br["rule"]}, indent=1))


# Statements in a migration's up half that a revert can't simply undo, or that can fail on rows already there.
RISKY_SQL = [
    (r"\bdrop\s+(table|column|type|schema|view|materialized\s+view)\b", "drops", {"permanence": "high", "data": "high"}),
    (r"\brename\s+(column\s+)?\w+\s+to\b|\brename\s+to\b", "renames", {"contracts": "medium", "permanence": "medium"}),
    (r"\balter\s+column\s+\w+\s+(set\s+data\s+)?type\b", "changes a column's type", {"permanence": "high", "data": "medium"}),
    (r"^\s*(update|delete\s+from|insert\s+into)\b", "rewrites existing rows", {"permanence": "high", "data": "high"}),
    (r"\btruncate\b", "empties a table", {"permanence": "high", "data": "high"}),
    (r"\bset\s+not\s+null\b|\badd\s+constraint\b|\bcreate\s+unique\s+index\b", "adds a rule existing rows must meet", {"data": "medium"}),
    (r"\b(create|alter|drop)\s+policy\b|\b(grant|revoke)\b|\brow\s+level\s+security\b", "changes who can read or write", {"data": "high"}),
]
# Areas where a mistake costs more than usual: a pattern for a path's words, or for the whole path with "path:".
SENSITIVE = [
    ("auth", r"auth\w*|login|logout|sessions?|oauth|tokens?|passwords?|credentials?|csrf|jwt|sso|saml|signin|signup", {"data": "medium"}),
    ("permissions", r"permissions?|polic(y|ies)|rbac|acls?|roles?|capabilit\w*|grants?|access", {"data": "medium"}),
    ("secrets", r"secrets?|crypto\w*|encrypt\w*|decrypt\w*|vault|kms", {"data": "medium"}),
    ("money", r"billing|payments?|invoices?|charges?|stripe|prices?|pricing|subscriptions?|refunds?|payouts?", {"data": "medium"}),
    ("deploy", r"path:(^|/)(\.github/|dockerfile|docker-compose|procfile|fly\.toml)|(^|/)(deploy|infra|terraform|helm|k8s)/|\.tf$", {"reach": "medium"}),
]


def sensitive_topics(f):
    words = path_words(f)
    return [name for name, pat, _ in SENSITIVE
            if (re.search(pat[5:], f, re.I) if pat.startswith("path:") else any(re.fullmatch(pat, w) for w in words))]


def path_words(f):
    """A path's words, lowercased, with camelCase split, so AuthProvider.tsx yields auth and provider."""
    return [w for w in re.split(r"[/_.\-\s]+", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", f).lower()) if w]


def goose_down_line(text):
    """The first line of a goose migration's down half, which never runs going forward, or None."""
    for n, line in enumerate(text.splitlines(), 1):
        if line.strip().startswith("-- +goose Down"):
            return n
    return None


def ts_dependents(repo, head, f, tree):
    """Files at head that import f, from relative specifiers resolved exactly, and aliased ones (@/lib/x) by
    their tail."""
    p = Path(f)
    stem = p.parent.name if p.stem == "index" else p.stem
    if not stem:
        return []
    target = str(p.with_suffix(""))
    # Git's -E is the platform's regex: macOS's has no \b, so a pattern that relies on one matches nothing there.
    # Find lines that name the stem with -F, which behaves the same everywhere, and match specifiers below.
    out = git(repo, "grep", "-I", "-n", "-F", "-e", stem,
              head, "--", "*.ts", "*.tsx", "*.js", "*.jsx", "*.mjs", "*.cjs", "*.vue", "*.svelte", check=False)
    deps = set()
    for line in out.splitlines():
        _, path, _, src = (line.split(":", 3) + ["", "", ""])[:4]
        if path == f or path not in tree:
            continue
        for spec in re.findall(r"""(?:from|import\(|require\()\s*['"]([^'"]+)['"]""", src):
            spec = re.sub(r"\.[cm]?[jt]sx?$", "", spec)
            if spec.startswith("."):
                res = os.path.normpath(str(Path(path).parent / spec))
                hit = res == target or (p.stem == "index" and res == str(p.parent))
            else:
                rest = spec.split("/", 1)[1] if spec[:1] in "@~#" and "/" in spec else spec
                hit = target.endswith("/" + rest) or target == rest or (p.stem == "index" and str(p.parent).endswith(rest))
            if hit:
                deps.add(path)
                break
    return sorted(deps)


def go_module(repo, head, f, tree):
    """The import path of f's package: the nearest go.mod's module plus the folder below it."""
    d = Path(f).parent
    while True:
        mod = str(d / "go.mod") if str(d) != "." else "go.mod"
        if mod in tree:
            m = re.search(r"^module\s+(\S+)", git(repo, "show", f"{head}:{mod}"), re.M)
            if not m:
                return None
            rel = os.path.relpath(Path(f).parent, d)
            return m.group(1) if rel == "." else f"{m.group(1)}/{rel}"
        if str(d) == ".":
            return None
        d = d.parent


def kind_of_path(f, o):
    return next((k for k, test in KINDS if test(f, o)), "other")


def blast(o):
    """Facts that bear on how far a mistake in the PR would spread. The agent rates the factors; these are the
    evidence and the floors it should explain if it rates lower."""
    o.head = o.head or "HEAD"
    rows = [l.split("\t") for l in git(o.repo, "diff", "--name-status", "-M", f"{o.base}..{o.head}").splitlines() if l]
    status = {r[-1]: r[0][0] for r in rows}
    kinds = classify(list(status), o)
    kind_of = {f: k for k, fs in kinds.items() for f in fs}
    size = {}
    for line in git(o.repo, "diff", "--numstat", "-M", f"{o.base}..{o.head}").splitlines():
        a, d, f = line.split("\t", 2)
        f = re.sub(r"\{[^}]*=> ([^}]*)\}", r"\1", f).replace("//", "/") if "=>" in f else f
        f = f.split(" => ")[-1]
        k = kind_of.get(f, "other")
        bucket = {"test": "tests", "generated": "generated", "docs": "docs", "lockfile": "generated", "catalog": "tests"}.get(k, "logic")
        s = size.setdefault(bucket, {"files": 0, "additions": 0, "deletions": 0})
        s["files"] += 1
        if a != "-":
            s["additions"] += int(a); s["deletions"] += int(d)
    hints = []
    hint = lambda factor, at_least, why: hints.append({"factor": factor, "atLeast": at_least, "why": why})
    migrations = []
    # A down migration never runs going forward, whether it is its own file or the second half of a goose one.
    mig_files = [f for f in kinds.get("migration", []) if status[f] != "D" and not re.search(r"[._-]down\.sql$", f)]
    blobs = read_blobs(o.repo, o.head, mig_files)
    added = added_lines(o.repo, o.base, o.head, mig_files) if mig_files else {}
    for f in mig_files:
        text = blobs[f]
        down = goose_down_line(text)
        lines = text.splitlines()
        risky = []
        for n in sorted(added.get(f, ())):
            if down and n >= down or n > len(lines):
                continue
            sql = lines[n - 1]
            if sql.strip().startswith("--"):
                continue
            for pat, what, floors in RISKY_SQL:
                if re.search(pat, sql, re.I):
                    risky.append({"line": n, "what": what, "sql": sql.strip()[:160]})
                    for factor, at in floors.items():
                        hint(factor, at, f"{f}:{n} {what}")
                    break
        migrations.append({"file": f, "status": "added" if status[f] == "A" else "changed", "risky": risky})
    sensitive = []
    for f in status:
        # A test of an auth path proves the area rather than changing it.
        topics = [] if kind_of.get(f) in ("test", "catalog", "docs", "generated") else sensitive_topics(f)
        if topics:
            sensitive.append({"file": f, "topics": topics})
            for name, _, floors in SENSITIVE:
                if name in topics:
                    for factor, at in floors.items():
                        hint(factor, at, f"{f} touches {name}")
    tree = set(git(o.repo, "ls-tree", "-r", "--name-only", o.head).splitlines())
    fan, seen_pkgs = [], set()
    for f, s in status.items():
        k = kind_of.get(f)
        if s not in ("M", "R") or k not in ("go", "ts", "component"):
            continue
        if k == "go":
            pkg = go_module(o.repo, o.head, f, tree)
            if not pkg or pkg in seen_pkgs:
                continue
            seen_pkgs.add(pkg)
            out = git(o.repo, "grep", "-l", "-F", f'"{pkg}"', o.head, "--", "*.go", check=False)
            deps = sorted({l.split(":", 1)[1] for l in out.splitlines() if ":" in l})
            entry = {"file": str(Path(f).parent) + "/", "package": pkg}
        else:
            deps = ts_dependents(o.repo, o.head, f, tree)
            entry = {"file": f}
        # Tests and catalog states that use the file show it is covered, not that a mistake would reach users.
        tested = [x for x in deps if kind_of_path(x, o) in ("test", "catalog")]
        deps = [x for x in deps if x not in tested]
        fan.append({**entry, "dependents": len(deps), "testDependents": len(tested), "examples": deps[:5]})
    fan.sort(key=lambda x: -x["dependents"])
    top = fan[0]["dependents"] if fan else 0
    if top >= 20:
        hint("reach", "high", f"{fan[0]['file']} has {top} dependents")
    elif top >= 5:
        hint("reach", "medium", f"{fan[0]['file']} has {top} dependents")
    logic = size.get("logic", {"additions": 0, "deletions": 0})
    churn = logic["additions"] + logic["deletions"]
    if churn >= 800:
        hint("complexity", "medium", f"{churn} lines of logic change")
    tests = size.get("tests", {}).get("additions", 0)
    if churn >= 200 and not tests:
        hint("gaps", "medium", f"{churn} lines of logic change and no test lines")
    only = sorted({kind_of.get(f, "other") for f in status})
    floors = {}
    for h in hints:
        if BLAST_RATINGS.index(h["atLeast"]) > BLAST_RATINGS.index(floors.get(h["factor"], {}).get("atLeast", "none")):
            floors[h["factor"]] = h
    return {"base": o.base, "head": git(o.repo, "rev-parse", "--short", o.head).strip(),
            "size": size, "byKind": {k: len(v) for k, v in kinds.items()},
            "docsAndTestsOnly": bool(status) and set(only) <= {"docs", "test", "catalog"},
            "deleted": sorted(f for f, s in status.items() if s == "D"), "renamed": sorted(f for f, s in status.items() if s == "R"),
            "migrations": migrations, "sensitive": sensitive, "fanIn": fan[:o.max_files],
            "fanInNote": "Dependents are files that import a changed file (TypeScript and JavaScript) or its package (Go); "
                         "same-package Go use, dynamic imports and reflection aren't counted.",
            "floors": {k: {"atLeast": v["atLeast"], "why": v["why"]} for k, v in floors.items()}, "hints": hints[:60]}


def cmd_blast(o):
    if not o.base:
        sys.exit("scan.py blast: --base is required")
    print(json.dumps(blast(o), indent=1))


# ---- snapshot and publish -------------------------------------------------------------------------------

def cmd_snapshot(o):
    """The snapshot a page carries, as render.py embedded it, so a rescan in a fresh session starts from the
    published page rather than from nothing."""
    page = Path(o.page).read_text(encoding='utf-8')
    m = re.search(r'<script type="application/json" id="pr-data">(.*?)</script>', page, re.S)
    if not m:
        raise SystemExit(f"{o.page} has no 5K PR review snapshot")
    data = json.loads(m.group(1).replace("<\\/", "</"))
    data.pop("renderedAt", None); data.pop("rescan", None); data.pop("change", None); data.pop("local", None)
    Path(o.out).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({"out": o.out, "scan": data.get("scan"), "sections": [k for k in data if isinstance(data[k], (dict, list)) and k not in ("pr", "scan", "people", "personas", "catalog", "demos")]}))


def cmd_started(o):
    """Mark a rescan, or with --change a page change a reader asked for, as under way. Render and republish
    the page alone right after, so its Rescan button, or its chat, shows that an agent has started;
    scan.py publish clears the mark for the finished page."""
    snap = json.loads(Path(o.snapshot).read_text(encoding='utf-8'))
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    key = "change" if o.change else "rescan"
    snap[key] = {"status": "running", "startedAt": now, "log": [{"at": now, "text": "The agent started" + (f": {o.note}." if o.note else ".")}]}
    if o.change:
        snap[key]["request"] = o.change
        if o.id:
            snap[key]["id"] = o.id
    write_snapshot(Path(o.snapshot), snap)
    print(json.dumps(snap[key]))


def cmd_progress(o):
    """Add one step to a running rescan's log. Render and republish the page alone after it, for a step
    worth the reader's notice, such as rebuilding previews; each republish reloads the page."""
    snap = json.loads(Path(o.snapshot).read_text(encoding='utf-8'))
    key = "change" if o.change else "rescan"
    if not (snap.get(key) or {}).get("status") == "running":
        raise SystemExit(f"no {'page change' if o.change else 'rescan'} is marked running; run scan.py started{' --change' if o.change else ''} first")
    snap[key].setdefault("log", []).append({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "text": o.step})
    write_snapshot(Path(o.snapshot), snap)
    print(json.dumps(snap[key]["log"][-1]))


def cmd_wait(o):
    """Take the next request the page posted to `render.py serve`: block until one is in the snapshot's inbox,
    print it, and mark it taken. Agents take turns on the inbox's lock, so two never get the same request, and
    a request is marked taken only once it is printed, so one that never reached the agent is offered again.
    While this runs, the page says an agent is waiting. With no request after --timeout seconds, print
    {"timeout": true} and exit 3, so the agent runs it again."""
    import fcntl
    from render import inbox, requests, taken
    files = inbox(o.snapshot)
    files["waiting"].mkdir(exist_ok=True)
    mark = files["waiting"] / str(os.getpid())
    mark.write_text(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), encoding="utf-8")
    try:
        deadline = time.time() + o.timeout
        while True:
            with open(files["lock"], "a", encoding="utf-8") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                reqs, n = requests(files), taken(files)
                if len(reqs) > n:
                    sys.stdout.write(json.dumps({**reqs[n], "stillQueued": len(reqs) - n - 1}, ensure_ascii=False, indent=1) + "\n")
                    sys.stdout.flush()
                    files["cursor"].write_text(str(n + 1), encoding="utf-8")
                    return
            if time.time() >= deadline:
                print(json.dumps({"timeout": True, "next": "run scan.py wait again"}))
                sys.exit(3)
            time.sleep(0.5)
    finally:
        mark.unlink(missing_ok=True)


def cmd_handled(o):
    """Record how a page change ended, by the id its request carried, and end its running mark: the section
    it added or changed, or a note saying why nothing changed. The page reads these records to tell the reader,
    so a later rescan or another request can't be taken for this one. Keeps the last 20."""
    snap = json.loads(Path(o.snapshot).read_text(encoding="utf-8"))
    if o.section and o.section not in [c.get("id") for c in snap.get("custom") or [] if isinstance(c, dict)]:
        raise SystemExit(f"no custom section {o.section}; add it before recording the request as handled")
    rec = {"id": o.id, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **({"section": o.section} if o.section else {}), **({"note": o.note} if o.note else {})}
    snap["handled"] = ([h for h in snap.get("handled") or [] if h.get("id") != o.id] + [rec])[-20:]
    if (snap.get("change") or {}).get("id") in (o.id, None):
        snap.pop("change", None)
    write_snapshot(o.snapshot, snap)
    print(json.dumps(rec))


def cmd_done(o):
    """End a rescan on a page served locally, where no publish clears its mark: the page, which reloads when
    the snapshot changes, then shows it finished. A page change ends with scan.py handled instead."""
    snap = json.loads(Path(o.snapshot).read_text(encoding="utf-8"))
    ended = snap.pop("rescan", None) is not None
    write_snapshot(o.snapshot, snap)
    print(json.dumps({"ended": ["rescan"] if ended else []}))


def cmd_publish(o):
    """The files a republish sends: every file under root, at its path relative to root, whose hash differs
    from the one recorded at the last publish, and null for each recorded file root no longer has, since a
    publish keeps the files it leaves out. Records the new hashes in the snapshot's scan.published. First it
    rewrites each U+FFFD in a .js, .mjs, .cjs, .json or .css file as an escape (see escape_replacement_chars),
    listed under `escaped`, and lists other files that still hold one under `unescaped`; a dry run writes
    nothing but hashes what a real run would send."""
    root = Path(o.root)
    snap = json.loads(Path(o.snapshot).read_text(encoding='utf-8'))
    scan = snap.setdefault("scan", {})
    before = scan.get("published") or {}
    now, escaped, unescaped = {}, {}, {}
    for f in sorted(root.rglob("*")):
        rel = f.relative_to(root).as_posix()
        if f.is_file() and rel != "index.html" and not any(part.startswith(".") for part in f.relative_to(root).parts):
            raw = f.read_bytes()
            data, n = escape_replacement_chars(raw, f.suffix)
            if n:
                escaped[rel] = n
                if not o.dry_run:
                    f.write_bytes(data)
            elif FFFD in raw:
                unescaped[rel] = raw.count(FFFD)
            now[rel] = hashlib.sha256(data).hexdigest()[:16]
    files = {p: str(root / p) for p, h in now.items() if before.get(p) != h}
    files.update({p: None for p in before if p not in now})
    if not o.dry_run:
        scan["published"] = now
        snap.pop("rescan", None); snap.pop("change", None)
        write_snapshot(Path(o.snapshot), snap)
    print(json.dumps({"send": len([v for v in files.values() if v]), "remove": len([v for v in files.values() if v is None]),
                      "unchanged": len(now) - len([p for p in files if p in now]), "firstPublish": not before,
                      **({"escaped": escaped} if escaped else {}), **({"unescaped": unescaped} if unescaped else {}),
                      "files": files}, indent=1))


# How each kind of text file spells U+FFFD as an escape that means the same character.
FFFD_ESCAPES = {".js": "\\uFFFD", ".mjs": "\\uFFFD", ".cjs": "\\uFFFD", ".json": "\\uFFFD", ".css": "\\FFFD "}
FFFD = "\ufffd".encode()


def escape_replacement_chars(data, suffix):
    """A built script, stylesheet or JSON file's bytes with each literal U+FFFD rewritten as an escape, and how many.
    The Artifact tool refuses a file holding U+FFFD, the mark of a botched decode, but bundlers emit it
    legitimately, such as in a sanitizer's replacement string. In valid JavaScript or JSON it can sit only
    inside a string, template, regex or comment, where the escape means the same character. The one value it
    changes is a tagged template's raw text, such as String.raw's, which keeps the escape's spelling; bundles
    ship such a character as text to show, not to tag. A U+FFFD right after a backslash would turn into a
    literal backslash and text, so a file holding one is left as it is, to be reported as unescaped."""
    esc = FFFD_ESCAPES.get(suffix)
    n = data.count(FFFD)
    if esc is None or not n or b"\\" + FFFD in data:
        return data, 0
    return data.replace(FFFD, esc.encode()), n


# ---- components -----------------------------------------------------------------------------------------

EXPORT_RE = re.compile(r"^export (?:default )?(?:function|const) ([A-Z]\w*)", re.M)
DECL_RE = re.compile(r"^(export )?(?:default )?(?:async )?(?:function|const|let|class) (\w+)", re.M)
TOP_RE = re.compile(r"^(?:export )?(?:default )?(?:async )?(?:function|const|let|type|interface|class|enum) ", re.M)


def lead(text, at):
    """Where the declaration at `at` begins, counting the comment lines and blank lines just above it."""
    lines = text[:at].split("\n")[:-1]
    keep = len(lines)
    while keep and re.match(r"\s*(//|/\*|\*|$)", lines[keep - 1]):
        keep -= 1
    return len("\n".join(lines[:keep])) + (1 if keep else 0)


def bodies(text):
    """Each exported component's source: from its export to the next top-level declaration, plus the file's
    unexported helpers it uses, which often hold the JSX it draws."""
    # Each declaration owns the doc comment above it, so editing one component's comment changes only that one.
    starts = [lead(text, m.start()) for m in TOP_RE.finditer(text)] + [len(text)]
    decls = {}
    for m in DECL_RE.finditer(text):
        nxt = next(x for x in starts if x > m.start())
        decls[m.group(2)] = (bool(m.group(1)), text[lead(text, m.start()):nxt])
    out = {}
    for name, (exported, own) in decls.items():
        if not exported or not name[0].isupper() or name.isupper():
            continue
        parts, seen, todo = [own], {name}, [own]
        while todo:
            for w in set(re.findall(r"[A-Za-z_]\w*", todo.pop())):
                if w in decls and w not in seen and not decls[w][0]:
                    seen.add(w); parts.append(decls[w][1]); todo.append(decls[w][1])
        out[name] = "\n".join(parts)
    return out


def cmd_components(o):
    print(json.dumps(components(o), indent=1))


def components(o):
    """The PR's new and changed components (each one whose own source changed, not every export of a changed
    file), which of the others each draws (JSX use, not imports), and how many levels of them sit beneath it,
    so the canvas can run bottom-up."""
    root = o.frontend.rstrip("/") + "/"
    files = [f for f in changed(o.repo, o.base, o.head) if f.startswith(root) and f.endswith(".tsx")
             and not re.search(r"\.(test|spec|catalog|stories)\.tsx$", f)
             # The catalog's own support code stages components; it isn't one of the product's.
             and not re.search(r"(^|/)catalog/", f[len(root):])]
    comps, unchanged = {}, []
    for f in files:
        head = bodies(git(o.repo, "show", f"{o.head}:{f}", check=False))
        base = bodies(git(o.repo, "show", f"{o.base}:{f}", check=False))
        for name, body in head.items():
            if base.get(name) == body:
                unchanged.append(name)
                continue
            comps[name] = {"file": f[len(root):], "status": "changed" if name in base else "new", "madeOf": [], "usedIn": [], "_body": body}
    names = set(comps) | set(unchanged)
    for name, c in comps.items():
        c["madeOf"] = sorted(n for n in comps if n != name and re.search(rf"<{n}[\s/>]", c["_body"]))
        c["drawsUnchanged"] = sorted(n for n in unchanged if n != name and re.search(rf"<{n}[\s/>]", c["_body"]))
    for name, c in comps.items():
        for n in c["madeOf"]:
            comps[n]["usedIn"].append(name)
    depth = {}
    def level(n, seen=()):
        if n in depth: return depth[n]
        if n in seen: return 0
        depth[n] = 1 + max((level(m, seen + (n,)) for m in comps[n]["madeOf"]), default=-1)
        return depth[n]
    for n in comps:
        comps[n]["level"] = level(n)
        del comps[n]["_body"]
    removed = [f[len(root):] for f in git(o.repo, "diff", "--name-only", "--diff-filter=D", f"{o.base}..{o.head}").splitlines()
               if f.startswith(root) and f.endswith(".tsx")]
    return {"components": dict(sorted(comps.items(), key=lambda kv: (kv[1]["level"], kv[1]["file"]))),
            "unchangedInChangedFiles": sorted(unchanged), "removedFiles": removed}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--repo", required=True)
    common.add_argument("--base"); common.add_argument("--head")
    common.add_argument("--migrations", default="**/migrations/*.sql", help="glob of migration files, relative to the repository")
    common.add_argument("--catalog", default="", help="the catalog's folder, from .fabrica/5k-pr-review/settings.yaml")
    common.add_argument("--generated", default=r"generated|\.gen\.|/bindings/", help="regex for generated files")
    p = sub.add_parser("changes", parents=[common]); p.add_argument("--since", help="the head the canvas was last built from")
    p = sub.add_parser("checkout", parents=[common]); p.add_argument("--dir", required=True); p.add_argument("--ref", required=True); p.add_argument("--no-install", action="store_true")
    p = sub.add_parser("schema", parents=[common]); p.add_argument("--format", choices=["goose", "plain"], default="plain")
    p.add_argument("--out", required=True); p.add_argument("--prefix", default="pr_review"); p.add_argument("--setup", help="SQL to run before the migrations, such as roles they grant to")
    p.add_argument("--all", action="store_true", help="include unchanged tables")
    p.add_argument("--rebuild", action="store_true", help="rebuild both databases even when their migrations didn't change")
    sub.add_parser("stats", parents=[common])
    p = sub.add_parser("components", parents=[common]); p.add_argument("--frontend", default="frontend", help="the frontend's folder, which paths are given relative to")
    p = sub.add_parser("deadcode", parents=[common]); p.add_argument("--base-dir", required=True); p.add_argument("--head-dir", required=True)
    p.add_argument("--knip-config"); p.add_argument("--go-dir"); p.add_argument("--go-tags"); p.add_argument("--goos")
    p.add_argument("--skip-knip", action="store_true"); p.add_argument("--skip-go", action="store_true")
    p.add_argument("--cache", help="a folder to keep each tree's findings in, by commit, so an unmoved base isn't run again")
    p = sub.add_parser("duplicates", parents=[common]); p.add_argument("--within", nargs="*", help="folders to search, relative to the repository, such as frontend")
    p.add_argument("--tree", help="a checkout of the head, to find copied blocks with jscpd"); p.add_argument("--min-tokens", type=int, default=40)
    p.add_argument("--similarity", type=float, default=0.6, help="how alike two class lists must be to count as copies: the weight of the classes they share over all their classes, rarer classes weighing more")
    p.add_argument("--min-classes", type=int, default=5, help="the fewest classes a list needs to count as a style definition")
    p.add_argument("--max-hits", type=int, default=25); p.add_argument("--max-places", type=int, default=12)
    p = sub.add_parser("rescan", parents=[common]); p.add_argument("--snapshot", required=True); p.add_argument("--out", required=True, help="a folder for the steps' outputs")
    p.add_argument("--frontend", help="the frontend's folder, to list components"); p.add_argument("--migrations-format", choices=["goose", "plain"], help="diff the schema too, with migrations in this format")
    p.add_argument("--prefix", default="pr_review"); p.add_argument("--setup"); p.add_argument("--all", action="store_true"); p.add_argument("--rebuild", action="store_true")
    p = sub.add_parser("verify", parents=[common]); p.add_argument("--snapshot", required=True)
    p.add_argument("--schema-diff", help="schema-diff.json from scan.py schema --all at the head"); p.add_argument("--frontend", help="the frontend's folder, to check components")
    p.add_argument("--props", help="props.cjs output at the head, keyed by component")
    p = sub.add_parser("history", parents=[common]); p.add_argument("--snapshot", required=True)
    p = sub.add_parser("blast", parents=[common]); p.add_argument("--max-files", type=int, default=15, help="the most changed files to list by dependents")
    p = sub.add_parser("blast-level"); p.add_argument("--snapshot", required=True)
    p = sub.add_parser("arch-diff", parents=[common]); p.add_argument("--paths", nargs="*", help="part folder paths to count files and lines for")
    p = sub.add_parser("started"); p.add_argument("--snapshot", required=True); p.add_argument("--note", help="a few words on what the rescan will do")
    p.add_argument("--change", metavar="REQUEST", help="mark a page change the reader asked for, quoting the request, instead of a rescan")
    p.add_argument("--id", help="with --change, the request id the page's message gives")
    p = sub.add_parser("progress"); p.add_argument("--snapshot", required=True); p.add_argument("--step", required=True, help="what the agent is doing now, as a sentence")
    p.add_argument("--change", action="store_true", help="log the running page change, not a rescan")
    p = sub.add_parser("wait"); p.add_argument("--snapshot", required=True); p.add_argument("--timeout", type=float, default=600, help="seconds to wait before exiting 3")
    p = sub.add_parser("done"); p.add_argument("--snapshot", required=True)
    p = sub.add_parser("handled"); p.add_argument("--snapshot", required=True); p.add_argument("--id", required=True, help="the request id the page's message gives")
    p.add_argument("--section", help="the custom section the request added or changed"); p.add_argument("--note", help="why nothing changed, or what was left out")
    p = sub.add_parser("snapshot"); p.add_argument("--page", required=True, help="a page render.py wrote"); p.add_argument("--out", required=True)
    p = sub.add_parser("publish"); p.add_argument("--root", required=True, help="the folder holding the page's files at their published paths")
    p.add_argument("--snapshot", required=True); p.add_argument("--dry-run", action="store_true")
    o = ap.parse_args()
    {"changes": cmd_changes, "checkout": cmd_checkout, "schema": cmd_schema, "stats": cmd_stats, "deadcode": cmd_deadcode, "components": cmd_components, "duplicates": cmd_duplicates,
     "blast": cmd_blast, "blast-level": cmd_blast_level, "arch-diff": cmd_arch_diff,
     "snapshot": cmd_snapshot, "history": cmd_history, "rescan": cmd_rescan, "verify": cmd_verify, "started": cmd_started, "progress": cmd_progress, "wait": cmd_wait, "done": cmd_done, "handled": cmd_handled, "publish": cmd_publish}[o.cmd](o)


if __name__ == "__main__":
    main()
