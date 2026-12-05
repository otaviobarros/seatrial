"""Codex CLI adapter: `codex exec --json` with a private CODEX_HOME and HOME.

Isolation: each trial gets its own CODEX_HOME holding a copy of the login, and its
own HOME, so user configuration and user-level skills (~/.agents) never load. The only
MCP servers are the case's stubs and the arm's servers: `--ignore-user-config` skips
config.toml, so they come in as `-c mcp_servers.<name>` overrides. The plugin is copied to `<project>/.agents`,
where Codex discovers project skills; the NONE revision copies nothing. Codex reads
AGENTS.md from the project, so instruction files an arm mounts load as they would in a
checkout; the private CODEX_HOME keeps the user's AGENTS.md out. The sandbox
writes only inside the project, including its `.git`; `.agents` stays read-only.
Delegated sessions do not appear in the parent's JSON stream; their rollouts in the
private CODEX_HOME are read before it is deleted. The parent's rollout times the
stream's calls, so delegated calls in `tools` appear where they completed.
"""
import difflib
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import subprocess
import tomllib

from seatrial import ui
from seatrial.ports import HostAdapter, doctor_check, mcp_servers, new_evidence, user_files
from seatrial.workspace import state


def homes():
    return state() / '.homes'


def _source_auth():
    return Path(os.environ.get('CODEX_HOME', Path.home() / '.codex')) / 'auth.json'


class Codex(HostAdapter):
    name = 'codex'
    default_model = 'gpt-6-luna'
    supports_no_plugin = True
    supports_mcp = True
    instruction_files = ('AGENTS.md', 'AGENTS.override.md')
    pass_env = ('OPENAI_*', 'AZURE_OPENAI_*')
    ci_install = ('npm install --global @openai/codex',)
    ci_secret = 'OPENAI_API_KEY'
    # Codex reads its login from CODEX_HOME, and seatrial copies that login into each trial.
    ci_sign_in = ('echo "CODEX_HOME=$RUNNER_TEMP/codex-home" >> "$GITHUB_ENV"',
                  'mkdir -p "$RUNNER_TEMP/codex-home" && chmod 700 "$RUNNER_TEMP/codex-home"',
                  'printenv OPENAI_API_KEY | CODEX_HOME="$RUNNER_TEMP/codex-home" '
                  'codex login -c \'cli_auth_credentials_store="file"\' --with-api-key')

    def project_model(self, root):
        try:
            value = tomllib.loads((Path(root) / '.codex/config.toml').read_text()).get('model')
        except (OSError, ValueError):
            return None
        return value if isinstance(value, str) and value else None

    def version(self):
        try:
            return subprocess.run(['codex', '--version'], capture_output=True, text=True,
                                  check=True, timeout=30).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return None

    def invocation(self, skill):
        return f'${skill}'

    def prepare(self, trial):
        installed = None
        if trial.plugin is not None:
            installed = trial.project / '.agents'
            if installed.is_symlink():  # Merging into it would write the plugin wherever the link points.
                raise ValueError('the case project already has .agents, where the plugin installs')
            # An arm's instruction files may already sit under .agents, such as .agents/rules;
            # the plugin must not overwrite one of them.
            clashes = [rel for rel in trial.instructions or () if Path(rel).parts[:1] == ('.agents',)
                       and os.path.lexists(trial.plugin / Path(rel).relative_to('.agents'))]
            if clashes:
                raise ValueError(f'the plugin installed at .agents also holds {", ".join(clashes)}, '
                                 'which the arm mounts from files')
            # Anything else already under .agents came from the case: merging would mix it into the plugin.
            mounted = {Path(rel) for rel in trial.instructions or ()}
            # A linked folder counts too: copying the plugin into it would write outside the project.
            existing = ([installed] if installed.is_symlink() or (os.path.lexists(installed) and not installed.is_dir())
                        else installed.rglob('*') if installed.is_dir() else [])
            foreign = sorted(p.relative_to(trial.project).as_posix() for p in existing
                             if (p.is_symlink() or not p.is_dir()) and p.relative_to(trial.project) not in mounted)
            if foreign:
                raise ValueError(f'the case project already has {", ".join(foreign[:5])}, where the plugin '
                                 'installs at .agents')
            shutil.copytree(trial.plugin, installed, dirs_exist_ok=True)
        home = homes() / secrets.token_hex(6)
        (home / 'codex').mkdir(parents=True, mode=0o700)
        (home / 'user').mkdir(mode=0o700)
        source = _source_auth()
        original = source.read_bytes() if source.exists() else None
        if original is not None:
            target = home / 'codex/auth.json'
            target.write_bytes(original)
            os.chmod(target, 0o600)
        trial.state.update(home=home, auth_source=source, auth_original=original)
        return installed

    def command(self, trial):
        return ['codex', 'exec', '--ignore-user-config', '--json',
                '--sandbox', 'workspace-write', '--enable', 'multi_agent',
                '-c', 'approval_policy="never"', '-c', 'web_search="disabled"',
                '-c', 'sandbox_workspace_write.network_access=false',
                '-c', 'sandbox_workspace_write.exclude_tmpdir_env_var=true',
                '-c', 'sandbox_workspace_write.exclude_slash_tmp=true',
                # Workspace-write keeps <project>/.git read-only; a trial must commit and merge.
                '-c', 'sandbox_workspace_write.writable_roots=' + json.dumps([str(trial.project / '.git')]),
                *self._stubs(trial),
                '-C', str(trial.project), '--model', trial.model,
                '-c', 'model_reasoning_effort=' + json.dumps(trial.effort), trial.prompt]

    @staticmethod
    def _stubs(trial):
        flags = []
        for name, (command, args, forward) in mcp_servers(trial).items():
            flags += ['-c', f'mcp_servers.{name}.command=' + json.dumps(command),
                      '-c', f'mcp_servers.{name}.args=' + json.dumps(args),
                      # Codex starts servers with a few default variables; forward the ones the arm reads.
                      *(['-c', f'mcp_servers.{name}.env_vars=' + json.dumps(list(forward))] if forward else []),
                      # With approval_policy never, a tool that needs approval is refused.
                      '-c', f'mcp_servers.{name}.default_tools_approval_mode="approve"']
        return flags

    def doctor_checks(self):
        home = _source_auth().parent
        found = [f for f in (user_files(home, 'AGENTS.md') + user_files(home, 'AGENTS.override.md'))]
        if not found:
            return []
        return [doctor_check('codex user instructions', 'ok',
                             f'{ui.count(len(found), "user instruction file")} in {home} cannot load: each trial '
                             'gets its own CODEX_HOME')]

    def environment(self, trial, base):
        env = super().environment(trial, base)
        env['CODEX_HOME'] = str(trial.state['home'] / 'codex')
        env['HOME'] = str(trial.state['home'] / 'user')
        return env

    def collect(self, trial):
        evidence = parse_stream(trial.trace)
        home = trial.state.get('home')
        if home:
            children = child_traces(home / 'codex')
            evidence['delegation_traces'] = children['sessions']
            evidence['delegations'] = max(evidence['delegations'], children['sessions'])
            evidence['commands'] += children['commands']
            evidence['file_changes'] += children['file_changes']
            evidence['tool_errors'] += children['tool_errors']
            evidence['tools'] = interleave(evidence['tools'], parent_calls(home / 'codex'),
                                           children['tools'])
            evidence['skills'] += children['skills']
            evidence['skill_reads'] = evidence.get('skill_reads', []) + children['skill_reads']
            _mark_missing(evidence.get('skill_reads', []), home)
        return evidence

    def foreign_skills(self, trial, evidence):
        """SKILL.md reads outside the installed plugin and the trial project."""
        return [read['path'] for read in _reads(evidence) if _origin(trial, read) == 'foreign']

    def project_skills(self, trial, evidence):
        """SKILL.md reads of the trial project's own files, such as a fixture's skills folder."""
        return [read['path'] for read in _reads(evidence) if _origin(trial, read) == 'project']

    def missing_skills(self, trial, evidence):
        """SKILL.md paths that did not exist when the trial ended: nothing loaded."""
        return [read['path'] for read in _reads(evidence) if _origin(trial, read) == 'missing']

    def unknown_skills(self, trial, evidence):
        """SKILL.md reads by a relative path from a directory the trace does not establish."""
        return [read['path'] for read in _reads(evidence) if _origin(trial, read) == 'unknown']

    def release(self, trial, lock):
        """Carry a refreshed login back only when the shared file is still the one we copied."""
        home = trial.state.get('home')
        audit = {'auth_refreshed': False, 'auth_carried_back': False}
        if not home:
            return audit
        try:
            refreshed_path = home / 'codex/auth.json'
            original, source = trial.state['auth_original'], trial.state['auth_source']
            if original is not None and refreshed_path.exists():
                refreshed = refreshed_path.read_bytes()
                audit['auth_refreshed'] = refreshed != original
                with lock:
                    if refreshed != original and source.read_bytes() == original:
                        tmp = source.with_name(f'.auth-{secrets.token_hex(8)}.tmp')
                        descriptor = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                        with os.fdopen(descriptor, 'wb') as handle:
                            handle.write(refreshed)
                        tmp.replace(source)
                        audit['auth_carried_back'] = True
        finally:
            shutil.rmtree(home, ignore_errors=True)  # Never keep a copied login.
        return audit


SKILL_FILE = re.compile(r'[\w./~-]*SKILL\.md')
PATH_TAIL = re.compile(r'[^"\'();,|&<>`]*SKILL\.md$')
GIT_OBJECT = re.compile(r'^[\w./^~@{}-]*:(?![/\\])(.+)$')  # REV:path, as `git show HEAD^:x/SKILL.md` reads.
SEPARATOR = re.compile(r'[;&|()\n]+')
SHELLS = {'sh', 'bash', 'zsh', 'dash'}


def _script(command):
    """The shell script a command runs: the argument after -c or -lc, else the command itself."""
    try:
        words = list(command) if isinstance(command, list) else shlex.split(command)
    except ValueError:
        return None
    for index, word in enumerate(words[:-1]):
        if Path(words[0]).name in SHELLS and word.startswith('-') and word.endswith('c'):
            return words[index + 1]
    return ' '.join(shlex.quote(w) for w in words)


def _skill_reads(command, cwd='.'):
    """SKILL.md paths a command reads, each with the directory it was read from.

    Quoted paths keep their spaces. A literal `cd` holds only for commands joined to it
    by `&&`: after any other separator the `cd` may have failed or been skipped, so the
    directory becomes None. A `cd` whose target the trace cannot show does the same."""
    script = _script(command)
    if script is None:  # Unbalanced quotes: keep the paths, but not where they were read.
        return [{'path': p, 'cwd': None} for p in SKILL_FILE.findall(str(command))]
    lexer = shlex.shlex(script, posix=True, punctuation_chars=';&|()\n')
    lexer.whitespace = ' \t\r'
    lexer.whitespace_split = True
    try:
        tokens = list(lexer)
    except ValueError:
        return [{'path': p, 'cwd': None} for p in SKILL_FILE.findall(script)]
    reads, stack, start, moved, joined = [], [], True, False, ''
    for index, token in enumerate(tokens):
        if SEPARATOR.fullmatch(token):
            for char in token:
                if char == '(':
                    stack.append((cwd, moved))
                    moved = False
                elif char == ')' and stack:
                    cwd, moved = stack.pop()
            joined = token.replace('(', '').replace(')', '')
            if joined and joined != '&&' and moved:  # The cd may not have run.
                cwd, moved = None, False
            start = True
            continue
        if start and token in ('cd', 'pushd'):
            target = tokens[index + 1] if index + 1 < len(tokens) else None
            literal = target and not SEPARATOR.fullmatch(target) and not re.search(r'[$`*?]|^[~-]', target)
            if literal and cwd is not None and joined not in ('||', '|'):
                cwd, moved = str(Path(cwd) / target), True
            else:
                cwd = None
        elif 'SKILL.md' in token:
            # Only the path that ends at SKILL.md: code or quotes in front of it, as in a Python
            # one-liner (`open(root/"skills/x/SKILL.md")`), are not part of it.
            head = token[:token.rindex('SKILL.md') + len('SKILL.md')].rsplit('=', 1)[-1]
            path = PATH_TAIL.search(head).group(0)
            reads.append({'path': path, 'cwd': cwd})
        start = False
    return reads


def _reads(evidence):
    """Recorded reads; evidence saved before directories were kept reads from the project."""
    if 'skill_reads' in evidence:
        return evidence['skill_reads']
    return [{'path': p, 'cwd': '.'} for p in evidence['skills']]


def _origin(trial, read):
    """'installed', 'project', 'missing', 'foreign', or 'unknown' for one SKILL.md read.

    'project' is a file of the trial project itself, such as a fixture's skills folder or
    `git show REV:skills/x/SKILL.md`: every arm has the same project, so reading it is the
    task, not a skill that loaded from outside the arm. The installed plugin's `.agents`
    folder is never 'project'."""
    if read.get('missing'):  # A file that was not there: nothing loaded.
        return 'missing'
    if read['path'].startswith('~'):  # HOME is private and empty: never the installed plugin.
        return 'foreign'
    revision = GIT_OBJECT.match(read['path'])
    if revision:  # A Git object path names a file of the project's history, from its root.
        path = trial.project / revision.group(1)
    else:
        path = Path(read['path'])
        if not path.is_absolute():
            if read['cwd'] is None:  # Without a plugin nothing can be installed: stay strict.
                return 'unknown' if trial.plugin is not None else 'foreign'
            path = trial.project / read['cwd'] / path
    path = Path(os.path.normpath(path)).resolve()
    agents = (trial.project / '.agents').resolve()
    if trial.plugin is not None:
        roots = [agents, Path(trial.plugin).resolve()]
        if any(path == r or r in path.parents for r in roots):
            return 'installed'
    project = trial.project.resolve()
    if read['path'].endswith('SKILL.md') and project in path.parents and path != agents and agents not in path.parents:
        return 'project'
    return 'foreign'


def _mark_missing(reads, home):
    """Mark reads of absolute SKILL.md paths that do not exist, before release deletes the private HOME.

    The parser sees a path, not whether a file was read: an agent may guess where the skill lives
    (`cat $CODEX_HOME/skills/.system/../seatrial/SKILL.md`) or pass a pattern to a search
    (`rg '/seatrial/SKILL.md$'`). A file that is not there loaded nothing. A SKILL.md that does
    exist, such as a bundled system skill in the HOME, keeps its origin."""
    home = Path(home).resolve()
    for read in reads:
        text = read['path']
        path = home / 'user' / text[2:] if text.startswith('~/') else Path(text)
        if path.is_absolute() and not Path(os.path.normpath(path)).exists():
            read['missing'] = True


def _add_reads(out, command, cwd):
    reads = _skill_reads(command, cwd if isinstance(cwd, str) and cwd else '.')
    out['skills'] += [r['path'] for r in reads]
    out.setdefault('skill_reads', []).extend(reads)


def _kind(item):
    """The item type in snake case: the stream writes `command_execution`, rollouts `CommandExecution`."""
    return re.sub(r'(?<=[a-z])(?=[A-Z])', '_', str(item.get('type') or '')).lower()


def tool_call(item):
    """A tool call entry for one Codex item, or None when the item is not a tool call.

    Names follow the Codex item: `shell`, `apply_patch`, `web_search`, the collaboration
    tool (`spawn_agent`, `wait`, ...), and `mcp__<server>__<tool>` for MCP calls."""
    kind = _kind(item)
    if kind == 'mcp_tool_call':
        arguments = item.get('arguments')
        return {'name': f"mcp__{item.get('server', '')}__{item.get('tool', '')}",
                'input': arguments if isinstance(arguments, dict) else {}}
    if kind == 'web_search' or (kind == 'extension' and item.get('kind') == 'web.search'):
        return {'name': 'web_search', 'input': {'query': str(item.get('query', ''))}}
    if kind in ('collab_tool_call', 'collab_agent_tool_call'):
        return {'name': str(item.get('tool', '')),
                'input': {k: item[k] for k in ('prompt', 'receiver_thread_ids') if item.get(k) is not None}}
    # Delegated rollouts may omit the item type; the command or changes field identifies the call.
    if kind == 'command_execution' or item.get('command'):
        command = item.get('command', '')
        return {'name': 'shell', 'input': {'command': shlex.join(command) if isinstance(command, list)
                                           else str(command)}}
    if kind == 'file_change' or item.get('changes'):
        found = item.get('changes')
        paths = [str(p) for p in found] if isinstance(found, dict) else \
            [str(c.get('path', '')) for c in found or [] if isinstance(c, dict)]
        return {'name': 'apply_patch', 'input': {'paths': paths}}
    return None


def failed(item):
    """1 when Codex marks a tool call failed: a nonzero exit, or an MCP error result."""
    return int(str(item.get('status') or '').lower() == 'failed')


def parse_stream(path):
    """Commands, edits, tool calls, failed calls, delegations, usage, and errors from a `codex exec --json` stream."""
    out = new_evidence() | {'tools': [], 'tool_errors': 0}
    collab, receivers, spawns = False, set(), 0
    path = Path(path)
    if not path.exists():
        return out
    for line in path.read_text(errors='replace').splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get('type')
        if kind == 'turn.completed':
            out['terminal'] = True
            out['usage'] = event.get('usage')
        elif kind in ('turn.failed', 'error'):
            out['errors'].append(json.dumps(event)[:500])
        elif kind == 'item.completed':
            item = event.get('item') or {}
            if (call := tool_call(item)) is not None:
                out['tools'].append(call)
                out['tool_errors'] += failed(item)
            if item.get('type') == 'command_execution':
                command = str(item.get('command', ''))
                out['commands'].append(command)
                _add_reads(out, item.get('command', ''), item.get('cwd'))
            elif item.get('type') == 'file_change':
                out['file_changes'] += [str(c.get('path', '')) for c in item.get('changes') or []
                                        if isinstance(c, dict)]
            elif item.get('type') == 'agent_message':
                out['final_message'] = item.get('text')
            elif item.get('type') == 'collab_tool_call':
                # Spawns may be missing from the stream; any collaboration call means one ran.
                collab = True
                receivers.update(item.get('receiver_thread_ids') or [])
                spawns += item.get('tool') == 'spawn_agent'
    out['delegations'] = max(spawns, len(receivers), 1 if collab else 0)
    return out


def _rollouts(codex_home):
    """(delegated, lines) for each session rollout in a private CODEX_HOME."""
    for rollout in sorted(Path(codex_home).glob('sessions/**/*.jsonl')):
        lines = rollout.read_text(errors='replace').splitlines()
        if not lines:
            continue
        try:
            first = json.loads(lines[0])
        except ValueError:
            first = None
        meta = first.get('payload') if isinstance(first, dict) else None
        if isinstance(meta, dict):
            yield meta.get('parent_thread_id') is not None, lines
        else:
            yield '"parent_thread_id"' in lines[0], lines


def _completed_items(lines):
    """(timestamp, item) for each completed item in a rollout."""
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        payload = event.get('payload') if isinstance(event, dict) else None
        if not isinstance(payload, dict) or payload.get('type') != 'item_completed':
            continue
        if isinstance(payload.get('item'), dict):
            yield str(event.get('timestamp') or ''), payload['item']


def parent_calls(codex_home):
    """(timestamp, call) for the top-level session's tool calls, or None without its rollout."""
    found = None
    for delegated, lines in _rollouts(codex_home):
        if delegated:
            continue
        found = found or []
        found += [(stamp, call) for stamp, item in _completed_items(lines)
                  if (call := tool_call(item)) is not None]
    return found


def interleave(stream, parent, children):
    """The stream's calls with delegated calls placed where they completed.

    The stream stays the record of the parent's calls. The parent's rollout gives the
    same calls with timestamps: aligning the two by tool name times each stream call,
    and an unmatched call takes the time of the call before it. Without a parent
    rollout, delegated calls follow the parent's calls."""
    if parent is None:
        return stream + [call for _, call in children]
    times, last = [], ''
    rollout_names = [call['name'] for _, call in parent]
    matcher = difflib.SequenceMatcher(None, [c['name'] for c in stream], rollout_names, autojunk=False)
    matched = {block.a + k: parent[block.b + k][0] for block in matcher.get_matching_blocks()
               for k in range(block.size)}
    for index in range(len(stream)):
        last = max(last, matched.get(index, last))
        times.append(last)
    # On equal times the parent's call stays first; sorted() keeps each list's order.
    timed = [(stamp, 0, call) for stamp, call in zip(times, stream)] + \
            [(stamp, 1, call) for stamp, call in children]
    return [call for _, _, call in sorted(timed, key=lambda entry: entry[:2])]


def child_traces(codex_home):
    """Commands, file edits, timed tool calls, and failed calls from delegated sessions in a private CODEX_HOME."""
    commands, changes, sessions, found_reads = [], [], 0, {'skills': [], 'skill_reads': []}
    calls, errors = [], 0
    for delegated, lines in _rollouts(codex_home):
        if not delegated:
            continue
        sessions += 1
        for stamp, item in _completed_items(lines):
            call = tool_call(item)
            if call is not None:
                calls.append((stamp, call))
                errors += failed(item)
            command = item.get('command')
            if command:
                text = shlex.join(command) if isinstance(command, list) else str(command)
                commands.append(text)
                _add_reads(found_reads, command, item.get('cwd'))
            found = item.get('changes')
            if isinstance(found, dict):
                changes += [str(p) for p in found]
            elif isinstance(found, list):
                changes += [str(c.get('path', '')) for c in found if isinstance(c, dict)]
    return {'sessions': sessions, 'commands': commands, 'file_changes': changes, 'tools': calls,
            'tool_errors': errors, **found_reads}


ADAPTER = Codex()
