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
CONTRACT_HEADING = '## Output contract'
# One reviewer per model family, so the insights don't share one model's blind spots. --reviewer replaces them.
REVIEWERS = {
    'carbon': {'name': 'Gemini 4 Carbon', 'harness': 'antigravity', 'model': 'gemini-4-carbon', 'effort': 'high'},
    'astra': {'name': 'GPT-6.3 Astra', 'harness': 'codex', 'model': 'gpt-6.3-astra', 'effort': 'high'},
    'fable': {'name': 'Fable 5.2', 'harness': 'claude-code', 'model': 'claude-fable-5-2', 'effort': 'high'},
}
COMMANDS = {'claude-code': 'claude', 'codex': 'codex', 'antigravity': 'agy'}
# Claude reviewers get file tools only: no shell, no project settings or project hooks, no MCP servers.
CLAUDE_TOOLS = ['Read', 'Grep', 'Glob']
CLAUDE_DENIED = ['Bash', 'Edit', 'Write', 'NotebookEdit', 'WebFetch', 'WebSearch', 'Agent', 'Task']
# In headless plan mode agy denies anything that needs approval, and a denial ends its turn with no reply at all,
# so the prompt says up front what is denied.
AGY_PREAMBLE = ('Use only your file reading, listing, and search tools. Do not run shell or terminal commands, and do not '
                'start subagents: in this mode they are denied and end the session with no reply.\n\n')
# agy takes the prompt as one argument, and Linux caps a single argument at 128 KiB.
AGY_PROMPT_LIMIT = 120_000
KINDS = ('recommend', 'consider')
MAX_INSIGHTS = 3
INSIGHT_KEYS = {'title', 'kind', 'problem', 'recommendation', 'removes', 'cost', 'illustration', 'details'}

_claude_help = None


def claude_supports(flag):
    """Whether this Claude Code's --help lists `flag`; older versions lack some hardening options."""
    global _claude_help
    if _claude_help is None:
        try:
            _claude_help = subprocess.run(['claude', '--help'], capture_output=True, text=True, timeout=30).stdout
        except (OSError, subprocess.TimeoutExpired):
            _claude_help = ''
    return flag in _claude_help


def command(agent, tree, inputs, prompt, last_message):
    """Return (argv, stdin) for one read-only session. `inputs` is the folder that holds only the diff, so no session
    can read another's answer."""
    harness, model, effort = agent['harness'], agent['model'], agent.get('effort', 'default')
    if harness == 'claude-code':
        # Layered, so each holds where the installed version lacks another: user settings only; only the file
        # tools exist; anything else is denied rather than asked about; and the deny list as a last layer.
        argv = ['claude', '-p', '--output-format', 'json', '--model', model, '--strict-mcp-config', '--add-dir', str(inputs),
                '--setting-sources', 'user']
        if claude_supports('--restricted'):
            argv += ['--restricted']
        if claude_supports('--tools'):
            argv += ['--tools', ','.join(CLAUDE_TOOLS)]
        if claude_supports('dontAsk'):
            argv += ['--permission-mode', 'dontAsk']
        argv += ['--allowedTools', *CLAUDE_TOOLS, '--disallowedTools', *CLAUDE_DENIED]
        return argv + (['--effort', effort] if effort != 'default' else []), prompt
    if harness == 'codex':
        argv = ['codex', 'exec', '--skip-git-repo-check', '-s', 'read-only', '-C', str(tree), '-c', 'mcp_servers={}',
                '-m', model, '-o', str(last_message)]
        return argv + (['-c', f'model_reasoning_effort="{effort}"'] if effort != 'default' else []) + ['-'], prompt
    if harness == 'antigravity':
        argv = ['agy', '--output-format', 'json', '--mode', 'plan', '--sandbox', '--model', model, '--add-dir', str(inputs)]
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
    if not isinstance(data, dict):
        return stdout
    if harness == 'antigravity':
        if data.get('status') not in (None, 'SUCCESS'):
            raise RuntimeError(f"agy ended with {data.get('status')}: {str(data.get('error') or '')[:300]}")
        return data.get('response') or ''
    if data.get('is_error'):
        raise RuntimeError(f"claude ended with an error: {str(data.get('result') or '')[:300]}")
    return data.get('result') or ''


def extract_json(text):
    """The last ```json block in a reply that parses, else the last top-level {...} object in it that parses."""
    text = text or ''
    for block in reversed(re.findall(r'```json\s*(\{.*?\})\s*```', text, re.S)):
        try:
            return json.loads(block)
        except json.JSONDecodeError:
            continue
    found, decoder, i = None, json.JSONDecoder(), text.find('{')
    while i != -1:
        try:
            value, end = decoder.raw_decode(text, i)
        except json.JSONDecodeError:
            i = text.find('{', i + 1)
            continue
        if isinstance(value, dict):
            found = value
        i = text.find('{', end)
    if found is None:
        raise ValueError('the reply has no JSON object')
    return found


def is_text(v):
    return isinstance(v, str) and bool(v.strip())


def is_texts(v):
    return isinstance(v, list) and all(is_text(x) for x in v)


def is_rows(v):
    return isinstance(v, list) and bool(v) and all(isinstance(r, list) and r and all(is_text(x) for x in r) for r in v)


def problems(value):
    """What breaks the output contract in references/skeptic.md, as lines to quote back to the session."""
    if not isinstance(value, dict):
        return ['the reply must be one JSON object']
    bad = [f'unknown key {k}' for k in sorted(set(value) - {'problem', 'sketch', 'holdsUp', 'insights'})]
    for key in ('problem', 'sketch'):
        if not is_text(value.get(key)):
            bad.append(f'{key} must be a non-empty string')
    holds = value.get('holdsUp')
    if not isinstance(holds, list) or not all(isinstance(h, dict) and set(h) == {'title', 'why'} and is_text(h['title']) and is_text(h['why']) for h in holds):
        bad.append('holdsUp must be a list of {"title", "why"} objects with string values')
    insights = value.get('insights')
    if not isinstance(insights, list):
        return bad + ['insights must be a list']
    if len(insights) > MAX_INSIGHTS:
        bad.append(f'insights holds at most {MAX_INSIGHTS}; keep the strongest')
    for k, it in enumerate(insights):
        if not isinstance(it, dict):
            bad.append(f'insights[{k}] must be an object'); continue
        bad += [f'insights[{k}] has unknown key {x}' for x in sorted(set(it) - INSIGHT_KEYS)]
        for key in ('title', 'problem', 'recommendation'):
            if not is_text(it.get(key)):
                bad.append(f'insights[{k}].{key} must be a non-empty string')
        if it.get('kind') not in KINDS:
            bad.append(f'insights[{k}].kind must be recommend or consider')
        if 'cost' in it and not isinstance(it['cost'], str):
            bad.append(f'insights[{k}].cost must be a string')
        for key in ('removes', 'details'):
            if key in it and not is_texts(it[key]):
                bad.append(f'insights[{k}].{key} must be a list of strings')
        ill = it.get('illustration')
        if ill is not None and not (isinstance(ill, dict) and set(ill) <= {'before', 'after'} and is_rows(ill.get('before')) and is_rows(ill.get('after'))):
            bad.append(f'insights[{k}].illustration must be {{"before", "after"}}, each a list of rows, each row a list of strings')
    return bad


def contract():
    """The output contract alone, from references/skeptic.md, for a retry."""
    text = PROMPT.read_text(encoding='utf-8')
    return text[text.index(CONTRACT_HEADING):] if CONTRACT_HEADING in text else text


def retry_prompt(text, bad):
    """A retry carries only the earlier reply, the contract it broke and how: the review itself is done."""
    return ('You reviewed a pull request and replied with the text below, but the JSON at its end does not meet the '
            'output contract. Do not review again and do not open any files: rewrite only the JSON.\n\n'
            '--- Your reply ---\n' + (text or '(empty)') + '\n--- End of your reply ---\n\n' + contract()
            + '\n\nWhat is wrong:\n' + '\n'.join(f'- {b}' for b in bad)
            + '\n\nReply with only the corrected JSON object in one ```json block.')


def run_one(key, agent, tree, inputs, folder, prompt, timeout):
    """Run one reviewer to a valid reply, asking once more with the problems quoted when it breaks the contract."""
    folder.mkdir(parents=True, exist_ok=True)
    result = {'key': key, **agent, 'ran': False}
    tool = COMMANDS[agent['harness']]
    if not shutil.which(tool):
        result['error'] = f'{tool} is not installed'
        return result
    current = prompt
    for attempt in (1, 2):
        last = folder / f'last-message-{attempt}.txt'
        last.unlink(missing_ok=True)  # an answer left by an earlier run in a reused folder is never this one's
        argv, stdin = command(agent, tree, inputs, current, last)
        if agent['harness'] == 'antigravity' and len(argv[-1].encode('utf-8')) > AGY_PROMPT_LIMIT:
            result['error'] = (f"the prompt is {len(argv[-1].encode('utf-8')):,} bytes, more than agy can take as one "
                               f'argument ({AGY_PROMPT_LIMIT:,}); shorten the brief')
            return result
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
        # Codex writes its last message even when the run fails, so its exit status decides.
        if done.returncode != 0 and (not text or agent['harness'] == 'codex'):
            result['error'] = f'{tool} exited with status {done.returncode}: {(done.stderr or done.stdout).strip()[-300:]}'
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
        current = retry_prompt(text, bad)
    result['error'] = 'invalid output: ' + '; '.join(bad[:5])
    return result


def run_safely(key, agent, *args):
    """run_one, with any unexpected failure reported as that reviewer's error, so the others still finish."""
    try:
        return run_one(key, agent, *args)
    except Exception as error:  # noqa: BLE001  (one reviewer's crash must not lose the rest)
        return {'key': key, **agent, 'ran': False, 'error': f'{type(error).__name__}: {error}'}


def parse_reviewer(text):
    """--reviewer KEY=NAME,HARNESS,MODEL[,EFFORT], such as carbon='Gemini 4 Carbon,antigravity,gemini-4-carbon,high'.
    The name may itself hold commas: the harness is the first field from the right that names one."""
    key, _, rest = text.partition('=')
    key = key.strip()
    if not re.fullmatch(r'[a-z0-9_-]+', key):
        # The key names the reviewer's folder under --out, so it can never be a path.
        raise argparse.ArgumentTypeError(f'reviewer key {key!r} must be lowercase letters, digits, "-" or "_"')
    for fields in (3, 2):  # HARNESS,MODEL,EFFORT after the name, else HARNESS,MODEL
        parts = [p.strip() for p in rest.rsplit(',', fields)]
        if len(parts) == fields + 1 and parts[1] in COMMANDS and parts[0] and all(parts[2:]):
            return key, {'name': parts[0], 'harness': parts[1], 'model': parts[2], 'effort': parts[3] if fields == 3 else 'default'}
    raise argparse.ArgumentTypeError(f"use KEY=NAME,HARNESS,MODEL[,EFFORT] with HARNESS one of {', '.join(COMMANDS)}")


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
    tree, out, brief = Path(o.tree).resolve(), Path(o.out).resolve(), Path(o.brief)
    if not brief.is_file():
        ap.error(f'--brief {brief} is not a file')
    if not tree.is_dir():
        ap.error(f'--tree {tree} is not a folder')
    reviewers = dict(o.reviewer) if o.reviewer else dict(REVIEWERS)
    if o.only:
        keys = [k.strip() for k in o.only.split(',') if k.strip()]
        unknown = [k for k in keys if k not in reviewers]
        if unknown:
            ap.error(f"unknown reviewer {', '.join(unknown)}; choose from {', '.join(reviewers)}")
        reviewers = {k: reviewers[k] for k in keys}
    diff = subprocess.run(['git', 'diff', '--no-color', f'{o.base}...{o.head}'], cwd=tree, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if diff.returncode != 0:
        ap.error(f'git diff {o.base}...{o.head} failed: {diff.stderr.strip()[-300:]}')
    if not diff.stdout.strip():
        ap.error(f'{o.base}...{o.head} has no changes to review')
    # The diff sits alone in its own folder, the only one the sessions are given, so none reads another's answer.
    inputs = out / 'input'
    inputs.mkdir(parents=True, exist_ok=True)
    (inputs / 'diff.patch').write_text(diff.stdout, encoding='utf-8')
    prompt = PROMPT.read_text(encoding='utf-8').replace('{{DIFF}}', str(inputs / 'diff.patch')).replace('{{BRIEF}}', brief.read_text(encoding='utf-8').strip())
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(reviewers) or 1) as pool:
        results = list(pool.map(lambda kv: run_safely(kv[0], kv[1], tree, inputs, out / 'reviewers' / kv[0], prompt, o.timeout), reviewers.items()))
    summary = {'reviewers': [{k: v for k, v in r.items() if k != 'result'} for r in results],
               'results': {r['key']: r['result'] for r in results if r.get('ran')}}
    (out / 'summary.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
    json.dump(summary, sys.stdout, indent=2, ensure_ascii=False)
    print()
    return 0 if summary['results'] else 1


if __name__ == '__main__':
    sys.exit(main())
