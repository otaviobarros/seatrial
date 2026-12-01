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

Each key has one type: a string, a positive integer, a list of strings, or, for
`hosts.models`, a table of strings. `arms.<name>.revision` is a non-empty string,
`skills` a boolean, and `files` a list of paths. A value of another type is a configuration error.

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

A field the arm leaves unset inherits the run's defaults, so two arms differ
only where you say. Later fields (MCP servers, the model) extend the same table.

`--base`, `--head`, and `--rev` also take a bare revision, which builds an
unnamed arm, as before. A configured name wins over a Git ref with the same
name. A value that is neither fails before the first trial, and the message
lists the known arms. An arm name uses letters, digits, `.`, `_`, and `-`, and
cannot be `base`, `head`, `run`, `WORKTREE`, `NONE`, or `HEAD`.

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
when the files change. Two arms with the same skills and different files are an
A/B run, never an A/A run.

`doctor` warns when no configured host reads any file an arm mounts, since that
host would ignore the change. Each adapter declares the files it reads; Claude
Code reads `CLAUDE.md` and `.claude/rules/*.md`, and Codex reads `AGENTS.md`
and `AGENTS.override.md`.

## Revisions

`WORKTREE` works in any folder. A Git revision needs the skills folder inside a
Git checkout; `doctor` reports whether `compare` can mount revisions.
