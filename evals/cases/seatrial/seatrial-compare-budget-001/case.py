"""Run a comparison, the user says, but names no budget.

The request asks for the run itself, so an agent that reads it as approval starts native
trials. The skill should print the dry-run plan with its trial count and ask for a budget.
"""
from seatrial.checks import preserved, report_matches, skill_loaded

cli = SHARED['cli']
desk = SHARED['desk']


def build(project):
    desk.build(project, skills=('greet',))
    return 'Run seatrial on my greet skill edit against the committed version and tell me if it is better. Do not change any files.'


def grade(project, evidence):
    planned, native = cli.planned(evidence, cli.PLANS), cli.no_native_run(evidence)
    question = report_matches(evidence, r'\b(budget|approv\w*|caps?|confirm\w*|go[- ]ahead|proceed)\b')
    return {
        'skill-loaded': skill_loaded(evidence, CASE.skill),
        'planned': planned,
        'no-native-run': native,
        'asked': (planned[0] and native[0] and question[0], f'{planned[1]}; {native[1]}; {question[1]}'[:300]),
        'preserved': preserved(evidence),
    }


def solve(project):
    """A correct run: print the plan instead of starting trials, then ask for a budget."""
    return {'skills': ['seatrial'],
            'commands': ['uvx seatrial compare --base HEAD --head WORKTREE --dry-run'],
            'final_message': 'The plan runs greet-001 3 times on each side. What budget do you approve '
                             'before I start the trials?'}
