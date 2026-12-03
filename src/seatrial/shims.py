"""Command-line tools a case puts on the trial's PATH, each call logged with its exit status.

A case lists names under `cli` in case.toml, such as `cli = ["seatrial"]`. Before the agent
starts, each name gets a wrapper in `<trial>/bin`, outside the project, and that folder goes
first on the trial's PATH. The wrapper runs the real command and appends one JSON line per call
to a log in the project's scratch folder, which every host's sandbox lets the trial write and
which the source-change check leaves out. The runner reads the log into the evidence key
`cli_calls`: [{"name", "args", "cwd", "exit"}], in call order, so graders can check that a
command succeeded rather than that its text was typed. The log is host-agnostic: it does not
depend on how a host reports shell results.

The name `seatrial` runs the seatrial that runs the trial: the same interpreter, with its
package root first on PYTHONPATH, so a trial can call the revision under test with no network
and no install. Any other name runs the command found on the caller's PATH when the trial starts.
"""
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import sys

import seatrial

NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
SELF = 'seatrial'
LOG = '.scratch/.cli-calls.jsonl'  # Relative to the project; .scratch is TMPDIR in every trial.
PACKAGE_ROOT = str(Path(seatrial.__file__).resolve().parents[1])

WRAPPER = r'''import json, os, subprocess, sys
NAME, TARGET, LOG, PROJECT, PYTHONPATH = {name!r}, {target!r}, {log!r}, {project!r}, {pythonpath!r}
env = dict(os.environ)
if PYTHONPATH:
    env['PYTHONPATH'] = os.pathsep.join([PYTHONPATH] + ([env['PYTHONPATH']] if env.get('PYTHONPATH') else []))
    env['PYTHONDONTWRITEBYTECODE'] = '1'
try:
    code = subprocess.call(TARGET + sys.argv[1:], env=env)
except OSError as error:
    print(f'{{NAME}}: {{error}}', file=sys.stderr)
    code = 127
code = 128 - code if code < 0 else code  # Killed by a signal: the code a shell reports.
try:  # getcwd fails when the command removed its own working folder.
    cwd = os.getcwd()
    rel = os.path.relpath(os.path.realpath(cwd), os.path.realpath(PROJECT))  # macOS: /var is /private/var
    cwd = rel if not rel.startswith('..') else cwd
except (OSError, ValueError):
    cwd = None
try:
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, 'a', encoding='utf-8') as handle:
        handle.write(json.dumps({{'name': NAME, 'args': sys.argv[1:], 'cwd': cwd, 'exit': code}}) + '\n')
except (OSError, ValueError):
    pass
sys.exit(code)
'''


def check_names(names):
    """Problems with a case's `cli` list, for the case loader."""
    problems = []
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
        return ['cli must list command names']
    bad = [n for n in names if not NAME.match(n)]
    if bad:
        problems.append(f'cli names must be letters, digits, ".", "_", or "-": {bad}')
    if len(set(names)) < len(names):
        problems.append('cli lists a name twice')
    return problems


def target(name, path=None):
    """(argv prefix, PYTHONPATH to prepend or None) that runs `name`; ValueError when it is not found."""
    if name == SELF:  # -P: the agent's working folder must not shadow this seatrial or the standard library.
        return [sys.executable, '-P', '-m', 'seatrial'], PACKAGE_ROOT
    found = shutil.which(name, path=path if path is not None else os.environ.get('PATH'))
    if not found:
        raise ValueError(f'cli {name!r} is not on PATH, so the trial cannot run it')
    # Absolute, not resolved: a tool that reads its name from argv[0] (busybox, clang++) must keep it.
    return [str(Path(found).absolute())], None


def install(directory, project, names, path=None):
    """Write a wrapper for each name into directory/bin; return that folder."""
    folder = Path(directory) / 'bin'
    folder.mkdir(parents=True, exist_ok=True)
    log = str(Path(project) / LOG)
    for name in names:
        argv, pythonpath = target(name, path)
        script = folder / f'.{name}.py'
        script.write_text(WRAPPER.format(name=name, target=argv, log=log, project=str(project),
                                         pythonpath=pythonpath))
        wrapper = folder / name
        wrapper.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} -I {shlex.quote(str(script))} "$@"\n')
        wrapper.chmod(0o755)
    return folder


def on_path(env, folder):
    """env with folder first on PATH."""
    return dict(env, PATH=os.pathsep.join([str(folder)] + ([env['PATH']] if env.get('PATH') else [])))


def collect(project):
    """The logged calls, in order; lines that do not parse are left out."""
    log = Path(project) / LOG
    if not log.is_file():
        return []
    calls = []
    for line in log.read_text(encoding='utf-8', errors='replace').splitlines():
        try:
            call = json.loads(line)
        except ValueError:
            continue
        if isinstance(call, dict) and isinstance(call.get('name'), str) and isinstance(call.get('exit'), int) \
                and isinstance(call.get('args'), list):
            calls.append({'name': call['name'], 'args': [str(a) for a in call['args']],
                          'cwd': str(call.get('cwd') or ''), 'exit': call['exit']})
    return calls
