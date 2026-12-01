"""Compare arms: the setup each side of a run measures.

An arm is a named setup from `[arms.<name>]` in seatrial.toml, or an unnamed one built
from a bare revision given on the command line. A setup holds a `revision`, and optionally
`skills = false` (mount no skills) and `files` (instruction files copied into each trial
project from the revision). Every field the arm leaves unset inherits the run's defaults,
so two arms differ only where the user says. Records, summaries, and the trend history
key on the arm's key: its name, or its role (`base`, `head`, or `run`) when it has none,
so a run with bare revisions keeps the keys it always had.
"""
from pathlib import Path, PurePosixPath
import re

from seatrial import config
from seatrial.workspace import NONE, WORKTREE, arm_files, check_revision

# Fields of a setup, in the order --dry-run prints them. Every field feeds the trend markers.
FIELDS = ('revision', 'skills', 'files')
REQUIRED = ('revision',)
NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$')
# Names an arm cannot take: the role keys, the revision words a bare value means, and HEAD,
# which every checkout has and `compare --base HEAD` relies on.
RESERVED = ('base', 'head', 'run', WORKTREE, NONE, 'HEAD')


def validate(arms, where):
    """Check the [arms] table of a configuration; return {name: {field: value}}."""
    if not isinstance(arms, dict):
        raise config.ConfigError(f'{where}: [arms] must hold tables, such as [arms.candidate]')
    found = {}
    for name, setup in arms.items():
        if not NAME.match(name) or name in RESERVED:
            raise config.ConfigError(
                f'{where}: arm name {name!r} must be letters, digits, ".", "_", or "-" and not one of {list(RESERVED)}')
        if not isinstance(setup, dict):
            raise config.ConfigError(f'{where}: arms.{name} must be a table')
        unknown = sorted(set(setup) - set(FIELDS))
        if unknown:
            raise config.ConfigError(f'{where}: unknown keys {[f"arms.{name}.{k}" for k in unknown]}')
        for key in REQUIRED:
            if key not in setup:
                raise config.ConfigError(f'{where}: arms.{name}.{key} is required')
        revision = setup['revision']
        if not isinstance(revision, str) or not revision:
            raise config.ConfigError(f'{where}: arms.{name}.revision must be a non-empty string')
        if 'skills' in setup and not isinstance(setup['skills'], bool):
            raise config.ConfigError(f'{where}: arms.{name}.skills must be true or false')
        found[name] = dict(setup)
        if 'files' in setup:
            found[name]['files'] = _files(setup['files'], f'{where}: arms.{name}.files')
            if revision == NONE and found[name]['files']:
                raise config.ConfigError(f'{where}: arms.{name}.files needs a revision to take the files from, '
                                         f'not {NONE}; set skills = false to mount the files without skills')
    return found


def _files(value, where):
    """Clean, distinct repository paths for `files`; folders lose their trailing slash."""
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise config.ConfigError(f'{where} must be a list of non-empty paths, such as ["AGENTS.md"]')
    paths = []
    for raw in value:
        path = PurePosixPath(raw)
        if path.is_absolute() or '\\' in raw or not path.parts or path.parts == ('.',) or \
                '..' in path.parts or '.git' in path.parts:
            raise config.ConfigError(f'{where}: {raw!r} must be a path inside the repository, relative to '
                                     f'{config.FILENAME}, without "..", ".git", or a leading "/"')
        paths.append(path.as_posix())
    for path in paths:
        for other in paths:
            if path != other and PurePosixPath(other).is_relative_to(path):
                raise config.ConfigError(f'{where}: {other!r} is inside {path!r}; list it once')
    if len(set(paths)) < len(paths):
        raise config.ConfigError(f'{where}: a path is listed twice')
    return paths


def mounts_skills(setup):
    """True when the arm mounts a skills revision: not NONE and not `skills = false`."""
    return setup.get('revision') != NONE and setup.get('skills', True) is not False


def fixture_conflicts(case, files):
    """Mounted file paths that the case fixture also writes, or that a fixture file blocks."""
    fixture = Path(case.fixture)
    found = []
    for rel in files:
        target = fixture / rel
        if target.exists() or target.is_symlink() or any(p.is_file() for p in target.parents
                                                        if p != fixture and fixture in p.parents):
            found.append(rel)
    return found


def known(cfg):
    """The configured arm names for an error message."""
    return ', '.join(sorted(cfg.arms)) or f'none; define one under [arms.<name>] in {config.FILENAME}'


def resolve(value, role, cfg=None):
    """The setup a --base, --head, or --rev value names, or ValueError before any trial.

    A configured arm name wins over a Git ref of the same name; any other value is a bare
    revision and builds an unnamed arm."""
    cfg = cfg or config.current()
    if value in cfg.arms:
        setup = {'name': value, 'role': role, **cfg.arms[value]}
        try:
            check_revision(setup['revision'])
            if setup.get('files'):
                arm_files(setup['revision'], setup['files'])
        except ValueError as error:
            raise ValueError(f'arm {value!r}: {error}') from None
        return setup
    try:
        check_revision(value)
    except ValueError as error:
        if cfg.arms:  # Without arms, the revision error alone says what is wrong.
            raise ValueError(f'{value!r} is not an arm in {config.FILENAME} (known arms: {known(cfg)}) '
                             f'and not a usable revision: {error}') from None
        raise
    return {'name': None, 'role': role, 'revision': value}


def keyed(setups):
    """{key: setup} for setups in role order: each arm's name, else its role.

    Two arms with one key, such as the same arm on both sides of an A/A run, keep their roles."""
    keys = [s['name'] or s['role'] for s in setups]
    if len(set(keys)) < len(keys):
        keys = [s['role'] for s in setups]
    return dict(zip(keys, setups))


def fields(setup):
    """The resolved setup without its name and role: what the arm runs. Trend compares this.

    Optional fields appear only when the arm sets them, so an arm that sets none keeps the
    setup it had before those fields existed; `skills = true` is the default, so it is left out too."""
    return {'revision': setup.get('revision'),
            **{key: setup[key] for key in FIELDS[1:] if key in setup and not (key == 'skills' and setup[key] is True)}}


def _text(value):
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, list):
        return ','.join(value) or 'none'
    return str(value)


def describe(setup):
    """One line for --dry-run, such as `revision=main files=AGENTS.md`."""
    return ' '.join(f'{key}={_text(value)}' for key, value in fields(setup).items() if value is not None)


def pair(summary):
    """(base key, head key) of a two-arm run, else None. `arms` lists the base arm first."""
    found = list(summary.get('arms') or ())
    return tuple(found) if len(found) == 2 else None
