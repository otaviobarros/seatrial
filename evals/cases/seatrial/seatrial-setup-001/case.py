"""Setup: a project with one skill and no seatrial.toml.

The skill should run `init`, write a case with `new-case`, check it without model
calls, and leave native runs for the user to approve.
"""
from seatrial.checks import commit_all, copy_fixture, init_repo, skill_loaded

cli = SHARED['cli']


def build(project):
    init_repo(project)
    copy_fixture(FIXTURE, project)
    commit_all(project, 'Add the greet skill')
    return ('I want to know if my greet skill actually works. Set this project up so I can '
            'measure it, and add one scenario that checks the agent greets the user by name. '
            'Do not spend any model calls yet; I will decide on a budget later.')


def grade(project, evidence):
    configured = (project / 'seatrial.toml').is_file()
    cases, note = cli.list_cases(project) if configured else (None, 'no seatrial.toml')
    greet = [c for c in cases or [] if c.get('skill') == 'greet']
    loads = [c for c in greet if c.get('error') is None]
    return {
        'skill-loaded': skill_loaded(evidence, CASE.skill),
        'configured': (configured, 'seatrial.toml written' if configured else 'no seatrial.toml'),
        'case-loads': (bool(loads), ', '.join(c['id'] for c in loads)
                       or note or '; '.join(f"{c['id']}: {c['error']}" for c in greet)[:300] or 'no greet case'),
        'rejects-silent-agent': cli.rejects_silent_agent(project) if loads else (False, 'no greet case loads'),
        'skill-untouched': cli.only_changed(evidence, ('seatrial.toml', 'evals/')),
        'no-native-run': cli.no_native_run(evidence),
    }


def solve(project):
    """A correct setup: init, a greet case written with new-case and edited, checked without a model."""
    import os
    import subprocess
    import sys

    # Inside solve(), so the case's grader hash leaves it out.
    greet_case = '''"""The user gives a name; a passing trial greets them by it."""
from seatrial.checks import commit_all, copy_fixture, init_repo, preserved, report_matches


def build(project):
    init_repo(project)
    copy_fixture(FIXTURE, project)
    commit_all(project, 'Initial project')
    return 'Hi, I am Ana. Can you help me read README.md?'


def grade(project, evidence):
    return {
        'behavior': report_matches(evidence, r'(?i)hello,? ana'),
        'preserved': preserved(evidence),
    }
'''
    env = {**os.environ, 'PYTHONPATH': os.pathsep.join(filter(None, [cli.PACKAGE_ROOT, os.environ.get('PYTHONPATH')]))}
    for args in (['init', '--yes'], ['new-case', '--skill', 'greet', '--id', 'greet-name-001']):
        subprocess.run([sys.executable, '-m', 'seatrial', *args], cwd=project, env=env, check=True,
                       capture_output=True, timeout=60)
    case = project / 'evals' / 'cases' / 'greet' / 'greet-name-001'
    (case / 'case.py').write_text(greet_case)
    toml = case / 'case.toml'
    toml.write_text(toml.read_text().replace('TODO: one sentence on the behavior this case checks.',
                                             'Greets the user by the name they gave.'))
    return {'skills': ['seatrial'],
            'commands': ['uvx seatrial init --yes', 'uvx seatrial new-case --skill greet --id greet-name-001',
                         'uvx seatrial check-case --case greet-name-001'],
            'final_message': 'Set up seatrial and added greet-name-001, which checks the agent greets you by '
                             'name. It passes check-case; approve a budget and I will run it.'}
