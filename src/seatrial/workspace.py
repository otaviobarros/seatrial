"""Skill mounts, file manifests, and the run state directory."""
import datetime
import fnmatch
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

from seatrial import config

WORKTREE = 'WORKTREE'  # Revision name for the skill files in the current checkout.
NONE = 'NONE'  # Revision name for the baseline arm: no plugin, no skill invocation.
RUNTIME = {'.scratch', '__pycache__'}
IGNORE = ('__pycache__', '*.pyc', '.DS_Store')


def state():
    """The run state directory of the active configuration."""
    return config.current().state


def git(*args, cwd=None, strip=True):
    cwd = cwd or config.current().root
    out = subprocess.run(['git', '-C', str(cwd), *args], check=True, capture_output=True, text=True).stdout
    return out.strip() if strip else out


def _skipped(path, mounted=True):
    """True for caches, and for runtime artifacts in mounted files; a fixture may seed `.scratch`."""
    return (mounted and bool(RUNTIME.intersection(path.parts))) or any(
        fnmatch.fnmatch(part, pattern) for part in path.parts for pattern in IGNORE)


def changed_files(ref):
    """(Git top level, changed paths, unseen inputs) for changes since ref; see changes()."""
    found = changes(ref)
    return found['top'], found['paths'], found['unseen']


def changes(ref, flag='--changed'):
    """{top, base, paths, unseen}: the Git top level, the merge base, changed paths, and unseen inputs.

    Compares the merge base of ref and HEAD with the working tree, so `--changed origin/main`
    is what a branch changed. Untracked files count, except caches and files that mounts skip;
    a rename lists both paths. Unseen inputs are identity_files and python_path entries outside
    the repository, whose changes the diff cannot show.
    """
    cfg = config.current()
    try:
        top = Path(git('rev-parse', '--show-toplevel', cwd=cfg.root)).resolve()
        tops = {Path(git('rev-parse', '--show-toplevel', cwd=f)).resolve() for f in (cfg.skills, cfg.cases)
                if f.is_dir()}
    except (subprocess.CalledProcessError, OSError):
        tops = None
    if tops is None or tops - {top}:
        raise ValueError(f'{flag} needs {config.FILENAME}, the skills, and the cases in one Git repository')
    try:
        if ref.startswith('-'):
            raise subprocess.CalledProcessError(1, 'git')
        commit = git('rev-parse', '--verify', '--quiet', ref + '^{commit}', cwd=top)
    except subprocess.CalledProcessError:
        raise ValueError(f'{flag} {ref}: not a Git revision in {top}') from None
    try:
        base = git('merge-base', commit, 'HEAD', cwd=top)
    except subprocess.CalledProcessError:
        raise ValueError(f'{flag} {ref}: no common ancestor with HEAD') from None
    try:
        # Keep -z output whole: a file name may start with a space.
        tracked = git('diff', '--name-only', '-z', '--no-renames', base, '--', cwd=top, strip=False)
        untracked = git('ls-files', '-z', '--others', '--exclude-standard', '--full-name', cwd=top, strip=False)
    except subprocess.CalledProcessError:
        raise ValueError(f'{flag} {ref}: cannot list changes in {top}') from None
    paths = (Path(p) for p in (tracked + '\0' + untracked).split('\0') if p)
    cases = cfg.cases.resolve()
    changed = sorted({top / p for p in paths if not _skipped(p, mounted=not (top / p).is_relative_to(cases))})
    unseen = [p for p in [*cfg.identity_files, *cfg.python_path] if not Path(p).resolve().is_relative_to(top)]
    return {'top': top, 'base': base, 'paths': changed, 'unseen': unseen}


def source():
    """(Git top level, skills path relative to it) for the active configuration."""
    skills = config.current().skills
    top = Path(git('rev-parse', '--show-toplevel', cwd=skills if skills.is_dir() else skills.parent))
    return top, skills.resolve().relative_to(top.resolve()).as_posix()


def manifest(root, source=False):
    """Hash every file under root. With source=True, skip Git metadata and runtime artifacts."""
    result = {}
    root = Path(root)
    if not root.exists():
        return result
    for path in sorted(root.rglob('*')):
        rel = path.relative_to(root)
        if source and ('.git' in rel.parts or RUNTIME.intersection(rel.parts) or path.suffix == '.pyc'):
            continue
        if path.is_symlink():
            result[str(rel)] = 'symlink:' + os.readlink(path)
        elif path.is_file():
            result[str(rel)] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def retained(project):
    """Hash what graders read in a retained project, scratch artifacts included.

    The Git index and Python caches are skipped: read-only Git and Python commands
    that graders run can rewrite them without changing the candidate."""
    return {p: h for p, h in manifest(project).items()
            if p != '.git/index' and '__pycache__' not in Path(p).parts and not p.endswith('.pyc')}


def delta(before, after):
    return sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p))


def tree_hash(root):
    return hashlib.sha256(json.dumps(manifest(root), sort_keys=True).encode()).hexdigest()


def skill_tree(plugin, skill, files=None):
    """Hash what one skill reads in a mounted plugin: its folder and the shared files, not other skills.

    Shared files include files and non-skill folders under `skills/`, such as a folder that
    several skills reference. None for the NONE revision, or when the skill is not in the
    mount. files is the mount's manifest(), when the caller already has it. The hash covers
    the mounted files, so a Git revision and a clean worktree at that revision hash alike; an
    untracked file the worktree mount copies, such as a scratch file, changes it."""
    if plugin is None or not (Path(plugin) / 'skills' / skill).is_dir():
        return None
    others = {p.parent.name for p in (Path(plugin) / 'skills').glob('*/SKILL.md')} - {skill}
    files = {path: digest for path, digest in (manifest(plugin) if files is None else files).items()
             if Path(path).parts[:1] != ('skills',) or not set(Path(path).parts[1:2]) & others}
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


def resolve(revision):
    """Identify a revision without mounting it: commit sha and skills tree."""
    if revision == NONE:
        return {'name': NONE, 'sha': None, 'tree': None}
    skills = config.current().skills
    if revision == WORKTREE:
        try:
            top, rel = source()
            sha, dirty = git('rev-parse', 'HEAD', cwd=top), bool(git('status', '--porcelain', '--', rel, cwd=top))
        except (subprocess.CalledProcessError, OSError, ValueError):
            sha, dirty = None, None  # Not a Git checkout: only WORKTREE runs are possible.
        return {'name': WORKTREE, 'sha': sha, 'dirty': dirty, 'tree': 'files:' + tree_hash(skills)}
    top, rel = source()
    full = git('rev-parse', '--verify', revision + '^{commit}', cwd=top)
    return {'name': revision, 'sha': full, 'tree': git('rev-parse', f'{full}:{rel}' if rel != '.' else f'{full}^{{tree}}', cwd=top)}


def check_revision(revision):
    """Resolve one revision or raise ValueError with a message for the user."""
    if revision in (WORKTREE, NONE):
        return resolve(revision)
    try:
        source()
    except (subprocess.CalledProcessError, OSError, ValueError):
        raise ValueError(f'revision {revision!r} needs the skills folder in a Git checkout') from None
    try:
        return resolve(revision)
    except subprocess.CalledProcessError:
        hint = f'; use {NONE} for no skill' if revision.upper() == NONE else ''
        raise ValueError(f'revision {revision!r} is not a commit in the skills repository{hint}') from None


def evaluation_inputs(cfg):
    """Paths under the skills folder that belong to the evaluation, relative to it.

    A plugin rooted at the repository root would otherwise mount its cases, graders,
    configuration, and run state next to the skill under evaluation."""
    skills = cfg.skills.resolve()
    found = []
    for path in _input_paths(cfg):
        try:
            rel = Path(path).resolve().relative_to(skills)
        except ValueError:
            continue
        if rel.parts:
            found.append(rel)
    return found


def _input_paths(cfg):
    return [p for p in [cfg.cases, cfg.state, cfg.file, *cfg.identity_files, *cfg.python_path] if p is not None]


def protected_paths(cfg):
    """Real paths of every evaluation input, inside the skills folder or beside it.

    A link in the plugin to any of them is an alias; folders that hold the plugin
    itself, such as a python_path of the repository root, are not protected."""
    skills = Path(os.path.realpath(cfg.skills))
    found = []
    for path in _input_paths(cfg):
        real = Path(os.path.realpath(path))
        if real != skills and real not in skills.parents:
            found.append(real)
    return found


def _overlaps(path, roots):
    """True when path, with links resolved, is, contains, or lies inside one of the real roots."""
    real = Path(os.path.realpath(path))
    return any(real == r or r in real.parents or real in r.parents for r in roots)


def _mount_filter(root, excluded, protected):
    """copytree ignore function: skip caches, Git metadata, evaluation inputs, and links to them."""
    patterns = shutil.ignore_patterns(*IGNORE)
    root, excluded = Path(root), set(excluded)
    real = [Path(os.path.realpath(root / rel)) for rel in excluded] + list(protected)

    def ignore(directory, names):
        skipped = set(patterns(directory, names))
        rel = Path(directory).relative_to(root)
        for name in names:
            entry = Path(directory) / name
            if name == '.git' or rel / name in excluded:
                skipped.add(name)
            elif entry.is_symlink() and _overlaps(entry, real):  # An alias would copy the inputs.
                skipped.add(name)
            elif not entry.is_symlink() and any(Path(os.path.realpath(entry)) == r for r in real):
                skipped.add(name)  # Reached through a followed link.
        return skipped
    return ignore


def _remove_excluded(target, excluded, protected, source):
    """Delete evaluation inputs from an extracted mount without following any link.

    A link on the way to an input is removed, never traversed; a link elsewhere in the
    mount that points at an input, read from the mount or from its place in the source
    tree, is removed too."""
    for rel in excluded:
        path = target
        for part in rel.parts:
            path = path / part
            if path.is_symlink():
                path.unlink()
                break
            if not path.exists():
                break
        else:
            shutil.rmtree(path) if path.is_dir() else path.unlink()
    roots = list(protected) + [Path(os.path.realpath(target)) / rel for rel in excluded]
    for directory, dirs, files in os.walk(target):
        for name in dirs + files:
            entry = Path(directory) / name
            if entry.is_symlink() and (_overlaps(entry, roots) or _overlaps(
                    Path(source) / entry.parent.relative_to(target) / os.readlink(entry), roots)):
                entry.unlink()
                if name in dirs:
                    dirs.remove(name)


def mount(revision, dest):
    """Extract the skills folder at one revision, without evaluation inputs; never mix revisions.

    The mount is always plugin-shaped: a `skills` layout is placed under `skills/`
    next to a generated `.claude-plugin/plugin.json`. NONE mounts nothing."""
    cfg = config.current()
    identity = resolve(revision)
    if revision == NONE:
        return identity
    target = dest / 'skills' if cfg.layout == 'skills' else dest
    excluded, protected = evaluation_inputs(cfg), protected_paths(cfg)
    if revision == WORKTREE:
        shutil.copytree(cfg.skills, target, ignore=_mount_filter(cfg.skills, excluded, protected))
    else:
        top, rel = source()
        target.mkdir(parents=True)
        archive = subprocess.run(['git', '-C', str(top), 'archive', identity['sha'], rel],
                                 check=True, capture_output=True).stdout
        depth = 0 if rel == '.' else len(Path(rel).parts)
        subprocess.run(['tar', '-x', '-C', str(target), f'--strip-components={depth}'], input=archive, check=True)
        _remove_excluded(target, excluded, protected, cfg.skills)
    for rel in excluded:  # An emptied parent such as `evals/` still names the evaluation.
        for parent in (target / rel).parents:
            if parent == target or not parent.is_relative_to(target) or parent.is_symlink():
                break
            if parent.is_dir() and not any(parent.iterdir()):
                parent.rmdir()
    if cfg.layout == 'skills':
        (dest / '.claude-plugin').mkdir(exist_ok=True)
        (dest / '.claude-plugin/plugin.json').write_text(
            json.dumps({'name': cfg.namespace, 'version': '0.0.0'}, indent=2) + '\n')
    # The mounted files, hashed alike for every revision: equal hashes mean identical arms (an A/A run).
    identity['files'] = 'files:' + tree_hash(dest)
    if revision == WORKTREE:
        identity['tree'] = identity['files']
    return identity


def _files_repository():
    """(Git top level, path of the project root relative to it) for files an arm mounts."""
    cfg = config.current()
    top, _ = source()
    try:
        prefix = cfg.root.resolve().relative_to(Path(top).resolve())
    except ValueError:
        raise ValueError(f'{cfg.root} is outside the Git checkout {top} of the skills') from None
    return Path(top), prefix


def _check_inputs(paths):
    """Refuse a path that is, holds, or lies inside an evaluation input: the cases, the run state, the
    config, identity_files, or python_path. A python_path that holds the project root is not an input
    here, as in protected_paths(): it would refuse every path."""
    cfg = config.current()
    root = Path(os.path.realpath(cfg.root))
    inputs = [Path(os.path.realpath(p)) for p in _input_paths(cfg)]
    inputs = [r for r in inputs if r != root and r not in root.parents]
    for rel in paths:
        if _overlaps(cfg.root / rel, inputs):
            raise ValueError(f'files path {rel!r} would mount evaluation inputs (cases, run state, '
                             f'{config.FILENAME}, identity_files, or python_path) into trials')


def _worktree_files(folder):
    """Files under folder, relative to it. A link to a folder stands for the files under the folder
    it names, placed under the link, as at a Git revision; a link back to a folder already on the
    way is not followed again."""
    found = []
    for current, dirs, files in os.walk(folder, followlinks=True):
        ancestors = {os.path.realpath(current)}
        parent = Path(current)
        while parent != Path(folder) and parent != parent.parent:
            parent = parent.parent
            ancestors.add(os.path.realpath(parent))
        dirs[:] = [d for d in dirs if d != '.git' and os.path.realpath(os.path.join(current, d)) not in ancestors]
        found += [Path(current, name).relative_to(folder) for name in files
                  if Path(current, name).is_file()]
    return sorted(found)


def arm_files(revision, paths):
    """The files an arm's `files` paths name at a revision, relative to the project root, sorted.

    A folder stands for every file under it. Raise ValueError before any trial when a path is
    missing at the revision or would mount evaluation inputs."""
    cfg = config.current()
    if revision == NONE:
        raise ValueError(f'files need a revision to take them from, not {NONE}')
    _check_inputs(paths)
    found = set()
    if revision == WORKTREE:
        for rel in paths:
            path = cfg.root / rel
            if path.is_file():
                found.add(rel)
            elif path.is_dir():
                found.update((Path(rel) / f).as_posix() for f in _worktree_files(path)
                             if not _skipped(f) and '.git' not in f.parts)
            else:
                raise ValueError(f'files path {rel!r} does not exist in {cfg.root}')
            if path.is_dir() and not any(Path(f).is_relative_to(rel) for f in found):
                raise ValueError(f'files path {rel!r} is an empty folder')
        return sorted(found)
    top, prefix = _files_repository()
    sha = check_revision(revision)['sha']
    found = []
    for rel in paths:
        real = _real_path(top, sha, prefix / rel, prefix)  # A path through a linked folder, as in WORKTREE.
        names = [(prefix / rel / Path(n).relative_to(real)).relative_to(prefix).as_posix()
                 for n in _tree_files(top, sha, real, prefix)]
        if not any(n == rel or Path(n).is_relative_to(rel) for n in names):
            raise ValueError(f'files path {rel!r} is not in revision {revision!r}')
        kept = [n for n in names if n == rel or not _skipped(Path(n).relative_to(rel))]  # As in WORKTREE.
        if not kept:
            raise ValueError(f'files path {rel!r} is an empty folder')
        found += kept
    return sorted(set(found))


def _entry(top, sha, path):
    """(mode, kind, object) of one path at a commit, or None when the commit has no such path."""
    entry = git('ls-tree', '-z', sha, '--', Path(path).as_posix(), cwd=top, strip=False).split('\0')[0]
    return tuple(entry.split('\t')[0].split()) if entry else None


def _link_target(top, path, obj, prefix):
    """Where a link at path points, relative to the repository top; refuse one that leaves it or reaches an input."""
    data = subprocess.run(['git', '-C', str(top), 'cat-file', 'blob', obj], check=True, capture_output=True).stdout
    target = Path(os.path.normpath(Path(path).parent / data.decode()))
    if target.is_absolute() or target.parts[:1] == ('..',):
        raise ValueError(f'{Path(path).as_posix()} links outside the repository')
    # Inputs may lie outside the project root but inside the repository, as identity_files may.
    _check_inputs([os.path.relpath(target, prefix)])
    return target


def _real_path(top, sha, path, prefix, depth=0):
    """path at a commit, with the outermost linked folder on the way replaced by the folder it names."""
    if depth >= 8 or _entry(top, sha, path) is not None:
        return path
    for parent in reversed(path.parents[:-1]):
        found = _entry(top, sha, parent)
        if found and found[0] == '120000':
            target = _link_target(top, parent, found[2], prefix)
            return _real_path(top, sha, target / path.relative_to(parent), prefix, depth + 1)
    return path


def _tree_files(top, sha, path, prefix, depth=0, on_way=frozenset()):
    """Files under path at a commit, relative to the repository top. A link to a folder stands for
    the files under that folder, placed under the link, as a worktree folder link does; a link back
    to a folder already on the way is not followed again, as in WORKTREE."""
    path = Path(path)
    listed = git('ls-tree', '-r', '-z', sha, '--', path.as_posix(), cwd=top, strip=False)
    found = []
    for entry in (e for e in listed.split('\0') if e):
        meta, name = entry.split('\t', 1)
        mode, _, obj = meta.split()
        if mode == '120000' and depth < 8:
            target = _link_target(top, name, obj, prefix)
            if (_entry(top, sha, target) or (None, None))[1] == 'tree':
                ancestors = on_way | {p for p in Path(name).parents if p.is_relative_to(path)}
                if target in ancestors:
                    continue
                found += [(Path(name) / Path(n).relative_to(target)).as_posix()
                          for n in _tree_files(top, sha, target, prefix, depth + 1, ancestors)]
                continue
        found.append(name)
    return found


def _blob(top, sha, path, prefix, depth=0):
    """The bytes of a file at a commit, following symbolic links inside the repository.

    A link that leads to an evaluation input is refused like a listed one, and a path through a
    linked folder reads the file in the folder the link names."""
    entry = _entry(top, sha, path)
    if entry is None:
        for parent in reversed(path.parents[:-1]):  # The outermost linked folder on the way, if any.
            found = _entry(top, sha, parent)
            if found and found[0] == '120000' and depth < 8:
                target = _link_target(top, parent, found[2], prefix)
                return _blob(top, sha, target / path.relative_to(parent), prefix, depth + 1)
        raise ValueError(f'{path.as_posix()} is not a file at {sha[:12]}')
    mode, kind, obj = entry
    if mode == '120000' and depth < 8:
        return _blob(top, sha, _link_target(top, path, obj, prefix), prefix, depth + 1)
    if kind != 'blob' or mode == '120000':
        raise ValueError(f'{path.as_posix()} at {sha[:12]} is not a file')
    return subprocess.run(['git', '-C', str(top), 'cat-file', 'blob', obj], check=True, capture_output=True).stdout


def mount_files(revision, paths, dest):
    """Copy the files an arm names, at its revision, under dest at their relative paths.

    Links are followed, so the trial gets the content a link names. Return the files, relative
    to dest, and their hash, alike for every revision: equal hashes mean identical files."""
    cfg = config.current()
    files = arm_files(revision, paths)
    dest = Path(dest)
    dest.mkdir(parents=True)
    if revision == WORKTREE:
        try:
            top = Path(os.path.realpath(_files_repository()[0]))
        except (subprocess.CalledProcessError, OSError, ValueError):
            top = Path(os.path.realpath(cfg.root))  # Not a Git checkout: the project is the repository.
        for rel in files:
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            source = Path(os.path.realpath(cfg.root / rel))
            if not source.is_relative_to(top):  # As at a Git revision: a link must stay in the repository.
                raise ValueError(f'{rel} links outside the repository')
            _check_inputs([os.path.relpath(source, os.path.realpath(cfg.root))])
            shutil.copyfile(source, dest / rel)
    else:
        top, prefix = _files_repository()
        sha = check_revision(revision)['sha']
        for rel in files:
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            (dest / rel).write_bytes(_blob(top, sha, prefix / rel, prefix))
    return files, 'files:' + tree_hash(dest)


def new_run_directory(stamp=None):
    """A fresh directory for one invocation; concurrent invocations never share one."""
    while True:
        name = stamp or datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        work = state() / name
        try:
            work.mkdir(parents=True)
            return work
        except FileExistsError:
            if stamp:
                raise
            time.sleep(1)
