"""MCP servers an arm attaches with `mcp = "<path>"` under `[arms.<name>]` in seatrial.toml.

The file uses the common `mcpServers` JSON shape and is read at the arm's revision; arms
with WORKTREE or NONE read it from the checkout:

    {"mcpServers": {"docs": {"command": "node", "args": ["servers/docs.js"],
                             "env": {"DOCS_TOKEN": "${DOCS_TOKEN}"}}}}

Before the first trial the runner copies the repository at the arm's revision, without
evaluation inputs, and each server runs from that copy: relative paths in `command` and
`args` resolve from the repository root as the arm's revision holds it. `${NAME}` in
`command`, `args`, or `env` reads NAME from the trial environment, which holds only the
variables seatrial passes, so NAME must match `[run] pass_env`. Three names need no
listing: SEATRIAL_PYTHON (the interpreter running seatrial), SEATRIAL_STUB_MCP (the
bundled stub server, see stub_mcp.py), and SEATRIAL_MCP_LOG (the trial's call log for
this server, which the runner copies into evidence `mcp_calls`).

The launcher half runs as a script: `python -I arm_mcp.py <servers.json> <name> <log>`.
It expands the variables, changes to the repository copy, and replaces itself with the
server. It imports only the standard library, so it runs from its file path.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import sys

SERVER_NAME = re.compile(r'^[a-z][a-z0-9]*(_[a-z0-9]+)*$')  # As stub_mcp: no `__` in mcp__<server>__<tool>.
VARIABLE = re.compile(r'\$\{([A-Za-z_][A-Za-z0-9_]*)\}')
BUILT_IN = ('SEATRIAL_PYTHON', 'SEATRIAL_STUB_MCP', 'SEATRIAL_MCP_LOG')
SERVER_KEYS = {'type', 'command', 'args', 'env'}
SPEC = 'servers.json'


def parse(text, where):
    """{name: {command, args, env}} from an `mcpServers` file, or ValueError naming the first problem."""
    try:
        data = json.loads(text)
    except ValueError as error:
        raise ValueError(f'{where}: {error}') from None
    servers = data.get('mcpServers') if isinstance(data, dict) else None
    if not isinstance(servers, dict) or not servers:
        raise ValueError(f'{where}: must be a JSON object whose "mcpServers" maps server names to servers')
    found = {}
    for name, server in servers.items():
        at = f'{where}: server {name!r}'
        if not SERVER_NAME.match(name):
            raise ValueError(f'{at}: names start with a lowercase letter and use lowercase letters, digits, '
                             'and single underscores')
        if not isinstance(server, dict):
            raise ValueError(f'{at}: must be an object with command, args, and env')
        unknown = sorted(set(server) - SERVER_KEYS)
        if unknown:
            raise ValueError(f'{at}: unknown keys {unknown}; seatrial runs stdio servers with command, args, and env')
        if server.get('type', 'stdio') != 'stdio':
            raise ValueError(f'{at}: type must be "stdio"')
        command, args, env = server.get('command'), server.get('args', []), server.get('env', {})
        if not isinstance(command, str) or not command:
            raise ValueError(f'{at}: command must be a non-empty string')
        if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
            raise ValueError(f'{at}: args must be a list of strings')
        if not isinstance(env, dict) or not all(isinstance(v, str) for v in env.values()):
            raise ValueError(f'{at}: env must map variable names to strings')
        found[name] = {'command': command, 'args': list(args), 'env': dict(env)}
    return found


def references(server):
    """Variables a server reads from the trial environment, without the built-in names."""
    texts = [server['command'], *server['args'], *server['env'].values()]
    return sorted({name for text in texts for name in VARIABLE.findall(text)} - set(BUILT_IN))


# Harness side: these run in the seatrial process, never in the launcher.

def _repository():
    """The Git top level of the configuration, or None outside Git."""
    import subprocess
    from seatrial import config, workspace
    try:
        return Path(workspace.git('rev-parse', '--show-toplevel', cwd=config.current().root)).resolve()
    except (subprocess.CalledProcessError, OSError):
        return None


def _commit(revision, base):
    """The commit a revision names in the repository that holds the servers, or ValueError.

    The skills folder may sit in another repository, such as a submodule, so the skills
    revision's sha cannot be used here."""
    import subprocess
    from seatrial import workspace
    try:
        return workspace.git('rev-parse', '--verify', revision + '^{commit}', cwd=base)
    except (subprocess.CalledProcessError, OSError):
        raise ValueError(f'revision {revision!r} is not a commit in the repository {base}') from None


def read(setup):
    """(servers, file bytes) of an arm's configuration at its revision, or ValueError."""
    import subprocess
    from seatrial import config, workspace
    cfg = config.current()
    path = Path(os.path.normpath(cfg.root / setup['mcp']))  # Lexical: a revision may not hold the checkout's links.
    top = _repository()
    base = top or cfg.root.resolve()
    if not path.is_relative_to(base):
        raise ValueError(f'mcp {setup["mcp"]!r} must be inside the repository {base}')
    if setup['revision'] in (workspace.WORKTREE, workspace.NONE):
        if not path.resolve().is_relative_to(base):
            raise ValueError(f'mcp {setup["mcp"]!r} must be inside the repository {base}')
        try:
            raw = path.read_bytes()
        except OSError as error:
            raise ValueError(f'mcp {setup["mcp"]!r}: {error.strerror or error}') from None
    else:
        sha = _commit(setup['revision'], base)
        rel = path.relative_to(base).as_posix()
        try:
            raw = subprocess.run(['git', '-C', str(base), 'show', f'{sha}:{rel}'], check=True,
                                 capture_output=True).stdout
        except subprocess.CalledProcessError:
            raise ValueError(f'mcp {setup["mcp"]!r} is not in revision {setup["revision"]!r}') from None
    return parse(raw.decode('utf-8', errors='replace'), f'mcp {setup["mcp"]!r}'), raw


def unlisted(servers, patterns):
    """{server: [variables]} that no pass pattern covers; such a variable never reaches the trial."""
    from fnmatch import fnmatchcase
    found = {}
    for name, server in servers.items():
        missing = [v for v in references(server) if not any(fnmatchcase(v, p) for p in patterns)]
        if missing:
            found[name] = missing
    return found


def pass_patterns():
    """The variable patterns every trial environment allows, before a host adds its own."""
    from seatrial import config
    from seatrial.ports import PASS_ENV
    active = config.active()
    return PASS_ENV + tuple(active.pass_env if active else ())


def copy_repository(revision, dest):
    """Copy the repository at a revision to dest, without Git metadata or evaluation inputs.

    WORKTREE and NONE copy the checkout's tracked and untracked files that Git does not ignore."""
    import shutil
    import subprocess
    from seatrial import config, workspace
    cfg = config.current()
    top = _repository()
    base = top or cfg.root.resolve()
    inputs = []
    for path in workspace._input_paths(cfg):
        try:
            rel = Path(path).resolve().relative_to(base)
        except ValueError:
            continue
        if rel.parts:  # A python_path of the repository root holds the servers too.
            inputs.append(rel)
    # Never walk into an input: run state inside the project holds this copy and every earlier run.
    skipped = {base / rel for rel in inputs}
    patterns = shutil.ignore_patterns('.git', *workspace.IGNORE)

    def ignore(directory, names):
        return set(patterns(directory, names)) | {n for n in names if Path(directory, n).resolve() in skipped}

    dest.mkdir(parents=True)
    if revision not in (workspace.WORKTREE, workspace.NONE):
        sha = _commit(revision, base)
        archive = subprocess.run(['git', '-C', str(base), 'archive', sha], check=True, capture_output=True).stdout
        subprocess.run(['tar', '-x', '-C', str(dest)], input=archive, check=True)
    elif top is None:
        shutil.copytree(base, dest, symlinks=True, dirs_exist_ok=True, ignore=ignore)
    else:
        listed = workspace.git('ls-files', '-z', '--cached', '--others', '--exclude-standard', cwd=top, strip=False)
        for rel in sorted({p for p in listed.split('\0') if p}):
            if any(Path(rel).is_relative_to(i) for i in inputs):
                continue
            source, target = top / rel, dest / rel
            if not os.path.lexists(source):  # A tracked file deleted in the checkout.
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.is_symlink():
                os.symlink(os.readlink(source), target)
            elif source.is_dir():  # A submodule.
                shutil.copytree(source, target, symlinks=True, ignore=shutil.ignore_patterns('.git'))
            else:
                shutil.copy2(source, target)
    workspace._remove_excluded(dest, inputs, [], base)


def _hash_paths(servers, repo):
    """Hash each repository path a server names in command or args."""
    from seatrial import workspace
    found = {}
    for server in servers.values():
        for value in [server['command'], *server['args']]:
            if VARIABLE.search(value) or os.path.isabs(value):
                continue
            path = repo / value
            try:
                inside = path.resolve().is_relative_to(repo.resolve())
            except OSError:
                continue
            if not inside or not path.exists():
                continue
            found[value] = (workspace.tree_hash(path) if path.is_dir()
                            else hashlib.sha256(path.read_bytes()).hexdigest())
    return found


def mount(setup, dest):
    """Copy the repository for an arm's servers; return {'servers': [...], 'identity': sha256}.

    Each server entry is {"name", "spec", "forward"}: the launch spec file and the variables
    the server reads, which a host that filters a server's environment must forward. The
    identity hashes the parsed configuration and every repository file it names."""
    servers, _ = read(setup)
    repo = dest / 'repo'
    copy_repository(setup['revision'], repo)
    spec = dest / SPEC
    spec.write_text(json.dumps({'cwd': str(repo.resolve()), 'servers': servers}, indent=2) + '\n')
    identity = hashlib.sha256(json.dumps({'servers': servers, 'files': _hash_paths(servers, repo)},
                                         sort_keys=True).encode()).hexdigest()
    return {'servers': [{'name': name, 'spec': str(spec), 'forward': references(server)}
                        for name, server in servers.items()], 'identity': identity}


def log_path(trial, name):
    return trial.directory / 'mcp' / f'{name}.jsonl'


def launch(trial):
    """{server name: (command, args, forwarded variables)} for the arm's servers in a trial."""
    return {server['name']: (sys.executable, ['-I', str(Path(__file__).resolve()), server['spec'], server['name'],
                                              str(log_path(trial, server['name']))], tuple(server['forward']))
            for server in trial.servers}


# Launcher side.

def expand(text, values, name):
    def value(match):
        found = values.get(match.group(1))
        if found is None:
            sys.exit(f'arm MCP server {name}: ${{{match.group(1)}}} is not set in the trial environment; '
                     'list it in [run] pass_env and set it before the run')
        return found
    return VARIABLE.sub(value, text)


def run(spec_path, name, log):
    spec = json.loads(Path(spec_path).read_text())
    server = spec['servers'][name]
    values = {**os.environ, 'SEATRIAL_PYTHON': sys.executable,
              'SEATRIAL_STUB_MCP': str(Path(__file__).resolve().with_name('stub_mcp.py')), 'SEATRIAL_MCP_LOG': log}
    env = dict(os.environ)
    env.update({key: expand(value, values, name) for key, value in server['env'].items()})
    command = expand(server['command'], values, name)
    args = [expand(arg, values, name) for arg in server['args']]
    Path(log).parent.mkdir(parents=True, exist_ok=True)  # A trial without case stubs has no mcp/ folder yet.
    os.chdir(spec['cwd'])
    try:
        os.execvpe(command, [command, *args], env)
    except (OSError, ValueError) as error:  # ValueError: a NUL byte, or `=` in an env name.
        sys.exit(f'arm MCP server {name}: cannot start {command}: {getattr(error, "strerror", None) or error}')


if __name__ == '__main__':
    if len(sys.argv) != 4:
        sys.exit('usage: arm_mcp.py <servers.json> <name> <log.jsonl>')
    run(*sys.argv[1:])
