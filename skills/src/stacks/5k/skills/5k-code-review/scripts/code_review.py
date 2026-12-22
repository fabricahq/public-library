#!/usr/bin/env python3
"""Run a panel of reviewer sessions on a change, synthesize their findings, and show progress live.

Each reviewer is a separate headless Claude Code (`claude -p`), Codex (`codex exec`), or Antigravity (`agy`) session with
read-only tools. The panel writes everything to a run directory: state.json (what the live page
polls), each reviewer's prompt, event log, and findings, the synthesis, and a standalone report.html.
"""
import argparse
import base64
import concurrent.futures
import datetime
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SKILL = Path(__file__).resolve().parent.parent
PAGE = SKILL / 'assets' / 'panel.html'
ROSTER = SKILL / 'panel.json'
# A repository customizes its panel here: panel.yaml picks and orders the reviewers, and reviewers/<name>.md
# replaces, extends, or adds a reviewer's focus prompt. Read from the checkout the command runs in, never from
# a pull request under review, so a change can't rewrite the panel that judges it.
CONFIG_DIR = Path('.fabrica') / '5k-code-review'
# An organization's shared settings: the same folder layout, at 5k-code-review/ in the organization's settings
# repository, <owner>/.fabrica unless the person picked another one (or none) in Settings.
ORG_CONFIG_PATH = '5k-code-review'
ORG_REPO_NAME = '.fabrica'
USER_SETTINGS = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / '5k-code-review' / 'settings.json'
ORG_CACHE = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache') / '5k-code-review' / 'org'
HARNESSES = ('claude-code', 'codex', 'antigravity')
ANTIGRAVITY_TIERED_MODELS = ('gemini-4-neon', 'gemini-4-carbon', 'gemini-helium', 'gemini-4-hydrogen')
# Host tools such as T3 Code set these to isolate their own Antigravity session, which hides the user's `agy login`.
ANTIGRAVITY_SANDBOX_ENV = ('GEMINI_HOME', 'AGY_CLI_FORCE_FILE_TOKEN_STORAGE', 'AGY_ACP_FORCE_FILE_TOKEN_STORAGE')
NEW_REVIEWER_AGENT = {'harness': 'claude-code', 'model': 'claude-opus-5-6', 'effort': 'high'}
# A finding's severity follows from its impact and likelihood (prompts/severity.md has the same table), so the
# same facts get the same severity whichever reviewer rated them. Critical and high block merging.
IMPACTS = ('severe', 'significant', 'minor', 'cosmetic')
LIKELIHOODS = ('common', 'uncommon', 'rare')
SEVERITY_TABLE = {
    'severe': ('critical', 'high', 'medium'),
    'significant': ('high', 'medium', 'low'),
    'minor': ('medium', 'low', 'low'),
    'cosmetic': ('low', 'low', 'low'),
}
SEVERITIES = ('critical', 'high', 'medium', 'low')
BLOCKING = ('critical', 'high')
CATEGORIES = ('defect', 'policy', 'negligible-likelihood')
CHECK_RESULTS = ('met', 'not-met', 'partly', 'unverified')
REVIEW_VERDICTS = ('pass', 'concerns', 'blocking')
SYNTHESIS_VERDICTS = ('ready', 'fix-first', 'needs-decision')
# Claude sessions read untrusted text (the diff, a pull request's description, the files it adds), so they
# get file-reading tools only: no shell, no project settings or hooks, no MCP servers. The run directory
# holds the patch and the base versions of changed files, so reviewers need no Git commands.
# Codex sessions can run shell commands, inside a sandbox that blocks writes and network access; that is
# an accepted risk. --claude-only gives the stricter no-shell setup for untrusted pull requests.
CLAUDE_TOOLS = ['Read', 'Grep', 'Glob']
# Walkthroughs are different: they run the change's code to record a video, so they get a shell and can write
# files, inside the run's temporary worktree. They run only when a repository opts in, and never on a pull
# request from a fork unless the person passes --allow-run.
WALKTHROUGH_TOOLS = ['Read', 'Grep', 'Glob', 'Bash', 'Write', 'Edit']
WALKTHROUGH_DENIED = ['WebFetch', 'WebSearch', 'Agent', 'Task']
RECORD_CHOICES = ('off', 'blocking', 'all')
WALKTHROUGH_OUTCOMES = ('reproduced', 'not-reproduced', 'not-reachable')
VIDEO_TYPES = {'.webm': 'video/webm', '.mp4': 'video/mp4'}
CLAUDE_DENIED = ['Bash', 'Edit', 'Write', 'NotebookEdit', 'WebFetch', 'WebSearch', 'Agent', 'Task']


class PanelError(Exception):
    """A problem the person running the panel can fix, reported without a traceback."""


# ---------------------------------------------------------------------------------------------
# Pure helpers: parsing and validating what sessions return.

def extract_json(text):
    """Return the JSON object a session ended its reply with.

    Sessions are asked for one fenced ```json block; take the last one, else the last balanced
    top-level object in the text.
    """
    if not text:
        raise ValueError('the session returned no text')
    fenced = re.findall(r'^```[^\n`]*\n(.*?)\n```[ \t]*$', text, re.S | re.M)
    for block in reversed(fenced):
        try:
            value = json.loads(block)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    decoder = json.JSONDecoder()
    found = None
    index = text.find('{')
    while index != -1:
        try:
            value, end = decoder.raw_decode(text, index)
        except json.JSONDecodeError:
            index = text.find('{', index + 1)
            continue
        if isinstance(value, dict):
            found = value
        index = text.find('{', end)
    if found is None:
        raise ValueError('the reply has no JSON object')
    return found


def _require(condition, message, problems):
    if not condition:
        problems.append(message)


def _check_finding(finding, where, problems):
    if not isinstance(finding, dict):
        problems.append(f'{where} is not an object')
        return
    for key in ('id', 'category', 'title', 'body', 'severity_reason'):
        _require(isinstance(finding.get(key), str) and finding[key].strip(), f'{where}.{key} must be a non-empty string', problems)
    _require(finding.get('impact') in IMPACTS, f'{where}.impact must be one of {", ".join(IMPACTS)}', problems)
    _require(finding.get('likelihood') in LIKELIHOODS, f'{where}.likelihood must be one of {", ".join(LIKELIHOODS)}', problems)
    _require(finding.get('category') in CATEGORIES, f'{where}.category must be one of {", ".join(CATEGORIES)}', problems)
    for key in ('file', 'line', 'fix'):
        if key in finding:
            _require(finding[key] is None or isinstance(finding[key], str), f'{where}.{key} must be a string or null', problems)
    rule = finding.get('rule')
    if rule is not None:
        _require(isinstance(rule, dict) and isinstance(rule.get('id'), str) and rule['id'].strip()
                 and isinstance(rule.get('quote'), str) and rule['quote'].strip()
                 and (rule.get('file') is None or isinstance(rule.get('file'), str)),
                 f'{where}.rule must be null or an object with id and quote strings and a file string or null', problems)


def validate_review(value):
    """Return the list of ways a reviewer's JSON breaks the reviewer contract (empty when valid)."""
    problems = []
    if not isinstance(value, dict):
        return ['the reply is not a JSON object']
    _require(value.get('verdict') in REVIEW_VERDICTS, f'verdict must be one of {", ".join(REVIEW_VERDICTS)}', problems)
    _require(isinstance(value.get('summary'), str) and value['summary'].strip(), 'summary must be a non-empty string', problems)
    findings = value.get('findings')
    _require(isinstance(findings, list), 'findings must be a list', problems)
    for index, finding in enumerate(findings if isinstance(findings, list) else []):
        _check_finding(finding, f'findings[{index}]', problems)
    _check_unique_ids(findings, problems)
    _check_items(value, 'unverified', ('claim', 'reason'), problems)
    _check_items(value, 'checks', ('check', 'result'), problems)
    for index, check in enumerate(value.get('checks') if isinstance(value.get('checks'), list) else []):
        if isinstance(check, dict):
            _require(check.get('result') in CHECK_RESULTS, f'checks[{index}].result must be one of {", ".join(CHECK_RESULTS)}', problems)
    _require(len(value.get('summary') or '') <= 400, 'summary must be under 400 characters; put the detail in checks and findings', problems)
    return problems


def _check_unique_ids(findings, problems):
    ids = [f.get('id') for f in findings if isinstance(f, dict)] if isinstance(findings, list) else []
    repeated = sorted({i for i in ids if isinstance(i, str) and ids.count(i) > 1})
    _require(not repeated, 'finding ids must be unique; repeated: ' + ', '.join(repeated), problems)


def _check_items(value, key, fields, problems):
    items = value.get(key, [])
    if not isinstance(items, list):
        problems.append(f'{key} must be a list')
        return
    for index, item in enumerate(items):
        for field in fields:
            _require(isinstance(item, dict) and isinstance(item.get(field), str) and item[field].strip(),
                     f'{key}[{index}].{field} must be a non-empty string', problems)


CONCLUSION_KINDS = ('fix', 'decide', 'check', 'note')


def _check_conclusion(item, where, ids, problems):
    if not isinstance(item, dict):
        _require(False, f'{where} must be an object with kind, headline, detail, and findings', problems)
        return
    _require(set(item) <= {'kind', 'headline', 'detail', 'findings'}, f"{where} has unknown keys; use kind, headline, detail, and findings", problems)
    _require(item.get('kind') in CONCLUSION_KINDS, f"{where}.kind must be one of {', '.join(CONCLUSION_KINDS)}", problems)
    headline = item.get('headline')
    _require(isinstance(headline, str) and headline.strip() and len(headline) <= 60, f'{where}.headline must be a few words under 60 characters', problems)
    detail = item.get('detail')
    _require(detail is None or (isinstance(detail, str) and len(detail) <= 200), f'{where}.detail must be one sentence under 200 characters, or null', problems)
    refs = item.get('findings', [])
    _require(isinstance(refs, list) and all(isinstance(r, str) for r in refs), f'{where}.findings must list finding IDs such as "S1"', problems)
    for ref in refs if isinstance(refs, list) else []:
        _require(ref in ids, f'{where}.findings names {ref!r}, which is not one of your findings', problems)


def conclusion_line(item):
    """One conclusion as a Markdown list item; earlier runs wrote plain strings."""
    if isinstance(item, str):
        return f'- {item}'
    refs = f" ({', '.join(item.get('findings') or [])})" if item.get('findings') else ''
    detail = f" {item['detail']}" if item.get('detail') else ''
    return f"- **{item['kind'].capitalize()}:** {item['headline']}.{detail}{refs}"


def validate_synthesis(value, reviews):
    """Return the list of ways the synthesis JSON breaks its contract (empty when valid).

    `reviews` maps each reviewer that reported to its review. Every reviewer finding must end up either
    merged into a synthesis finding or dropped with a reason, so nothing a reviewer raised goes missing.
    """
    known = {f'{name}:{f["id"]}' for name, review in reviews.items() for f in review.get('findings', [])}
    accounted = set()
    seen = []
    problems = []
    if not isinstance(value, dict):
        return ['the reply is not a JSON object']
    _require(value.get('verdict') in SYNTHESIS_VERDICTS, f'verdict must be one of {", ".join(SYNTHESIS_VERDICTS)}', problems)
    _require(isinstance(value.get('summary'), str) and value['summary'].strip(), 'summary must be a non-empty string', problems)
    findings = value.get('findings')
    _require(isinstance(findings, list), 'findings must be a list', problems)
    for index, finding in enumerate(findings if isinstance(findings, list) else []):
        where = f'findings[{index}]'
        _check_finding(finding, where, problems)
        merges = finding.get('merges') if isinstance(finding, dict) else None
        _require(isinstance(merges, list) and merges, f'{where}.merges must list the reviewer findings it covers, as "reviewer:F1"', problems)
        for ref in merges if isinstance(merges, list) else []:
            valid = isinstance(ref, str) and ref in known
            _require(valid, f'{where}.merges names {ref!r}, which is not a reviewer finding in the reports', problems)
            if valid:
                accounted.add(ref)
                seen.append(ref)
    _check_unique_ids(findings, problems)
    _require(len(value.get('summary') or '') <= 600, 'summary must be under 600 characters; put the detail in findings and questions', problems)
    conclusions = value.get('conclusions')
    _require(isinstance(conclusions, list) and 1 <= len(conclusions) <= 5, 'conclusions must list one to five conclusions', problems)
    ids = {f.get('id') for f in findings if isinstance(f, dict)} if isinstance(findings, list) else set()
    for index, item in enumerate(conclusions if isinstance(conclusions, list) else []):
        _check_conclusion(item, f'conclusions[{index}]', ids, problems)
    _check_items(value, 'dropped', ('reviewer', 'finding', 'reason'), problems)
    for item in value.get('dropped') if isinstance(value.get('dropped'), list) else []:
        if isinstance(item, dict):
            ref = f"{item.get('reviewer')}:{item.get('finding')}"
            _require(ref in known, f'dropped names {ref!r}, which is not a reviewer finding in the reports', problems)
            accounted.add(ref)
            seen.append(ref)
    repeated = sorted({ref for ref in seen if seen.count(ref) > 1})
    _require(not repeated, 'each reviewer finding belongs in exactly one finding\'s merges or in dropped; listed more than once: '
             + ', '.join(repeated[:10]), problems)
    missing = sorted(known - accounted)
    _require(not missing, 'every reviewer finding must be merged into a finding or dropped with a reason; missing: ' + ', '.join(missing[:10]), problems)
    _check_items(value, 'questions', ('question',), problems)
    questions = value.get('questions') if isinstance(value.get('questions'), list) else []
    for index, question in enumerate(questions):
        _require(isinstance(question, dict) and isinstance(question.get('blocking'), bool),
                 f'questions[{index}].blocking must be true or false', problems)
    blocking_question = any(isinstance(q, dict) and q.get('blocking') is True for q in questions)
    if isinstance(findings, list):
        blocking = any(isinstance(f, dict) and severity_of(f) in BLOCKING for f in findings)
        verdict = value.get('verdict')
        _require(not (verdict == 'ready' and blocking), "verdict can't be 'ready' while a finding is critical or high", problems)
        _require(not (verdict == 'fix-first' and not blocking), "verdict 'fix-first' needs a critical or high finding", problems)
        _require(not (verdict == 'needs-decision' and not blocking_question),
                 "verdict 'needs-decision' needs at least one blocking question", problems)
        _require(not (verdict == 'ready' and blocking_question), "verdict can't be 'ready' while a question is blocking", problems)
    return problems


def severity_of(finding):
    """The severity the table gives a finding's impact and likelihood, or None when either is missing."""
    row = SEVERITY_TABLE.get(finding.get('impact'))
    likelihood = finding.get('likelihood')
    return row[LIKELIHOODS.index(likelihood)] if row and likelihood in LIKELIHOODS else None


def apply_severity(findings):
    """Set each finding's severity from its impact and likelihood, replacing any severity a session wrote."""
    for finding in findings:
        if isinstance(finding, dict):
            finding['severity'] = severity_of(finding)


def normalize_synthesis(value):
    """Derive each synthesis finding's severity, and its raised_by from the reviewer findings it merges."""
    if isinstance(value, dict) and isinstance(value.get('findings'), list):
        apply_severity(value['findings'])
    for finding in value.get('findings', []) if isinstance(value, dict) and isinstance(value.get('findings'), list) else []:
        if isinstance(finding, dict) and isinstance(finding.get('merges'), list):
            names = [ref.split(':', 1)[0] for ref in finding['merges'] if isinstance(ref, str)]
            finding['raised_by'] = list(dict.fromkeys(names))
    return value


def normalize(value):
    """Fix what the script can decide itself instead of asking a session again.

    A whole-number line becomes a string, each finding's severity follows from its impact and likelihood, and a
    reviewer's verdict follows from those severities.
    """
    if not isinstance(value, dict) or not isinstance(value.get('findings'), list):
        return value
    findings = value['findings']
    for finding in findings:
        if isinstance(finding, dict) and isinstance(finding.get('line'), int):
            finding['line'] = str(finding['line'])
    apply_severity(findings)
    if value.get('verdict') in REVIEW_VERDICTS:
        if any(isinstance(f, dict) and f.get('severity') in BLOCKING for f in findings):
            value['verdict'] = 'blocking'
        else:
            value['verdict'] = 'concerns' if findings else 'pass'
    return value


def summarize_tool_input(name, data):
    """A short label for what a session is doing, shown on its reviewer card."""
    if not isinstance(data, dict):
        return name
    for key in ('file_path', 'path', 'Path', 'DirectoryPath', 'SearchPath', 'pattern', 'Pattern', 'command', 'CommandLine', 'query', 'Query'):
        if isinstance(data.get(key), str):
            return f'{name} {data[key]}'[:160]
    return name


SIGNED_OUT = ('failed to authenticate', 'oauth', 'not logged in', 'invalid api key', 'please run /login', 'auth login')


def claude_failure(event):
    """Turn a failed `claude -p` result event into one line a person can act on."""
    detail = str(event.get('result') or '').strip()
    if any(word in detail.lower() for word in SIGNED_OUT):
        return 'Claude Code is not signed in; run `claude auth login`, then run the panel again'
    subtype = event.get('subtype')
    kind = subtype.replace('_', ' ') if subtype and subtype != 'success' else 'an error'
    return f'claude ended with {kind}: {detail}' if detail else f'claude ended with {kind}'


def claude_signed_in():
    """Return False only when `claude auth status` clearly reports no sign-in; None when it can't tell."""
    try:
        done = subprocess.run(['claude', 'auth', 'status'], capture_output=True, text=True, timeout=10,
                              stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    text = (done.stdout or '') + (done.stderr or '')
    try:
        data = json.loads(done.stdout)
    except (json.JSONDecodeError, TypeError):
        data = None
    if isinstance(data, dict) and 'loggedIn' in data:
        return bool(data['loggedIn'])
    if any(word in text.lower() for word in ('not logged in', 'not signed in', 'logged out')):
        return False
    return None


def claude_event(line, usage):
    """Read one stream-json line from `claude -p`; return (activity, result_text, session_id).

    `usage` is updated in place with token counts.
    """
    try:
        event = json.loads(line)
    except json.JSONDecodeError:
        return None, None, None
    kind = event.get('type')
    if kind == 'assistant':
        message = event.get('message') or {}
        activity = None
        for part in message.get('content') or []:
            if part.get('type') == 'tool_use':
                activity = summarize_tool_input(part.get('name', 'tool'), part.get('input'))
        return activity, None, event.get('session_id')
    if kind == 'result':
        totals = event.get('usage') or {}
        usage['input'] = sum(int(totals.get(key) or 0) for key in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens'))
        usage['cached'] = int(totals.get('cache_read_input_tokens') or 0)
        usage['output'] = int(totals.get('output_tokens') or 0)
        if isinstance(event.get('total_cost_usd'), (int, float)):
            usage['cost'] = float(event['total_cost_usd'])  # What Claude Code works out at API prices.
        if event.get('is_error') or event.get('subtype') not in (None, 'success'):
            raise RuntimeError(claude_failure(event))
        return None, event.get('result') or '', event.get('session_id')
    return None, None, event.get('session_id')


CODEX_MODEL_UNAVAILABLE = 'model not available to this Codex'
# How OpenAI refuses a model to Codex: the sign-in may not use it, or the Codex CLI is too old for it. An old CLI
# gets this for every current model, worded as "not supported when using Codex with a ChatGPT account".
CODEX_MODEL_MARKERS = (CODEX_MODEL_UNAVAILABLE, 'model_not_in_accessible_catalog', 'model_not_found',
                       'not supported when using Codex with a ChatGPT account')


def codex_model_unavailable(text):
    """Whether a Codex failure says OpenAI refused the requested model."""
    return any(marker in (text or '') for marker in CODEX_MODEL_MARKERS)


_codex = None


def codex_cli():
    """The `codex` the panel runs as (path, version), or (None, None) without one: the newest on PATH.

    A machine can hold several, such as a standalone install beside an old npm global, and which comes first
    depends on the shell. OpenAI refuses current models from an old CLI, so the panel takes the newest.

    Only an absolute PATH folder outside the repository under review counts. An empty or relative entry, or a
    folder inside the checkout, holds whatever the reviewed code puts there, and the panel runs none of it.
    """
    global _codex
    if _codex is None:
        top = subprocess.run(['git', 'rev-parse', '--show-toplevel'], capture_output=True, text=True).stdout.strip()
        repo = Path(top or '.').resolve()
        found = []
        for folder in os.environ.get('PATH', '').split(os.pathsep):
            path = shutil.which('codex', path=folder) if os.path.isabs(folder) else None
            if not path or Path(path).resolve().is_relative_to(repo) or Path(folder).resolve().is_relative_to(repo):
                continue
            if not any(os.path.samefile(path, other) for other, _ in found):
                found.append((path, codex_version(path)))
        path, version = max(found, key=lambda item: item[1] or (), default=(None, None))  # First on PATH wins a tie.
        _codex = (path, '.'.join(map(str, version)) if version else None)
    return _codex


def codex_version(path):
    """The version `path --version` reports as a tuple of numbers, or None when it doesn't say."""
    try:
        done = subprocess.run([path, '--version'], capture_output=True, text=True, errors='replace', timeout=10,
                              stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    # The line that names Codex, on either stream: a wrapper may print other versions, such as Node's, around it.
    match = re.search(r'^codex(?:-cli)?\s+v?(\d+)\.(\d+)\.(\d+)', done.stdout + '\n' + done.stderr, re.M | re.I)
    return tuple(map(int, match.groups())) if match and done.returncode == 0 else None


def codex_event(line, usage):
    """Read one --json line from `codex exec`; return (activity, final_text, thread_id)."""
    try:
        event = json.loads(line)
    except json.JSONDecodeError:
        return None, None, None
    kind = event.get('type', '')
    item = event.get('item') or {}
    if kind == 'thread.started':
        return None, None, event.get('thread_id')
    if kind == 'turn.completed':
        totals = event.get('usage') or {}
        usage['input'] = usage.get('input', 0) + int(totals.get('input_tokens') or 0)
        usage['cached'] = usage.get('cached', 0) + int(totals.get('cached_input_tokens') or 0)
        usage['output'] = usage.get('output', 0) + int(totals.get('output_tokens') or 0)
    if kind in ('turn.failed', 'error'):
        error = event.get('error') or {}
        message = error.get('message') or event.get('message') or line.strip()
        if codex_model_unavailable(line):
            message = f'{CODEX_MODEL_UNAVAILABLE}: {message}'
        raise RuntimeError(f'codex failed: {message}')
    if kind == 'item.started' and item.get('type') == 'command_execution':
        return f"$ {item.get('command', '')}"[:160], None, None
    if kind == 'item.completed' and item.get('type') == 'agent_message':
        return None, item.get('text'), None
    return None, None, None


_agy = None
_agy_strip_env = False


def antigravity_cli():
    """The `agy` CLI outside the repository under review, or None when not installed."""
    global _agy
    if _agy is None:
        top = subprocess.run(['git', 'rev-parse', '--show-toplevel'], capture_output=True, text=True).stdout.strip()
        repo = Path(top or '.').resolve()
        found = None
        for folder in os.environ.get('PATH', '').split(os.pathsep):
            path = shutil.which('agy', path=folder) if os.path.isabs(folder) else None
            if not path or Path(path).resolve().is_relative_to(repo) or Path(folder).resolve().is_relative_to(repo):
                continue
            found = path
            break
        _agy = found or ''
    return _agy or None


def antigravity_session_env():
    """Environment for `agy` subprocesses: None to inherit, or os.environ without host sandbox overrides."""
    if not _agy_strip_env:
        return None
    return {k: v for k, v in os.environ.items() if k not in ANTIGRAVITY_SANDBOX_ENV}


def antigravity_signed_in(path=None):
    """Return True when `agy login --status` reports an active sign-in, False when signed out, None if unknown.

    If the inherited environment has host sandbox overrides (such as GEMINI_HOME from T3 Code) and reports
    signed out, retry without those overrides so the user's normal `agy login` session is used.
    """
    global _agy_strip_env
    _agy_strip_env = False
    agy = path or antigravity_cli()
    if not agy:
        return False
    try:
        done = subprocess.run([agy, 'login', '--status'], capture_output=True, text=True, timeout=10,
                              stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode == 0:
        return True
    if any(key in os.environ for key in ANTIGRAVITY_SANDBOX_ENV):
        clean = {k: v for k, v in os.environ.items() if k not in ANTIGRAVITY_SANDBOX_ENV}
        try:
            retry = subprocess.run([agy, 'login', '--status'], capture_output=True, text=True, timeout=10,
                                   stdin=subprocess.DEVNULL, env=clean)
        except (OSError, subprocess.SubprocessError):
            return None
        if retry.returncode == 0:
            _agy_strip_env = True
            return True
    return False


def antigravity_model(model, effort):
    """Turn a panel.json model + effort into the (slug, effort_flag) Antigravity CLI accepts."""
    if model in ANTIGRAVITY_TIERED_MODELS:
        tier = 'medium' if effort in (None, '', 'default') else effort
        return f'{model}-{tier}', None
    return model, (effort if effort not in (None, '', 'default') else None)


def antigravity_event(line, usage):
    """Read one --output-format stream-json line from `agy`; return (activity, final_text, conversation_id)."""
    try:
        event = json.loads(line)
    except json.JSONDecodeError:
        return None, None, None
    kind = event.get('event')
    if kind == 'init':
        return None, None, event.get('conversation_id')
    if kind == 'step_update':
        step = event.get('step_update') or {}
        conv_id = step.get('conversation_id') or event.get('conversation_id')
        if step.get('step_type') == 'tool' and step.get('state') == 'DONE':
            info = step.get('tool_info') or {}
            name = step.get('tool_name') or info.get('name') or 'tool'
            return summarize_tool_input(name, info.get('parameters')), None, conv_id
        return None, None, conv_id
    if kind == 'result':
        result = event.get('result') or {}
        totals = result.get('usage') or {}
        usage['input'] = int(totals.get('input_tokens') or 0)
        usage['cached'] = int(totals.get('cache_read_tokens') or 0)
        usage['output'] = int(totals.get('output_tokens') or 0)
        conv_id = result.get('conversation_id') or event.get('conversation_id')
        status = result.get('status')
        if status and status != 'SUCCESS':
            detail = str(result.get('error') or '').strip()
            raise RuntimeError(f'antigravity failed ({status}): {detail}' if detail else f'antigravity failed ({status})')
        return None, result.get('response') or '', conv_id
    return None, None, None


# ---------------------------------------------------------------------------------------------
# Run state, shared with the live page.

MAX_STEPS = 500


def add_step(entry, seconds, activity):
    """Record one step of a session for the page's live activity view, keeping the latest MAX_STEPS."""
    steps = entry.setdefault('steps', [])
    steps.append({'t': seconds, 'text': activity})
    if len(steps) > MAX_STEPS:
        entry['steps_dropped'] = entry.get('steps_dropped', 0) + len(steps) - MAX_STEPS
        del steps[:len(steps) - MAX_STEPS]


class State:
    def __init__(self, path, data):
        self.path = path
        self.data = data
        self.lock = threading.Lock()
        self.version = 0
        self.served_version = None  # The version the live page last fetched; None until it fetches one.
        self.save()

    def update(self, change):
        with self.lock:
            change(self.data)
            self.data['updated_at'] = now()
            self.version += 1
            self._write()

    def save(self):
        with self.lock:
            self._write()

    def snapshot(self):
        with self.lock:
            return json.dumps(self.data, ensure_ascii=False)

    def serve_snapshot(self):
        with self.lock:
            self.served_version = self.version
            return json.dumps(self.data, ensure_ascii=False)

    def _write(self):
        fd, name = tempfile.mkstemp(dir=self.path.parent, prefix='.state-')
        with os.fdopen(fd, 'w') as stream:
            json.dump(self.data, stream, ensure_ascii=False, indent=2)
        os.replace(name, self.path)


def model_prices():
    """Each priced model's list prices in USD per million tokens, from panel.json."""
    return {m['id']: m['price'] for m in json.loads(ROSTER.read_text()).get('models', []) if isinstance(m.get('price'), dict)}


def price_usage(model, usage, prices):
    """Set a Codex session's API-equivalent cost from its tokens, or mark it unpriced when the model has no price.

    Codex reports tokens but no cost; its input count includes the cached input, which is billed at its own rate.
    """
    price = prices.get(model)
    if not price:
        usage['unpriced'] = 1
        return
    cached = min(usage.get('cached', 0), usage.get('input', 0))
    usage['cost'] = ((usage.get('input', 0) - cached) * price['input'] + cached * price.get('cached_input', price['input'])
                     + usage.get('output', 0) * price['output']) / 1_000_000


def add_usage(first, second):
    return {key: first.get(key, 0) + second.get(key, 0) for key in set(first) | set(second)}


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')


# ---------------------------------------------------------------------------------------------
# Git: what is being reviewed.

# Plain unified diffs whatever the person's Git configuration says (external diff tools, textconv, color).
DIFF = ['diff', '--no-ext-diff', '--no-textconv', '--no-color']


def git(args, cwd, check=True, env=None, raw=False):
    result = subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, errors='replace', env=env)
    if check and result.returncode != 0:
        raise PanelError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout if raw else result.stdout.strip()


def default_base(repo):
    ref = git(['symbolic-ref', '--quiet', 'refs/remotes/origin/HEAD'], repo, check=False)
    if ref:
        return ref.replace('refs/remotes/', '')
    for candidate in ('origin/main', 'origin/master', 'main', 'master'):
        if git(['rev-parse', '--verify', '--quiet', candidate], repo, check=False):
            return candidate
    raise PanelError('could not find a base branch; pass --base')


def snapshot_commit(repo):
    """Record the working tree, with uncommitted and new untracked files, as a commit on top of HEAD.

    It uses a temporary index, so the person's index, working tree, branches, and stash are untouched;
    the commit is unreferenced, and Git's garbage collection removes it later. Ignored files are left out.
    """
    with tempfile.TemporaryDirectory() as temp:
        env = {**os.environ, 'GIT_INDEX_FILE': str(Path(temp) / 'index'),
               'GIT_AUTHOR_NAME': '5k-code-review', 'GIT_AUTHOR_EMAIL': '5k-code-review@localhost',
               'GIT_COMMITTER_NAME': '5k-code-review', 'GIT_COMMITTER_EMAIL': '5k-code-review@localhost'}
        git(['read-tree', 'HEAD'], repo, env=env)
        git(['add', '--all'], repo, env=env)
        tree = git(['write-tree'], repo, env=env)
        return git(['commit-tree', tree, '-p', 'HEAD', '-m', '5k-code-review snapshot'], repo, env=env)


def github_repo(repo):
    """owner/name when origin is a GitHub repository, else None."""
    url = git(['remote', 'get-url', 'origin'], repo, check=False) or ''
    match = re.search(r'github\.com[:/]([^/]+/[^/]+?)(?:\.git)?/?$', url)
    return match.group(1) if match else None


def open_pull_request(repo):
    """The open pull request for the current branch, if gh can find one quickly; None otherwise."""
    if not shutil.which('gh'):
        return None
    try:
        result = subprocess.run(['gh', 'pr', 'view', '--json', 'number,title,url,state'], cwd=repo,
                                capture_output=True, text=True, timeout=10)
        pr = json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    return pr if pr and pr.get('state') == 'OPEN' else None


def prepare_target(args, repo, run_dir):
    """Return the target description and the worktree reviewers read code from.

    Both kinds of target come down to one commit range, merge_base..head, checked out in a worktree.
    """
    if args.pr:
        if not shutil.which('gh'):
            raise PanelError('--pr needs the GitHub CLI (gh), signed in')
        result = subprocess.run(
            ['gh', 'pr', 'view', str(args.pr), '--json', 'number,title,body,baseRefName,headRefOid,url,isCrossRepository'],
            cwd=repo, capture_output=True, text=True)
        if result.returncode != 0:
            raise PanelError(f'gh pr view {args.pr} failed: {result.stderr.strip()}')
        pr = json.loads(result.stdout)
        git(['fetch', '--quiet', 'origin', pr['baseRefName'], f"refs/pull/{pr['number']}/head"], repo)
        base, head = f"origin/{pr['baseRefName']}", pr['headRefOid']
        target = {'kind': 'pr', 'label': f"PR #{pr['number']}: {pr['title']}", 'url': pr['url'],
                  'description': pr.get('body') or '', 'number': pr['number'], 'title': pr['title'],
                  'cross_repo': bool(pr.get('isCrossRepository'))}
    else:
        base = args.base or default_base(repo)
        branch = git(['branch', '--show-current'], repo, check=False) or git(['rev-parse', '--short', 'HEAD'], repo)
        # Reviewers read a snapshot, so the person can keep working while the panel runs.
        head = snapshot_commit(repo)
        target = {'kind': 'local', 'label': f'{branch} against {base}', 'url': None, 'description': '', 'branch': branch}
        # A local review of a branch that has a pull request links to it, but still reviews the local snapshot.
        pr = open_pull_request(repo)
        if pr:
            target.update(url=pr['url'], number=pr['number'], title=pr['title'])
    merge_base = git(['merge-base', base, head], repo)
    worktree = run_dir / 'worktree'
    git(['worktree', 'add', '--quiet', '--detach', str(worktree), head], repo)
    log = git(['log', '--no-color', '--format=%h %s%n%n%b', f'{merge_base}..{head}'], repo)
    github = github_repo(repo)
    target.update(repo_name=github or repo.name, github=github, base=base, merge_base=merge_base, head=head, commits=log[:20_000],
                  diff_command=f'git diff {merge_base} {head}')
    return target, worktree, git([*DIFF, merge_base, head], repo, raw=True)


def changed_files(repo, target):
    names = git([*DIFF, '--name-only', '--no-renames', '-z', target['merge_base'], target['head']], repo, raw=True)
    return [name for name in names.split('\0') if name]


def without_generated(argv):
    """`argv` without any --generated option and its value."""
    kept, skip = [], False
    for arg in argv:
        if skip:
            skip = False
        elif arg == '--generated':
            skip = True
        elif not arg.startswith('--generated='):
            kept.append(arg)
    return kept


def context_markdown(target, files, stat, extra_context, note, generated=None):
    lines = [
        '# The change under review', '',
        f"- Target: {target['label']}",
        f"- Base: `{target['base']}` (merge base `{target['merge_base']}`)",
        f"- Head: `{target['head']}`" + (', a snapshot of the working tree including uncommitted and new files' if target['kind'] == 'local' else ''),
        f"- Patch: `{files['diff']}`. Where you can run Git, `{target['diff_command']}` in the working directory shows the same diff.",
        f"- Each changed file as it was at the merge base: under `{files['base']}/`, at its repository path.",
    ]
    if generated:
        lines.append(f"- Output the requester generated from the change: under `{generated}/`. The diff doesn't include it, "
                     'so read it as part of the change. The panel can\'t confirm it matches the head above; '
                     'where it contradicts the changed inputs, say so instead of trusting it.')
    lines += ['', '## Diff stat', '', '```', stat or '(empty)', '```']
    if extra_context:
        lines += ['', '## Spec, acceptance criteria, and decisions supplied by the requester', '', extra_context.strip()]
    if note:
        lines += ['', '## Note from the requester', '', note.strip()]
    # The change's author wrote these; they state intent but are not the requester's decisions.
    if target['description'].strip():
        lines += ['', '## Pull request description, written by the change\'s author', '', '```text',
                  target['description'].strip().replace('```', "'''"), '```']
    if target['commits'].strip():
        lines += ['', '## Commit messages, written by the change\'s author', '', '```text',
                  target['commits'].strip().replace('```', "'''"), '```']
    return '\n'.join(lines) + '\n'


# ---------------------------------------------------------------------------------------------
# Sessions.

class Session:
    """One headless agent session whose process group can be stopped from another thread."""

    def __init__(self, cancelled):
        self.cancelled = cancelled
        self.process = None
        self.timed_out = False
        self.lock = threading.RLock()  # Reentrant: Ctrl-C can call stop() on the thread that holds it.

    def run(self, command, prompt, cwd, log_path, timeout, on_line, env=None):
        with self.lock:
            if self.cancelled.is_set():
                raise RuntimeError('cancelled')
            self.process = subprocess.Popen(
                command, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1, start_new_session=True, env=env)
        timer = threading.Timer(timeout, self._time_out)
        timer.start()
        try:
            try:
                self.process.stdin.write(prompt)
                self.process.stdin.close()
            except BrokenPipeError:
                pass
            with log_path.open('a') as log:
                for line in self.process.stdout:
                    log.write(line)
                    log.flush()
                    on_line(line)
            code = self.process.wait()
        except BaseException:
            self.stop()
            raise
        finally:
            timer.cancel()
        if self.cancelled.is_set():
            raise RuntimeError('cancelled')
        if self.timed_out:
            raise RuntimeError(f'timed out after {timeout} seconds (--timeout)')
        return code

    def _time_out(self):
        self.timed_out = True
        self.stop()

    def stop(self):
        with self.lock:
            process = self.process
        if process and process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait(timeout=10)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass


_claude_help = None


def claude_supports(flag):
    """Whether this Claude Code's --help lists `flag`; older versions lack some hardening options."""
    global _claude_help
    if _claude_help is None:
        _claude_help = subprocess.run(['claude', '--help'], capture_output=True, text=True).stdout
    return flag in _claude_help


def claude_command(agent, run_dir, resume=None, read_dirs=()):
    command = ['claude', '-p', '--output-format', 'stream-json', '--verbose', '--model', agent['model'],
               '--strict-mcp-config', '--add-dir', str(run_dir)]
    for folder in read_dirs:  # Codex's read-only sandbox reads anywhere; Claude needs each folder named.
        command += ['--add-dir', str(folder)]
    # Layered, so each holds where the installed version lacks another: no project settings or hooks; only the
    # file tools exist; anything else is denied rather than asked about; and the deny list as a last layer.
    command += ['--setting-sources', 'user']
    walkthrough = agent.get('mode') == 'walkthrough'
    tools, denied = (WALKTHROUGH_TOOLS, WALKTHROUGH_DENIED) if walkthrough else (CLAUDE_TOOLS, CLAUDE_DENIED)
    if claude_supports('--restricted') and not walkthrough:
        command += ['--restricted']
    if claude_supports('--tools'):
        command += ['--tools', ','.join(tools)]
    if claude_supports('dontAsk'):
        command += ['--permission-mode', 'dontAsk']
    command += ['--allowedTools', *tools, '--disallowedTools', *denied]
    if agent.get('effort', 'default') != 'default':
        command += ['--effort', agent['effort']]
    if resume:
        command += ['--resume', resume]
    return command


def codex_command(agent, cwd, last_message):
    # No MCP servers from the person's Codex config, matching Claude's --strict-mcp-config.
    codex = codex_cli()[0]
    if not codex:  # Never the bare name: from the worktree, PATH could resolve it to a file of the reviewed code.
        raise RuntimeError('codex is not installed on PATH outside the repository under review')
    command = [codex, 'exec', '--json', '--skip-git-repo-check', '-s', 'read-only', '-C', str(cwd),
               '-c', 'mcp_servers={}', '-m', agent['model'], '-o', str(last_message)]
    if agent.get('effort', 'default') != 'default':
        command += ['-c', f"model_reasoning_effort=\"{agent['effort']}\""]
    return command + ['-']


def antigravity_command(agent, run_dir, code_dir, resume=None, read_dirs=()):
    agy = antigravity_cli()
    if not agy:  # Never the bare name: from the worktree, PATH could resolve it to a file of the reviewed code.
        raise RuntimeError('antigravity (agy) is not installed on PATH outside the repository under review')
    slug, effort_flag = antigravity_model(agent['model'], agent.get('effort', 'default'))
    read_allow = [f'read_file({Path(folder).resolve()})' for folder in (code_dir, run_dir, *read_dirs)]
    settings = {
        'agentMode': 'plan',
        'toolPermission': 'request-review',
        'permissions': {
            'allow': read_allow,
            'deny': ['write_file(*)', 'command(*)', 'read_url(*)', 'execute_url(*)', 'download_url(*)', 'mcp(*)'],
        },
    }
    command = [agy, '--mode', 'plan', '--disable-slash-commands', '--no-server',
               '--input-format', 'stream-json', '--output-format', 'stream-json',
               '--model', slug, '--settings', json.dumps(settings, separators=(',', ':')),
               '--add-dir', str(run_dir)]
    for folder in read_dirs:
        command += ['--add-dir', str(folder)]
    if effort_flag:
        command += ['--effort', effort_flag]
    if resume:
        command += ['--conversation', resume]
    return command


class Panel:
    """What every session in one run shares: where it runs, its limits, and how to stop it."""

    def __init__(self, run_dir, code_dir, state, timeout, retries, read_dirs=()):
        self.run_dir = run_dir
        self.code_dir = code_dir
        self.read_dirs = read_dirs
        self.state = state
        self.timeout = timeout
        self.retries = retries
        self.cancelled = threading.Event()
        self.sessions = []

    def cancel(self):
        self.cancelled.set()
        for session in list(self.sessions):
            session.stop()

    def run_agent(self, agent, prompt, folder, attempt, report, earlier, resume=None):
        """Run one session to completion; return (final_text, session_id, usage). Raises on failure.

        `earlier` is the usage of the stage's earlier attempts, which reports add this attempt's to.
        `resume` continues an earlier Claude session instead of starting a new one.
        """
        session = Session(self.cancelled)
        self.sessions.append(session)
        usage = {}
        final = {'text': None, 'id': None}
        log_path = folder / 'events.jsonl'
        (folder / f'prompt-{attempt}.md').write_text(prompt)
        stdin_text = prompt
        if agent['harness'] == 'claude-code':
            command, parse, last_message = claude_command(agent, self.run_dir, resume, self.read_dirs), claude_event, None
        elif agent['harness'] == 'antigravity':
            command = antigravity_command(agent, self.run_dir, self.code_dir, resume, self.read_dirs)
            parse, last_message = antigravity_event, None
            stdin_text = json.dumps({'event': 'user', 'message': {'content': prompt}}, ensure_ascii=False) + '\n'
        else:
            last_message = folder / f'last-message-{attempt}.txt'
            command, parse = codex_command(agent, self.code_dir, last_message), codex_event
        prices = model_prices() if agent['harness'] in ('codex', 'antigravity') else None
        (folder / f'command-{attempt}.json').write_text(json.dumps(command))  # How this session ran.

        def on_line(line):
            compact = line.replace(' ', '')
            if '"subtype":"init"' in compact:  # Claude's first event names the model it resolved.
                try:
                    report(None, None, json.loads(line).get('model'))
                except (json.JSONDecodeError, AttributeError):
                    pass
            elif '"event":"init"' in compact:  # Antigravity's first event may name the model it resolved.
                try:
                    report(None, None, (json.loads(line).get('init') or {}).get('model'))
                except (json.JSONDecodeError, AttributeError):
                    pass
            activity, text, ident = parse(line, usage)
            if prices is not None:
                price_usage(agent.get('model'), usage, prices)
            if ident and ident != final['id']:
                session_meta = {'harness': agent['harness'], 'id': ident, 'cwd': str(self.code_dir)}
                if agent['harness'] == 'antigravity' and _agy_strip_env:
                    stripped = [k for k in ANTIGRAVITY_SANDBOX_ENV if k in os.environ]
                    if stripped:
                        session_meta['unset_env'] = stripped
                report(None, None, session=session_meta)
            if ident:
                final['id'] = ident
            if text is not None:
                final['text'] = text
            if activity:
                usage['steps'] = usage.get('steps', 0) + 1
                activity = activity.replace(f'{self.code_dir}/', '').replace(f'{self.run_dir}/', '')
            report(activity, add_usage(earlier, usage))

        env = antigravity_session_env() if agent['harness'] == 'antigravity' else None
        code = session.run(command, stdin_text, self.code_dir, log_path, self.timeout, on_line, env=env)
        if last_message and last_message.exists():
            final['text'] = last_message.read_text() or final['text']
        if code != 0 and not final['text']:
            tail = log_path.read_text().strip().splitlines()[-3:]
            raise RuntimeError(f"{agent['harness']} exited with status {code}: {' | '.join(tail)[:400]}")
        return final['text'], final['id'], usage

    def run_until_valid(self, agent, prompt, validator, folder, report):
        """Run a session, and when its JSON breaks the contract, ask again with the problems quoted."""
        attempt = 0
        current, resume, totals = prompt, None, {}
        while True:
            attempt += 1
            text, ident, usage = self.run_agent(agent, current, folder, attempt, report, totals, resume)
            totals = add_usage(totals, usage)
            (folder / f'reply-{attempt}.md').write_text(text or '')
            try:
                value = normalize(extract_json(text))
                problems = validator(value)
            except ValueError as error:
                value, problems = None, [str(error)]
            if not problems:
                return value
            if attempt > self.retries:
                raise RuntimeError('invalid output: ' + '; '.join(problems[:5]))
            report(f'retrying: {problems[0]}'[:160], None)
            fix = ('Your reply did not meet the output contract:\n' + '\n'.join(f'- {p}' for p in problems) +
                   '\n\nReply again with only the corrected JSON object in one ```json block.')
            if agent['harness'] in ('claude-code', 'antigravity') and ident:
                current, resume = fix, ident  # A resumable session keeps its context, so it only needs the problems.
            else:  # A fresh session: give it the reply to correct rather than asking it to review again.
                current, resume = (prompt + '\n\n---\n\nYou already reviewed this change. Your reply was:\n\n'
                                   + (text or '(empty)') + '\n\n' + fix), None

    def run_stage(self, entry, agent, prompt, validator, folder, on_update=None):
        """Run one reviewer or the synthesis, keeping its entry in the run state current.

        `entry` picks the state entry from the run state. A failure ends this stage only, and is recorded.
        """
        folder.mkdir(parents=True, exist_ok=True)
        started = time.monotonic()

        def mutate(fn):
            def wrapped(data):
                fn(data)
                if on_update:
                    on_update(data)
            self.state.update(wrapped)

        def report(activity, usage, model=None, session=None):
            def change(data):
                if model:
                    entry(data)['served_model'] = model
                if session:
                    entry(data)['session'] = session  # Lets the page offer the command that reopens it.
                if activity:
                    entry(data)['activity'] = activity
                    add_step(entry(data), round(time.monotonic() - started), activity)
                if usage is not None:
                    entry(data)['usage'] = usage
            mutate(change)

        mutate(lambda data: entry(data).update(status='running', started_at=now(), prompt=prompt))
        try:
            result = self.run_until_valid(agent, prompt, validator, folder, report)
        except Exception as error:  # Any failure ends this stage only; the rest of the panel goes on.
            message = str(error) if isinstance(error, (RuntimeError, PanelError)) else f'{type(error).__name__}: {error}'
            (folder / 'error.txt').write_text(traceback.format_exc())
            status = 'cancelled' if self.cancelled.is_set() else 'failed'
            mutate(lambda data: entry(data).update(status=status, ended_at=now(), error=message, activity=None))
            return None
        (folder / 'result.json').write_text(json.dumps(result, indent=2, ensure_ascii=False))
        mutate(lambda data: entry(data).update(status='done', ended_at=now(), result=result, activity=None))
        return result


# ---------------------------------------------------------------------------------------------
# The panel.

def _scalar(text):
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in '"\'':
        return text[1:-1]
    return {'true': True, 'false': False}.get(text, text)


def _strip_comment(line):
    quote = None
    for index, char in enumerate(line):
        if quote:
            quote = None if char == quote else quote
        elif char in '"\'':
            quote = char
        elif char == '#' and (index == 0 or line[index - 1] in ' \t'):
            return line[:index]
    return line


def parse_yaml(text, where):
    """Parse the small YAML subset panel files use: `key: value`, and a key holding a list or a flat map.

    The skill runs on the Python standard library alone, so it reads this subset rather than full YAML,
    and names the line it can't read instead of guessing.
    """
    data, current = {}, None
    for number, raw in enumerate(text.splitlines(), 1):
        line = _strip_comment(raw).rstrip()
        if not line.strip():
            continue
        indented = line[0] in ' \t'
        stripped = line.strip()
        if not indented:
            key, sep, value = stripped.partition(':')
            if not sep or not re.fullmatch(r'[A-Za-z0-9_-]+', key.strip()):
                raise PanelError(f'{where}:{number}: expected "key: value"')
            key = key.strip()
            if value.strip():
                data[key], current = _scalar(value), None
            else:
                data[key], current = None, key
            continue
        if current is None:
            raise PanelError(f'{where}:{number}: indented line with no key above it')
        if stripped.startswith('- '):
            if data[current] is None:
                data[current] = []
            if not isinstance(data[current], list):
                raise PanelError(f'{where}:{number}: {current} mixes a list and a map')
            data[current].append(_scalar(stripped[2:]))
        else:
            key, sep, value = stripped.partition(':')
            if not sep or not value.strip():
                raise PanelError(f'{where}:{number}: expected "- item" or "key: value" under {current}')
            if data[current] is None:
                data[current] = {}
            if not isinstance(data[current], dict):
                raise PanelError(f'{where}:{number}: {current} mixes a list and a map')
            data[current][key.strip()] = _scalar(value)
    return data


def read_prompt_file(path):
    """Split a reviewer file into its front matter (settings) and its Markdown body (the focus prompt)."""
    text = path.read_text()
    match = re.match(r'---\n(.*?)\n---\n?(.*)', text, re.S)
    if not match:
        return {}, text.strip()
    return parse_yaml(match.group(1), str(path)), match.group(2).strip()


def _agent_with(agent, settings, where):
    agent = dict(agent)
    for key in ('harness', 'model', 'effort'):
        if settings.get(key) is not None:
            agent[key] = str(settings[key])
    if agent['harness'] not in HARNESSES:
        raise PanelError(f"{where}: harness must be one of {', '.join(HARNESSES)}")
    return agent


def spec_agents(spec):
    """The ordered list of model configs a reviewer runs (one for most reviewers; several for multi-model reviewers)."""
    agents = spec.get('agents')
    if isinstance(agents, list) and agents:
        return [dict(a) for a in agents]
    return [dict(spec['agent'])]


def model_label(model, models=None):
    """Human-readable label for a model ID, using panel.json's roster when available."""
    for entry in models or ():
        if entry.get('id') == model and entry.get('name'):
            return entry['name']
    text = str(model or '')
    match = re.match(r'^gemini-(?:[\d.]+-)?([a-z]+)(?:-(low|medium|high|xhigh|max))?$', text, re.I)
    if match:
        return f"Gemini {match.group(1).capitalize()}"
    match = re.match(r'^claude-([a-z]+)(?:-(\d+)(?:-(\d+))?)?$', text, re.I)
    if match:
        ver = f" {match.group(2)}{'.' + match.group(3) if match.group(3) else ''}" if match.group(2) else ''
        return match.group(1).capitalize() + ver
    return text


def aggregate_reviewer_results(session_entries, models=None):
    """Combine findings, checks, and unverified items from a multi-model reviewer without a synthesis session."""
    completed = [(index, s) for index, s in enumerate(session_entries, 1) if isinstance(s.get('result'), dict)]
    if not completed:
        return None
    findings, checks, unverified, summaries = [], [], [], []
    for slot, sub in completed:
        res = sub['result']
        agent = sub.get('agent') or {}
        model_id = sub.get('served_model') or agent.get('model') or ''
        harness = agent.get('harness') or ''
        label = model_label(model_id, models)
        for finding in res.get('findings') or []:
            findings.append({**finding, 'id': f'M{slot}-{finding["id"]}', 'model': model_id, 'harness': harness})
        for check in res.get('checks') or []:
            checks.append({**check, 'model': model_id, 'harness': harness})
        for item in res.get('unverified') or []:
            unverified.append({**item, 'model': model_id, 'harness': harness})
        if res.get('summary'):
            summaries.append((label, res['summary'].strip()))
    indexed = list(enumerate(findings))
    indexed.sort(key=lambda pair: (SEVERITIES.index(pair[1]['severity']) if pair[1].get('severity') in SEVERITIES else len(SEVERITIES), pair[0]))
    ordered = [finding for _, finding in indexed]
    verdict = 'blocking' if any(f.get('severity') in BLOCKING for f in ordered) else ('concerns' if ordered else 'pass')
    summary = summaries[0][1] if len(summaries) == 1 else ' | '.join(f'{label}: {text}' for label, text in summaries)
    return {'verdict': verdict, 'summary': summary, 'findings': ordered, 'checks': checks, 'unverified': unverified}


def sync_multi_reviewer(entry, models=None):
    """Keep a multi-model reviewer's top-level state in sync with its per-model sub-sessions."""
    sessions = entry.get('sessions') or []
    usage = {}
    for sub in sessions:
        usage = add_usage(usage, sub.get('usage') or {})
    entry['usage'] = usage
    starts = [s['started_at'] for s in sessions if s.get('started_at')]
    ends = [s['ended_at'] for s in sessions if s.get('ended_at')]
    if starts:
        entry['started_at'] = min(starts)
    active = [s for s in sessions if s.get('status') in ('queued', 'running')]
    if active:
        entry['status'] = 'running'
        parts = []
        for sub in active:
            if sub.get('activity'):
                label = model_label((sub.get('agent') or {}).get('model'), models)
                parts.append(f'{label}: {sub["activity"]}')
        entry['activity'] = ' · '.join(parts) or None
    else:
        entry['activity'] = None
        if ends:
            entry['ended_at'] = max(ends)
        done = [s for s in sessions if s.get('status') == 'done']
        cancelled = [s for s in sessions if s.get('status') == 'cancelled']
        failed = [s for s in sessions if s.get('status') == 'failed']
        if done:
            entry['status'] = 'done'
            entry['error'] = None
        elif cancelled:
            entry['status'] = 'cancelled'
            entry['error'] = cancelled[0].get('error') or 'cancelled'
        else:
            entry['status'] = 'failed'
            entry['error'] = '; '.join(f"{model_label((s.get('agent') or {}).get('model'), models)}: {s.get('error') or s.get('status')}" for s in failed) or 'all models failed'
    notes = []
    for sub in sessions:
        planned = sub.get('planned') or sub.get('agent') or {}
        label = model_label(planned.get('model'), models)
        if sub.get('status') == 'skipped' and sub.get('note'):
            notes.append(f'{label} skipped: {sub["note"]}')
        elif sub.get('status') == 'failed' and sub.get('error'):
            notes.append(f'{label} failed: {sub["error"]}')
        elif sub.get('note') and sub.get('status') == 'done':
            notes.append(f'{label}: {sub["note"]}')
    entry['note'] = '; '.join(notes)[:500] if notes else None
    aggregated = aggregate_reviewer_results(sessions, models)
    if aggregated is not None:
        entry['result'] = aggregated


def apply_repo_config(roster, folder, label, layer='repository'):
    """Merge a settings folder over the roster, in place: an organization's over the built-in roster, then a
    repository's over that. Returns the folder's reviewers list, if its panel.yaml has one."""
    reviewers = roster['reviewers']
    config_path = folder / 'panel.yaml'
    config = parse_yaml(config_path.read_text(), str(config_path)) if config_path.exists() else {}
    unknown = sorted(set(config) - {'reviewers', 'synthesis', 'codex_fallback', 'walkthroughs', 'retention'})
    if unknown:
        raise PanelError(f"{config_path}: unknown setting {', '.join(unknown)}; use reviewers, synthesis, codex_fallback, walkthroughs, or retention")
    retention = config.get('retention')
    if retention is not None:
        days = retention.get('days') if isinstance(retention, dict) else None
        if set(retention if isinstance(retention, dict) else {'x'}) != {'days'} or not isinstance(days, int) or days < 1:
            raise PanelError(f'{config_path}: retention must be a map with days, a whole number of days of at least 1')
        roster['retention'] = {'days': days}
    apply_walkthroughs(roster, config.get('walkthroughs'), folder, label, config_path, layer)
    for key, target in (('synthesis', roster['synthesize']), ('codex_fallback', None)):
        settings = config.get(key)
        if settings is None:
            continue
        if not isinstance(settings, dict):
            raise PanelError(f'{config_path}: {key} must be a map of harness, model, and effort')
        if target is None:
            roster['codex_fallback'] = _agent_with(roster['codex_fallback'], settings, f'{config_path} {key}')
        else:
            target['agent'] = _agent_with(target['agent'], settings, f'{config_path} {key}')
    added = []
    for path in sorted((folder / 'reviewers').glob('*.md')):
        name = path.stem
        if not re.fullmatch(r'[a-z0-9-]+', name):
            raise PanelError(f'{path}: reviewer file names use lowercase letters, digits, and hyphens')
        settings, body = read_prompt_file(path)
        extra = sorted(set(settings) - {'summary', 'harness', 'model', 'effort', 'mode', 'icon'})
        if extra:
            raise PanelError(f"{path}: unknown setting {', '.join(extra)}")
        mode = settings.get('mode', 'replace')
        if mode not in ('replace', 'append'):
            raise PanelError(f'{path}: mode must be replace or append')
        relative = f'{label}/reviewers/{path.name}'
        if name in reviewers:
            reviewers[name].update(file=relative, file_body=body, mode=mode)
            spec = reviewers[name]
            base = 'organization' if spec.get('org_file') else 'built-in'
            if not body:  # Front matter only: change the summary or agent and keep the inherited prompt.
                spec['source'] = f'{base} prompt, settings from {relative}'
            elif mode == 'append':
                spec['focus_text'] += f'\n\n## Added by this {layer}\n\n' + body
                spec['source'] = f'{base}, extended by {relative}'
            else:
                spec['focus_text'] = body
                spec['source'] = f'replaced by {relative}'
        else:
            if mode == 'append':
                raise PanelError(f'{path}: mode append needs a built-in reviewer named {name}; this one is new')
            if not settings.get('summary'):
                raise PanelError(f'{path}: a new reviewer needs a summary in its front matter')
            spec = reviewers[name] = {'agent': dict(NEW_REVIEWER_AGENT), 'focus_text': body, 'source': f'added by {relative}',
                                      'file': relative, 'file_body': body, 'mode': mode}
            added.append(name)
        if not body and name in added:
            raise PanelError(f'{path}: a new reviewer needs a prompt below the front matter')
        if settings.get('summary'):
            spec['summary'] = str(settings['summary'])
        if settings.get('icon') is not None:
            if not re.fullmatch(r'[a-z0-9-]+', str(settings['icon'])):
                raise PanelError(f'{path}: icon is a Lucide icon name, such as credit-card')
            spec['icon'] = str(settings['icon'])
        spec['agent'] = _agent_with(spec['agent'], settings, str(path))
        if any(settings.get(key) is not None for key in ('harness', 'model', 'effort')):
            spec['agents'] = [dict(spec['agent'])]
            spec['agent_overridden'] = True
    chosen = config.get('reviewers')
    if chosen is not None:
        if not isinstance(chosen, list) or not chosen or not all(isinstance(n, str) for n in chosen):
            raise PanelError(f'{config_path}: reviewers must be a list of reviewer names')
        missing = [n for n in chosen if n not in reviewers]
        if missing:
            raise PanelError(f"{config_path}: no reviewer named {', '.join(missing)}; add reviewers/{missing[0]}.md "
                             f"or choose from {', '.join(reviewers)}")
    roster.setdefault('config', {})['panel' if layer == 'repository' else 'org_panel'] = config
    return chosen, added


def inherit_layer(roster):
    """After the organization's folder: what it set becomes what the repository's settings start from, so the
    settings window shows it as inherited and saves only the repository's own changes."""
    for spec in roster['reviewers'].values():
        if spec.get('file'):
            spec['org_file'] = spec.pop('file')
            spec['org_source'] = spec['source']
            spec.pop('file_body', None)
            spec.pop('mode', None)
        spec.pop('agent_overridden', None)
        spec.update(builtin_text=spec['focus_text'], builtin_agent=dict(spec['agent']), builtin_agents=spec_agents(spec),
                    builtin_summary=spec.get('summary', ''), builtin_icon=spec.get('icon'))
    roster['builtin_synthesis'] = dict(roster['synthesize']['agent'])
    walk = roster['walkthroughs']
    roster['builtin_walkthroughs'] = {'record': walk['record'], 'agent': dict(walk['agent'])}
    if walk.get('file'):
        walk['org_file'], walk['file'] = walk['file'], None
    roster['builtin_retention'] = dict(roster.get('retention') or {'days': 14})


def read_user_settings():
    try:
        data = json.loads(USER_SETTINGS.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def org_repo_choice(owner):
    """The organization settings repository for a GitHub owner: the person's pick, or <owner>/.fabrica; None if off."""
    picked = read_user_settings().get('org_repos', {}).get(owner)
    if picked is None:
        return f'{owner}/{ORG_REPO_NAME}', False
    return (picked or None), True


def set_org_repo(owner, name):
    """Remember which repository holds this owner's organization settings; '' turns them off, None restores the default."""
    if name and not re.fullmatch(r'[A-Za-z0-9-]+/[A-Za-z0-9._-]+', name):
        raise PanelError('the organization settings repository looks like owner/name, such as fabricahq/.fabrica')
    data = read_user_settings()
    repos = data.setdefault('org_repos', {})
    if name is None:
        repos.pop(owner, None)
    else:
        repos[owner] = name
    USER_SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    USER_SETTINGS.write_text(json.dumps(data, indent=2) + '\n')


def gh_api(path):
    """GET a GitHub API path with the gh CLI's login. Returns (data, None), or (None, 'missing' | a reason)."""
    if not shutil.which('gh'):
        return None, 'the GitHub CLI (gh) is not installed'
    try:
        result = subprocess.run(['gh', 'api', path], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as error:
        return None, f'gh api failed: {error}'
    if result.returncode != 0:
        if 'HTTP 404' in result.stderr or 'Not Found' in result.stderr:
            return None, 'missing'
        return None, (result.stderr.strip().splitlines() or ['gh api failed'])[-1]
    try:
        return json.loads(result.stdout), None
    except ValueError:
        return None, 'gh api returned something other than JSON'


def fetch_org_folder(name):
    """Download 5k-code-review/ from the head of name's default branch into a cache keyed by commit.

    Returns (folder or None, commit or None, status, note). Status is found, missing (no such repository you can
    read, or no 5k-code-review/ folder in it), cached (GitHub couldn't be reached, so the last copy is used), or
    unreachable (no copy either). Only this one configured repository is read, never anything the reviewed code names."""
    cache = ORG_CACHE / name.replace('/', '__')
    def last_copy(reason):
        try:
            commit = (cache / 'latest').read_text().strip()
            if (cache / commit / '.complete').exists():
                return cache / commit, commit, 'cached', f'could not reach GitHub ({reason}); using the copy from commit {commit[:7]}'
        except OSError:
            pass
        return None, None, 'unreachable', f'could not read {name} ({reason}), and there is no earlier copy'
    head, error = gh_api(f'repos/{name}/commits/HEAD')
    if error == 'missing':
        return None, None, 'missing', f'no repository {name}, or this GitHub login cannot read it'
    if error:
        return last_copy(error)
    commit = head.get('sha', '') if isinstance(head, dict) else ''
    if not re.fullmatch(r'[0-9a-f]{40}', commit):
        return last_copy('unexpected reply for the head commit')
    folder = cache / commit
    if not (folder / '.complete').exists():
        tree, error = gh_api(f'repos/{name}/git/trees/{commit}?recursive=1')
        if error:
            return last_copy(error)
        prefix = ORG_CONFIG_PATH + '/'
        blobs = {e['path'][len(prefix):]: e['sha'] for e in tree.get('tree', [])
                 if e.get('type') == 'blob' and e.get('path', '').startswith(prefix) and SETTINGS_FILE.fullmatch(e['path'][len(prefix):])}
        if not blobs:
            return None, commit, 'missing', f'{name} has no {ORG_CONFIG_PATH}/ folder with panel.yaml or reviewers/'
        shutil.rmtree(folder, ignore_errors=True)
        for path, sha in blobs.items():
            blob, error = gh_api(f'repos/{name}/git/blobs/{sha}')
            if error:
                return last_copy(error)
            target = folder / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(base64.b64decode(blob.get('content', '')))
        (folder / '.complete').write_text('')
        (cache / 'latest').write_text(commit)
    return folder, commit, 'found', None


def resolve_org(repo):
    """Where this checkout's organization settings come from, fetched: a dict the settings window shows."""
    full = github_repo(repo) if repo else None
    if not full:
        return {'status': 'none', 'note': 'origin is not a GitHub repository, so there is no organization to read settings from'}
    owner = full.split('/')[0]
    name, picked = org_repo_choice(owner)
    org = {'owner': owner, 'repo': name, 'picked': picked, 'default': f'{owner}/{ORG_REPO_NAME}', 'path': ORG_CONFIG_PATH}
    if not name:
        return {**org, 'status': 'off', 'note': 'turned off in Settings'}
    folder, commit, status, note = fetch_org_folder(name)
    org.update(status=status, note=note, commit=commit, folder=str(folder) if folder else None,
               url=f'https://github.com/{name}/tree/{commit or "HEAD"}/{ORG_CONFIG_PATH}')
    return org


def apply_walkthroughs(roster, settings, folder, label, config_path, layer='repository'):
    """Read panel.yaml's walkthroughs map and the folder's walkthroughs.md, which tells the agent how to run the app."""
    walk = roster.setdefault('walkthroughs', {'record': 'off', 'agent': dict(NEW_REVIEWER_AGENT), 'instructions': '', 'file': None})
    guide = folder / 'walkthroughs.md'
    if guide.exists():
        walk.update(instructions=guide.read_text().strip(), file=f'{label}/walkthroughs.md')
    if settings is None:
        return
    if not isinstance(settings, dict):
        raise PanelError(f'{config_path}: walkthroughs must be a map of record, model, and effort')
    extra = sorted(set(settings) - {'record', 'model', 'effort'})
    if extra:
        raise PanelError(f"{config_path}: unknown walkthroughs setting {', '.join(extra)}; use record, model, or effort")
    record = str(settings.get('record', walk['record']))
    if record not in RECORD_CHOICES:
        raise PanelError(f"{config_path}: walkthroughs record must be one of {', '.join(RECORD_CHOICES)}")
    if record != 'off' and not walk.get('instructions') and layer == 'repository':  # Each repository says how to run its app.
        raise PanelError(f'{config_path}: walkthroughs record {record} needs {label}/walkthroughs.md, which tells the '
                         'agent how to start the app and record a browser session')
    walk['record'] = record
    walk['agent'] = _agent_with(walk['agent'], {k: v for k, v in settings.items() if k != 'record'}, f'{config_path} walkthroughs')
    if walk['agent']['harness'] != 'claude-code':
        raise PanelError(f'{config_path}: walkthroughs run on Claude Code')


def roster_summary(roster):
    """Every reviewer the panel would run, and where each setting comes from, for the settings window."""
    chosen = roster.get('chosen')
    every = {**roster.get('built_in', {}), **roster['reviewers']}
    if chosen:
        every = {**{n: every[n] for n in chosen if n in every}, **every}
    return {
        'reviewers': {name: {'summary': spec.get('summary', ''), 'agent': dict(spec['agent']), 'agents': spec_agents(spec), 'source': spec['source'],
                             'builtin': 'builtin_text' in spec, 'builtin_text': spec.get('builtin_text', ''),
                             'builtin_agent': spec.get('builtin_agent'), 'builtin_agents': spec.get('builtin_agents'), 'builtin_summary': spec.get('builtin_summary'),
                             'agent_overridden': bool(spec.get('agent_overridden')),
                             'icon': spec.get('icon'), 'builtin_icon': spec.get('builtin_icon'),
                             'file': spec.get('file'), 'file_body': spec.get('file_body', ''), 'mode': spec.get('mode', 'replace'),
                             'org_file': spec.get('org_file'), 'org_source': spec.get('org_source'),
                             'included': chosen is None or name in chosen}
                      for name, spec in every.items()},
        'synthesis': dict(roster['synthesize']['agent']),
        'builtin_synthesis': roster.get('builtin_synthesis'),
        'codex_fallback': dict(roster['codex_fallback']),
        'panel_codex_fallback': roster['config'].get('panel', {}).get('codex_fallback'),
        'walkthroughs': dict(roster.get('walkthroughs') or {}),
        'retention': dict(roster.get('retention') or {'days': 14}),
        'builtin_retention': dict(roster.get('builtin_retention') or {'days': 14}),
        'builtin_walkthroughs': roster.get('builtin_walkthroughs'),
    }


def load_roster(only, claude_only, repo=None, panel=None, settings_only=False, org=None):
    roster = json.loads(ROSTER.read_text())
    for name, spec in roster['reviewers'].items():
        spec['focus_text'] = spec['builtin_text'] = (SKILL / spec.pop('focus')).read_text().strip()
        if spec.get('agents'):
            spec['agents'] = [_agent_with(a, {}, f'{ROSTER} {name}') for a in spec['agents']]
            spec['agent'] = dict(spec['agents'][0])
        spec['builtin_agent'], spec['builtin_agents'], spec['builtin_summary'], spec['builtin_icon'] = (
            dict(spec['agent']), spec_agents(spec), spec['summary'], spec.get('icon'))
        spec['source'] = 'built-in'
    folder = Path(panel) if panel else (repo / CONFIG_DIR if repo else None)
    if panel and not folder.is_dir():
        raise PanelError(f'--panel {panel} is not a folder')
    roster['built_in'] = roster['reviewers']
    roster['builtin_synthesis'] = dict(roster['synthesize']['agent'])
    roster['walkthroughs'] = {**roster['walkthroughs'], 'agent': dict(roster['walkthroughs']['agent']), 'instructions': '', 'file': None}
    roster['builtin_walkthroughs'] = {'record': roster['walkthroughs']['record'], 'agent': dict(roster['walkthroughs']['agent'])}
    script = Path(__file__).resolve()
    roster['config'] = {'dir': str(CONFIG_DIR) if not panel else str(folder), 'found': bool(folder and folder.is_dir()),
                        'command': shlex.join(['python3', str(script), 'settings', *(['--panel', str(panel)] if panel else [])])}
    org = org if org is not None else (resolve_org(repo) if repo else {'status': 'none'})
    roster['config']['org'] = {k: v for k, v in org.items() if k != 'folder'}
    roster['org_folder'] = org.get('folder')
    chosen = None
    if org.get('folder'):
        chosen, _ = apply_repo_config(roster, Path(org['folder']), f"{org['repo']}/{ORG_CONFIG_PATH}", layer='organization')
        inherit_layer(roster)
    if roster['config']['found']:
        repo_chosen, added = apply_repo_config(roster, folder, roster['config']['dir'])
        # Without its own list, a repository runs the organization's list plus the reviewers it adds.
        chosen = repo_chosen if repo_chosen is not None else (chosen + [n for n in added if n not in chosen] if chosen else None)
    roster['chosen'] = chosen
    if chosen is not None:
        roster['reviewers'] = {n: roster['reviewers'][n] for n in chosen}
    roster['all'] = roster_summary(roster)
    reviewers = roster['reviewers']
    if only:
        unknown = [name for name in only if name not in reviewers]
        if unknown:
            raise PanelError(f"unknown reviewer {', '.join(unknown)}; choose from {', '.join(reviewers)}")
        reviewers = {name: reviewers[name] for name in only}
    # Looked for only when a reviewer would run on it: asking each `codex` on PATH for its version takes time.
    all_planned = [a for spec in reviewers.values() for a in spec_agents(spec)]
    wants_codex = not claude_only and any(a['harness'] == 'codex' for a in all_planned)
    has_codex = wants_codex and (shutil.which('codex') if settings_only else codex_cli()[0]) is not None
    wants_agy = not claude_only and any(a['harness'] == 'antigravity' for a in all_planned)
    agy_path = (shutil.which('agy') if settings_only else antigravity_cli()) if wants_agy else None
    agy_signed = True if settings_only else (antigravity_signed_in(agy_path) is not False if agy_path else False)

    def unavailable(harness):
        if harness == 'codex':
            if claude_only:
                return '--claude-only'
            return None if has_codex else 'codex is not installed'
        if harness == 'antigravity':
            if claude_only:
                return '--claude-only'
            if not agy_path:
                return 'antigravity (agy) is not installed'
            return None if agy_signed else 'antigravity (agy) is not signed in; run `agy login`'
        return None

    models = roster.get('models', [])
    for spec in reviewers.values():
        planned_list = spec_agents(spec)
        spec['planned'] = dict(planned_list[0])
        if len(planned_list) == 1:
            reason = unavailable(planned_list[0]['harness'])
            if reason:
                spec['agent'] = dict(roster['codex_fallback'])
                spec['note'] = f'ran on Claude: {reason}'
        else:
            sessions = [{'planned': dict(a), 'agent': dict(a), 'skip': unavailable(a['harness']), 'note': None} for a in planned_list]
            if all(s['skip'] for s in sessions):
                reason = sessions[0]['skip']
                sessions[0].update(agent=dict(roster['codex_fallback']), skip=None, note=f'ran on Claude: {reason}')
            spec['sessions'] = sessions
            spec['agent'] = dict(next((s['agent'] for s in sessions if not s['skip']), sessions[0]['agent']))
            skipped = [f"{model_label(s['planned']['model'], models)} skipped: {s['skip']}" for s in sessions if s['skip']]
            if skipped:
                spec['note'] = '; '.join(skipped)[:500]
    if not settings_only:
        if not shutil.which('claude'):
            raise PanelError('the panel needs Claude Code (`claude`) on PATH')
        if claude_signed_in() is False:
            raise PanelError('Claude Code is not signed in; run `claude auth login`, then run the panel again')
    return roster, reviewers


def severity_text():
    return (SKILL / 'prompts' / 'severity.md').read_text().strip()


def reviewer_prompt(name, spec, context, files):
    base = (SKILL / 'prompts' / 'reviewer.md').read_text().replace('{{SEVERITY}}', severity_text())
    focus = spec['focus_text']
    return (base.replace('{{REVIEWER}}', name).replace('{{CONTEXT_FILE}}', files['context'])
            + '\n\n---\n\n# Your focus\n\n' + focus + '\n\n---\n\n' + context)


def synthesis_prompt(context, reviews, failures):
    base = (SKILL / 'prompts' / 'synthesize.md').read_text().replace('{{SEVERITY}}', severity_text())
    ran = ', '.join([*reviews, *failures])
    parts = [base, '\n---\n', context, f'\n# Reviewer reports\n\nThis run asked these reviewers only: {ran}.\n']
    for name, review in reviews.items():
        parts += [f'\n## {name}\n', '```json', json.dumps(review, indent=2, ensure_ascii=False), '```']
    if failures:
        parts += ['\n# Reviewers that did not report\n'] + [f'- {name}: {reason}' for name, reason in failures.items()]
    return '\n'.join(parts) + '\n'


def validate_walkthrough(value, folder):
    """Return the ways a walkthrough's JSON breaks its contract, including a video it names but didn't save."""
    if not isinstance(value, dict):
        return ['the reply is not a JSON object']
    problems = []
    _require(value.get('outcome') in WALKTHROUGH_OUTCOMES, f"outcome must be one of {', '.join(WALKTHROUGH_OUTCOMES)}", problems)
    _require(isinstance(value.get('summary'), str) and value['summary'].strip(), 'summary must be a non-empty string', problems)
    steps = value.get('steps', [])
    _require(isinstance(steps, list) and all(isinstance(s, str) for s in steps), 'steps must be a list of strings', problems)
    video = value.get('video')
    if video is not None:
        ok = isinstance(video, str) and re.fullmatch(r'[A-Za-z0-9._-]+', video) and Path(video).suffix in VIDEO_TYPES
        _require(bool(ok), f"video must be a file name ending in {' or '.join(VIDEO_TYPES)}, or null", problems)
        if ok:
            _require((folder / video).is_file(), f'video {video} is not in the output folder {folder}', problems)
    _require(value.get('outcome') != 'reproduced' or video, 'a reproduced finding needs its video', problems)
    return problems


def walkthrough_findings(synthesis, record):
    """The synthesis findings a walkthrough setting asks to record, in ranked order."""
    if record == 'off' or not synthesis:
        return []
    return [f for f in synthesis['findings'] if record == 'all' or f['severity'] in BLOCKING]


def walkthrough_prompt(finding, instructions, context, out_dir):
    base = (SKILL / 'prompts' / 'walkthrough.md').read_text().replace('{{OUTPUT_DIR}}', str(out_dir))
    shown = {k: finding.get(k) for k in ('id', 'severity', 'impact', 'likelihood', 'severity_reason', 'category', 'title', 'file', 'line', 'body', 'fix')}
    return '\n'.join([base, '\n---\n', "# This repository's walkthrough instructions\n", instructions, '\n---\n',
                      '# The finding\n', '```json', json.dumps(shown, indent=2, ensure_ascii=False), '```', '\n---\n', context]) + '\n'


def report_markdown(state):
    synthesis = state['synthesis'].get('result')
    if synthesis is None:
        return unsynthesized_markdown(state)
    lines = [f"# 5k-code-review: {state['target']['label']}", '', *model_change_lines(state),
             f"Verdict: **{synthesis['verdict']}**", '']
    lines += [conclusion_line(item) for item in synthesis.get('conclusions', [])] + ['', synthesis['summary'], '']
    for finding in synthesis['findings']:
        where = finding.get('file') or ''
        if finding.get('line'):
            where += f":{finding['line']}"
        lines += [f"## {finding['id']} [{finding['severity']}] {finding['title']}",
                  f"{where} (merges {', '.join(finding.get('merges', []))})", '']
        if finding.get('severity_reason'):
            lines += [f"Severity: {finding['severity_reason']} ({finding.get('impact')} impact, {finding.get('likelihood')})", '']
        rule = finding.get('rule')
        if isinstance(rule, dict):
            lines += [f"Rule {rule.get('id')}" + (f" ({rule['file']})" if rule.get('file') else '') + ':', '',
                      *['> ' + line for line in str(rule.get('quote', '')).splitlines()], '']
        lines += [finding['body'], '']
        if finding.get('fix'):
            lines += ['Fix: ' + finding['fix'], '']
    if synthesis.get('questions'):
        lines += ['## Questions for you', ''] + [f"- {'[blocking] ' if q.get('blocking') else ''}{q['question']}"
                                                 for q in synthesis['questions']] + ['']
    dropped = []
    for item in synthesis.get('dropped', []):
        result = state['reviewers'].get(item['reviewer'], {}).get('result') or {}
        original = next((f for f in result.get('findings', []) if f.get('id') == item['finding']), {})
        dropped.append((original.get('severity') not in BLOCKING, item, original))
    if dropped:
        lines += ['## Dropped by the synthesis', '']
        for _, item, original in sorted(dropped, key=lambda d: d[0]):
            lines.append(f"- {item['reviewer']}:{item['finding']} [{original.get('severity', '?')}] "
                         f"{original.get('title', '')}: {item['reason']}")
        lines.append('')
    for name, reviewer in state['reviewers'].items():
        if reviewer['status'] != 'done':
            lines.append(f"- {name} did not report: {reviewer.get('error') or reviewer['status']}")
    return '\n'.join(lines) + '\n'


def model_change_lines(state):
    """A warning for reviewers that ran on another model than planned, so a reader of the report doesn't assume
    Codex or Antigravity reviewed the change when it fell back to Claude or was skipped."""
    # Only reviewers that reported: one that failed or was cancelled is listed as not reporting instead.
    changed = [(name, reviewer) for name, reviewer in state['reviewers'].items()
               if reviewer.get('note') and reviewer['status'] == 'done']
    if not changed:
        return []
    lines = ['> [!WARNING]', '> Some reviewers ran on another model than planned:']
    for name, reviewer in changed:
        if reviewer.get('sessions'):
            lines.append(f"> - {name}: {reviewer['note']}")
        else:
            agent = reviewer.get('agent') or {}
            lines.append(f"> - {name} ran on {agent.get('harness')} {agent.get('model')}: {reviewer['note']}")
    all_slots = [s for r in state['reviewers'].values() for s in (r.get('sessions') or [r])]
    planned_codex = [s for s in all_slots if (s.get('planned') or {}).get('harness') == 'codex']
    if planned_codex and not any(s['agent']['harness'] == 'codex' and s['status'] == 'done' for s in planned_codex):
        lines.append('> - No reviewer ran on Codex, so this review had no second model family.')
    return lines + ['']


def unsynthesized_markdown(state):
    """The report when synthesis didn't finish: say why, then each reviewer's own findings, unverified."""
    synthesis = state['synthesis']
    lines = [f"# 5k-code-review: {state['target']['label']}", '', *model_change_lines(state),
             f"Synthesis {synthesis['status']}: {synthesis.get('error') or 'no reason recorded'}. "
             'The findings below are each reviewer\'s own, not checked or merged.', '']
    models = state.get('models') or []
    for name, reviewer in state['reviewers'].items():
        result = reviewer.get('result')
        if not result:
            lines.append(f"- {name} did not report: {reviewer.get('error') or reviewer['status']}")
            continue
        lines += [f"## {name}: {result['verdict']}", '', result['summary'], '']
        for finding in result['findings']:
            where = (finding.get('file') or '') + (f":{finding['line']}" if finding.get('line') else '')
            by = f" ({model_label(finding['model'], models)})" if finding.get('model') else ''
            lines.append(f"- {finding['id']} [{finding['severity']}]{by} {finding['title']} {where}".rstrip())
        lines.append('')
    return '\n'.join(lines) + '\n'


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


def page_html():
    return with_shell(PAGE.read_text(), PAGE)


def standalone_html(state_json):
    page = page_html()
    # Escaped this way, nothing in the state (a PR description, a finding) can end the script element early.
    inline = state_json.replace('&', '\\u0026').replace('<', '\\u003c').replace('>', '\\u003e')
    return page.replace('<script id="inline-state" type="application/json"></script>',
                        f'<script id="inline-state" type="application/json">{inline}</script>')


SETTINGS_FILE = re.compile(r'(panel\.yaml|walkthroughs\.md|reviewers/[a-z0-9-]+\.md)')


def save_settings(repo, panel, files, remove, org=None):
    """Write the settings window's files into the repository's config folder, after checking the result loads.

    `files` maps a path inside the folder (panel.yaml or reviewers/<name>.md) to its text; `remove` lists paths to
    delete. Nothing is written unless the folder, with these changes, is one the next run would accept."""
    folder = Path(panel) if panel else repo / CONFIG_DIR
    org = org if org is not None else resolve_org(repo)
    paths = [*files, *remove]
    bad = [p for p in paths if not isinstance(p, str) or not SETTINGS_FILE.fullmatch(p)]
    if bad:
        raise PanelError(f'can only write panel.yaml, walkthroughs.md, and reviewers/<name>.md, not {bad[0]}')
    if not all(isinstance(text, str) for text in files.values()):
        raise PanelError('each file needs its text')
    with tempfile.TemporaryDirectory() as scratch:
        trial = Path(scratch) / '5k-code-review'
        if folder.is_dir():
            shutil.copytree(folder, trial)
        (trial / 'reviewers').mkdir(parents=True, exist_ok=True)
        for path in remove:
            (trial / path).unlink(missing_ok=True)
        for path, text in files.items():
            (trial / path).write_text(text)
        load_roster(None, False, panel=trial, settings_only=True, org=org)  # Raises PanelError, which the page shows.
    (folder / 'reviewers').mkdir(parents=True, exist_ok=True)
    for path in remove:
        (folder / path).unlink(missing_ok=True)
    for path, text in files.items():
        (folder / path).write_text(text)
    roster, _ = load_roster(None, False, repo, panel, settings_only=True, org=org)
    return roster


def org_settings_roster(org):
    """The built-in roster with only the organization's folder over it: what the settings window edits when it
    writes the organization's files."""
    roster, _ = load_roster(None, False, settings_only=True, org={**org, 'folder': None})
    if org.get('folder'):
        apply_repo_config(roster, Path(org['folder']), f"{org['repo']}/{ORG_CONFIG_PATH}", layer='organization')
        roster['all'] = roster_summary(roster)
    return roster['all']


def refresh_settings(data, roster):
    org = roster['config'].get('org') or {}
    data.update(roster=roster['all'], models=roster.get('models', []),
                org_roster=org_settings_roster({**org, 'folder': roster.get('org_folder')}),
                config={k: v for k, v in roster['config'].items() if k not in ('panel', 'org_panel')})


def set_archived(data, keys, archived):
    """Archive or unarchive findings by their page keys, such as S:S1 or R:check-docs:F2.

    An archived finding is one the person chose to leave as it is; the page hides it from the table and the
    handoff, and lists it under Archived. The choice lives in the run's state, so it goes when the run is pruned.
    """
    if not isinstance(keys, list) or not all(isinstance(k, str) and re.fullmatch(r'[SR]:[A-Za-z0-9:_-]{1,120}', k) for k in keys):
        raise ValueError('keys must be a list of finding keys')
    if not isinstance(archived, bool):
        raise ValueError('archived must be true or false')
    store = data.setdefault('archived', {})
    for key in keys:
        if archived:
            store.setdefault(key, now())
        else:
            store.pop(key, None)


def serve(state, run_dir, port, token, repo=None, panel=None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            path = self.path.split('?')[0]
            if path == f'/{token}/':
                body, kind = page_html().encode(), 'text/html; charset=utf-8'
            elif path == f'/{token}/state.json':
                body, kind = state.serve_snapshot().encode(), 'application/json'
            elif re.fullmatch(rf'/{re.escape(token)}/walkthroughs/S[0-9]+/[A-Za-z0-9._-]+', path):
                file = run_dir / path.split('/', 2)[2]
                if file.suffix not in VIDEO_TYPES or not file.is_file():
                    self.send_error(404)
                    return
                self.send_video(file)
                return
            elif path.startswith(f'/{token}/log/'):
                rest = path[len(f'/{token}/log/'):]
                parts = rest.split('/')
                if len(parts) == 1 and re.fullmatch(r'[a-z0-9-]+', parts[0]):
                    name = parts[0]
                    # After a fallback, the session that produced the result logged under fallback/.
                    candidates = [run_dir / 'reviewers' / name / 'fallback' / 'events.jsonl',
                                  run_dir / 'reviewers' / name / 'events.jsonl',
                                  run_dir / 'reviewers' / name / 'model-1' / 'events.jsonl']
                elif len(parts) == 2 and re.fullmatch(r'[a-z0-9-]+', parts[0]) and re.fullmatch(r'[1-9][0-9]*', parts[1]):
                    name, idx = parts
                    candidates = [run_dir / 'reviewers' / name / f'model-{idx}' / 'fallback' / 'events.jsonl',
                                  run_dir / 'reviewers' / name / f'model-{idx}' / 'events.jsonl']
                else:
                    self.send_error(404)
                    return
                log = next((c for c in candidates if c.exists()), None)
                if not log:
                    self.send_error(404)
                    return
                body, kind = log.read_bytes()[-200_000:], 'text/plain; charset=utf-8'
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type', kind)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def send_video(self, file):
            """Serve a walkthrough video, honoring one byte range so the player can seek."""
            size = file.stat().st_size
            start, end = 0, size - 1
            match = re.fullmatch(r'bytes=(\d*)-(\d*)', self.headers.get('Range', ''))
            if match and (match.group(1) or match.group(2)):
                if match.group(1):
                    start, end = int(match.group(1)), int(match.group(2) or size - 1)
                else:
                    start = max(0, size - int(match.group(2)))
                end = min(end, size - 1)
                if start > end:
                    self.send_error(416)
                    return
            with file.open('rb') as handle:
                handle.seek(start)
                body = handle.read(end - start + 1)
            self.send_response(206 if match and (match.group(1) or match.group(2)) else 200)
            self.send_header('Content-Type', VIDEO_TYPES[file.suffix])
            self.send_header('Accept-Ranges', 'bytes')
            if match and (match.group(1) or match.group(2)):
                self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            # Only the page this server handed out can save: the path holds the secret token, and a JSON body
            # from another site needs a CORS preflight, which this server never answers.
            archive = self.path == f'/{token}/archive'
            pick_org = self.path == f'/{token}/org' and repo is not None
            cancel = self.path == f'/{token}/cancel'
            if not archive and not pick_org and not cancel and (self.path != f'/{token}/settings' or repo is None):
                self.send_error(404)
                return
            if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                self.send_error(415)
                return
            origin = self.headers.get('Origin')
            if origin and origin != f'http://{self.headers.get("Host")}':
                self.send_error(403)
                return
            try:
                request = json.loads(self.rfile.read(min(int(self.headers.get('Content-Length', 0)), 2_000_000)))
                if cancel:
                    stop = getattr(self.server, 'cancel_run', None)
                    if stop is None or state.data.get('status') != 'running':
                        raise PanelError('this review is not running here, so there is nothing to stop')
                    self.server.cancel_requested = True
                    stop()  # Running sessions stop; the run finishes as cancelled and writes its report.
                    self.reply(200, {'ok': True})
                    return
                if archive:
                    state.update(lambda data: set_archived(data, request.get('keys'), request.get('archived')))
                    (run_dir / 'report.html').write_text(standalone_html(state.snapshot()))
                    self.reply(200, {'ok': True, 'archived': state.data['archived']})
                    return
                if pick_org:
                    full = github_repo(repo)
                    if not full:
                        raise PanelError('origin is not a GitHub repository, so there is no organization')
                    choice = request.get('repo')
                    set_org_repo(full.split('/')[0], None if choice is None else str(choice).strip())
                    roster, _ = load_roster(None, False, repo, panel, settings_only=True)
                else:
                    roster = save_settings(repo, panel, dict(request.get('files') or {}), list(request.get('remove') or []))
                state.update(lambda data: refresh_settings(data, roster))
                status, reply = 200, {'ok': True, 'roster': state.data['roster'], 'config': state.data['config'],
                                      'org_roster': state.data.get('org_roster')}
            except (ValueError, AttributeError, TypeError) as error:
                status, reply = 400, {'ok': False, 'error': f'bad request: {error}'}
            except (PanelError, OSError) as error:
                status, reply = 400, {'ok': False, 'error': str(error)}
            self.reply(status, reply)

        def reply(self, status, reply):
            body = json.dumps(reply).encode()
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def open_page(url):
    opener = 'open' if sys.platform == 'darwin' else 'xdg-open'
    if shutil.which(opener):
        subprocess.Popen([opener, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        webbrowser.open(url)


def write_base_files(repo, target, run_dir):
    """Copy each changed file's version at the merge base into the run directory, for reviewers without Git."""
    base_dir = run_dir / 'base'
    for name in changed_files(repo, target):
        result = subprocess.run(['git', 'show', f"{target['merge_base']}:{name}"], cwd=repo, capture_output=True)
        if result.returncode == 0 and len(result.stdout) <= 1_000_000:
            path = base_dir / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(result.stdout)
    return base_dir


SNIPPET_CONTEXT = 2       # lines shown around each cited range
SNIPPET_MAX_LINES = 60    # longest single range shown
SNIPPET_MAX_RANGES = 4    # ranges shown per finding


def line_ranges(line):
    """Parse a finding's `line` ("42", "40-55", "472-484, 528") into (start, end) pairs; [] if it has none."""
    ranges = []
    for start, end in re.findall(r'(\d+)(?:\s*[-\u2013]\s*(\d+))?', str(line or '')):
        start, end = int(start), int(end or start)
        if start > 0 and end >= start:
            ranges.append((start, min(end, start + SNIPPET_MAX_LINES - 1)))
    return ranges[:SNIPPET_MAX_RANGES]


def code_snippets(code_dir, findings):
    """Excerpts of the code each finding cites, read from the reviewed snapshot, keyed "file:line".

    The page shows them in the finding window, and the standalone report keeps them after the worktree is gone.
    """
    root = Path(code_dir).resolve()
    snippets = {}
    for finding in findings:
        file, line = finding.get('file'), finding.get('line')
        key = f'{file}:{line}'
        if not file or key in snippets:
            continue
        path = (root / file).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            continue
        try:
            lines = path.read_text(errors='replace').splitlines()
        except OSError:
            continue
        excerpts = []
        for start, end in line_ranges(line):
            if start > len(lines):
                continue
            first, last = max(1, start - SNIPPET_CONTEXT), min(len(lines), end + SNIPPET_CONTEXT)
            excerpts.append({'start': first, 'focus': [start, min(end, len(lines))],
                             'lines': [text[:400] for text in lines[first - 1:last]]})
        snippets[key] = excerpts
    return snippets


def stage_entry(agent, **extra):
    return {'agent': agent, 'status': 'queued', 'started_at': None, 'ended_at': None, 'activity': None,
            'usage': {}, 'result': None, 'error': None, **extra}


def initial_state(repo, run_dir, target, stat, roster, reviewers):
    entry = stage_entry
    def reviewer_entry(spec):
        extra = dict(focus=spec['summary'], planned=spec['planned'], note=spec.get('note'),
                     focus_text=spec['focus_text'], source=spec['source'], icon=spec.get('icon'))
        if spec.get('sessions'):
            extra['sessions'] = [
                entry(s['agent'], planned=s['planned'], status='skipped' if s['skip'] else 'queued', note=s['skip'] or s.get('note'))
                for s in spec['sessions']
            ]
        return entry(spec['agent'], **extra)
    all_active = [s['agent'] for spec in reviewers.values() for s in (spec.get('sessions') or [{'agent': spec['agent'], 'skip': None}]) if not s.get('skip')]
    return {
        'status': 'running', 'started_at': now(), 'updated_at': now(), 'ended_at': None,
        'repo': str(repo), 'run_dir': str(run_dir), 'target': target, 'diff_stat': stat,
        # Which Codex CLI runs the Codex reviewers, for telling an old one apart.
        'codex': dict(zip(('path', 'version'), codex_cli())) if any(a['harness'] == 'codex' for a in all_active) else None,
        'reviewers': {name: reviewer_entry(spec) for name, spec in reviewers.items()},
        'config': {k: v for k, v in roster.get('config', {}).items() if k not in ('panel', 'org_panel')}, 'snippets': {},
        'models': roster.get('models', []), 'prices_as_of': roster.get('prices_as_of'), 'roster': roster.get('all'),
        'org_roster': org_settings_roster({**roster['config'].get('org', {}), 'folder': roster.get('org_folder')}) if 'config' in roster else None,
        'synthesis': entry(roster['synthesize']['agent'], status='waiting'),
        'walkthroughs': {'record': 'off', 'note': None, 'items': {}},
        'retention_days': (roster.get('retention') or {}).get('days', 14),
    }


def walkthrough_plan(args, roster, target):
    """Return (record, note): which findings to record, and why none will be when something stands in the way."""
    walk = roster['walkthroughs']
    record = getattr(args, 'walkthroughs', None) or walk['record']
    if record == 'off':
        return record, None
    if not walk.get('instructions'):
        return record, f'no {CONFIG_DIR}/walkthroughs.md tells the agent how to start the app and record it'
    if target.get('cross_repo') and not getattr(args, 'allow_run', False):
        return record, 'this pull request comes from a fork; walkthroughs run its code, so pass --allow-run to record them'
    return record, None


def run_walkthroughs(panel, run_dir, state, context, roster, record, note):
    """Record a video walkthrough of each finding the setting picks, one at a time, since each starts the app."""
    findings = [] if note or panel.cancelled.is_set() else walkthrough_findings(state.data['synthesis'].get('result'), record)
    walk = roster['walkthroughs']
    agent = {**walk['agent'], 'mode': 'walkthrough'}
    state.update(lambda data: data['walkthroughs'].update(
        record=record, note=note, items={f['id']: stage_entry(walk['agent']) for f in findings}))
    for finding in findings:
        if panel.cancelled.is_set():
            break
        key, out = finding['id'], run_dir / 'walkthroughs' / finding['id']
        out.mkdir(parents=True, exist_ok=True)
        panel.run_stage(lambda data, k=key: data['walkthroughs']['items'][k], agent,
                        walkthrough_prompt(finding, walk['instructions'], context, out),
                        lambda value, o=out: validate_walkthrough(value, o), out)


def wait_for_page(state, server, limit=20):
    """Give an open live page up to `limit` seconds to fetch the final state, then stop serving."""
    final = state.version
    deadline = time.monotonic() + limit
    while state.served_version is not None and state.served_version < final and time.monotonic() < deadline:
        time.sleep(0.5)
    server.shutdown()


def git_common(repo):
    common = Path(git(['rev-parse', '--git-common-dir'], repo))
    return common if common.is_absolute() else repo / common


def folder_size(path):
    return sum(f.stat().st_size for f in path.rglob('*') if f.is_file() and not f.is_symlink())


def prune_reason(run_dir, repo, days, pr_state):
    """Why a finished run can be deleted, or None to keep it. `pr_state(number)` returns GitHub's state or None."""
    state_path = run_dir / 'state.json'
    try:
        data = json.loads(state_path.read_text())
    except (OSError, json.JSONDecodeError):
        data = None
    stamp = state_path if state_path.exists() else run_dir
    age_days = (time.time() - stamp.stat().st_mtime) / 86400
    if data and data.get('status') == 'running' and age_days < 1:
        return None  # Another panel may still be writing it.
    if age_days > days:
        return f'older than {days} days'
    target = (data or {}).get('target') or {}
    if target.get('kind') == 'pr' and target.get('number'):
        status = pr_state(target['number'])
        return f"PR #{target['number']} is {status.lower()}" if status in ('MERGED', 'CLOSED') else None
    if target.get('kind') == 'local' and target.get('branch') and target.get('head'):
        branch = target['branch']
        if git(['rev-parse', '--verify', '--quiet', f'refs/heads/{branch}'], repo, check=False) == '':
            return f'branch {branch} no longer exists'
        base = target.get('base')
        if base and subprocess.run(['git', 'merge-base', '--is-ancestor', target['head'], base], cwd=repo,
                                   capture_output=True).returncode == 0:
            return f'branch {branch} is merged into {base}'
    return None


def prune_runs(repo, days, dry_run=False, keep=None):
    """Delete finished runs whose review is over: the PR merged or closed, the branch merged or gone, or too old.

    Returns [(run_dir, reason, bytes)]. A run whose PR state GitHub can't report is kept, not guessed about."""
    root = git_common(repo) / '5k-code-review'
    if not root.is_dir():
        return []
    states = {}

    def pr_state(number):
        if number not in states:
            states[number] = None
            if shutil.which('gh'):
                done = subprocess.run(['gh', 'pr', 'view', str(number), '--json', 'state', '-q', '.state'], cwd=repo,
                                      capture_output=True, text=True, timeout=30)
                states[number] = done.stdout.strip() if done.returncode == 0 else None
        return states[number]

    removed = []
    for run_dir in sorted(p for p in root.iterdir() if p.is_dir() and p != keep):
        reason = prune_reason(run_dir, repo, days, pr_state)
        if reason:
            removed.append((run_dir, reason, folder_size(run_dir)))
            if not dry_run:
                if (run_dir / 'worktree').exists():
                    git(['worktree', 'remove', '--force', str(run_dir / 'worktree')], repo, check=False)
                shutil.rmtree(run_dir, ignore_errors=True)
    if removed and not dry_run:
        git(['worktree', 'prune'], repo, check=False)
    return removed


def megabytes(size):
    return f'{size / 1e6:.1f} MB'


def prune_command(args):
    repo = Path(git(['rev-parse', '--show-toplevel'], Path.cwd()))
    roster, _ = load_roster(None, False, repo, args.panel, settings_only=True)
    days = args.days or roster.get('retention', {}).get('days', 14)
    removed = prune_runs(repo, days, dry_run=args.dry_run)
    for run_dir, reason, size in removed:
        print(f"{'would delete' if args.dry_run else 'deleted'} {run_dir.name} ({reason}, {megabytes(size)})")
    total = sum(size for _, _, size in removed)
    print(f"{'Would free' if args.dry_run else 'Freed'} {megabytes(total)} from {len(removed)} run{'s' if len(removed) != 1 else ''}."
          if removed else 'Nothing to delete.')
    return 0


def run(args):
    repo = Path(git(['rev-parse', '--show-toplevel'], Path.cwd()))
    common = git_common(repo)
    roster, reviewers = load_roster(args.only, args.claude_only, repo, args.panel)
    org = roster['config'].get('org') or {}
    if org.get('status') in ('found', 'cached'):
        print(f"Organization settings: {org['repo']}/{ORG_CONFIG_PATH} at {org['commit'][:7]}", flush=True)
    if org.get('status') in ('cached', 'unreachable'):
        print(f"5k-code-review: organization settings: {org['note']}", file=sys.stderr, flush=True)
    if not args.keep_runs:
        try:
            removed = prune_runs(repo, roster.get('retention', {}).get('days', 14))
        except (OSError, subprocess.SubprocessError) as error:  # Cleanup never stops a review.
            removed = []
            print(f'5k-code-review: skipped cleaning up old runs: {error}', file=sys.stderr)
        if removed:
            print(f"Deleted {len(removed)} finished run{'s' if len(removed) != 1 else ''} whose review is over "
                  f"({megabytes(sum(size for _, _, size in removed))}).", flush=True)
    try:
        extra = Path(args.context).read_text() if args.context else ''
    except OSError as error:
        raise PanelError(f'cannot read --context: {error}') from error
    if args.generated:
        args.generated = str(Path(args.generated).expanduser().resolve())
        if not Path(args.generated).is_dir():
            raise PanelError(f'--generated is not a folder: {args.generated}')
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    run_dir = common / '5k-code-review' / f"{stamp}-{f'pr{args.pr}' if args.pr else 'local'}"
    (run_dir / 'reviewers').mkdir(parents=True)
    try:
        target, code_dir, diff = prepare_target(args, repo, run_dir)
        # The page's Rerun button copies this, so a person can review the change again after fixing it.
        # Generated output belongs to this revision, so a rerun after a fix must supply fresh output, not reuse it.
        target['rerun'] = shlex.join(['python3', str(Path(__file__).resolve()), *without_generated(sys.argv[1:])])
        if not diff.strip():
            raise PanelError(f"there is nothing to review: no changes between {target['base']} and the working tree")
        return review(args, repo, run_dir, target, code_dir, diff, extra, roster, reviewers)
    finally:
        if (run_dir / 'worktree').exists():
            git(['worktree', 'remove', '--force', str(run_dir / 'worktree')], repo, check=False)
        if not (run_dir / 'state.json').exists():  # Nothing ran; leave no empty run behind.
            shutil.rmtree(run_dir, ignore_errors=True)


def review(args, repo, run_dir, target, code_dir, diff, extra, roster, reviewers):
    (run_dir / 'diff.patch').write_text(diff)
    files = {'diff': str(run_dir / 'diff.patch'), 'context': str(run_dir / 'context.md'),
             'base': str(write_base_files(repo, target, run_dir))}
    stat = git([*DIFF, '--stat', target['merge_base'], target['head']], repo)
    context = context_markdown(target, files, stat, extra, args.note, args.generated)
    Path(files['context']).write_text(context)

    state = State(run_dir / 'state.json', initial_state(repo, run_dir, target, stat, roster, reviewers))
    server = None
    if not args.no_serve:
        token = secrets.token_urlsafe(12)
        try:
            server = serve(state, run_dir, args.port, token, repo, args.panel)
        except OSError as error:
            state.path.unlink()  # Nothing ran, so the run directory is removed.
            raise PanelError(f'cannot serve the live view on port {args.port}: {error}') from error
        url = f'http://127.0.0.1:{server.server_address[1]}/{token}/'
        print(f'Live view: {url}', flush=True)
        if not args.no_open:
            open_page(url)
    print(f'Run directory: {run_dir}', flush=True)
    try:
        return run_panel(args, run_dir, code_dir, state, server, context, files, roster, reviewers)
    except BaseException as error:
        message = f'{type(error).__name__}: {error}'
        state.update(lambda data: data.update(status='failed', ended_at=now(), error=message))
        if server:
            server.shutdown()
        raise


def run_panel(args, run_dir, code_dir, state, server, context, files, roster, reviewers):
    panel = Panel(run_dir, code_dir, state, args.timeout, args.retries, [args.generated] if args.generated else [])
    if server:
        server.cancel_run = panel.cancel  # The page's Cancel button.
    signal.signal(signal.SIGINT, lambda signum, frame: panel.cancel())
    signal.signal(signal.SIGTERM, lambda signum, frame: panel.cancel())

    models = roster.get('models', [])

    def fallback_reason(agent, error):
        if agent['harness'] == 'codex' and codex_model_unavailable(error):
            path, version = codex_cli()
            # The hint goes first so a long error can't push it out of the note.
            error = (f"Codex {version or 'of an unknown version'} at {path} may be out of date, which OpenAI "
                     f'reports this way: update it, and remove any older copy. {error}')
        return f"ran on Claude: {agent['harness']} failed ({error})"[:500]

    def run_single(name, spec):
        entry = lambda data: data['reviewers'][name]  # noqa: E731
        prompt = reviewer_prompt(name, spec, context, files)
        folder = run_dir / 'reviewers' / name
        result = panel.run_stage(entry, spec['agent'], prompt, validate_review, folder)
        if result is None and spec['agent']['harness'] in ('codex', 'antigravity') and not panel.cancelled.is_set():
            # Non-Claude CLI failed (signed out, out of quota): keep the panel's coverage.
            error = state.data['reviewers'][name]['error']
            fallback = dict(roster['codex_fallback'])
            note = fallback_reason(spec['agent'], error)
            state.update(lambda data: entry(data).update(agent=fallback, error=None, note=note))
            result = panel.run_stage(entry, fallback, prompt, validate_review, folder / 'fallback')
        if result:
            add_snippets(result['findings'])
        return result

    def run_multi_slot(name, spec, index):
        prompt = reviewer_prompt(name, spec, context, files)
        slot_agent = spec['sessions'][index]['agent']
        sub_entry = lambda data: data['reviewers'][name]['sessions'][index]  # noqa: E731
        folder = run_dir / 'reviewers' / name / f'model-{index + 1}'
        state.update(lambda data: (
            data['reviewers'][name].update(prompt=prompt),
            sync_multi_reviewer(data['reviewers'][name], models),
        ))
        result = panel.run_stage(sub_entry, slot_agent, prompt, validate_review, folder,
                                 on_update=lambda data: sync_multi_reviewer(data['reviewers'][name], models))
        if result:
            add_snippets(result['findings'])
        return result

    def add_snippets(findings):
        found = code_snippets(code_dir, findings)
        state.update(lambda data: data.setdefault('snippets', {}).update(found))

    tasks = []
    for name, spec in reviewers.items():
        if spec.get('sessions'):
            for index, sub in enumerate(spec['sessions']):
                if not sub['skip']:
                    tasks.append(('multi', name, spec, index))
        else:
            tasks.append(('single', name, spec, None))

    def dispatch(task):
        kind, name, spec, index = task
        return run_single(name, spec) if kind == 'single' else run_multi_slot(name, spec, index)

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        list(pool.map(dispatch, tasks))

    # Finalize multi-model reviewers: write aggregated result.json and fall back only if every model failed.
    for name, spec in reviewers.items():
        if not spec.get('sessions'):
            continue
        state.update(lambda data, n=name: sync_multi_reviewer(data['reviewers'][n], models))
        rev_state = state.data['reviewers'][name]
        if rev_state.get('result') is None and not panel.cancelled.is_set():
            non_claude = next((i for i, s in enumerate(spec['sessions']) if not s['skip'] and s['agent']['harness'] in ('codex', 'antigravity')), None)
            if non_claude is not None and not any(s['agent']['harness'] == 'claude-code' and not s['skip'] for s in spec['sessions']):
                prompt = reviewer_prompt(name, spec, context, files)
                fallback = dict(roster['codex_fallback'])
                err = rev_state['sessions'][non_claude].get('error') or 'failed'
                note = fallback_reason(spec['sessions'][non_claude]['agent'], err)
                sub_entry = lambda data, n=name, i=non_claude: data['reviewers'][n]['sessions'][i]  # noqa: E731
                state.update(lambda data, n=name, i=non_claude, fb=fallback, nt=note: (
                    data['reviewers'][n]['sessions'][i].update(agent=fb, error=None, note=nt),
                    sync_multi_reviewer(data['reviewers'][n], models),
                ))
                res = panel.run_stage(sub_entry, fallback, prompt, validate_review, run_dir / 'reviewers' / name / f'model-{non_claude + 1}' / 'fallback')
                state.update(lambda data, n=name: sync_multi_reviewer(data['reviewers'][n], models))
                if res:
                    add_snippets(res['findings'])
        if state.data['reviewers'][name].get('result') is not None:
            agg = state.data['reviewers'][name]['result']
            (run_dir / 'reviewers' / name / 'result.json').write_text(json.dumps(agg, indent=2, ensure_ascii=False))
            add_snippets(agg['findings'])

    results = {name: state.data['reviewers'][name].get('result') for name in reviewers}
    reviews = {name: result for name, result in results.items() if result is not None}
    failures = {name: state.data['reviewers'][name]['error'] for name, result in results.items() if result is None}

    if reviews and not panel.cancelled.is_set():
        panel.run_stage(lambda data: data['synthesis'], roster['synthesize']['agent'],
                        synthesis_prompt(context, reviews, failures),
                        lambda value: validate_synthesis(normalize_synthesis(value), reviews), run_dir / 'synthesis')
        if state.data['synthesis'].get('result'):
            add_snippets(state.data['synthesis']['result']['findings'])
        record, note = walkthrough_plan(args, roster, state.data['target'])
        if record != 'off':
            run_walkthroughs(panel, run_dir, state, context, roster, record, note)
    else:
        reason = 'cancelled' if panel.cancelled.is_set() else 'no reviewer reported'
        state.update(lambda data: data['synthesis'].update(status='skipped', error=reason))

    if panel.cancelled.is_set():
        final_status = 'cancelled'
    else:
        final_status = 'done' if state.data['synthesis']['status'] == 'done' else 'failed'
    state.update(lambda data: data.update(status=final_status, ended_at=now()))
    final_json = state.snapshot()
    (run_dir / 'report.html').write_text(standalone_html(final_json))
    (run_dir / 'report.md').write_text(report_markdown(json.loads(final_json)))
    if server:
        # Stopped from the keyboard: don't keep the person waiting, but give an open page a moment to see the end.
        stopped_here = panel.cancelled.is_set() and not getattr(server, 'cancel_requested', False)
        wait_for_page(state, server, limit=3 if stopped_here else 20)
    print(f"Report: {run_dir / 'report.md'}")
    print(f"Standalone page: {run_dir / 'report.html'}")
    print(f'Status: {final_status}')
    return 0 if final_status == 'done' else 1



def reopen(args):
    run_dir = Path(args.run_dir).resolve()
    page = run_dir / 'report.html'
    if not page.exists():
        raise PanelError(f'{page} does not exist; the run may still be going or was interrupted')
    open_page(page.as_uri())
    print(page)
    return 0


def attach_command(args):
    """Add videos recorded outside the panel to a finished run's finding, and rebuild its report page."""
    run_dir = Path(args.run_dir).resolve()
    state_path = run_dir / 'state.json'
    if not state_path.exists():
        raise PanelError(f'{run_dir} is not a 5k-code-review run (no state.json)')
    data = json.loads(state_path.read_text())
    ids = [f['id'] for f in ((data.get('synthesis') or {}).get('result') or {}).get('findings', [])]
    if args.finding not in ids:
        raise PanelError(f"no synthesis finding {args.finding} in this run; choose from {', '.join(ids) or 'none'}")
    out = run_dir / 'walkthroughs' / args.finding
    out.mkdir(parents=True, exist_ok=True)
    videos = []
    for index, source in enumerate(args.video, 1):
        source = Path(source)
        if source.suffix not in VIDEO_TYPES or not source.is_file():
            raise PanelError(f"{source} is not a {' or '.join(VIDEO_TYPES)} file")
        name = f'walkthrough-{index}{source.suffix}' if len(args.video) > 1 else f'walkthrough{source.suffix}'
        shutil.copyfile(source, out / name)
        videos.append({'file': name, 'title': (args.title or [])[index - 1] if args.title and index <= len(args.title) else source.stem})
    result = {'outcome': args.outcome, 'summary': args.summary, 'steps': args.step or [], 'video': videos[0]['file'] if videos else None,
              'videos': videos, 'attached': True}
    problems = validate_walkthrough({k: v for k, v in result.items() if k not in ('videos', 'attached')}, out)
    if problems:
        raise PanelError('; '.join(problems))
    walk = data.setdefault('walkthroughs', {'record': 'off', 'note': None, 'items': {}})
    walk.setdefault('items', {})[args.finding] = {**stage_entry(None), 'status': 'done', 'ended_at': now(), 'result': result}
    state_path.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    (run_dir / 'report.html').write_text(standalone_html(json.dumps(data, ensure_ascii=False)))
    print(f"Attached {len(videos)} video{'s' if len(videos) != 1 else ''} to {args.finding}: {run_dir / 'report.html'}")
    return 0


def settings_command(args):
    """Serve the latest run's page with its settings window open, so saved settings land in the repository."""
    repo = Path(git(['rev-parse', '--show-toplevel'], Path.cwd()))
    common = Path(git(['rev-parse', '--git-common-dir'], repo))
    common = common if common.is_absolute() else repo / common
    runs = sorted((common / '5k-code-review').glob('*/state.json'))
    if not runs:
        raise PanelError('no review has run in this repository yet; run `code_review.py run` once first')
    data = json.loads(runs[-1].read_text())
    roster, _ = load_roster(None, False, repo, args.panel, settings_only=True)
    refresh_settings(data, roster)
    with tempfile.TemporaryDirectory() as scratch:
        state = State(Path(scratch) / 'state.json', data)
        token = secrets.token_urlsafe(12)
        try:
            server = serve(state, runs[-1].parent, args.port, token, repo, args.panel)
        except OSError as error:
            raise PanelError(f'cannot serve the settings page on port {args.port}: {error}') from error
        url = f'http://127.0.0.1:{server.server_address[1]}/{token}/#settings'
        print(f'Settings: {url}', flush=True)
        print('Saved settings go to ' + str(Path(args.panel) if args.panel else repo / CONFIG_DIR) + '. Press Ctrl-C to stop.', flush=True)
        if not args.no_open:
            open_page(url)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            server.shutdown()
    return 0


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError('must be 1 or more')
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest='command', required=True)
    start = commands.add_parser('run', help='review the current branch (or a pull request) with the panel')
    start.add_argument('--pr', type=int, help='review this GitHub pull request in a temporary worktree')
    start.add_argument('--base', help='base for a local review (default: origin/HEAD, else the first of origin/main, origin/master, main, master)')
    start.add_argument('--only', type=lambda v: [s.strip() for s in v.split(',') if s.strip()], help='comma-separated reviewers to run')
    start.add_argument('--context', help='a file with the spec, acceptance criteria, or decisions to judge against')
    start.add_argument('--note', help='a short note every reviewer reads, such as what to focus on')
    start.add_argument('--generated', metavar='DIR', help="a folder of files generated from the change, which reviewers read as part of it")
    start.add_argument('--claude-only', action='store_true', help='run every reviewer on Claude Code')
    start.add_argument('--panel', metavar='DIR', help=f'read panel settings from DIR instead of {CONFIG_DIR} in the repository')
    start.add_argument('--concurrency', type=positive, default=8, help='reviewers running at once (default 8)')
    start.add_argument('--timeout', type=positive, default=20 * 60, metavar='SECONDS', help='limit per session (default 1200)')
    start.add_argument('--retries', type=int, choices=range(0, 6), default=2, metavar='N',
                       help='retries for a reply that breaks the output contract (0-5, default 2)')
    start.add_argument('--port', type=int, default=0, help='port for the live view (default: any free port)')
    start.add_argument('--no-open', action='store_true', help='print the live view URL without opening a browser')
    start.add_argument('--no-serve', action='store_true', help='skip the live view; write the report only')
    start.add_argument('--walkthroughs', choices=RECORD_CHOICES, help="record video walkthroughs of these findings (default: the repository's setting, else off)")
    start.add_argument('--allow-run', action='store_true', help="let walkthroughs run a fork's pull request code")
    start.add_argument('--keep-runs', action='store_true', help="don't delete finished runs whose review is over before starting")
    again = commands.add_parser('open', help="open a finished run's standalone report page")
    again.add_argument('run_dir')
    prune = commands.add_parser('prune', help='delete finished runs whose PR merged or closed, whose branch merged or is gone, or that are too old')
    prune.add_argument('--dry-run', action='store_true', help='list what would be deleted')
    prune.add_argument('--days', type=positive, help='also delete runs older than this (default: the retention setting, else 14)')
    prune.add_argument('--panel', metavar='DIR', help=f'read the retention setting from DIR instead of {CONFIG_DIR}')
    attach = commands.add_parser('attach', help="add videos recorded outside the panel to a finished run's finding")
    attach.add_argument('run_dir')
    attach.add_argument('finding', help='the synthesis finding, such as S1')
    attach.add_argument('video', nargs='+', help='.webm or .mp4 files, shown in this order')
    attach.add_argument('--outcome', choices=WALKTHROUGH_OUTCOMES, default='reproduced')
    attach.add_argument('--summary', required=True, help='what the videos show, and how much it matters')
    attach.add_argument('--title', action='append', help='a title for each video, in order (default: its file name)')
    attach.add_argument('--step', action='append', help='a step the recording took; repeat for each')
    config = commands.add_parser('settings', help="edit this repository's panel settings in the page, saving them to its config folder")
    config.add_argument('--panel', metavar='DIR', help=f'save to DIR instead of {CONFIG_DIR} in the repository')
    config.add_argument('--port', type=int, default=0, help='port for the page (default: any free port)')
    config.add_argument('--no-open', action='store_true', help='print the URL without opening a browser')
    args = parser.parse_args(argv)
    try:
        return {'run': run, 'open': reopen, 'attach': attach_command, 'prune': prune_command, 'settings': settings_command}[args.command](args)
    except PanelError as error:
        print(f'5k-code-review: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
