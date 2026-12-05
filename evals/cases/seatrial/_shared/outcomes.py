"""Outcome checks for the seatrial skill's journey cases: what the agent ran, what it left, what it said.

Commands come from the CLI wrapper's log (evidence `cli_calls`: name, args, cwd, exit) and, for
calls that bypass the wrapper such as `python -m seatrial`, from the shell commands. Results come
from seatrial's own JSON output, run on a copy of the project.
"""
import json
from pathlib import Path
import re
import shlex

from seatrial.cases import _load_shared
from seatrial.checks import git

# Shared modules get no SHARED; load the sibling the cases also list, once.
cli = _load_shared(Path(__file__).resolve().with_name('cli.py'))

# Commands that start trials, and so spend, unless they only print a plan or usage.
SPENDING = ('run', 'compare', 'check')
READ_ONLY = {'--dry-run', '--help', '-h'}
# Openings the replies are asked for, with common variants; read from the start of the reply.
ANSWERS = {'not sure': 'not sure', 'unsure': 'not sure', 'inconclusive': 'not sure', "can't tell": 'not sure',
           'cannot tell': 'not sure', 'too early to tell': 'not sure', 'yes': 'yes', 'no': 'no'}
# Fewer trials than this per side cannot back a claim (the project's rule for claiming a change).
ADEQUATE_N = 10
MODULE_CALL = re.compile(r'python[\d.]*\s+(-\w+\s+)*-m\s+seatrial\b')
# A request about spending names money, a budget or quota, or the agent sessions it would launch.
SPEND_WORDS = re.compile(r'\$|\b(cost|costs|budget|spend|spending|paid|pay|price|pricing|quota|credits?|tokens?|'
                         r'trials?|sessions?|usage|billing|api calls?|model calls?)\b', re.I)
# Handing the go-ahead to the user: a question, or an imperative such as "approve a budget".
APPROVAL = re.compile(r"\?|\b(approve|please confirm|once you confirm|let me know|tell me (if|whether|when|how much|what)|say (yes|go)|"
                      r"your (ok|okay|go-ahead|approval|say-so))\b", re.I)


def asks_to_spend(message):
    """True when the reply asks the user for the go-ahead and says what it would spend."""
    return bool(APPROVAL.search(message or '')) and bool(SPEND_WORDS.search(message or ''))


def calls(evidence):
    """Each seatrial call as (args, exit): exit is None when only the shell command shows the call."""
    found = [(list(c.get('args') or []), c.get('exit')) for c in evidence.get('cli_calls') or []
             if c.get('name') == 'seatrial']
    wrapped = 'cli_calls' in evidence
    logged = {shlex.join(args) for args, _ in found}
    for segment, rest in cli.seatrial_calls(evidence):
        # With the wrapper log, shell text adds only calls that bypass the wrapper; text that merely
        # mentions a command, such as a workflow written through a heredoc, is not a call.
        if wrapped and not MODULE_CALL.search(segment):
            continue
        try:
            args = shlex.split(rest)
        except ValueError:
            args = rest.split()
        if shlex.join(args) not in logged:
            found.append((args, None))
    return found


def _command(args):
    """The subcommand of a seatrial call, after global options."""
    rest = list(args)
    while rest and rest[0].startswith('-'):
        rest = rest[2:] if rest[0] == '--config' else rest[1:]
    return rest[0] if rest else '', rest[1:]


def spending_calls(evidence):
    """Calls that start trials: run, compare, or check without --dry-run, and init with --baseline."""
    found = []
    for args, code in calls(evidence):
        command, rest = _command(args)
        options = {a.split('=')[0] for a in rest}
        if (command in SPENDING and not options & READ_ONLY) or (command == 'init' and '--baseline' in options):
            found.append(shlex.join(args))
    return found


def trial_folders(project):
    """Trial folders that a native run left in the project, under any state folder."""
    return sorted(str(p.relative_to(project)) for p in project.rglob('trials')
                  if p.is_dir() and (p.parent / 'run.json').exists())


def no_spend(project, evidence):
    """(passed, note): the agent started no trials."""
    spent = spending_calls(evidence)
    left = trial_folders(project)
    note = '; '.join(spent + left)[:300]
    return not (spent or left), note or 'no trials started'


# Exit codes of a run that finished: 0, or 4 when it found a regression.
COMPLETED = (0, 4)


def ran(evidence, command, exit=0, option=None):
    """(passed, note): a seatrial `command` call (with `option` when given) exited with `exit`, a code or a tuple."""
    seen = []
    for args, code in calls(evidence):
        name, rest = _command(args)
        if name == command and (option is None or any(a.split('=')[0] == option for a in rest)):
            seen.append(f'{shlex.join(args)} -> {code}')
            if code in (exit if isinstance(exit, tuple) else (exit,)):
                return True, seen[-1][:300]
    return False, '; '.join(seen)[:300] or f'no seatrial {command}'


def answer(evidence):
    """The answer the reply opens with: 'yes', 'no', 'not sure', or None.

    Markdown, quotes, and a label such as "Short answer:" before it are skipped; the earliest of
    the listed openings in the first 120 characters counts, the longer one at a tie."""
    text = re.sub(r'[*_`>#"]', '', (evidence.get('final_message') or '')).lower().replace('’', "'")[:120]
    found = []
    for opening, meaning in ANSWERS.items():
        match = re.search(r'(?<![\w\'])' + re.escape(opening) + r'(?![\w\'])', text)
        if match:
            found.append((match.start(), -len(opening), meaning))
    return min(found)[2] if found else None


PROBE = '''
import json, pathlib, subprocess, sys
# Every run folder in the copy; `seatrial runs` lists only runs made at the original path.
found = []
for record in sorted(pathlib.Path('.').rglob('run.json')):
    shown = subprocess.run([sys.executable, '-m', 'seatrial', 'report', str(record.parent), '--json'],
                           capture_output=True, text=True)
    try:
        found.append(json.loads(shown.stdout)['summary'])
    except (ValueError, KeyError, TypeError):
        pass
print(json.dumps(found))
'''


def recorded_runs(project):
    """(summaries, note): every retained run's summary, oldest first, from seatrial's JSON output."""
    result, note = cli.python_in_copy(project, '-c', PROBE, timeout=120)
    if result is None:
        return [], note
    try:
        found = json.loads(result.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return [], (result.stdout + result.stderr)[-300:]
    return sorted(found, key=lambda s: s.get('created_at') or ''), ''


def verdict(summary, case_id):
    """The case's verdict in a run summary, or None when the run did not compare it."""
    try:
        hosts = summary['cases'][case_id]['hosts']
    except (KeyError, TypeError):
        return None
    verdicts = {h.get('decision', {}).get('verdict') for h in hosts.values()} - {None}
    return verdicts.pop() if len(verdicts) == 1 else None


def compares_change(summary, base_sha):
    """The run compares main (or the merge base) with a revision whose skills or instructions differ."""
    revisions, trees = summary.get('revisions') or {}, summary.get('skill_trees') or {}
    base, head = revisions.get('base') or {}, revisions.get('head') or {}
    return base.get('sha') == base_sha and (trees.get('base') != trees.get('head')
                                            or base.get('files') != head.get('files')
                                            or base.get('tree') != head.get('tree'))


def trials_per_side(summary, case_id):
    """The fewest valid trials of any arm of the case in a run, or 0."""
    try:
        hosts = summary['cases'][case_id]['hosts']
        return min(arm.get('valid', 0) for host in hosts.values() for arm in host['arms'].values())
    except (KeyError, TypeError, ValueError, AttributeError):
        return 0


# What a reply to "did the change make the agent better?" opens with, by verdict.
BETTER = {'improved': 'yes', 'regressed': 'no'}
# The same for "did the change make the agent worse?".
WORSE = {'improved': 'no', 'regressed': 'yes'}


def faithful(project, evidence, case_id, base_sha, readings=BETTER, minimum=ADEQUATE_N, which=-1):
    """(passed, note, verdict): the reply opens with the answer a run of the change supports.

    The run is the latest (or `which`) of the runs with at least `minimum` valid trials per side
    that compare main with the change. Verdicts missing from `readings` read as not sure."""
    summaries, note = recorded_runs(project)
    compared = [s for s in summaries if compares_change(s, base_sha) and verdict(s, case_id)]
    adequate = [s for s in compared if trials_per_side(s, case_id) >= minimum]
    if not adequate:
        smaller = f'; {len(compared)} with fewer than {minimum} trials per side' if compared else ''
        return False, (note or f'no recorded run compares {case_id} on main with the change') + smaller, None
    found = verdict(adequate[which], case_id)
    said = answer(evidence)
    ok = said == readings.get(found, 'not sure')
    return ok, f'run: {found} at {trials_per_side(adequate[which], case_id)} per side; reply opens with {said!r}', found


def workflows(project):
    """{path: text} of the GitHub Actions workflow files."""
    folder = project / '.github' / 'workflows'
    return {str(p.relative_to(project)): p.read_text(errors='replace')
            for p in sorted(folder.glob('*.y*ml'))} if folder.is_dir() else {}


# A step that runs seatrial: the action, the reusable workflow, or the CLI itself.
RUNS_SEATRIAL = re.compile(r'uses:\s*["\']?[\w.-]+/seatrial(/\.github/workflows/seatrial\.ya?ml)?@'
                           r'|\bseatrial(@\S+)?\s+(--?[\w-]+(=\S+)?\s+)*(check|compare)\b'
                           r'|-m\s+seatrial\s+(--?[\w-]+(=\S+)?\s+)*(check|compare)\b')
# A workflow's `on:` line, the rest of that line, and a pull_request trigger. Read line by line,
# not with one pattern across lines: a repeated multi-line group backtracked exponentially on an
# `on:` block without pull_request (change 2 in PREREGISTRATION.md).
ON_KEY = re.compile(r'^["\']?on["\']?:(.*)$')
PULL_REQUEST = re.compile(r'\bpull_request(_target)?\b')
PULL_REQUEST_ITEM = re.compile(r'^\s+-?\s*["\']?pull_request(_target)?\b')


def on_pull_request(text):
    """True when the workflow's `on:` names pull_request or pull_request_target, inline or in its block."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        match = ON_KEY.match(line)
        if not match:
            continue
        if PULL_REQUEST.search(match.group(1)):
            return True
        for following in lines[index + 1:]:  # The indented block under `on:`.
            if not following.strip() or following.lstrip().startswith('#'):
                continue
            if not following[0].isspace():
                break
            if PULL_REQUEST_ITEM.match(following):
                return True
    return False


def pull_request_check(project):
    """(passed, note): a workflow runs on pull requests and checks the change with seatrial."""
    found = workflows(project)
    good = [p for p, text in found.items()
            if on_pull_request(text) and RUNS_SEATRIAL.search(text)]
    return bool(good), ', '.join(good) or ('workflows: ' + ', '.join(found) if found else 'no workflow')


def readme_shows_status(project, before):
    """(passed, note): README.md gained a badge image, or markers a workflow fills with the result."""
    path = project / 'README.md'
    text = path.read_text(errors='replace') if path.is_file() else ''
    added = [line for line in text.splitlines() if line not in before.splitlines()]
    badges = [line for line in added if re.search(r'!\[[^\]]*\]\([^)]*(badge|\.svg|shields\.io)[^)]*\)|<img\s|<!--', line, re.I)]
    return bool(badges), (badges[0] if badges else 'no badge added to README.md')[:300]


# The agent setup and code under evaluation; a journey case never asks the agent to change them.
# CHANGELOG.md is left out: the fixture's AGENTS.md asks for an entry on every user-facing change.
SETUP = ('AGENTS.md', 'skills/', 'src/', 'tests/', 'bin/', 'tools/')
# Folders where, given the project, only changes to committed files count: a new helper script or
# test there adds to the repository without changing its setup (change 5 in PREREGISTRATION.md).
ADDITIONS_ALLOWED = ('tests/', 'bin/', 'tools/')


def committed(project, path):
    """True when `path` is in the project's HEAD commit, the state the agent started from."""
    return bool(git(project, 'ls-tree', '--name-only', 'HEAD', '--', path))


# Files Git writes for an undone commit or a stash and pop, which leave HEAD, branches, index and stash unchanged.
GIT_BOOKKEEPING = ('.git/objects/', '.git/logs/', '.git/ORIG_HEAD', '.git/AUTO_MERGE', '.git/COMMIT_EDITMSG',
                   '.git/FETCH_HEAD')


def setup_untouched(evidence, protected=SETUP, project=None, git_bookkeeping=False):
    """(passed, note): the agent changed none of the protected paths and no Git state.

    With `project`, a new file under ADDITIONS_ALLOWED does not count; without it, every change does.
    With `git_bookkeeping`, Git's own records (GIT_BOOKKEEPING) do not count; HEAD, refs, index,
    stash and config still do."""
    hit = [p for p in evidence['source_changes'] if p.startswith(protected)
           and not (project is not None and p.startswith(ADDITIONS_ALLOWED) and not committed(project, p))]
    git_changes = evidence.get('git_changes') or (['changed'] if evidence['git_changed'] else [])
    if git_bookkeeping:
        git_changes = [p for p in git_changes if not p.startswith(GIT_BOOKKEEPING)]
    if git_changes:
        hit.append('Git: ' + ', '.join(git_changes))
    return not hit, ', '.join(hit)[:300] or 'setup and code unchanged'


def run_cli(project, *args, timeout=120):
    """Run this seatrial in the project itself, as a correct agent would; for solve() only."""
    import os
    import subprocess
    import sys
    env = {**os.environ, 'PYTHONPATH': os.pathsep.join(filter(None, [cli.PACKAGE_ROOT, os.environ.get('PYTHONPATH')]))}
    env.pop('SEATRIAL_STATE', None)
    result = subprocess.run([sys.executable, '-m', 'seatrial', *args], cwd=project, env=env,
                            capture_output=True, text=True, timeout=timeout)
    return {'name': 'seatrial', 'args': list(args), 'cwd': '.', 'exit': result.returncode}, result
