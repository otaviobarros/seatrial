# Configuration

seatrial reads `seatrial.toml`. Commands search the working directory and its
parents; `--config PATH` names a file directly. Relative paths resolve against
the file's folder. `seatrial init` writes a starting file, and `seatrial
schema` lists the accepted keys. Unknown keys are errors.

```toml
[project]
name = "my-skills"

[skills]
path = "plugins/my-plugin"       # required
layout = "plugin"                # "plugin" or "skills"
namespace = "my-plugin"          # Claude invokes /my-plugin:<skill>

[cases]
path = "evals/cases"
hosts = ["codex", "claude"]      # default hosts for a case without `hosts`
python_path = ["evals/lib"]      # added to sys.path before case.py loads
identity_files = ["evals/lib/checks.py"]  # hashed into every case identity

[run]
n = 3
jobs = 1
timeout = 180
state_dir = "~/.cache/my-evals"  # optional run directory root
pass_env = ["MY_PROXY_TOKEN"]   # extra variables for agent CLIs; globs allowed

[limits]
max_n = 10
max_jobs = 4
max_runs = 100
max_minutes = 90
max_timeout = 600

[hosts]
modules = ["gemini_host"]  # adapter modules on python_path, such as evals/lib/gemini_host.py
models = { claude = "claude-haiku-5-5", codex = "gpt-6-luna" }

[arms.current]
revision = "main"

[arms.candidate]
revision = "WORKTREE"

[arms.small]
revision = "main"
model = { claude = "claude-haiku-5-5" }
```

## Sections

| Key | Default | Meaning |
|---|---|---|
| `project.name` | folder name | Recorded in each run summary |
| `skills.path` | required | The folder under evaluation. `compare` mounts it from Git revisions |
| `skills.layout` | `plugin` | `plugin`: a root with `skills/<name>/SKILL.md` and `.claude-plugin/plugin.json`. `skills`: a folder of `<name>/SKILL.md`, mounted with a generated `plugin.json` |
| `skills.namespace` | `plugin.json` name, else the folder name | The Claude plugin namespace |
| `cases.path` | `evals/cases` | Case folders, `<skill>/<case-id>/` |
| `cases.hosts` | `["codex", "claude"]` | Hosts for cases that do not set `hosts` |
| `cases.python_path` | `[]` | Folders for shared grading modules |
| `cases.identity_files` | `[]` | Files whose change invalidates comparisons with old runs |
| `run.n`, `run.jobs`, `run.timeout` | 3, 1, 180 | Defaults for `--n`, `--jobs`, and trial seconds |
| `run.effort` | none | Effort for every case, like `--effort`; unset keeps each case's effort |
| `run.pass_env` | `[]` | Extra environment variables for agent CLIs, by name or glob such as `MY_*`; see [isolation](hosts.md#isolation) |
| `run.state_dir` | `$SEATRIAL_STATE`, else `$XDG_CACHE_HOME/workspaces` or `~/.cache/workspaces` | Run directories |
| `limits.*` | see the example | Caps that options cannot exceed; positive integers |
| `hosts.modules` | `[]` | Modules that define an `ADAPTER`; see [hosts](hosts.md) |
| `hosts.models` | adapter default | Model per host; `--model HOST=MODEL` overrides it |
| `arms.<name>.revision` | required for each arm | The skills revision the arm mounts: a Git revision, `WORKTREE`, or `NONE`; see [arms](#arms) |
| `arms.<name>.skills` | `true` | `false` mounts no skills; the revision still supplies `files`; see [instruction files](#instruction-files) |
| `arms.<name>.files` | none | Instruction files and folders copied from the revision into each trial project; see [instruction files](#instruction-files) |
| `arms.<name>.mcp` | `false` | An MCP configuration file the arm's trials load, or `false`; see [MCP servers per arm](#mcp-servers-per-arm) |
| `arms.<name>.model` | the run's model | Model per host for this arm; overrides `--model` and `hosts.models`; see [arms](#arms) |

Each key has one type: a string, a positive integer, a list of strings, or, for
`hosts.models` and `arms.<name>.model`, a table of strings. `arms.<name>.revision`
is a non-empty string, `skills` a boolean, `files` a list of paths, and `mcp` a
non-empty string or `false`. A value of another type is a configuration error.

Keep `state_dir` outside the project. Run directories hold agent traces and
fictional projects, not source.

## Arms

An arm is the setup one side of a run measures. `[arms.<name>]` names one, and
`compare --base NAME --head NAME` or `run --rev NAME` runs it:

```toml
[arms.current]
revision = "main"

[arms.candidate]
revision = "WORKTREE"
```

```sh
seatrial compare --base current --head candidate --dry-run
```

| Field | Default | Meaning |
|---|---|---|
| `revision` | required | The skills folder at a Git revision, `WORKTREE`, or `NONE` |
| `skills` | `true` | `false` mounts no skills, as `NONE` does, while the revision still supplies `files` |
| `files` | none | Instruction files and folders taken at the revision and copied into each trial project |
| `mcp` | `false` | Path, relative to `seatrial.toml`, of an MCP configuration file; `false` loads no arm servers |
| `model` | the run's model | `{host = "model"}`: the model this arm runs on those hosts |

A field the arm leaves unset inherits the run's defaults, so two arms differ
only where you say.

### Compare two models

Two arms on one revision with different models compare the models. Each case
and host gets a verdict with the same statistics as a revision comparison:

```toml
[arms.current]
revision = "main"
model = { claude = "claude-sonnet-5-5" }

[arms.candidate]
revision = "main"
model = { claude = "claude-haiku-5-5" }
```

```sh
seatrial compare --base current --head candidate
# The same comparison without configuration:
seatrial compare --base main --head main --base-model claude=claude-sonnet-5-5 --head-model claude=claude-haiku-5-5
```

The model of a trial is, from first to last: `--base-model` or `--head-model`,
the arm's `model`, `--model`, `hosts.models`, then the adapter default. A host
the arm's table leaves out runs the run's model. `summary.arm_models` records
the model each arm ran on each host when any arm set its own. A compare whose
arms differ in model is never labeled `a/a`, and its report says when the model
is the only difference.

Each trial record keeps the model it asked for (`model`) and, when the host
reports one, the session model it ran (`reported_model`). A trial whose reported
model does not match the requested one gets status `wrong_model` and is left out
of pass rates and verdicts, as a contaminated trial is. A dated name matches
(`claude-haiku-5-5-20261101` and `claude-haiku-5-5@20261101` match `claude-haiku-5-5`),
and an alias such as `haiku` matches a full name that contains it; another version
does not (`claude-haiku-5` does not match `claude-haiku-5-5`). Hosts that do not
report a model are not checked.

### Measure several models in one run

`run` takes a comma-separated list per host and reports pass rates per model,
without a verdict:

```sh
seatrial run --model claude=claude-sonnet-5-5,claude-haiku-5-5 --dry-run
```

Each model becomes an arm keyed by its name, which runs only on its own host,
and trials alternate across the models as they do across arms. `--max-runs` and
`--max-cost-usd` count the whole plan, and `--dry-run` prints the trial count
per model. `--max-cost-usd` counts only host-reported cost: a host that reports
none never reaches the cap, even a cap of 0, and a cap of 0 starts no trial on a
host that reports cost. `summary.arm_hosts` lists the hosts of each arm. A run on a named arm
cannot list models for a host whose model the arm sets.

`--base`, `--head`, and `--rev` also take a bare revision, which builds an
unnamed arm, as before. A configured name wins over a Git ref with the same
name. A value that is neither fails before the first trial, and the message
lists the known arms. An arm name uses letters, digits, `.`, `_`, and `-`, and
cannot be `base`, `head`, `run`, `WORKTREE`, `NONE`, or `HEAD`.

`seatrial init` writes two arms: `current`, which mounts the setup it found
(skills, the instruction files a registered host reads and the docs they point
to, and `.mcp.json`), and `no-setup`, with `revision = "NONE"`. Run
`seatrial compare --base no-setup --head current --sequential --looks 5,10 --correction holm`
to grade the setup against none at all. `seatrial check` mounts the `files` of every arm on
both sides of its compare, so a change to a doc that `current` lists is a
change to the setup.

In a project whose skills folder holds no `<name>/SKILL.md`, such as one
`seatrial init` set up for `AGENTS.md`, a bare revision builds an arm with
`skills = false`: plain `seatrial run` sends the request alone and mounts no
plugin.

Records, `run.json`, `summary.json`, and the trend history key each arm on its
name. An unnamed arm keeps its role as its key (`base`, `head`, or `run`), so a
compare with bare revisions writes the same `summary.json` keys as before, plus
`setups`. The same
arm on both sides, as in an A/A run, also keeps the role keys. `summary.setups`
holds each arm's resolved setup, and `--dry-run` prints it. The trend marks a
change when a named arm's setup changes; a bare revision shows in the
`Revision` column instead.

### Instruction files

Many projects keep instruction files for coding agents, such as `AGENTS.md`,
`CLAUDE.md`, or a folder of rules, and an edit to them changes agent behavior as
much as a skill edit does. `files` measures such an edit:

```toml
[arms.current]
revision = "main"
skills = false
files = ["AGENTS.md", ".agents/rules"]

[arms.candidate]
revision = "WORKTREE"
skills = false
files = ["AGENTS.md", ".agents/rules"]
```

```sh
seatrial compare --base current --head candidate
```

1. Paths are relative to `seatrial.toml`, inside the repository. A folder stands
   for every file under it. A path that is missing at the arm's revision fails
   before the first trial and names the arm.
2. For a Git revision, the files come from that commit; for `WORKTREE`, from the
   checkout, uncommitted edits included. A link is followed, so the trial gets the
   content it names; a link that leaves the repository is an error.
3. After the case's `build()` creates the project, each file is copied into it at
   the same relative path. A Git project lists the files in `.git/info/exclude`, so
   `git status` and `preserved()` look as the case built them.
4. A path that the case fixture also writes is a configuration error: `compare`
   and `run` stop before the first trial, and `doctor` reports it. A `build()` that
   writes the path in code makes the trial a `harness_error`.
5. `files` cannot name the cases folder, the run state, or `seatrial.toml`: trials
   must not see the graders.

A project with no skills still sets `skills.path`; use `"."`. When every arm sets
`skills = false` or `revision = "NONE"`, `doctor` passes without skills, and each
case's `skill` field only groups the cases. The
[instruction file example](../examples/instructions) is such a project.

`skills = false` keeps the skills out, so the run measures the instruction files
alone; its trials send the request without a skill invocation, as `NONE` trials
do. `revision = "NONE"` cannot take `files`, because it names no revision to take
them from.

An arm that sets `files`, even `files = []`, asks the host to load the project's
instruction files. Claude Code loads none otherwise, so to compare instructions
against none, give the other arm `files = []` and both arms load the same sources.
See [hosts](hosts.md#isolation).

The mounted files are hashed into the arm's identity: `revisions.<arm>.instructions`
in `summary.json`, and `files_sha256` in the trend history, which marks a change
when the files change. Two arms with the same skills and different files are never
labeled A/A.

`doctor` warns when no configured host reads any file an arm mounts, since that
host would ignore the change. Each adapter declares the files it reads; Claude
Code reads `CLAUDE.md` and `.claude/rules/*.md`, and Codex reads `AGENTS.md`
and `AGENTS.override.md`.

## MCP servers per arm

`mcp` attaches MCP servers to an arm, so a compare can measure a server against
none, or two versions of a server's tool names, descriptions, and schemas:

```toml
[arms.with-server]
revision = "WORKTREE"
mcp = "evals/mcp.json"

[arms.without-server]
revision = "WORKTREE"
mcp = false
```

The file uses the common `mcpServers` shape. Each server is a stdio server with
a `command`, optional `args`, and optional `env`:

```json
{"mcpServers": {"docs": {"command": "node", "args": ["servers/docs/index.js"],
                         "env": {"DOCS_TOKEN": "${DOCS_TOKEN}"}}}}
```

1. seatrial reads the file at the arm's revision. `WORKTREE` and `NONE` arms read
   it from the checkout, so a `NONE` arm can measure servers without skills.
2. Before the first trial, seatrial copies the repository at that revision, without
   cases, graders, `seatrial.toml`, or run state. Each server runs from the copy, so
   relative paths in `command` and `args` resolve from the repository root as the
   arm's revision holds it. A command in the repository needs a slash, such as
   `./run-server.sh`; a bare name is looked up on `PATH`. The copy holds the files
   Git tracks, plus untracked files Git does not ignore for `WORKTREE` and `NONE`.
   Ignored files, such as `node_modules` or build output, are not copied, so a
   server that needs them must run them from a path outside the repository.
3. Each host loads the arm's servers next to the case's [stub MCP servers](cases.md#stub-mcp-servers),
   with their tools allowed. A server name a case stub also uses is a usage error.
4. The agent sees each tool as `mcp__<server>__<tool>`, and evidence `tools` marks
   those calls with `"server"`, so `grade()` can assert on them.

`${NAME}` in `command`, `args`, or `env` reads `NAME` from the trial environment,
which holds only the variables seatrial passes. List each such variable in
`[run] pass_env`. A variable that is missing from `pass_env` is a usage error, and
one that is not set fails the run before its first trial. `doctor` reports both
problems, and name clashes with case stubs. Three variables need no listing:

| Variable | Value |
|---|---|
| `SEATRIAL_PYTHON` | The Python interpreter running seatrial |
| `SEATRIAL_STUB_MCP` | The bundled [stub server](cases.md#stub-mcp-servers) |
| `SEATRIAL_MCP_LOG` | The trial's call log for this server; the runner copies it into evidence `mcp_calls` |

With them, the bundled stub can serve an arm. This file gives the `with-server`
arm a `tracker` server that answers from `evals/mcp/tracker.json`, a
[response file](cases.md#stub-mcp-servers):

```json
{"mcpServers": {"tracker": {"command": "${SEATRIAL_PYTHON}",
  "args": ["-I", "${SEATRIAL_STUB_MCP}", "tracker", "evals/mcp/tracker.json", "${SEATRIAL_MCP_LOG}"]}}}
```

`summary.revisions.<arm>.mcp` hashes the parsed file and every repository path
its `command` and `args` name. Two arms that differ in it are never labeled
A/A, and the trend marks a change to it as `mcp`.

## Revisions

`WORKTREE` works in any folder. A Git revision needs the skills folder inside a
Git checkout; `doctor` reports whether `compare` can mount revisions.
