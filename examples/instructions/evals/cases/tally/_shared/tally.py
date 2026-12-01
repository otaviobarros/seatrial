"""Checks shared by the tally cases: run the script and read the changelog."""
import sys

from seatrial.checks import run


def tally(project, *args):
    """Run tally.py in the project; return (stdout lines, a note for a failed run)."""
    result = run(project, sys.executable, 'tally.py', *args, timeout=30)
    if result.returncode:
        return [], (result.stderr.strip().splitlines() or [f'exit {result.returncode}'])[-1][:200]
    return result.stdout.splitlines(), ''


def changelog_entry(project):
    """(passed, note): CHANGELOG.md has a new list item above the `## 1.0.0` release.

    The fixture starts with no `## Unreleased` section, so the agent must add one."""
    path = project / 'CHANGELOG.md'
    text = path.read_text() if path.is_file() else ''
    if '## 1.0.0' not in text:
        return False, 'CHANGELOG.md lost its ## 1.0.0 section'
    head = text.split('## 1.0.0', 1)[0]
    items = [line.strip() for line in head.splitlines() if line.strip().startswith(('- ', '* '))]
    return bool(items), (items[0][:200] if items else 'no new line above ## 1.0.0')
