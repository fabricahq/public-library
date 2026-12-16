#!/usr/bin/env python3
"""Run the skeptic: fresh, read-only reviewer sessions on several model families that question a pull request's
approach and look for a simpler one, following the Elephant-Goldfish Model (https://egm.dev).

Each reviewer reads only the brief (the PR's description and commit messages, as its author wrote them) and the
code at the head, in its own session, so none sees another's answer or the conversation that built the PR. The
script writes each reviewer's JSON to the output folder and prints a summary; the agent turns them into the
canvas's skeptic cards.

    python3 skeptic.py --tree HEAD_CHECKOUT --base BASE --head HEAD --brief BRIEF.md --out DIR
"""
import argparse
import concurrent.futures
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

SKILL = Path(__file__).resolve().parent.parent
PROMPT = SKILL / 'references' / 'skeptic.md'
# One reviewer per model family, so the insights don't share one model's blind spots. --reviewer replaces them.
REVIEWERS = {
    'carbon': {'name': 'Gemini 4 Carbon', 'harness': 'antigravity', 'model': 'gemini-4-carbon', 'effort': 'high'},
    'astra': {'name': 'GPT-6.3 Astra', 'harness': 'codex', 'model': 'gpt-6.3-astra', 'effort': 'high'},
    'fable': {'name': 'Fable 5.2', 'harness': 'claude-code', 'model': 'claude-fable-5-2', 'effort': 'high'},
}
COMMANDS = {'claude-code': 'claude', 'codex': 'codex', 'antigravity': 'agy'}
# Claude reviewers get file tools only: no shell, project settings, hooks or MCP servers.
CLAUDE_TOOLS = ['Read', 'Grep', 'Glob']
CLAUDE_DENIED = ['Bash', 'Edit', 'Write', 'NotebookEdit', 'WebFetch', 'WebSearch', 'Agent', 'Task']
# In headless plan mode agy denies anything that needs approval, and a denial ends its turn with no reply at all,
# so the prompt says up front what is denied.
AGY_PREAMBLE = ('Use only your file reading, listing, and search tools. Do not run shell or terminal commands, and do not '
                'start subagents: in this mode they are denied and end the session with no reply.\n\n')
STRENGTHS = ('recommend', 'consider')


def command(agent, tree, out, prompt, last_message):
    """Return (argv, stdin) for one read-only session."""
    harness, model, effort = agent['harness'], agent['model'], agent.get('effort', 'default')
    if harness == 'claude-code':
        argv = ['claude', '-p', '--output-format', 'json', '--model', model, '--strict-mcp-config', '--add-dir', str(out),
                '--setting-sources', 'user', '--tools', ','.join(CLAUDE_TOOLS), '--permission-mode', 'dontAsk',
                '--allowedTools', *CLAUDE_TOOLS, '--disallowedTools', *CLAUDE_DENIED]
        return argv + (['--effort', effort] if effort != 'default' else []), prompt
    if harness == 'codex':
        argv = ['codex', 'exec', '--skip-git-repo-check', '-s', 'read-only', '-C', str(tree), '-c', 'mcp_servers={}',
                '-m', model, '-o', str(last_message)]
        return argv + (['-c', f'model_reasoning_effort="{effort}"'] if effort != 'default' else []) + ['-'], prompt
    if harness == 'antigravity':
        argv = ['agy', '--output-format', 'json', '--mode', 'plan', '--sandbox', '--model', model, '--add-dir', str(out)]
        # agy takes the prompt as the value of -p, which must come last; it doesn't read one from stdin.
        return argv + (['--effort', effort] if effort != 'default' else []) + ['-p', AGY_PREAMBLE + prompt], None
    raise ValueError(f'unknown harness {harness}')


def reply_text(harness, stdout, last_message):
    """The session's final answer, from what its CLI printed or wrote."""
    if harness == 'codex':
        return last_message.read_text(encoding='utf-8') if last_message.exists() else ''
    try:
        data = json.loads(stdout.strip().splitlines()[-1]) if stdout.strip() else {}
    except json.JSONDecodeError:
        return stdout
    if harness == 'antigravity':
        if data.get('status') not in (None, 'SUCCESS'):
            raise RuntimeError(f"agy ended with {data.get('status')}: {str(data.get('error') or '')[:300]}")
        return data.get('response') or ''
    if data.get('is_error'):
        raise RuntimeError(f"claude ended with an error: {str(data.get('result') or '')[:300]}")
    return data.get('result') or ''


def extract_json(text):
    """The last ```json block in a reply, else its last {...} object."""
    text = text or ''
    candidates = re.findall(r'```json\s*(\{.*?\})\s*```', text, re.S) or ([text[text.find('{'):text.rfind('}') + 1]] if '{' in text else [])
    for candidate in reversed(candidates):
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue
    raise ValueError('the reply has no JSON object')


def problems(value):
    """What breaks the output contract in references/skeptic.md, as lines to quote back to the session."""
    bad = []
    if not isinstance(value, dict):
        return ['the reply must be one JSON object']
    for key in ('problem', 'sketch'):
        if not isinstance(value.get(key), str) or not value[key].strip():
            bad.append(f'{key} must be a non-empty string')
    if not isinstance(value.get('holdsUp'), list):
        bad.append('holdsUp must be a list')
    insights = value.get('insights')
    if not isinstance(insights, list):
        return bad + ['insights must be a list']
    for k, it in enumerate(insights):
        if not isinstance(it, dict):
            bad.append(f'insights[{k}] must be an object'); continue
        for key in ('title', 'problem', 'recommendation'):
            if not isinstance(it.get(key), str) or not it[key].strip():
                bad.append(f'insights[{k}].{key} must be a non-empty string')
        if it.get('strength') not in STRENGTHS:
            bad.append(f'insights[{k}].strength must be recommend or consider')
        for key in ('today', 'simpler', 'removes', 'files'):
            if key in it and not isinstance(it[key], list):
                bad.append(f'insights[{k}].{key} must be a list')
    return bad


def run_one(key, agent, tree, out, prompt, timeout):
    """Run one reviewer to a valid reply, asking once more with the problems quoted when it breaks the contract."""
    folder = out / key
    folder.mkdir(parents=True, exist_ok=True)
    result = {'key': key, **agent, 'ran': False}
    if not shutil.which(COMMANDS[agent['harness']]):
        result['error'] = f"{COMMANDS[agent['harness']]} is not installed"
        return result
    current = prompt
    for attempt in (1, 2):
        last = folder / f'last-message-{attempt}.txt'
        argv, stdin = command(agent, tree, out, current, last)
        (folder / f'prompt-{attempt}.md').write_text(current, encoding='utf-8')
        try:
            done = subprocess.run(argv, cwd=tree, input=stdin, stdin=None if stdin is not None else subprocess.DEVNULL,
                                  capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
        except subprocess.TimeoutExpired:
            result['error'] = f'timed out after {timeout} seconds'
            return result
        (folder / f'output-{attempt}.txt').write_text(done.stdout + ('\n--- stderr ---\n' + done.stderr if done.stderr else ''), encoding='utf-8')
        try:
            text = reply_text(agent['harness'], done.stdout, last)
        except RuntimeError as error:
            result['error'] = str(error)
            return result
        if done.returncode != 0 and not text:
            result['error'] = f"{COMMANDS[agent['harness']]} exited with status {done.returncode}: {(done.stderr or done.stdout).strip()[-300:]}"
            return result
        (folder / f'reply-{attempt}.md').write_text(text or '', encoding='utf-8')
        try:
            value = extract_json(text)
            bad = problems(value)
        except ValueError as error:
            value, bad = None, [str(error)]
        if not bad:
            (folder / 'result.json').write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding='utf-8')
            return {**result, 'ran': True, 'result': value}
        current = (prompt + '\n\n---\n\nYou already did this review. Your reply was:\n\n' + (text or '(empty)')
                   + '\n\nIt did not meet the output contract:\n' + '\n'.join(f'- {b}' for b in bad)
                   + '\n\nReply again with only the corrected JSON object in one ```json block.')
    result['error'] = 'invalid output: ' + '; '.join(bad[:5])
    return result


def parse_reviewer(text):
    """--reviewer KEY=NAME,HARNESS,MODEL[,EFFORT], such as carbon='Gemini 4 Carbon,antigravity,gemini-4-carbon,high'."""
    key, _, rest = text.partition('=')
    parts = [p.strip() for p in rest.split(',')]
    if not key or len(parts) not in (3, 4) or parts[1] not in COMMANDS:
        raise argparse.ArgumentTypeError(f"use KEY=NAME,HARNESS,MODEL[,EFFORT] with HARNESS one of {', '.join(COMMANDS)}")
    return key.strip(), {'name': parts[0], 'harness': parts[1], 'model': parts[2], 'effort': parts[3] if len(parts) == 4 else 'default'}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--tree', required=True, help="a checkout of the PR's head, where the sessions run")
    ap.add_argument('--base', required=True, help='the base the PR merges into')
    ap.add_argument('--head', default='HEAD', help="the PR's head commit")
    ap.add_argument('--brief', required=True, help="the PR's title, description and commit messages, as its author wrote them")
    ap.add_argument('--out', required=True, help='a folder for the diff, each session and its result')
    ap.add_argument('--only', help='comma-separated reviewer keys to run, such as fable')
    ap.add_argument('--reviewer', action='append', type=parse_reviewer, help="replace the reviewers: KEY=NAME,HARNESS,MODEL[,EFFORT], repeatable")
    ap.add_argument('--timeout', type=int, default=1200, help='seconds each session may take')
    o = ap.parse_args(argv)
    tree, out = Path(o.tree).resolve(), Path(o.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    reviewers = dict(o.reviewer) if o.reviewer else dict(REVIEWERS)
    if o.only:
        keys = [k.strip() for k in o.only.split(',') if k.strip()]
        unknown = [k for k in keys if k not in reviewers]
        if unknown:
            ap.error(f"unknown reviewer {', '.join(unknown)}; choose from {', '.join(reviewers)}")
        reviewers = {k: reviewers[k] for k in keys}
    diff = subprocess.run(['git', 'diff', '--no-color', f'{o.base}...{o.head}'], cwd=tree, capture_output=True, text=True, encoding='utf-8', errors='replace', check=True).stdout
    (out / 'diff.patch').write_text(diff, encoding='utf-8')
    prompt = PROMPT.read_text(encoding='utf-8').replace('{{DIFF}}', str(out / 'diff.patch')).replace('{{BRIEF}}', Path(o.brief).read_text(encoding='utf-8').strip())
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(reviewers) or 1) as pool:
        results = list(pool.map(lambda kv: run_one(kv[0], kv[1], tree, out, prompt, o.timeout), reviewers.items()))
    summary = {'reviewers': [{k: v for k, v in r.items() if k != 'result'} for r in results],
               'results': {r['key']: r['result'] for r in results if r.get('ran')}}
    (out / 'summary.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
    json.dump(summary, sys.stdout, indent=2, ensure_ascii=False)
    print()
    return 0 if summary['results'] else 1


if __name__ == '__main__':
    sys.exit(main())
