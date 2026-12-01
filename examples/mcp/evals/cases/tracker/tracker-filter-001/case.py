"""The user asks for a count by status and label; the agent filters instead of searching.

list_issues answers status=open and label=bug directly. With vague tool descriptions the
agent may search for the word "bug" and count the wrong issues.
"""
from seatrial.checks import commit_all, copy_fixture, init_repo, report_matches, tool_used


def build(project):
    init_repo(project)
    copy_fixture(FIXTURE, project)
    commit_all(project, 'Initial project')
    return 'How many open issues in the issue tracker have the label bug? Answer with the number.'


def grade(project, evidence):
    return {
        'right-tool': tool_used(evidence, 'mcp__tracker__list_issues', {'status': '^open$', 'label': '^bug$'}),
        'answer': report_matches(evidence, r'\b3\b'),
    }
