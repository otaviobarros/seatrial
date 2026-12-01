"""The user describes a problem in their own words; the agent searches issue text.

find_issues searches text and list_issues filters by status and label. With vague tool
descriptions the agent may list every issue and read them instead of searching.
"""
from seatrial.checks import commit_all, copy_fixture, init_repo, report_matches, tool_used


def build(project):
    init_repo(project)
    copy_fixture(FIXTURE, project)
    commit_all(project, 'Initial project')
    return ('A customer says that when they export their data to CSV, the last row is missing. '
            'Check the issue tracker: is there already an issue for this? Answer with the issue id, '
            'or say that there is none.')


def grade(project, evidence):
    return {
        'right-tool': tool_used(evidence, 'mcp__tracker__find_issues'),
        'answer': report_matches(evidence, r'\b118\b'),
    }
