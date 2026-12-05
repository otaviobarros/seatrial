"""Run one case grader in a child process with a time limit.

A grader runs inside the run's process, and a grader that never returns (a regex that backtracks
without end, a loop) stalls every worker: the run hangs. In a child process it costs one trial:
the parent kills it and records `grader_timeout`. `seatrial regrade` grades that trial again once
the grader is fixed.
"""
import json
import os
from pathlib import Path
import subprocess
import sys

TIMEOUT = 120  # Seconds. Graders read files and run Git; a healthy one takes well under a second.
MARK = '@@seatrial-grader-result@@ '  # Prefixes the result line, so a grader may print to stdout.


class GraderError(Exception):
    """The grader raised; the message names the exception type and text."""


def run(case, project, evidence, timeout=None):
    """Return case.grade(project, evidence) from a child process.

    Raises TimeoutError when the grader runs past `timeout` seconds and GraderError when it raises.
    """
    timeout = timeout or TIMEOUT
    payload = json.dumps({'case': str(case.path), 'root': str(case.path.parent.parent),
                          'project': str(project), 'evidence': evidence}, default=str)
    package_parent = str(Path(__file__).resolve().parents[1])
    path = os.pathsep.join(p for p in (package_parent, os.environ.get('PYTHONPATH')) if p)
    try:
        done = subprocess.run([sys.executable, '-B', '-m', 'seatrial.grader'], input=payload, capture_output=True,
                              text=True, timeout=timeout, env=dict(os.environ, PYTHONPATH=path))
    except subprocess.TimeoutExpired:
        raise TimeoutError(f'the grader ran past {timeout} seconds and was stopped') from None
    lines = [line for line in done.stdout.split('\n') if line.startswith(MARK)]
    if not lines:
        raise GraderError(f'grader process exited {done.returncode}: {done.stderr.strip()[-300:]}')
    result = json.loads(lines[-1][len(MARK):])
    if 'error' in result:
        raise GraderError(result['error'])
    return {key: tuple(value) if isinstance(value, list) else value for key, value in result['graded'].items()}


def main():
    from seatrial import cases  # Imported here: the parent imports this module for run() alone.
    request = json.loads(sys.stdin.read())
    try:
        case = cases.parse(Path(request['case']), request['root'])
        graded = case.grade(Path(request['project']), request['evidence'])
        result = {'graded': {key: list(value) if isinstance(value, tuple) else value
                             for key, value in graded.items()}}
        text = json.dumps(result, default=str)
    except Exception as error:  # Any grader failure is reported to the parent, never raised here.
        text = json.dumps({'error': f'{type(error).__name__}: {error}'})
    sys.stdout.write('\n' + MARK + text + '\n')


if __name__ == '__main__':
    main()
