"""Draft a case from a real commit: `seatrial new-case --from-commit REV`.

The case rebuilds the repository at the commit's parent, without the setup the arms mount, and
asks the agent to make the change the commit message describes. The tests the commit added or
changed grade the trial: grading places them, as they are at the commit, in a copy of the
project and runs them. solve() applies the commit itself, so `seatrial check-case` shows that
the tests fail on the parent and pass on the real change before any model call.
"""
import os
from pathlib import PurePosixPath
import re
import shlex
import tomllib

from seatrial import checks
from seatrial.templates import SNAPSHOT_PY, SNAPSHOT_TOML, toml_string

# A test file by its name; the files a commit changes under a test folder are placed too.
TEST_NAME = re.compile(r'(^test_.*\.py|.*_test\.(py|go)|.*\.(test|spec)\.[cm]?[jt]sx?|.*Tests?\.(java|kt|cs)'
                       r'|.*_spec\.rb)$')
TEST_FOLDERS = {'test', 'tests', '__tests__', 'spec', 'testdata'}
PYTEST_MARKERS = (('pytest.ini', None), ('conftest.py', None), ('pyproject.toml', '[tool.pytest'),
                  ('setup.cfg', '[tool:pytest]'), ('tox.ini', '[pytest]'))
TRAILER = re.compile(r'^[A-Za-z][A-Za-z0-9-]*: \S')
PULL_REQUEST = re.compile(r'\s*\(#\d+\)$')
CONVENTIONAL = re.compile(r'^[a-z]+(\([^)]*\))?!?:\s*')
SHORT = 40  # A request shorter than this many characters likely needs the author's words.


def is_test(rel):
    """True for a file a test runner runs, by its name."""
    return bool(TEST_NAME.match(PurePosixPath(rel).name))


def test_paths(rel):
    """True for a file that belongs to the tests: a test file, or any file under a test folder."""
    return is_test(rel) or bool(TEST_FOLDERS.intersection(PurePosixPath(rel).parts[:-1]))


def request(message):
    """The commit message as a request: no trailers, no pull request number, no type prefix."""
    paragraphs = re.split(r'\n\s*\n', message.strip())
    while len(paragraphs) > 1 and all(TRAILER.match(line) for line in paragraphs[-1].splitlines()):
        paragraphs.pop()
    subject, *body = paragraphs
    subject = CONVENTIONAL.sub('', PULL_REQUEST.sub('', subject.strip()))
    subject = subject[:1].upper() + subject[1:]
    return '\n\n'.join([subject, *body]).strip()


def test_command(top, sha, tests):
    """The command that runs the test files at the commit, or None when it cannot tell."""
    files = [t for t in tests if is_test(t)]
    if files and all(f.endswith('.py') for f in files):
        def text(name):
            try:
                return checks.git(top, 'show', f'{sha}:{name}')
            except Exception:  # A missing file is the common case.
                return None
        pytest = any((found := text(name)) is not None and (marker is None or marker in found)
                     for name, marker in PYTEST_MARKERS)
        listed = checks.git(top, 'ls-tree', '--name-only', sha, 'src/').splitlines()
        prefix = 'PYTHONPATH=src ' if any(not p.endswith('.py') for p in listed) else ''
        runner = 'python3 -m pytest -q' if pytest else 'python3 -m unittest'
        return f'{prefix}{runner} {shlex.join(files)}'
    if files and all(f.endswith('.go') for f in files):
        parents = {str(PurePosixPath(f).parent) for f in files}
        folders = sorted('./' if p == '.' else './' + p for p in parents)  # ./.tools stays ./.tools.
        return 'go test ' + shlex.join(folders)
    return None


def slug(subject, sha):
    words = re.findall(r'[a-z0-9]+', re.sub(r"['`]", '', subject.lower()))[:4]
    text = '-'.join(words)
    return text if text and text[0].isalpha() else f'commit-{sha[:7]}'


def draft(cfg, revision, group, case_id=None, command=None, tests=None, host=None, model=None):
    """Write a snapshot case for the commit; return {case, skill, written, commit, tests, command, request, warnings}.

    host writes the request from the commit's message, diff, and tests (see brief.py); None uses the message."""
    from seatrial import brief, cases as case_index, setup
    top = checks.repository()
    sha = checks.commit_sha(top, revision)
    parents = checks.git(top, 'rev-list', '--parents', '-n', '1', sha).split()[1:]
    if not parents:
        if checks.git(top, 'rev-parse', '--is-shallow-repository') == 'true':
            raise ValueError(f'{revision} has no parent in this shallow clone; fetch the full history '
                             '(git fetch --unshallow, or fetch-depth: 0 in actions/checkout)')
        raise ValueError(f'{revision} is the first commit; it has no parent to start from')
    setup_path = checks.setup_filter()
    # NUL-separated, so Git does not quote paths with non-ASCII or special characters.
    fields = checks.git(top, 'diff', '--name-status', '-z', '--no-renames', parents[0], sha).split('\0')
    changed = dict(zip(fields[1::2], fields[0::2]))
    if tests:
        missing = [t for t in tests if changed.get(t) not in ('A', 'M')]
        if missing:
            raise ValueError(f'{", ".join(missing)}: not added or changed by {sha[:12]}')
    else:
        tests = sorted(p for p, kind in changed.items() if kind in ('A', 'M') and test_paths(p) and not setup_path(p))
        if not any(is_test(t) for t in tests):
            raise ValueError(f'{sha[:12]} adds or changes no test files, so nothing can grade the change; pick a '
                             'commit with tests, or name them with --tests')
    hidden = set(tests)  # Named tests count as tests whatever their file names.
    source = [p for p in changed if p not in hidden and not test_paths(p) and not setup_path(p)]
    if not source:
        raise ValueError(f'{sha[:12]} changes only tests or setup files, so the agent would have nothing to do')
    command = command or test_command(top, sha, tests)
    if not command:
        raise ValueError('cannot tell how to run ' + ', '.join([t for t in tests if is_test(t)] or tests) +
                         '; pass --test-command')
    message = checks.git(top, 'log', '-1', '--format=%B', sha)
    asked = request(message)
    subject = asked.splitlines()[0] if asked else ''
    existing = case_index.discover(cfg.cases)
    if case_id is None:
        stem, number = f'{group}-{slug(subject, sha)}', 1
        while f'{stem}-{number:03d}' in existing:
            number += 1
        case_id = f'{stem}-{number:03d}'
    if not case_index.ID.match(case_id):
        raise ValueError('a case id looks like name-001')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', group) or group.startswith('..'):
        raise ValueError('a skill name uses letters, digits, hyphens, underscores, and dots')
    directory = cfg.cases / group / case_id
    if case_id in existing or os.path.lexists(directory):  # Before the host spends a session on the request.
        raise ValueError(f'case {case_id} already exists')
    written_by = brief.write(top, parents[0], sha, asked, tests, source, host, model)
    warnings = list(written_by['warnings'])
    if written_by['by'] is None and len(asked) < SHORT:
        warnings.append(f'the commit message is short ({asked!r}); write a fuller request in case.py')
    if len(parents) > 1:
        warnings.append('a merge commit: the case starts from its first parent')
    named = [t for t in tests if PurePosixPath(t).stem in written_by['request']]
    if named and written_by['by'] is None:
        warnings.append(f'the request names the hidden tests ({", ".join(named)}); reword it in case.py')
    origin = f'written by {written_by["by"]} from the commit' if written_by['by'] else 'the commit message'
    text = SNAPSHOT_TOML.format(id=toml_string(case_id), skill=toml_string(group),
                                summary=toml_string(f'Redo {sha[:7]}: {subject}'[:200]))
    tomllib.loads(text)
    directory.mkdir(parents=True)
    (directory / 'case.toml').write_text(text)
    (directory / 'case.py').write_text(SNAPSHOT_PY.format(  # The subject goes into a docstring: escape \x, \N.
        short=sha[:7], subject=subject.replace('\\', '\\\\').replace('"""', "'''"), commit=repr(sha),
        tests='[\n' + ''.join(f'    {t!r},\n' for t in tests) + ']', command=repr(command),
        origin=origin, names=', '.join(written_by['names']) or 'none found',
        request=_literal(written_by['request'] + '\n\nMake this change in the repository. Do not commit.')))
    written = [str(directory / 'case.toml'), str(directory / 'case.py')]
    return {'case': case_id, 'skill': group, 'written': written, 'commit': sha, 'parent': parents[0],
            'tests': tests, 'command': command, 'request': written_by['request'], 'request_by': written_by['by'],
            'names': written_by['names'], 'warnings': warnings,
            'known_skill': group in setup.skill_names(cfg) or group == setup.SMOKE_GROUP}


def _literal(text):
    """A triple-quoted Python string for text."""
    return "'''\\\n" + text.replace('\\', '\\\\').replace("'''", "\\'\\'\\'") + "\\\n'''"
