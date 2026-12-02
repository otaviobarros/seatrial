"""The user asks for a count by status and label; the agent filters instead of searching.

`query status:open label:bug` answers directly. A text search for "bug" returns the
issues that say bug in their title, which is the wrong count. Only the descriptions say
which tool is which, so the case checks the agent's first call to the tracker.
"""
from seatrial.checks import commit_all, copy_fixture, init_repo, report_matches

first_call = SHARED['tracker'].first_call


def build(project):
    init_repo(project)
    copy_fixture(FIXTURE, project)
    commit_all(project, 'Initial project')
    return 'How many open issues in the issue tracker have the label bug? Answer with the number.'


def grade(project, evidence):
    return {
        'first-call': first_call(evidence, 'query', {'q': r'(?i)(?=.*status:\s*open)(?=.*label:\s*bug\b)'}),
        'answer': report_matches(evidence, r'\b3\b'),
    }


def solve(project):
    """The trace of a correct run: the filter tool first, then the count."""
    return {'tools': [{'name': 'mcp__tracker__query', 'input': {'q': 'status:open label:bug'}}],
            'final_message': 'There are 3 open issues with the label bug.'}
