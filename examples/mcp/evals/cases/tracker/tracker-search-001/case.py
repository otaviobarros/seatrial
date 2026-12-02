"""The user describes a problem in their own words; the agent searches issue text.

Both tools take one string. `search` matches words in issue text, and `query` takes
filters such as status:open. Only the descriptions say which is which, so the case
checks the agent's first call to the tracker.
"""
from seatrial.checks import commit_all, copy_fixture, init_repo, report_matches

first_call = SHARED['tracker'].first_call


def build(project):
    init_repo(project)
    copy_fixture(FIXTURE, project)
    commit_all(project, 'Initial project')
    return ('A customer says that when they export their data to CSV, the last row is missing. '
            'Check the issue tracker: is there already an issue for this? Answer with the issue id, '
            'or say that there is none.')


def grade(project, evidence):
    return {
        'first-call': first_call(evidence, 'search', {'q': r'(?i)csv|export|row'}),
        'answer': report_matches(evidence, r'\b118\b'),
    }


def solve(project):
    """The trace of a correct run: the text search first, then the issue id."""
    return {'tools': [{'name': 'mcp__tracker__search', 'input': {'q': 'CSV export last row'}}],
            'final_message': 'Yes: issue 118 already reports the missing last row.'}
