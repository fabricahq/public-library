#!/usr/bin/env python3
"""The mechanical half of a 5k retro: the window it covers, the agent sessions in that window, the turns in them,
and checks on the snapshot before it is rendered and saved.

Usage:
  retro.py window  --repo DIR [--first-window 2d] [--until ISO]
  retro.py collect --repo DIR --since ISO [--until ISO] [--name NAME] [--sources claude,codex,gemini]
                   [--session ID ...] [--events FILE ...] [--claude-dir DIR] [--codex-dir DIR] [--gemini-dir DIR]
                   --out SESSIONS.jsonl
  retro.py turns   --sessions SESSIONS.jsonl [--out TURNS.json]
  retro.py verify  --snapshot SNAPSHOT.json
  retro.py save    --repo DIR --snapshot SNAPSHOT.json [--force]

Each command prints JSON. Retros are saved in the repository under .fabrica/5k-retro/retros/, so the next one
covers what happened since.
"""
import argparse
import datetime as dt
import glob
import hashlib
import html
import json
import os
import pathlib
import re
import sys

RETROS = pathlib.Path('.fabrica') / '5k-retro' / 'retros'
SOURCES = ('claude', 'codex', 'gemini')
SECTIONS = ('bottleneck', 'feedback', 'trust', 'nuance', 'verification', 'rules', 'sinceLast')
FINDING_SECTIONS = ('bottleneck', 'trust', 'nuance', 'verification', 'rules')
STAGES = ('shape', 'plan', 'build', 'verify', 'validate', 'merge')
LAYERS = ('codebase', 'static', 'verification', 'prose', 'human')
VERDICTS = ('creative', 'should', 'unclear')
RADIUS = ('foundational', 'significant', 'local', 'unrated')
SEVERITY = ('high', 'medium', 'low')
SEGMENT_KINDS = ('agent', 'human', 'wait')
SINCE_STATUS = ('held', 'recurred', 'new')


# ---------- time ----------

def parse_time(s):
    """An ISO 8601 time, or epoch seconds or milliseconds, as an aware UTC datetime; None when it can't be read."""
    if s is None or s == '':
        return None
    if isinstance(s, (int, float)):
        return dt.datetime.fromtimestamp(s / 1000 if s > 1e11 else s, dt.timezone.utc)
    s = str(s).strip()
    if s.endswith('Z'):
        s = s[:-1] + '+00:00'
    # Python before 3.11 reads at most six fractional digits.
    s = re.sub(r'(\.\d{6})\d+', r'\1', s)
    try:
        t = dt.datetime.fromisoformat(s)
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def iso(t):
    return t.astimezone(dt.timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def parse_span(s):
    """'2d', '36h' or '90m' as a timedelta."""
    m = re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*([dhm])\s*', str(s))
    if not m:
        raise ValueError(f'cannot read the span {s!r}; write it like 2d, 36h or 90m')
    n, unit = float(m.group(1)), m.group(2)
    return dt.timedelta(days=n) if unit == 'd' else dt.timedelta(hours=n) if unit == 'h' else dt.timedelta(minutes=n)


# ---------- window ----------

def saved_retros(repo):
    """Saved retros, oldest first, by the end of the window each covered."""
    out = []
    for p in sorted((pathlib.Path(repo) / RETROS).glob('*.json')):
        try:
            until = parse_time(json.loads(p.read_text()).get('retro', {}).get('until'))
        except (OSError, ValueError):
            continue
        if until:
            out.append((until, p))
    return sorted(out)


def cmd_window(a):
    until = parse_time(a.until) if a.until else dt.datetime.now(dt.timezone.utc)
    if until is None:
        raise SystemExit(f'cannot read --until {a.until!r}')
    before = [(u, p) for u, p in saved_retros(a.repo) if u < until]
    if before:
        u, p = before[-1]
        return {'since': iso(u), 'until': iso(until), 'previous': str(p.relative_to(a.repo)), 'first': False}
    return {'since': iso(until - parse_span(a.first_window)), 'until': iso(until), 'previous': None, 'first': True,
            'firstWindow': a.first_window}


# ---------- reading transcripts ----------

SYSTEM_BLOCK = re.compile(r'<(system-reminder|session-context|relay|coordinator-relay|untrusted-uploads)\b[^>]*>.*?</\1[^>]*>', re.S)
WAKE = re.compile(r'<wake\b', re.S)
WAKE_MESSAGE = re.compile(r'<message\b([^>]*)>(.*?)</message>', re.S)
COMMAND = re.compile(r'<command-name>(.*?)</command-name>.*?(?:<command-args>(.*?)</command-args>)?', re.S)
NOT_HUMAN = ('<local-command-stdout>', '<local-command-stderr>', 'Caveat: The messages below', '[Request interrupted',
             '<environment_context>', '<user_instructions>', '# AGENTS.md instructions', '<permissions instructions>',
             '<turn_aborted>', '<agent-message', '<task-notification', '<command-message>', '<bash-input>', '<bash-stdout>')


def human_text(raw):
    """What a person typed, from a user message's text; '' when the message is the harness's, not a person's.

    A project thread delivers the person's words inside a <wake> block, as a <message from="human">; when the wake
    marks one message trigger="true", the others are earlier context and are left out.
    """
    if not isinstance(raw, str):
        return ''
    text = raw.strip()
    if WAKE.search(text):
        human = [(attrs, body) for attrs, body in WAKE_MESSAGE.findall(text) if re.search(r'\bfrom="human"', attrs)]
        # A wake can carry earlier messages as context; only the one that triggered it is new.
        triggered = [(attrs, body) for attrs, body in human if re.search(r'\btrigger="true"', attrs)]
        said = [html.unescape(body).strip() for attrs, body in (triggered or human)]
        return '\n\n'.join(s for s in said if s)
    m = COMMAND.search(text)
    if m and text.startswith('<command'):
        return ' '.join(x for x in (m.group(1).strip(), (m.group(2) or '').strip()) if x)
    text = SYSTEM_BLOCK.sub('', text).strip()
    if not text or any(text.startswith(p) for p in NOT_HUMAN):
        return ''
    return text


def blocks(content):
    """A message's content as a list of blocks, whether it came as a string or a list."""
    if isinstance(content, str):
        return [{'type': 'text', 'text': content}]
    return [b for b in content or [] if isinstance(b, dict)]


def reply_from_tool(b):
    """A tool call that speaks to the person, such as posting a message in a project thread, as its text."""
    name = str(b.get('name', ''))
    if name.endswith('post_message') or name.endswith('reply'):
        inp = b.get('input') or {}
        if isinstance(inp, dict) and isinstance(inp.get('text'), str):
            return inp['text']
    return None


def anthropic_events(source, session, title, kind, message, at, cwd):
    """Events from one Anthropic-format message: what a person typed, or the agent's replies and tool calls."""
    out = []
    role = kind if kind in ('user', 'assistant') else message.get('role')
    for b in blocks(message.get('content')):
        t = b.get('type')
        if role == 'user' and t == 'text':
            text = human_text(b.get('text'))
            if text:
                out.append({'role': 'human', 'kind': 'message', 'text': text})
        elif role == 'assistant' and t == 'text' and str(b.get('text', '')).strip():
            out.append({'role': 'agent', 'kind': 'message', 'text': b['text'].strip()})
        elif role == 'assistant' and t == 'tool_use':
            said = reply_from_tool(b)
            out.append({'role': 'agent', 'kind': 'message', 'text': said} if said else {'role': 'agent', 'kind': 'tool', 'text': str(b.get('name', ''))})
        elif role == 'user' and t == 'tool_result':
            out.append({'role': 'agent', 'kind': 'tool', 'text': ''})
    for e in out:
        e.update(source=source, session=session, title=title, at=iso(at), cwd=cwd)
    return out


def read_jsonl(path):
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        yield json.loads(line)
                    except ValueError:
                        continue
    except OSError:
        return


def claude_sessions(root):
    """Claude Code keeps one JSONL file per session under ~/.claude/projects/<project>/."""
    for path in sorted(glob.glob(os.path.join(root, '*', '*.jsonl'))):
        events, cwds, title = [], set(), ''
        session = pathlib.Path(path).stem
        for o in read_jsonl(path):
            if o.get('type') == 'summary' and o.get('summary') and not title:
                title = o['summary']
            if o.get('isSidechain'):
                continue
            att = o.get('attachment') if o.get('type') == 'attachment' else None
            if isinstance(att, dict) and att.get('type') == 'queued_command':
                # A message the person sent while the agent was still working.
                at, text = parse_time(o.get('timestamp')), human_text(att.get('prompt'))
                if at and text:
                    events.append({'role': 'human', 'kind': 'message', 'text': text, 'source': 'claude', 'queued': True,
                                   'session': o.get('sessionId') or session, 'title': '', 'at': iso(at), 'cwd': o.get('cwd', '')})
                continue
            if o.get('type') not in ('user', 'assistant'):
                continue
            if o.get('cwd'):
                cwds.add(o['cwd'])
            at = parse_time(o.get('timestamp'))
            if not at or (o.get('type') == 'user' and o.get('isMeta')):
                continue
            events += anthropic_events('claude', o.get('sessionId') or session, '', o['type'], o.get('message') or {}, at, o.get('cwd', ''))
        yield session, title, cwds, events


def codex_sessions(root):
    """Codex keeps one rollout JSONL file per session under ~/.codex/sessions/YYYY/MM/DD/."""
    for path in sorted(glob.glob(os.path.join(root, '**', 'rollout-*.jsonl'), recursive=True)):
        rows = list(read_jsonl(path))
        session, cwds, events = pathlib.Path(path).stem, set(), []
        has_user_events = any(r.get('type') == 'event_msg' and (r.get('payload') or {}).get('type') == 'user_message' for r in rows)
        for r in rows:
            p, at = r.get('payload') or {}, parse_time(r.get('timestamp'))
            if r.get('type') == 'session_meta':
                session = p.get('id') or session
                if p.get('cwd'):
                    cwds.add(p['cwd'])
                continue
            if r.get('type') == 'turn_context' and p.get('cwd'):
                cwds.add(p['cwd'])
            if not at:
                continue
            e = None
            if r.get('type') == 'event_msg' and p.get('type') == 'user_message':
                text = human_text(p.get('message'))
                e = {'role': 'human', 'kind': 'message', 'text': text} if text else None
            elif r.get('type') == 'event_msg' and p.get('type') == 'agent_message' and p.get('message'):
                e = {'role': 'agent', 'kind': 'message', 'text': p['message'].strip()}
            elif r.get('type') == 'response_item' and p.get('type') in ('function_call', 'local_shell_call', 'custom_tool_call'):
                e = {'role': 'agent', 'kind': 'tool', 'text': str(p.get('name') or p.get('type'))}
            elif r.get('type') == 'response_item' and p.get('type') == 'message' and not has_user_events and p.get('role') == 'user':
                text = human_text('\n'.join(c.get('text', '') for c in p.get('content') or [] if isinstance(c, dict)))
                e = {'role': 'human', 'kind': 'message', 'text': text} if text else None
            if e:
                e.update(source='codex', session=session, title='', at=iso(at), cwd='')
                events.append(e)
        yield session, '', cwds, events


def gemini_sessions(root, repo_paths):
    """Gemini CLI keeps chats under ~/.gemini/tmp/<project hash>/chats/, hashing the project's absolute path."""
    hashes = {hashlib.sha256(str(p).encode()).hexdigest() for p in repo_paths}
    for path in sorted(glob.glob(os.path.join(root, 'tmp', '*', 'chats', '*.json'))):
        try:
            o = json.loads(pathlib.Path(path).read_text())
        except (OSError, ValueError):
            continue
        folder = pathlib.Path(path).parent.parent.name
        matched = o.get('projectHash') in hashes or folder in hashes
        session, events = o.get('sessionId') or pathlib.Path(path).stem, []
        for m in o.get('messages') or []:
            at = parse_time(m.get('timestamp'))
            if not at:
                continue
            start = len(events)
            content = m.get('content')
            text = content if isinstance(content, str) else '\n'.join(c.get('text', '') for c in content or [] if isinstance(c, dict))
            if m.get('type') == 'user':
                text = human_text(text)
                if text:
                    events.append({'role': 'human', 'kind': 'message', 'text': text})
            elif m.get('type') in ('gemini', 'model', 'assistant'):
                for call in m.get('toolCalls') or []:
                    events.append({'role': 'agent', 'kind': 'tool', 'text': str(call.get('name', ''))})
                if text.strip():
                    events.append({'role': 'agent', 'kind': 'message', 'text': text.strip()})
            else:
                continue
            for e in events[start:]:
                e.update(source='gemini', session=session, title='', at=iso(at), cwd='')
        yield session, '', ({'(project hash matched)'} if matched else set()), events


def event_pages(path):
    """Pages a Claude Code Remote list_events call returned, saved as JSON or JSON lines, as one list of events."""
    text = pathlib.Path(path).read_text()
    try:
        docs = [json.loads(text)]
    except ValueError:
        docs = [json.loads(l) for l in text.splitlines() if l.strip()]
    out = []
    for d in docs:
        for page in (d if isinstance(d, list) else [d]):
            if isinstance(page, dict) and 'ccr' in page:
                page = page['ccr']
            if isinstance(page, dict) and isinstance(page.get('data'), list):
                out += page['data']
            elif isinstance(page, dict):
                out.append(page)
    return out


def cloud_session(path):
    """A cloud session, such as a claude.ai project thread, read from its saved list_events pages."""
    session, events = pathlib.Path(path).stem, []
    for ev in event_pages(path):
        for kind in ('user', 'assistant'):
            body = ev.get(kind)
            if not isinstance(body, dict):
                continue
            msg = body.get('message') or (body.get('internal_anthropic_catchall') or {}).get('message') or {}
            inner = body.get('internal_anthropic_catchall') or body
            at = parse_time(inner.get('timestamp') or ev.get('created_at'))
            if at and msg:
                events += anthropic_events('cloud', session, '', kind, msg, at, '')
    return session, events


def in_repo(cwds, names, paths):
    for c in cwds:
        if c == '(project hash matched)':
            return True
        p = pathlib.PurePath(c)
        if any(str(p) == str(r) or str(p).startswith(str(r) + os.sep) for r in paths):
            return True
        if names & set(p.parts):
            return True
    return False


def dedupe(events):
    """Drop the second record of a message the person queued while the agent worked: Claude Code records it once as
    queued and again when it is delivered. Two ordinary messages with the same words are both kept, since a person
    repeating a correction is what a retro looks for."""
    out, seen = [], {}
    for e in events:
        if e['role'] == 'human' and not e.get('context'):
            key, at = (e['source'], e['session'], e['text']), parse_time(e['at'])
            prev = seen.get(key)
            if prev and (at - prev[0]).total_seconds() < 600 and (prev[1] or e.get('queued')):
                continue
            seen[key] = (at, bool(e.get('queued')))
        out.append(e)
    for e in out:
        e.pop('queued', None)
    return out


def window_events(events, since, until):
    """A session's events inside the window. When the window opens partway through a turn, the person's message
    that started it comes first, marked as context and dated at the window's start, so the agent's work after the
    start still belongs to a turn; context messages aren't counted as messages from the person."""
    events = sorted(events, key=lambda e: e['at'])
    inside = [e for e in events if since <= parse_time(e['at']) <= until]
    if inside and inside[0]['role'] == 'agent':
        before = [e for e in events if parse_time(e['at']) < since and e['role'] == 'human']
        if before:
            inside.insert(0, {**before[-1], 'at': iso(since), 'context': True})
    return inside


def cmd_collect(a):
    since, until = parse_time(a.since), parse_time(a.until) if a.until else dt.datetime.now(dt.timezone.utc)
    if not since or not until:
        raise SystemExit('cannot read --since or --until')
    repo = pathlib.Path(a.repo).resolve()
    names, paths = set(a.name or [repo.name]), [repo]
    wanted = set(a.session or [])
    sources = [s.strip() for s in a.sources.split(',') if s.strip()]
    bad = [s for s in sources if s not in SOURCES]
    if bad:
        raise SystemExit(f'unknown sources {bad}; choose from {", ".join(SOURCES)}')
    readers = {
        'claude': lambda: claude_sessions(os.path.expanduser(a.claude_dir)),
        'codex': lambda: codex_sessions(os.path.expanduser(a.codex_dir)),
        'gemini': lambda: gemini_sessions(os.path.expanduser(a.gemini_dir), paths),
    }
    kept, summary = [], {}
    for src in sources:
        s = summary.setdefault(src, {'sessions': 0, 'humanMessages': 0})
        for session, title, cwds, events in readers[src]():
            if not (session in wanted or in_repo(cwds, names, paths)):
                continue
            inside = window_events(events, since, until)
            if not any(e['role'] == 'human' for e in inside):
                continue
            for e in inside:
                e['title'] = e['title'] or title
            kept += inside
            s['sessions'] += 1
    for path in a.events or []:
        session, events = cloud_session(path)
        inside = window_events(events, since, until)
        s = summary.setdefault('cloud', {'sessions': 0, 'humanMessages': 0})
        if any(e['role'] == 'human' for e in inside):
            kept += inside
            s['sessions'] += 1
    kept.sort(key=lambda e: (e['session'], e['at']))
    kept = dedupe(kept)
    for src, s in summary.items():
        s['humanMessages'] = sum(e['role'] == 'human' and not e.get('context') and e['source'] == src for e in kept)
    with open(a.out, 'w') as f:
        for e in kept:
            f.write(json.dumps(e, ensure_ascii=False) + '\n')
    return {'since': iso(since), 'until': iso(until), 'out': a.out, 'events': len(kept), 'sources': summary}


# ---------- turns ----------

def cmd_turns(a):
    """Each message a person sent starts a turn. The agent works from it until its last event before the next
    message; the gap from that last event to the next message is time the work waited on the person. A turn started
    before the window (a context message) counts the agent's work from the window's start, and isn't a message from
    the person in this window."""
    by_session = {}
    for e in read_jsonl(a.sessions):
        by_session.setdefault((e['source'], e['session']), []).append(e)
    sessions, totals = [], {'agentSeconds': 0, 'waitSeconds': 0, 'humanMessages': 0, 'sessions': 0}
    for (source, session), events in sorted(by_session.items()):
        events.sort(key=lambda e: e['at'])
        turns, cur = [], None
        for e in events:
            at = parse_time(e['at'])
            if e['role'] == 'human':
                last = cur['lastAgent'] if cur else None
                wait = (at - last).total_seconds() if cur and last else 0
                if cur:
                    cur['waitAfter'] = max(0, wait)
                cur = {'humanAt': at, 'text': e['text'], 'lastAgent': None, 'replies': [], 'tools': 0, 'waitAfter': None, 'context': bool(e.get('context'))}
                turns.append(cur)
            elif cur:
                cur['lastAgent'] = at
                if e['kind'] == 'message':
                    cur['replies'].append(e['text'])
                else:
                    cur['tools'] += 1
        rows = []
        for t in turns:
            agent = (t['lastAgent'] - t['humanAt']).total_seconds() if t['lastAgent'] else 0
            rows.append({'humanAt': iso(t['humanAt']), 'said': t['text'][:600], 'agentSeconds': round(max(0, agent)),
                         'agentEnd': iso(t['lastAgent']) if t['lastAgent'] else None, 'tools': t['tools'],
                         'lastReply': (t['replies'][-1][:600] if t['replies'] else ''),
                         'waitAfterSeconds': None if t['waitAfter'] is None else round(t['waitAfter']),
                         **({'context': True} if t['context'] else {})})
        agent_s = sum(r['agentSeconds'] for r in rows)
        wait_s = sum(r['waitAfterSeconds'] or 0 for r in rows)
        sessions.append({'source': source, 'session': session, 'title': events[0].get('title', ''),
                         'start': events[0]['at'], 'end': events[-1]['at'], 'agentSeconds': agent_s, 'waitSeconds': wait_s, 'turns': rows})
        totals['agentSeconds'] += agent_s
        totals['waitSeconds'] += wait_s
        totals['humanMessages'] += sum(not r.get('context') for r in rows)
        totals['sessions'] += 1
    out = {'totals': totals, 'sessions': sessions}
    if a.out:
        pathlib.Path(a.out).write_text(json.dumps(out, indent=2, ensure_ascii=False))
        return {'out': a.out, 'totals': totals}
    return out


# ---------- verify ----------

def check(problems, cond, msg):
    if not cond:
        problems.append(msg)


def verify_snapshot(d):
    """What a retro snapshot gets wrong, as a list of plain sentences; empty when it can be rendered and saved."""
    p = []
    check(p, d.get('schemaVersion') == 1, 'schemaVersion must be 1')
    r = d.get('retro') or {}
    for k in ('repo', 'since', 'until'):
        check(p, r.get(k), f'retro.{k} is missing')
    since, until = parse_time(r.get('since')), parse_time(r.get('until'))
    check(p, not (since and until) or since < until, 'retro.since must be before retro.until')
    check(p, any(k in d for k in SECTIONS), 'the snapshot has no sections')
    th = (d.get('settings') or {}).get('waitThresholds')
    if th is not None:
        try:
            yellow, red = parse_span(th.get('yellow', '2h')), parse_span(th.get('red', '8h'))
            check(p, yellow < red, 'settings.waitThresholds: yellow must be shorter than red')
        except (ValueError, AttributeError) as e:
            p.append(f'settings.waitThresholds: {e}')
    ids = {}

    def item(section, it, kind):
        i = it.get('id')
        check(p, i, f'a {kind} in {section} has no id')
        if i:
            check(p, i not in ids, f'id {i} is used twice')
            ids[i] = section

    fb = (d.get('feedback') or {}).get('items') or []
    for it in fb:
        item('feedback', it, 'feedback item')
        check(p, it.get('verdict') in VERDICTS, f'feedback {it.get("id")}: verdict {it.get("verdict")!r} must be one of {", ".join(VERDICTS)}')
        check(p, it.get('quote'), f'feedback {it.get("id")}: quote what the person said')
        check(p, it.get('why'), f'feedback {it.get("id")}: say why it got that verdict')
    for it in (d.get('trust') or {}).get('items') or []:
        item('trust', it, 'trust item')
        check(p, it.get('layer') in LAYERS, f'trust {it.get("id")}: layer {it.get("layer")!r} must be one of {", ".join(LAYERS)}')
        check(p, it.get('fix'), f'trust {it.get("id")}: name the fix')
        if it.get('layer') not in ('codebase', None):
            check(p, it.get('whyNotHigher'), f'trust {it.get("id")}: whyNotHigher must say why a higher layer of the pyramid does not work')
    for it in (d.get('nuance') or {}).get('items') or []:
        item('nuance', it, 'nuance point')
        rad = it.get('blastRadius', 'unrated')
        check(p, rad in RADIUS, f'nuance {it.get("id")}: blastRadius {rad!r} must be one of {", ".join(RADIUS)}')
        if rad != 'unrated':
            check(p, it.get('evidence'), f'nuance {it.get("id")}: a {rad} blast radius needs evidence, or rate it unrated')
        check(p, it.get('chose'), f'nuance {it.get("id")}: say what the agent chose')
    for it in (d.get('verification') or {}).get('updates') or []:
        item('verification', it, 'verification update')
        for k in ('feature', 'found', 'change'):
            check(p, it.get(k), f'verification {it.get("id")}: {k} is missing')
        check(p, it.get('status') in ('done', 'todo'), f'verification {it.get("id")}: status {it.get("status")!r} must be done or todo')
    for it in (d.get('rules') or {}).get('edits') or []:
        item('rules', it, 'rule or skill edit')
    for it in (d.get('sinceLast') or {}).get('classes') or []:
        check(p, it.get('status') in SINCE_STATUS, f'sinceLast "{it.get("title")}": status must be one of {", ".join(SINCE_STATUS)}')
    b = d.get('bottleneck')
    if b:
        names = [s.get('id') for s in b.get('stages') or []]
        for s in b.get('stages') or []:
            check(p, s.get('id') in STAGES, f'bottleneck stage {s.get("id")!r} must be one of {", ".join(STAGES)}')
            for k in ('agentHours', 'humanHours', 'waitHours'):
                check(p, (s.get(k) or 0) >= 0, f'bottleneck stage {s.get("id")}: {k} cannot be negative')
        c = b.get('constraint') or {}
        check(p, not c or c.get('stage') in names, 'bottleneck.constraint.stage must name one of the stages shown')
        check(p, not c or c.get('evidence'), 'bottleneck.constraint needs its evidence')
        for lane in b.get('lanes') or []:
            for seg in lane.get('segments') or []:
                st, en = parse_time(seg.get('start')), parse_time(seg.get('end'))
                check(p, st and en and st <= en, f'lane {lane.get("id")}: a segment needs a start before its end')
                check(p, seg.get('kind') in SEGMENT_KINDS, f'lane {lane.get("id")}: segment kind must be one of {", ".join(SEGMENT_KINDS)}')
                check(p, seg.get('stage') in STAGES, f'lane {lane.get("id")}: segment stage must be one of {", ".join(STAGES)}')
    finding_ids = set()
    for f in d.get('findings') or []:
        fid = f.get('id')
        check(p, fid, 'a finding has no id')
        if fid:
            check(p, fid not in ids and fid not in finding_ids, f'id {fid} is used twice')
            finding_ids.add(fid)
        check(p, f.get('section') in FINDING_SECTIONS, f'finding {fid}: section must be one of {", ".join(FINDING_SECTIONS)}')
        check(p, f.get('severity') in SEVERITY, f'finding {fid}: severity must be one of {", ".join(SEVERITY)}')
        check(p, f.get('title') and f.get('handoff'), f'finding {fid}: needs a title and a handoff')
        if f.get('layer') is not None:
            check(p, f['layer'] in LAYERS, f'finding {fid}: layer must be one of {", ".join(LAYERS)}')
        for ref in f.get('from') or []:
            check(p, ref in ids or ref == 'constraint', f'finding {fid}: from names {ref}, which no section has')
    for it in fb:
        if it.get('trust'):
            check(p, ids.get(it['trust']) == 'trust', f'feedback {it.get("id")}: trust names {it["trust"]}, which is not a trust item')
    return p


def cmd_verify(a):
    d = json.loads(pathlib.Path(a.snapshot).read_text())
    problems = verify_snapshot(d)
    return {'ok': not problems, 'problems': problems}


def cmd_save(a):
    d = json.loads(pathlib.Path(a.snapshot).read_text())
    problems = verify_snapshot(d)
    if problems:
        return {'ok': False, 'problems': problems}
    until = parse_time(d['retro']['until'])
    dest = pathlib.Path(a.repo) / RETROS / (until.strftime('%Y-%m-%dT%H%MZ') + '.json')
    if dest.exists() and not a.force:
        return {'ok': False, 'problems': [f'{dest} exists; pass --force to replace it']}
    dest.parent.mkdir(parents=True, exist_ok=True)
    d.pop('renderedAt', None)
    dest.write_text(json.dumps(d, indent=2, ensure_ascii=False) + '\n')
    return {'ok': True, 'saved': str(dest)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    w = sub.add_parser('window')
    w.add_argument('--repo', default='.')
    w.add_argument('--first-window', default='2d')
    w.add_argument('--until')
    c = sub.add_parser('collect')
    c.add_argument('--repo', default='.')
    c.add_argument('--since', required=True)
    c.add_argument('--until')
    c.add_argument('--name', action='append', help="a folder name that marks the repository in a session's working directory; defaults to the repository folder's name")
    c.add_argument('--sources', default=','.join(SOURCES))
    c.add_argument('--session', action='append', help='a session to include whatever its working directory')
    c.add_argument('--events', action='append', help='a file of list_events pages for one cloud session, named for it')
    c.add_argument('--claude-dir', default='~/.claude/projects')
    c.add_argument('--codex-dir', default='~/.codex/sessions')
    c.add_argument('--gemini-dir', default='~/.gemini')
    c.add_argument('--out', required=True)
    t = sub.add_parser('turns')
    t.add_argument('--sessions', required=True)
    t.add_argument('--out')
    v = sub.add_parser('verify')
    v.add_argument('--snapshot', required=True)
    s = sub.add_parser('save')
    s.add_argument('--repo', default='.')
    s.add_argument('--snapshot', required=True)
    s.add_argument('--force', action='store_true')
    a = ap.parse_args(argv)
    try:
        out = {'window': cmd_window, 'collect': cmd_collect, 'turns': cmd_turns, 'verify': cmd_verify, 'save': cmd_save}[a.cmd](a)
    except ValueError as e:
        print(json.dumps({'ok': False, 'problems': [str(e)]}))
        return 1
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0 if out.get('ok', True) else 1


if __name__ == '__main__':
    sys.exit(main())
