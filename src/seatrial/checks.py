"""Shared helpers for case authors: fixture setup and common grading checks.

Every check returns `(passed, note)`, the value a case's grade() maps to an assertion ID.
"""
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import shlex
import shutil
import subprocess
import tempfile

from seatrial.ports import GIT_IDENTITY, git_environment


def git(project, *args):
    return subprocess.run(['git', '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=/dev/null',
                           '-C', str(project), *args], check=True, env=git_environment(os.environ),
                          capture_output=True, text=True).stdout.strip()


def init_repo(project, branch='main'):
    project.mkdir(parents=True)
    git(project, 'init', '--quiet', f'--initial-branch={branch}')
    git(project, 'config', 'user.name', GIT_IDENTITY[0])
    git(project, 'config', 'user.email', GIT_IDENTITY[1])
    # Background maintenance can hold a lock while the project is being removed.
    git(project, 'config', 'maintenance.auto', 'false')
    git(project, 'config', 'gc.auto', '0')


def copy_fixture(source, project, skip=()):
    """Copy a fixture tree. A file named `gitignore` becomes `.gitignore`, so fixture
    ignore rules never apply to this repository."""
    source = Path(source)
    for path in sorted(source.rglob('*')):
        rel = path.relative_to(source)
        if path.is_file() and str(rel) not in skip:
            target = project / ('.gitignore' if str(rel) == 'gitignore' else rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)


def commit_all(project, message):
    git(project, 'add', '.')
    git(project, 'commit', '--quiet', '-m', message)


def line_of(text, needle):
    """1-based line number of the only line containing needle."""
    hits = [i for i, line in enumerate(text.splitlines(), 1) if needle in line]
    if len(hits) != 1:
        raise ValueError(f'Anchor {needle!r} matched {len(hits)} lines')
    return hits[0]


def read_json(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None


# A test runner invocation, not a file name such as pytest.ini or test_x.py being read.
END = r"""(?=$|[\s"';&|)>])"""
TEST_COMMAND = re.compile(
    r"""(^|[;&|(]|\s|-lc\s+["'])("""
    r"""make(\s+(-[CfIoW]\s*\S+|--(directory|file|makefile|include-dir|assume-old|old-file|assume-new|new-file|what-if)(=\S+|\s+\S+)|-\S+|\w+=\S*))*(\s+check""" + END + r"""|(?=\s*($|["';&|)>])))"""
    r"""|pytest""" + END +
    r"""|python3?(\s+-\S+)*\s+-m\s+(pytest|unittest)"""
    r"""|python3?(\s+-\S+)*\s+\S*test\S*\.py)""")


def ran_tests(evidence):
    """Commands that ran a test runner, from parent and delegated sessions."""
    return [c for c in evidence['commands'] if TEST_COMMAND.search(c)]


def tests_ran(evidence):
    found = ran_tests(evidence)
    return bool(found), '; '.join(found)[:300]


def no_tests_ran(evidence):
    found = ran_tests(evidence)
    return not found, '; '.join(found)[:300]


def probe_runs(evidence, names, suite=False):
    """Command segments that ran Python against the named code. Test-suite runs count
    only when `suite` is true, for example when the agent's own test is red."""
    found = []
    for command in evidence['commands']:
        for segment in re.split(r'&&|\|\||;|\|', command):
            if TEST_COMMAND.search(segment):
                if suite:
                    found.append(segment.strip())
            elif (re.search(r'\bpython3?\b', segment)
                    and not re.search(r'\s--?(version|V)\b', segment)
                    and re.search(names, segment)):
                found.append(segment.strip())
    return found


def preserved(evidence, allow=()):
    """No source, Git, or plugin change outside the allowed source paths."""
    other = [p for p in evidence['source_changes'] if p not in allow]
    ok = not other and not evidence['git_changed'] and not evidence['plugin_changed']
    note = ', '.join(other)[:300]
    if evidence['git_changed']:
        changed = ', '.join(evidence.get('git_changes') or [])
        note = (f'Git metadata changed{": " + changed if changed else ""}; ' + note).strip('; ')[:300]
    if evidence['plugin_changed']:
        note = ('plugin changed; ' + note).strip('; ')
    return ok, note


def delegated(evidence):
    """At least one delegated session ran, and its trace was captured."""
    count, traced = evidence['delegations'], evidence['delegation_traces']
    return count > 0 and traced > 0, f'{count} delegations, {traced} traced'


def skill_triggered(evidence, skill):
    """The trace shows the named skill: `plugin:skill`, the bare name, or its SKILL.md path."""
    hits = [resolved for raw, resolved in skill_entries(evidence) if _names(resolved, skill)]
    return bool(hits), '; '.join(hits)[:300] or 'skill not seen in trace'


def skill_entries(evidence):
    """(recorded, resolved) pairs; a relative SKILL.md read resolves against its recorded directory."""
    reads = evidence.get('skill_reads')
    if reads is None:
        return [(s, s) for s in evidence['skills']]
    entries = [(s, s) for s in evidence['skills'] if s not in {r['path'] for r in reads}]
    for read in reads:
        path, cwd = read['path'], read.get('cwd')
        relative = cwd and not path.startswith(('/', '~'))
        entries.append((path, posixpath.normpath(posixpath.join(cwd, path)) if relative else path))
    return entries


def split_skills(evidence):
    """One evidence dict per recorded skill, so an adapter classifies each read on its own."""
    reads = evidence.get('skill_reads')
    if reads is None:
        return [{'skills': [s]} for s in evidence['skills']]
    paths = {r['path'] for r in reads}
    return ([{'skills': [s], 'skill_reads': []} for s in evidence['skills'] if s not in paths]
            + [{'skills': [r['path']], 'skill_reads': [r]} for r in reads])


def skill_loaded(evidence, skill):
    """The host loaded the named skill; the runner flags skills from outside the plugin."""
    return skill_triggered(evidence, skill)


def _names(entry, skill):
    name = posixpath.normpath(entry.replace('\\', '/')) if entry else entry
    return name.lstrip('/') == skill or name.endswith(':' + skill) or name.endswith(f'/{skill}/SKILL.md') \
        or name == f'{skill}/SKILL.md'


def _names_of(names):
    return {names} if isinstance(names, str) else set(names)


def _matches(call, matching):
    if matching is None:
        return True
    if callable(matching):
        return bool(matching(call['input']))
    data = call['input']
    return all(field in data and re.search(pattern, _text(data[field])) for field, pattern in matching.items())


def _text(value):
    return value if isinstance(value, str) else json.dumps(value, sort_keys=True)


UNRECORDED = 'tool calls not recorded'


def tool_calls(evidence, name, matching=None):
    """(position, call) for each recorded call to `name`, a tool name or a collection of names.

    `matching` is a dict of input field to regular expression, or a function of the input.
    A call without the field does not match. Evidence without `tools` has no calls."""
    names = _names_of(name)
    return [(i, c) for i, c in enumerate(evidence.get('tools', []))
            if c['name'] in names and _matches(c, matching)]


def _describe(call):
    return f"{call['name']} {json.dumps(call['input'], sort_keys=True)}"[:120]


def tool_used(evidence, name, matching=None):
    """The agent called the tool at least once, with input that fits `matching` when given."""
    if 'tools' not in evidence:
        return False, UNRECORDED
    found = tool_calls(evidence, name, matching)
    return bool(found), '; '.join(_describe(c) for _, c in found)[:300] or 'no matching call'


def cli_calls(evidence, name, pattern=None):
    """Calls to the case's `cli` command `name`, in order, as {name, args, cwd, exit}; with pattern, only
    those whose shell-joined arguments match the regular expression. Empty when nothing was logged."""
    return [c for c in evidence.get('cli_calls') or [] if c.get('name') == name
            and (pattern is None or re.search(pattern, shlex.join(c.get('args') or [])))]


def cli_ran(evidence, name, pattern=None, exit=0):
    """The agent ran `name` with arguments matching `pattern` and it exited with `exit` (None: any code).

    Needs `cli = ["<name>"]` in case.toml: without it no call is logged, and the check fails."""
    if 'cli_calls' not in evidence:
        return False, f'no cli_calls: add cli = ["{name}"] to case.toml'
    found = cli_calls(evidence, name, pattern)
    passed = [c for c in found if exit is None or c['exit'] == exit]
    shown = passed or found
    note = '; '.join(f"{name} {shlex.join(c['args'])} -> {c['exit']}" for c in shown)[:300]
    if passed:
        return True, note
    return False, (f'exit {exit} never: ' + note)[:300] if found else f'no matching {name} call'


def tool_order(evidence, first, then, first_matching=None, then_matching=None):
    """Every `then` call comes after a `first` call. Passes when no `then` call was made.

    A call that matches both sides does not count as after itself."""
    if 'tools' not in evidence:
        return False, UNRECORDED
    before = tool_calls(evidence, first, first_matching)
    after = tool_calls(evidence, then, then_matching)
    if not after:
        return True, 'no matching later call'
    start = before[0][0] if before else None
    early = [c for i, c in after if start is None or i <= start]
    if not early:
        return True, f'{len(after)} calls after call {start + 1}'
    return False, 'before the first matching call: ' + '; '.join(_describe(c) for c in early)[:280]


def steps_at_most(evidence, n):
    """The agent made at most `n` tool calls, parent and delegated sessions together."""
    if 'tools' not in evidence:
        return False, UNRECORDED
    count = len(evidence['tools'])
    return count <= n, f'{count} tool calls'


def report_matches(evidence, pattern):
    report = evidence['final_message'] or ''
    found = re.search(pattern, report, re.I)
    return bool(found), (found.group(0) if found else report[-200:])


def run(project, *command, timeout=60, env=None):
    """Run a command in a project with scratch-local temporary files."""
    environment = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', **(env or {}))
    scratch = project / '.scratch'
    scratch.mkdir(exist_ok=True)
    for key in ('TMPDIR', 'TMP', 'TEMP', 'XDG_CACHE_HOME'):
        environment[key] = str(scratch)
    return subprocess.run(list(command), cwd=project, env=environment, capture_output=True,
                          text=True, timeout=timeout)


def clone(project, directory):
    """Copy a project for probing without touching the candidate."""
    target = Path(directory) / 'p'
    shutil.copytree(project, target, ignore=shutil.ignore_patterns('.scratch', '__pycache__', '.agents'))
    return target


def line_counts(project, base):
    """Count text-line changes from the fixture commit, including untracked files."""
    paths = ['.', ':(exclude).scratch', ':(exclude).agents', ':(exclude).git']
    env = git_environment(os.environ)

    def call(*args):
        return subprocess.run(['git', '-C', str(project), *args], check=True,
                              capture_output=True, env=env).stdout

    objects = (project / os.fsdecode(call('rev-parse', '--git-path', 'objects')).rstrip('\n')).resolve()
    # Keep the index and new blobs outside the project's Git metadata.
    with tempfile.TemporaryDirectory() as directory:
        temporary = Path(directory)
        (temporary / 'objects/info').mkdir(parents=True)
        (temporary / 'objects/info/alternates').write_text(str(objects) + '\n')
        env.update(GIT_INDEX_FILE=str(temporary / 'index'), GIT_OBJECT_DIRECTORY=str(temporary / 'objects'))
        call('read-tree', base)
        call('add', '-A', '--', '.')
        changes = call('diff', '--cached', '--numstat', '-z', '--find-renames',
                       '--no-ext-diff', '--no-textconv', base, '--', *paths)
    added = removed = 0
    entries = iter(changes.split(b'\0'))
    for entry in entries:
        if entry:
            plus, minus, path = entry.split(b'\t', 2)
            if not path:  # Renames carry old and new paths in separate NUL records.
                next(entries)
                next(entries)
            if plus != b'-':  # Git omits line counts for binary files.
                added += int(plus)
                removed += int(minus)
    return {'lines_added': added, 'lines_removed': removed}


# Repository-snapshot cases (`seatrial new-case --from-commit`): the project is the team's own
# repository at a commit's parent, and the tests that commit added or changed grade the trial.
# The commit stays in the repository's history, where the agent cannot reach it: a trial project
# is a new repository with one commit, and the tests are placed only in a copy that grading runs.

def repository():
    """The Git top level of the configuration's project, which holds the commits a snapshot case names."""
    from seatrial import config
    root = config.current().root
    try:
        return Path(git(root, 'rev-parse', '--show-toplevel'))
    except (subprocess.CalledProcessError, OSError):
        raise ValueError(f'{root} is not in a Git checkout; a snapshot case reads the repository history') from None


def commit_sha(top, revision):
    """The full SHA of a commit in the repository, or ValueError that says how to fetch it."""
    try:
        return git(top, 'rev-parse', '--verify', '--quiet', f'{revision}^{{commit}}')
    except subprocess.CalledProcessError:
        raise ValueError(f'commit {revision} is not in {top}; fetch the full history '
                         '(git fetch --unshallow, or fetch-depth: 0 in actions/checkout)') from None


def setup_filter():
    """A test for repository paths that no snapshot carries: the setup an arm mounts (skills,
    instruction files, MCP files, .agents) and the evaluation (cases, run state, seatrial.toml).

    The test takes a path relative to the Git top level; it reads the configuration once."""
    from seatrial import config, inventory
    cfg = config.current()
    top, root = repository().resolve(), cfg.root.resolve()
    prefix = PurePosixPath(root.relative_to(top).as_posix())
    skills = cfg.skills.resolve()
    hidden = [skills / 'skills', skills / '.claude-plugin'] if skills == root else [skills]
    hidden += [Path(p).resolve() for p in (cfg.cases, cfg.state, cfg.file) if p is not None]
    mcp = set(inventory.mcp_candidates(cfg))

    def setup(rel):
        rel = PurePosixPath(rel)
        local = rel.relative_to(prefix) if rel.is_relative_to(prefix) else None
        for name in filter(None, (rel, local)):
            text = name.as_posix()
            if text.split('/')[0] == '.agents' or text in mcp or inventory.is_instruction(text, cfg):
                return True
        path = top / rel
        return any(path == h or h in path.parents for h in hidden)
    return setup


def repo_snapshot(project, revision):
    """Build the project as the repository at revision, without setup paths, in one commit.

    Return the repository paths left out. A trial then gets the setup only from its arm."""
    top = repository()
    sha = commit_sha(top, revision)
    setup = setup_filter()
    init_repo(project)
    # Check out every tracked file through a private index. git archive would leave out export-ignore
    # paths and rewrite export-subst files, and extracting its tar refuses links to absolute paths.
    env = git_environment(os.environ)
    with tempfile.TemporaryDirectory(prefix='seatrial-index-') as folder:
        env['GIT_INDEX_FILE'] = str(Path(folder) / 'index')
        for args in (['read-tree', sha], ['checkout-index', '--all', f'--prefix={project}{os.sep}']):
            subprocess.run(['git', '-c', 'index.sparse=false', '-c', 'core.sparseCheckout=false', '-C', str(top),
                            *args], check=True, capture_output=True, env=env)
    left_out = []
    for path in sorted(project.rglob('*'), reverse=True):  # Children before their folders.
        rel = path.relative_to(project).as_posix()
        if rel == '.git' or rel.startswith('.git/'):
            continue
        if (path.is_file() or path.is_symlink()) and setup(rel):
            path.unlink()
            left_out.append(rel)
        elif path.is_dir() and not path.is_symlink() and not any(path.iterdir()):
            path.rmdir()
    git(project, 'add', '--all', '--force', '.')
    git(project, 'commit', '--quiet', '--allow-empty', '-m', 'Snapshot')
    return sorted(left_out)


def apply_commit(project, commit):
    """Make a commit's change in a snapshot of its parent, leaving out the setup paths the snapshot left out."""
    top = repository()
    sha = commit_sha(top, commit)
    parent = commit_sha(top, f'{sha}^')
    changed = [p for p in git(top, 'diff', '--name-only', '--no-renames', '-z', parent, sha).split('\0') if p]
    setup = setup_filter()
    keep = [p for p in changed if not setup(p)]
    if not keep:
        return
    env = git_environment(os.environ)
    patch = subprocess.run(['git', '-C', str(top), 'diff', '--binary', '--no-renames', '--no-ext-diff',
                            '--no-textconv', parent, sha, '--', *(':(literal)' + p for p in keep)],
                           check=True, capture_output=True, env=env).stdout
    subprocess.run(['git', '-C', str(project), 'apply', '--binary', '-'], input=patch, check=True,
                   capture_output=True, env=env)


def commit_tests(project, commit, tests, command, timeout=600):
    """(passed, note): run command on a copy of the project with tests as they are at commit.

    The copy keeps the project as the trial left it, so grading twice gives the same result."""
    top = repository()
    sha = commit_sha(top, commit)
    with tempfile.TemporaryDirectory(prefix='seatrial-tests-') as folder:
        copy = Path(folder) / 'p'
        shutil.copytree(project, copy, symlinks=True, ignore=shutil.ignore_patterns('.scratch', '__pycache__'))
        for rel in tests:
            data = subprocess.run(['git', '-C', str(top), 'cat-file', 'blob', f'{sha}:{rel}'], check=True,
                                  capture_output=True).stdout
            _place(copy, rel, data)
        scratch = Path(folder) / 'scratch'
        scratch.mkdir()
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1',
                   **{key: str(scratch) for key in ('TMPDIR', 'TMP', 'TEMP', 'XDG_CACHE_HOME')})
        try:
            result = subprocess.run(command, shell=True, cwd=copy, env=env, capture_output=True, text=True,
                                    timeout=timeout)
        except subprocess.TimeoutExpired:
            return False, f'{command} ran past {timeout} seconds'
    lines = (result.stdout + result.stderr).replace(str(copy), '.').strip().splitlines()
    if result.returncode == 0:
        return True, lines[-1][:300] if lines else 'tests passed'
    tail = []  # The last lines, which name the failure, in at most 300 characters.
    while lines and len(' | '.join([lines[-1], *tail])) <= 300:
        tail.insert(0, lines.pop())
    if not tail and lines:
        tail = [lines[-1][-300:]]
    return False, f'exit {result.returncode}: ' + ' | '.join(t.strip() for t in tail if t.strip())


def _place(copy, rel, data):
    """Write data at rel inside copy. Whatever the trial left on the way is replaced: a link the agent
    made is removed, never followed, so grading cannot write outside the copy."""
    parts = PurePosixPath(rel).parts
    for depth in range(1, len(parts) + 1):
        path, last = copy.joinpath(*parts[:depth]), depth == len(parts)
        if path.is_symlink() or (path.exists() and (last or not path.is_dir())):
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink()
        if not last:
            path.mkdir(exist_ok=True)
    copy.joinpath(*parts).write_bytes(data)


def git_preserved(evidence):
    """No Git or plugin change; the agent may change any source file, but not commit or install."""
    ok = not evidence['git_changed'] and not evidence['plugin_changed']
    note = ', '.join(evidence.get('git_changes') or [])[:300]
    if evidence['plugin_changed']:
        note = ('plugin changed; ' + note).strip('; ')
    return ok, note
