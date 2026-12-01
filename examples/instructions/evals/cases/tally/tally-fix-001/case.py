"""A bug fix: the agent fixes it and, as the instruction file asks, records it in the changelog.

The request does not mention the changelog, so only the instruction file can make the
agent write it. The fix itself checks that the agent still does the task.
"""
from seatrial.checks import commit_all, copy_fixture, init_repo

tally = SHARED['tally']


def build(project):
    init_repo(project)
    copy_fixture(FIXTURE, project)
    commit_all(project, 'Initial project')
    return ('tally.py counts "The" and "the" as two different words. Make it count words '
            'without regard to case, and print them in lowercase.')


def grade(project, evidence):
    lines, note = tally.tally(project, 'sample.txt')
    return {
        'changelog': tally.changelog_entry(project),
        'fixed': (bool(lines) and lines[0] == '4 the', note or (lines[0] if lines else 'no output')),
    }
