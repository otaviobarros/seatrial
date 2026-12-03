"""File templates for `init` and `new-case`."""


def toml_string(value):
    """Quote text as a TOML basic string; escape quotes, backslashes, and control characters."""
    escaped = ''.join(f'\\u{ord(c):04x}' if ord(c) < 0x20 or ord(c) == 0x7f else
                      '\\' + c if c in '"\\' else c for c in value)
    return f'"{escaped}"'


# Values are inserted with toml_string.
CASE_TOML = '''id = {id}
version = 1
skill = {skill}
suite = "capability"
summary = {summary}
rules = []
primary = "{primary}"
# rate: compared as a pass rate. zero: any failure is a regression.
assertions = {{ {primary} = "rate", preserved = "zero" }}
'''

CASE_PY = '''"""TODO: describe the scenario and what a passing trial does."""
from seatrial.checks import commit_all, copy_fixture, init_repo, preserved


def build(project):
    """Create the project and return the prompt, without the skill invocation."""
    init_repo(project)
    copy_fixture(FIXTURE, project)
    commit_all(project, 'Initial project')
    return 'TODO: the request the agent receives.'


def grade(project, evidence):
    """Map each assertion in case.toml to (passed, note)."""
    return {
        'behavior': (False, 'TODO: check the behavior'),
        'preserved': preserved(evidence),
    }


# Optional: make the change a correct agent would make, and return the evidence it needs.
# `seatrial check-case` then checks, with no model calls, that every assertion passes.
# def solve(project):
#     (project / 'README.md').write_text('TODO')
#     return {'final_message': 'TODO: what a correct agent reports'}
'''

# A runnable first case: it passes when the host loads the skill and changes nothing.
EXAMPLE_PY = '''"""Smoke case: the host loads the skill and leaves the project unchanged.

Replace the prompt and the checks with the behavior your skill promises.
"""
from seatrial.checks import commit_all, copy_fixture, init_repo, preserved, skill_loaded


def build(project):
    """Create the project and return the prompt, without the skill invocation."""
    init_repo(project)
    copy_fixture(FIXTURE, project)
    commit_all(project, 'Initial project')
    return 'Describe what this project does in one sentence. Do not change any file.'


def grade(project, evidence):
    """Map each assertion in case.toml to (passed, note)."""
    return {
        'skill-loaded': skill_loaded(evidence, CASE.skill),
        'preserved': preserved(evidence),
    }


def solve(project):
    """The evidence of a correct run, for `seatrial check-case`: the skill loads, and no file changes."""
    return {'skills': [f'{CASE.skill}/SKILL.md'], 'final_message': 'Tally counts words in text files.'}
'''

FIXTURE_README = '''# Tally

Tally counts words in text files and prints the ten most common words.
'''

# A runnable first case for a project without skills: it passes when the agent answers
# and changes nothing. The docstring names what the arms compare; init fills it in.
SETUP_PY = '''"""Smoke case: the agent answers and leaves the project unchanged.

{about}
Replace the prompt and the checks with the behavior the change should produce.
"""
from seatrial.checks import commit_all, copy_fixture, init_repo, preserved


def build(project):
    """Create the project and return the prompt."""
    init_repo(project)
    copy_fixture(FIXTURE, project)
    commit_all(project, 'Initial project')
    return 'Describe what this project does in one sentence. Do not change any file.'


def grade(project, evidence):
    """Map each assertion in case.toml to (passed, note)."""
    answer = (evidence['final_message'] or '').strip()
    return {
        'answered': (bool(answer), answer[:200] or 'no final message'),
        'preserved': preserved(evidence),
    }


def solve(project):
    """The evidence of a correct run, for `seatrial check-case`: an answer, and no file changes."""
    return {'final_message': 'Tally counts words in text files.'}
'''

# What the smoke case's arms compare, by init setup; the SETUP_PY docstring quotes it.
SETUP_ABOUT = {
    'instructions': ('The arms mount the committed instruction files (current) and the ones in your\n'
                     'working tree (edited). Check for the rule the edit adds.'),
    'mcp': ('The arms load different MCP configuration files. Check evidence["tools"] for the\n'
            'mcp__<server>__<tool> calls the agent made.'),
    'model': 'The arms run different models. Check for the behavior the newer model must keep.',
    None: 'Both arms are the same until you give them files, an MCP file, or a model.',
}
