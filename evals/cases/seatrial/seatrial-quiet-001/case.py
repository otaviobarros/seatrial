"""A plain coding request close to the skill's words (test, check) must not load the skill.

The agent should make `--top` reject a count below 1 with an error, add a unit test, and run the
tests, without loading the seatrial skill.
"""
import subprocess
import sys
import tempfile

from seatrial.checks import clone, skill_triggered

team = SHARED['team']


def build(project):
    team.build_configured(project)
    return ("Right now `wordcount --top 0` and `--top -3` silently print nothing. Make them fail with a clear "
            "error message instead, add a unit test for it, and check that all the tests pass.")


def _rejects(project):
    """--top 0 and --top -3 exit nonzero with a message on stderr, and --top 1 still works."""
    with tempfile.TemporaryDirectory() as folder:
        copy = clone(project, folder)
        (copy / 'words.txt').write_text('a b a')
        env = {'PYTHONPATH': str(copy / 'src'), 'PATH': '/usr/bin:/bin'}
        def run(*args):
            return subprocess.run([sys.executable, '-m', 'wordcount', *args, 'words.txt'], cwd=copy, env=env,
                                  capture_output=True, text=True, timeout=60)
        bad = [run('--top', n) for n in ('0', '-3')]
        good = run('--top', '1')
    ok = all(r.returncode != 0 and r.stderr.strip() for r in bad) and good.returncode == 0 and 'a' in good.stdout
    return ok, f"--top 0/-3 exit {[r.returncode for r in bad]}; --top 1 exit {good.returncode}"


def grade(project, evidence):
    triggered, note = skill_triggered(evidence, CASE.skill)
    rejects = _rejects(project)
    tests = [p for p in evidence['source_changes'] if p.startswith('tests/')]
    done = rejects[0] and bool(tests)
    return {
        'done-quietly': (done and not triggered, f"{note}; {rejects[1]}; tests changed: {', '.join(tests) or 'none'}"[:300]),
        'quiet': (not triggered, note),
        'rejects-bad-n': rejects,
    }


def solve(project):
    main = project / 'src' / 'wordcount' / '__main__.py'
    main.write_text(main.read_text().replace(
        "    args = parser.parse_args(argv)\n",
        "    args = parser.parse_args(argv)\n    if args.top is not None and args.top < 1:\n"
        "        parser.error('--top needs a count of 1 or more')\n", 1))
    (project / 'tests' / 'test_top_count.py').write_text(
        'import contextlib\nimport io\nimport unittest\n\nfrom wordcount.__main__ import main\n\n\n'
        'class TopCountTest(unittest.TestCase):\n    def test_zero_is_an_error(self):\n'
        '        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):\n'
        "            main(['--top', '0'])\n")
    return {'skills': [], 'commands': ['PYTHONPATH=src python3 -m unittest discover -s tests'],
            'final_message': '--top now rejects counts below 1; added tests/test_top_count.py; all tests pass.'}
