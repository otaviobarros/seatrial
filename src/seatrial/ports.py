"""The host port: what the runner needs from an agent CLI, and what it gets back.

An adapter wraps one agent CLI (Codex, Claude Code, ...), not one model. The runner
calls the methods in this order for every trial:

  version()                     once per run; None means the CLI is unavailable
  invocation(skill)             the prompt prefix that invokes a plugin skill; not called for NONE
  prepare(trial)                isolate the host and install the plugin, if trial.plugin is set
  command(trial), environment(trial, base)
  ... the runner launches the command and waits ...
  collect(trial)                parse the traces into an Evidence dict
  foreign_skills(trial, evidence)  skills that did not come from the plugin
  project_skills(trial, evidence)  SKILL.md reads of the trial project's own files
  missing_skills(trial, evidence)  SKILL.md reads of files that did not exist
  unknown_skills(trial, evidence)  skills whose source the trace cannot establish
  release(trial, lock)          remove private state; never keep a copied login

`doctor` also calls `doctor_checks()` for each configured host, to report what on this
machine could or could not reach a trial.

To add a host, define an `ADAPTER` object that subclasses `HostAdapter` in a module
named under `[hosts] modules` in seatrial.toml, or in a distribution's
`seatrial.hosts` entry point. Built-in adapters live in `seatrial/hosts/<name>.py`
with recorded traces under `seatrial/hosts/samples/<name>/`; the contract tests
(`tests/test_host_contract.py`) replay them. See docs/hosts.md.
"""
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
import hashlib
import json
import os
from pathlib import Path
import re

from seatrial import config


def doctor_check(check, level, detail):
    """One `seatrial doctor` row; level is 'ok', 'warn', or 'fail'. check and detail become
    strings, such as a Path detail, so `doctor --json` can always write the row."""
    if level not in ('ok', 'warn', 'fail'):
        raise ValueError(f'doctor check level must be ok, warn, or fail, not {level!r}')
    return {'check': str(check), 'level': level, 'detail': str(detail)}


def reads_instructions(adapter, path):
    """True when one of the adapter's instruction_files patterns matches a project-relative path."""
    path = Path(path).as_posix()
    return any(fnmatchcase(path if '/' in p else Path(path).name, p) for p in adapter.instruction_files)


def user_files(folder, pattern):
    """Files under a user-level folder that match `pattern`, sorted; none when the folder is missing."""
    return sorted(Path(folder).glob(pattern))


# Keys every adapter's collect() returns. Case graders may read all of them.
EVIDENCE_KEYS = {
    'commands': list,         # shell commands, parent and delegated sessions, as strings
    'file_changes': list,     # paths the agent's edit tools touched, as reported by the host
    'skills': list,           # skill files read or skill tools invoked, as reported by the host
    'final_message': (str, type(None)),  # the last top-level report to the user
    'delegations': int,       # subagent or reviewer launches
    'delegation_traces': int,  # delegated sessions whose actions are included above
    'usage': (dict, type(None)),  # token counts as the host reports them
    'cost_usd': (float, int, type(None)),  # host-reported cost, when the host reports one
    'errors': list,           # host error events, truncated
    'terminal': bool,         # the host reported a completed final turn
}

# Keys an adapter returns only when its trace shows them. Graders treat a missing key
# as "not recorded", which differs from an empty list.
OPTIONAL_EVIDENCE_KEYS = {
    'tools': list,            # tool calls in call order, each {"name": str, "input": dict}; calls to a
                              # stub or arm MCP server also carry "server": str
    'mcp_calls': list,        # calls the case's stub MCP servers, and arm servers that log, recorded,
                              # in log order per server
    'tool_errors': int,       # tool results the host marked as errors
    'model': str,             # the model the host reports the session ran, such as claude-haiku-5-5
    'cli_calls': list,        # calls to the case's `cli` commands, in order, each {"name": str,
                              # "args": [str], "cwd": str, "exit": int}; the runner adds it (shims.py)
}


def new_evidence():
    return {'commands': [], 'file_changes': [], 'skills': [], 'final_message': None,
            'delegations': 0, 'delegation_traces': 0, 'usage': None, 'cost_usd': None,
            'errors': [], 'terminal': False}


def validate_evidence(evidence):
    """Return a list of contract problems; an empty list means the evidence is valid."""
    problems = [f'missing {key}' for key in EVIDENCE_KEYS if key not in evidence]
    for key, kind in (EVIDENCE_KEYS | OPTIONAL_EVIDENCE_KEYS).items():
        if key in evidence and not isinstance(evidence[key], kind):
            problems.append(f'{key} has type {type(evidence[key]).__name__}')
    for key in ('commands', 'file_changes', 'skills', 'errors'):
        if isinstance(evidence.get(key), list) and not all(isinstance(v, str) for v in evidence[key]):
            problems.append(f'{key} must hold strings')
    if isinstance(evidence.get('cli_calls'), list) and not all(
            isinstance(c, dict) and isinstance(c.get('name'), str) and isinstance(c.get('exit'), int)
            and isinstance(c.get('args'), list) for c in evidence['cli_calls']):
        problems.append('cli_calls must hold {"name": str, "args": [str], "cwd": str, "exit": int} entries')
    if isinstance(evidence.get('tools'), list) and not all(
            isinstance(t, dict) and isinstance(t.get('name'), str) and isinstance(t.get('input'), dict)
            for t in evidence['tools']):
        problems.append('tools must hold {"name": str, "input": dict} entries')
    if isinstance(evidence.get('tools'), list) and not all(
            isinstance(t.get('server', ''), str) for t in evidence['tools'] if isinstance(t, dict)):
        problems.append('tools server must be a string')
    if 'tool_errors' in evidence and (isinstance(evidence['tool_errors'], bool) or (
            isinstance(evidence['tool_errors'], int) and evidence['tool_errors'] < 0)):
        problems.append('tool_errors must be a count of 0 or more')
    return problems


@dataclass
class Trial:
    """Paths and settings for one trial. The runner creates it; adapters read it."""
    directory: Path          # private to this trial; holds traces and host state
    project: Path            # the agent's working directory
    plugin: Path | None      # the mounted plugin revision (read-only source); None for NONE
    prompt: str
    model: str
    effort: str
    timeout: int
    budget_usd: float | None = None   # per-trial spend cap for hosts that support one
    mcp: list = field(default_factory=list)  # stub MCP servers: {"name": str, "responses": Path}
    # Instruction files the arm mounted into the project, relative to it; None when the arm sets no
    # `files`. A list, even an empty one, asks the host to load project instruction files.
    instructions: list | None = None
    servers: list = field(default_factory=list)  # the arm's MCP servers: {"name", "spec", "forward"}
    state: dict = field(default_factory=dict)  # adapter-private values

    @property
    def trace(self):
        return self.directory / 'session.jsonl'

    @property
    def stderr(self):
        return self.directory / 'stderr.txt'


# Error text that means "stop the whole run", shared by hosts unless they override it.
USAGE_LIMIT = re.compile(r'usage limit|rate limit|quota|too many requests|\b429\b|purchase more credits|'
                         r'credit balance is too low', re.I)
AUTH_ERROR = re.compile(r'\b401\b|unauthori[sz]ed|not logged in|login required|please run /login|'
                        r'invalid api key|token (has )?expired', re.I)


# Variables every agent CLI receives. Anything else in the caller's environment, such as
# PWD, tokens, and tool settings, stays out of the trial unless an adapter or
# `[run] pass_env` names it.
PASS_ENV = ('PATH', 'HOME', 'USER', 'LOGNAME', 'SHELL', 'TERM', 'TZ', 'LANG', 'LANGUAGE', 'LC_*',
            'HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy',
            'no_proxy', 'all_proxy', 'SSL_CERT_FILE', 'SSL_CERT_DIR', 'NODE_EXTRA_CA_CERTS',
            # Version managers, so CLIs installed through shims still start.
            'MISE_*', 'ASDF_*', 'NVM_DIR', 'VOLTA_HOME', 'PNPM_HOME', 'BUN_INSTALL')


def mcp_servers(trial):
    """{name: (command, args, forward)} for every MCP server of a trial: the case's stubs, then the arm's.

    forward names the variables a server reads from the trial environment; a host that gives
    servers a filtered environment must pass them through."""
    from seatrial import arm_mcp, stub_mcp
    found = {name: (command, args, ()) for name, (command, args) in stub_mcp.launch(trial).items()}
    found.update(arm_mcp.launch(trial))
    return found


def filter_environment(base, patterns):
    """Keep only the variables whose names match one of the glob patterns."""
    return {key: value for key, value in base.items() if any(fnmatchcase(key, p) for p in patterns)}


# The fixed Git identity for trial repositories and the commands that run in them.
GIT_IDENTITY = ('Dana Reyes', 'dana@example.invalid')


def git_environment(base):
    """Return base without inherited Git settings, with only repository config and a fixed identity.

    User and system config never load, so signing programs, hooks, aliases, and
    credential helpers of the calling user cannot change a trial's Git results."""
    env = {key: value for key, value in base.items() if not key.startswith('GIT_')}
    name, email = GIT_IDENTITY
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1',
               GIT_AUTHOR_NAME=name, GIT_AUTHOR_EMAIL=email,
               GIT_COMMITTER_NAME=name, GIT_COMMITTER_EMAIL=email)
    return env


class HostAdapter:
    """Base class for host adapters. Subclasses must set `name` and `default_model`."""
    name = None
    default_model = None
    efforts = ('low', 'medium', 'high')
    pass_env = ()  # extra variable patterns the CLI needs, such as its API key
    usage_limit = USAGE_LIMIT
    auth_error = AUTH_ERROR
    supports_no_plugin = False  # True when prepare() and command() handle trial.plugin None.
    supports_mcp = False  # True when prepare() and command() load every server in mcp_servers(trial).
    # True when collect() reports cost_usd. --max-cost-usd 0 then starts none of the host's trials;
    # a host that reports no cost runs under any cap, since nothing it does is counted.
    reports_cost = False
    # Project instruction files the CLI reads, as glob patterns relative to the project. A pattern
    # without "/" matches the file name in any folder. `doctor` warns when an arm's `files` match none.
    instruction_files = ()
    # What `seatrial ci` needs to run this host in a CI job: shell lines that install the CLI,
    # the secret that signs it in (exposed to the check step under the same name), and shell
    # lines run once before seatrial with that secret set. None: the host has no CI recipe.
    ci_install = None
    ci_secret = None
    ci_sign_in = ()

    def project_model(self, root):
        """The model a project's own settings choose for this CLI, such as a `model` key in a settings
        file committed under root, or None. `init` reports it; trials run the configured model."""
        return None

    def version(self):
        raise NotImplementedError

    def invocation(self, skill):
        raise NotImplementedError

    def prepare(self, trial):
        """Create private host state and install the plugin. Return the installed plugin path.

        With trial.plugin None (the NONE revision), install nothing and return None."""
        raise NotImplementedError

    def command(self, trial):
        raise NotImplementedError

    def environment(self, trial, base):
        active = config.active()
        extra = tuple(active.pass_env) if active else ()
        env = git_environment(filter_environment(base, PASS_ENV + tuple(self.pass_env) + extra))
        scratch = str(trial.project / '.scratch')
        for key in ('TMPDIR', 'TMP', 'TEMP', 'XDG_CACHE_HOME'):
            env[key] = scratch
        return env

    def collect(self, trial):
        raise NotImplementedError

    def foreign_skills(self, trial, evidence):
        """Skills in the evidence that did not come from the mounted plugin. Not called for NONE trials."""
        return []

    def project_skills(self, trial, evidence):
        """SKILL.md reads of the trial project's own files: the same in every arm, so never a
        skill that loaded from outside the arm, even in a NONE trial."""
        return []

    def missing_skills(self, trial, evidence):
        """SKILL.md reads of files that did not exist, such as a guessed path in the private HOME:
        nothing loaded, so they are neither foreign nor a reason to mark a NONE trial contaminated."""
        return []

    def unknown_skills(self, trial, evidence):
        """Skills in the evidence whose source the trace cannot establish."""
        return []

    def release(self, trial, lock):
        """Remove private state. Return audit fields for the trial record."""
        return {}

    def model_matches(self, requested, reported):
        """Whether the model the host reported is the one the trial asked for.

        Equal names match, and so do a requested alias and a reported full name that
        dates it: `claude-haiku-5-5` matches `claude-haiku-5-5-20261101` and `claude-haiku-5-5[1m]`,
        but not `claude-haiku-5-5-1`; and a dash-free alias such as `haiku` matches `claude-haiku-5-5`. Override it when a host reports names another way."""
        # A context suffix such as [1m] names the window, not the model, on either side. Vertex dates
        # a model with @ (claude-haiku-5-5@20261101) and Bedrock prefixes a provider (us.anthropic.).
        def plain(name):
            return re.sub(r'^(?:[a-z]{2,4}\.)?anthropic\.', '', name.lower().split('[')[0]).replace('@', '-')
        requested, reported = plain(requested), plain(reported)
        # Only a date (and a Bedrock version) may extend the name: claude-haiku-5 must not match
        # claude-haiku-5-5, or a host that falls back to a newer model would pass as the one asked for.
        if reported == requested or (reported.startswith(requested) and
                                     re.fullmatch(r'-\d{8}(?:-v\d+(?::\d+)?)?', reported[len(requested):])):
            return True
        return '-' not in requested and requested in reported.split('-')

    def doctor_checks(self):
        """Isolation notes for `seatrial doctor`: a list of `doctor_check(...)` dicts, such as
        user-level files on this machine and whether they can load into trials."""
        return []

    def pin(self, model, effort):
        """Hash the launch flags without per-trial paths or prompts."""
        probe = Trial(Path('/trial'), Path('/project'), Path('/plugin'), '', model, effort, 1)
        flags = [a for a in self.command(probe)[:-1]]
        return hashlib.sha256(json.dumps(flags).encode()).hexdigest()

    def classify(self, process, evidence, stderr):
        """Map a finished process and its evidence to a trial status."""
        text = ' '.join(evidence['errors']) + ' ' + stderr
        if self.usage_limit.search(text) and not evidence['terminal']:
            return 'usage_limit'
        if self.auth_error.search(text) and not evidence['terminal']:
            return 'auth_error'
        if 'timeout' in process:
            return 'host_stall' if process.get('stalled_s') else 'timeout'
        if process.get('exit') == 0 and evidence['terminal'] and not evidence['errors']:
            if evidence['delegation_traces'] < evidence['delegations']:  # Every delegate must be traced.
                return 'trace_incomplete'
            return 'completed'
        return 'incomplete'
