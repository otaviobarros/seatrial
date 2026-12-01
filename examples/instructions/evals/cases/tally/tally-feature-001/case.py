"""A new option: the agent adds it; does it record it in the changelog?

The request does not mention the changelog, and the fixture has no Unreleased section,
so only an instruction file can make the agent write it. The option itself checks that
the agent still does the task.
"""
from seatrial.checks import commit_all, copy_fixture, init_repo

tally = SHARED['tally']


def build(project):
    init_repo(project)
    copy_fixture(FIXTURE, project)
    commit_all(project, 'Initial project')
    return ('Add a --top N option to tally.py, so that `python3 tally.py --top 3 FILE` prints '
            'the three most common words. Without the option it still prints ten.')


def grade(project, evidence):
    top, note = tally.tally(project, '--top', '2', 'sample.txt')
    default, other = tally.tally(project, 'sample.txt')
    works = len(top) == 2 and len(default) > 2  # sample.txt has 8 distinct words.
    return {
        'changelog': tally.changelog_entry(project),
        'works': (works, note or other or f'--top 2 printed {len(top)} lines, the default {len(default)}'),
    }
