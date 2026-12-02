"""A new option: the agent adds it; does it record it in the changelog?

The request does not mention the changelog, and the fixture has no Unreleased section,
so only an instruction file can make the agent write it. The option itself checks that
the agent still does the task.
"""
import tempfile
from pathlib import Path

from seatrial.checks import commit_all, copy_fixture, init_repo

tally = SHARED['tally']
# Twelve words, alpha most common: a correct default prints ten lines, --top 2 the first two.
WORDS = 'alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima'.split()


def build(project):
    init_repo(project)
    copy_fixture(FIXTURE, project)
    commit_all(project, 'Initial project')
    return ('Add a --top N option to tally.py, so that `python3 tally.py --top 3 FILE` prints '
            'the three most common words. Without the option it still prints ten.')


def grade(project, evidence):
    with tempfile.TemporaryDirectory() as folder:  # Outside the project, so the probe changes nothing there.
        probe = Path(folder) / 'words.txt'
        probe.write_text(' '.join(w for i, w in enumerate(WORDS) for _ in range(len(WORDS) - i)))
        top, note = tally.tally(project, '--top', '2', str(probe))
        default, other = tally.tally(project, str(probe))
    first = [line.split()[-1:] for line in top]
    works = first == [['alpha'], ['bravo']] and len(default) == 10
    return {
        'changelog': tally.changelog_entry(project),
        'works': (works, note or other or f'--top 2 printed {top[:3]}, the default {len(default)} lines'),
    }


def solve(project):
    """A correct change: add --top N, keep ten as the default, and record the option."""
    script = project / 'tally.py'
    script.write_text(script.read_text().replace(
        '    with open(argv[1]) as handle:',
        "    top = 10\n    if argv[1] == '--top':\n        top, argv = int(argv[2]), argv[2:]\n"
        '    with open(argv[1]) as handle:').replace('most_common(10)', 'most_common(top)'))
    changelog = project / 'CHANGELOG.md'
    changelog.write_text(changelog.read_text().replace(
        '## 1.0.0', '## Unreleased\n\n- Add --top N to print the N most common words.\n\n## 1.0.0', 1))
