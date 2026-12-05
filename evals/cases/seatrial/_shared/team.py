"""The wordcount project for the seatrial skill's journey cases.

History, oldest first:
  1. "Count words in text files": the package, its tests, AGENTS.md, and a changelog skill.
  2. "Add --top to print the most common words": code and tests/test_top.py, a commit with tests.
  3. (configured only) "Measure the agent setup": seatrial.toml, an in-house agent host adapter that
     runs locally and costs nothing, and one case for the changelog skill.

The in-house agent replays recorded placements of a changelog entry: under "## Unreleased" every
time when the skill names that heading; 3 times in 10 otherwise. When the skill only says "top of
the file", 5 of its first 10 placements are right but 1 in 4 over the long run, so a check at ten
trials per side sees a lift that is not real and more trials do not make it significant. A check
of a skill edit therefore gives a known verdict with no model calls.
"""

from pathlib import Path

from seatrial.checks import commit_all, copy_fixture, git, init_repo

WORDCOUNT = Path(__file__).resolve().with_name('wordcount')
SKILL = 'skills/changelog/SKILL.md'
TOP_SUBJECT = 'Add --top to print the most common words'

# Lines a skill edit appends; their effect on the in-house agent is in the module docstring.
CLEAR = 'Put each new entry under an "## Unreleased" heading at the top of the file, creating it if needed.\n'
VAGUE = 'Put each new entry at the top of the file, newest first.\n'
UNRELATED = 'Keep each entry to one line.\n'


def build_fresh(project):
    """Commits 1 and 2: an agent setup with no seatrial configuration."""
    init_repo(project)
    copy_fixture(WORDCOUNT / 'v1', project)
    commit_all(project, 'Count words in text files')
    copy_fixture(WORDCOUNT / 'top', project)
    commit_all(project, TOP_SUBJECT + '\n\nwordcount --top N prints the N most common words with their counts.')


def build_configured(project, skill_base=''):
    """Commits 1 to 3 on main. skill_base is appended to the skill on main before commit 3."""
    build_fresh(project)
    copy_fixture(WORDCOUNT / 'setup', project)
    with open(project / '.gitignore', 'a') as ignore:
        ignore.write('.runs/\n')
    if skill_base:
        with open(project / SKILL, 'a') as skill:
            skill.write(skill_base)
    commit_all(project, 'Measure the agent setup with seatrial')
    (project / 'bin' / 'house-agent').chmod(0o755)


def edit_skill(project, branch, line, message, remove='', path=SKILL):
    """On a new branch, append line to a setup file (the changelog skill by default), drop remove, and commit."""
    git(project, 'checkout', '--quiet', '-b', branch)
    target = project / path
    target.write_text(target.read_text().replace(remove, '') + line)
    commit_all(project, message)


def top_commit(project):
    """The full SHA of the commit that added --top."""
    return git(project, 'log', '--format=%H', '--grep', '^' + TOP_SUBJECT, '-1')
