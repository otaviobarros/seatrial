"""Claude Code adapter: `claude -p --output-format stream-json` with an inline plugin.

Isolation: no setting sources, no MCP servers except the case's stubs and the arm's
servers, no session persistence, a sandbox that denies network and reads of the evaluated
project, and a fixed tool list that adds only those servers' tools. Scheduling tools
(ScheduleWakeup, CronCreate, Monitor) are not offered, so a trial cannot schedule
extra turns after its report. Background tasks are disabled: an auto-backgrounded
shell command kept the CLI alive after its final result until the trial timed out. The plugin loads from a mounted copy with --plugin-dir;
the NONE revision passes no --plugin-dir.
Because no setting sources load, skills in the user's config (~/.claude/skills) cannot
load, whether the trial signs in with ANTHROPIC_API_KEY or a subscription login. Skills
bundled with the Claude CLI stay visible, and so may managed (enterprise) skills, because
managed settings apply whatever the setting sources are; `foreign_skills` reports any skill
from outside the plugin that a trial used. With ANTHROPIC_API_KEY set, each trial also gets
its own CLAUDE_CONFIG_DIR; a subscription login lives in the user's config, so those
trials keep it.
Delegated sessions stream into the same trace, marked with parent_tool_use_id, so
`tools` holds parent and delegated calls in the order the trace shows them.
"""
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys

from seatrial.ports import HostAdapter, doctor_check, mcp_servers, new_evidence, user_files
from seatrial import config, ui

TOOLS = 'Read,Write,Edit,Glob,Grep,Skill,Agent,Bash'
EDIT_TOOLS = {'Write', 'Edit', 'MultiEdit', 'NotebookEdit'}
DELEGATE_TOOLS = {'Agent', 'Task'}
# Session variables of a calling Claude Code process must not leak into the trial.
SESSION_VARIABLES = ('CLAUDECODE', 'CLAUDE_CODE_ENTRYPOINT', 'CLAUDE_CODE_SSE_PORT')

# Managed (enterprise) settings folders; `.claude/skills` inside one holds managed skills.
MANAGED_SETTINGS = {'darwin': '/Library/Application Support/ClaudeCode', 'linux': '/etc/claude-code',
                    'win32': r'C:\Program Files\ClaudeCode'}


def managed_skills_folder(platform=sys.platform):
    """The managed skills folder for this platform, or None on a platform without one."""
    root = MANAGED_SETTINGS.get('linux' if platform.startswith('linux') else platform)
    return Path(root) / '.claude' / 'skills' if root else None


class Claude(HostAdapter):
    name = 'claude'
    default_model = 'claude-haiku-5-5'
    supports_no_plugin = True
    supports_mcp = True
    pass_env = ('ANTHROPIC_*', 'CLAUDE_CODE_*', 'CLAUDE_CONFIG_DIR', 'AWS_*', 'CLOUD_ML_REGION',
                'GOOGLE_APPLICATION_CREDENTIALS', 'VERTEX_REGION_*')

    # Aliases whose model depends on the account or the plan mode, so no reported name contradicts them.
    UNPINNED_ALIASES = ('default', 'opusplan')

    def model_matches(self, requested, reported):
        if requested.lower().split('[')[0] in self.UNPINNED_ALIASES:
            return True
        return super().model_matches(requested, reported)

    def version(self):
        try:
            return subprocess.run(['claude', '--version'], capture_output=True, text=True,
                                  check=True, timeout=30).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return None

    def invocation(self, skill):
        return f'/{config.current().namespace}:{skill}'

    def prepare(self, trial):
        servers = {name: {'type': 'stdio', 'command': command, 'args': args}
                   for name, (command, args, _) in mcp_servers(trial).items()}  # Servers inherit the CLI's environment.
        (trial.directory / 'mcp.json').write_text(json.dumps({'mcpServers': servers}) + '\n')
        return trial.plugin

    def command(self, trial):
        allowed = ','.join([TOOLS, *(f'mcp__{name}' for name in mcp_servers(trial))])
        settings = {'sandbox': {'enabled': True, 'allowUnsandboxedCommands': False,
                                'network': {'allowedDomains': []},
                                'filesystem': {'denyRead': [str(config.current().root)]}}}
        command = ['claude', '-p', *(['--plugin-dir', str(trial.plugin)] if trial.plugin else []),
                   '--setting-sources', '', '--strict-mcp-config',
                   '--mcp-config', str(trial.directory / 'mcp.json'),
                   '--settings', json.dumps(settings), '--permission-mode', 'acceptEdits',
                   '--permission-prompts', 'none', '--tools', TOOLS, '--allowedTools', allowed,
                   '--output-format', 'stream-json', '--verbose', '--no-session-persistence',
                   '--model', trial.model, '--effort', trial.effort]
        if trial.budget_usd:
            command += ['--max-budget-usd', f'{trial.budget_usd:.2f}']
        return command + [trial.prompt]

    def environment(self, trial, base):
        env = super().environment(trial, base)
        env['NODE_COMPILE_CACHE'] = env['TMPDIR']
        env['CLAUDE_CODE_DISABLE_BACKGROUND_TASKS'] = '1'
        for key in SESSION_VARIABLES:
            env.pop(key, None)
        if env.get('ANTHROPIC_API_KEY'):
            private = trial.directory / 'claude-config'
            private.mkdir(exist_ok=True)
            env['CLAUDE_CONFIG_DIR'] = str(private)
        return env

    def doctor_checks(self):
        rows = []
        folder = Path(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude') / 'skills'
        skills = user_files(folder, '*/SKILL.md')
        if skills:
            rows.append(doctor_check('claude isolation', 'ok',
                                     f'{ui.count(len(skills), "user skill")} in {folder} cannot load: '
                                     'trials run with no setting sources. Skills bundled with the Claude CLI '
                                     'stay visible; foreign_skills in the records shows whether any ran'))
        managed = managed_skills_folder()
        skills = user_files(managed, '*/SKILL.md') if managed else []
        if skills:
            rows.append(doctor_check('claude managed skills', 'warn',
                                     f'{ui.count(len(skills), "managed skill")} in {managed} may load in Claude '
                                     'trials: managed settings apply whatever the setting sources are. '
                                     'foreign_skills in the records shows whether any ran'))
        return rows

    def release(self, trial, lock):
        shutil.rmtree(trial.directory / 'claude-config', ignore_errors=True)
        return {}

    def foreign_skills(self, trial, evidence):
        prefix = config.current().namespace + ':'
        plugin = Path(trial.plugin).resolve()
        foreign = []
        for skill in evidence['skills']:
            if skill.endswith('SKILL.md'):
                path = Path(skill).resolve()
                if path != plugin and plugin not in path.parents:
                    foreign.append(skill)
            elif skill and not skill.startswith(prefix):
                foreign.append(skill)
        return foreign

    def collect(self, trial):
        return parse_stream(trial.trace, trial.project, trial.prompt)


def _relative(path, project):
    try:
        return str(Path(path).resolve().relative_to(Path(project).resolve()))
    except (ValueError, OSError):
        return str(path)


def _failed_results(event):
    """Tool results in one user event that the host marked `is_error`."""
    content = (event.get('message') or {}).get('content')
    if not isinstance(content, list):
        return 0
    return sum(1 for block in content if isinstance(block, dict)
               and block.get('type') == 'tool_result' and block.get('is_error') is True)


def parse_stream(path, project='.', prompt=''):
    """Commands, edits, tool calls, failed tool results, delegations, usage, and errors from a stream-json trace.

    The final message is the last `result` event: a run that waits for a background
    subagent emits one result per turn, and only the last one ends the process.
    A prompt that starts with `/<skill>` expands that skill without a Skill call, so the
    skill counts as loaded when the init event lists it as a slash command."""
    out = new_evidence() | {'tools': [], 'tool_errors': 0}
    path = Path(path)
    if not path.exists():
        return out
    delegated, traced, results, slash = set(), set(), [], set()
    tokens = {}
    for line in path.read_text(errors='replace').splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get('type')
        parent = event.get('parent_tool_use_id')
        if kind == 'system' and event.get('subtype') == 'init':
            slash = set(event.get('slash_commands') or [])
            if isinstance(event.get('model'), str) and event['model']:
                out['model'] = event['model']
        elif kind == 'assistant':
            if parent:
                traced.add(parent)
            for block in (event.get('message') or {}).get('content') or []:
                if not isinstance(block, dict) or block.get('type') != 'tool_use':
                    continue
                name, data = block.get('name'), block.get('input') or {}
                out['tools'].append({'name': str(name or ''), 'input': data if isinstance(data, dict) else {}})
                if name == 'Bash':
                    out['commands'].append(str(data.get('command', '')))
                elif name in EDIT_TOOLS:
                    target = data.get('file_path') or data.get('notebook_path')
                    if target:
                        out['file_changes'].append(_relative(target, project))
                elif name in DELEGATE_TOOLS:
                    delegated.add(block.get('id'))
                elif name == 'Skill':
                    out['skills'].append(str(data.get('skill') or data.get('command') or ''))
                elif name == 'Read' and str(data.get('file_path', '')).endswith('SKILL.md'):
                    out['skills'].append(str(data['file_path']))
        elif kind == 'user':
            out['tool_errors'] += _failed_results(event)
        elif kind == 'result':
            results.append(event)
            for model, usage in (event.get('model_usage_since_last_result') or {}).items():
                entry = tokens.setdefault(model, {})
                for key, value in usage.items():
                    if isinstance(value, (int, float)) and key != 'contextWindow' and key != 'maxOutputTokens':
                        entry[key] = entry.get(key, 0) + value
    if results:
        last = results[-1]
        out['final_message'] = last.get('result')
        out['terminal'] = last.get('subtype') == 'success' and not last.get('is_error', False)
        out['cost_usd'] = last.get('total_cost_usd')
        out['usage'] = {'models': tokens, 'turns': len(results), 'num_turns': last.get('num_turns')}
        for event in results:
            if event.get('is_error') or event.get('subtype') != 'success':
                out['errors'].append(json.dumps({k: event.get(k) for k in
                                                 ('subtype', 'is_error', 'api_error_status', 'result')})[:500])
    invoked = re.match(r'/(\S+)', prompt or '')
    if invoked and invoked.group(1) in slash:
        out['skills'].insert(0, invoked.group(1))
    out['delegations'] = len(delegated)
    out['delegation_traces'] = len(delegated & traced)
    return out


ADAPTER = Claude()
