<!-- markdownlint-disable-next-line MD041 -->
<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/otaviobarros/seatrial/main/docs/images/logo-dark.png">
  <img alt="seatrial" src="https://raw.githubusercontent.com/otaviobarros/seatrial/main/docs/images/logo-light.png" width="420">
</picture>
</p>

<p align="center">Sea trials for agent setups: skills, instruction files, MCP servers, and models.</p>

<p align="center">
  <a href="https://github.com/otaviobarros/seatrial/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/otaviobarros/seatrial/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-1d6fa5">
  <img alt="No dependencies" src="https://img.shields.io/badge/dependencies-none-0b7a8f">
  <a href="https://github.com/otaviobarros/seatrial/blob/main/LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-0b2540"></a>
</p>

You changed what a coding agent reads: a skill, an `AGENTS.md` rule, an MCP
server's tool descriptions, or the model behind it. Did the agent get better, or
did it only feel better on the one prompt you tried? seatrial answers that the
way a shipyard tests a boat: it takes each setup out on a fixed course, many
times, and records what happened.

- **Real agents.** Each trial runs the actual CLI, Claude Code (`claude -p`) or
  Codex (`codex exec`), in a fresh project. Add other hosts through a small
  [adapter](https://github.com/otaviobarros/seatrial/blob/main/docs/hosts.md).
- **Graded by code.** A case's `grade()` checks files, Git state, commands, tool
  calls, and the final message. No model judges the result.
- **Two setups, one verdict.** `compare` runs two arms, such as `main` against
  your uncommitted edits, no skill against your skill, or one model against
  another, and reports `improved`, `non-inferior`, `regressed`, or
  `inconclusive`.
- **One command per change.** `seatrial check` finds what your branch changed,
  runs the cases it affects on both sides, and opens with a plain-language verdict.
- **Nothing to install into your project.** Python 3.11+ standard library and Git.

## What you can compare

An arm is one setup of the agent. `compare` runs the same cases on two arms that
differ in one thing:

| Change | Question it answers | Arms | Example |
|---|---|---|---|
| Skill | Did this skill edit help, or does the skill help at all? | Two revisions of the skills folder, or `NONE` against a revision | [`examples/skill`](https://github.com/otaviobarros/seatrial/tree/main/examples/skill) |
| Instruction files | Did this `AGENTS.md` edit help? | `files = ["AGENTS.md"]` at two revisions | [`examples/instructions`](https://github.com/otaviobarros/seatrial/tree/main/examples/instructions) |
| MCP server | Do these tool descriptions get the right tool called? | Two `mcp` configurations, or one against `mcp = false` | [`examples/mcp`](https://github.com/otaviobarros/seatrial/tree/main/examples/mcp) |
| Model | Does the cheaper or newer model hold up on my cases? | One revision with a different `model` per arm | [`examples/model-upgrade`](https://github.com/otaviobarros/seatrial/tree/main/examples/model-upgrade) |

[Arms](#arms) shows the configuration for each.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/otaviobarros/seatrial/main/docs/images/how-it-works-dark.svg">
  <img alt="Diagram of one trial in five steps: case, mount, agent, evidence, grade. The trial repeats n times per case, host, and arm, and the results go to summary.json." src="https://raw.githubusercontent.com/otaviobarros/seatrial/main/docs/images/how-it-works-light.svg">
</picture>

<details>
<summary>The five steps in text</summary>

Each trial runs these steps:

1. **Case.** `build()` in the case's `case.py` writes a small fictional project
   and returns the request a user would type.
2. **Mount.** seatrial sets up the arm at one revision, a Git ref such as
   `main` or the uncommitted `WORKTREE`: the skills as a plugin, instruction
   files copied into the project, and MCP servers in the host's configuration.
3. **Agent.** The real host CLI (`claude` or `codex`) runs the request on the
   arm's model in a fresh, isolated folder.
4. **Evidence.** seatrial records the commands, file edits, tool calls, loaded
   skills, and final message in `evidence.json`.
5. **Grade.** `grade()` checks that evidence and the project, and returns pass or
   fail for each assertion in `case.toml`.

</details>

seatrial repeats each trial n times per case, host, and arm, and writes the
pass rates and verdicts to `summary.json`. Repetition turns one lucky run into a
pass rate.

## How seatrial compares

Other tools evaluate agents too. This table reflects their public documentation
in November 2026.

| | seatrial | [`claude plugin eval`](https://code.claude.com/docs/en/plugin-evals) | [promptfoo](https://www.promptfoo.dev/docs/guides/test-agent-skills/) | [Inspect](https://inspect.aisi.org.uk) + [inspect_swe](https://meridianlabs-ai.github.io/inspect_swe) |
|---|---|---|---|---|
| Agents | Claude Code and Codex CLIs; others through an adapter | Claude Code | Claude Agent SDK, Codex SDK, OpenCode SDK | Claude Code and Codex CLI as Inspect agents, with any model |
| Compares | Two arms that differ in skills, instruction files, MCP servers, or model, at Git revisions including uncommitted edits; or a revision against no skill | The plugin loaded against no plugin | Skill versions in separate fixture folders, side by side | Models and agents on a task set |
| Grading | Your Python code over files, Git state, commands, and the final message | Regex, tool use, and file checks, plus model-judged rubrics | Assertions such as skill used, custom JavaScript, plus model-graded | Code or model scorers |
| Statistics | Fisher exact test per assertion and a verdict per case and host, with Wilson and effect-size intervals, Holm or Benjamini-Hochberg correction, sequential stopping, a pooled verdict per skill, and an A/A noise floor | Three runs per case by default, mean scores against a threshold | `--repeat`; no significance test | Metrics such as accuracy and standard error |
| Isolation | Fresh Git project per trial, filtered environment, flags skills from outside the plugin | Fresh home, working folder, and config per run | A `working_dir` per provider | Docker sandbox |
| Runtime | Python 3.11+ standard library; no dependencies | Built into Claude Code 2.1.269+ | Node and the agent SDK packages | Python packages; Docker for the sandbox |

Choose seatrial to answer "did this change to the agent's setup make it better
or worse", whether the change is a skill, an instruction file, an MCP server, or
the model, on the real CLIs, with code-graded cases and a statistical verdict. Choose
`claude plugin eval` to check that a plugin helps compared with no plugin, inside
Claude Code. Choose promptfoo when your evals already live in promptfoo or need
model-graded rubrics. Choose Inspect for benchmark-scale runs in sandboxes or
across many models.

## Install

Run it with [uv](https://docs.astral.sh/uv/). `uvx` builds the package into a cached,
isolated environment and runs the command; nothing is installed into your project.

```sh
uvx seatrial --help                  # from PyPI
uvx --from . seatrial --help         # from a checkout
uv tool install seatrial             # keep `seatrial` on PATH
```

Without uv, use `pipx install seatrial`, or run `python3 -m seatrial`
with `src/` on `PYTHONPATH`. The package has no dependencies beyond Python 3.11+.

seatrial runs on macOS and Linux. Windows is not supported; use WSL.

## Quickstart

```sh
cd my-project
seatrial init            # take stock of your agent setup, write seatrial.toml, offer a graded baseline
seatrial doctor          # check Python, Git, the configuration, cases, and host CLIs
seatrial list
seatrial check-case      # check each case's grader; no model calls
seatrial run --dry-run   # print the trial plan; no model calls
seatrial run --host claude --n 1
seatrial check           # after an edit: did it help, against your base branch?
seatrial                 # interactive mode on a terminal
```

`init` takes stock of the agent setup the project already has:

- skills: folders that hold `<name>/SKILL.md`, as a `plugin` (a Claude Code
  plugin root with `skills/` and `.claude-plugin/plugin.json`) or a plain
  `skills` folder that seatrial mounts as a generated plugin;
- instruction files a host reads, such as `AGENTS.md`, `CLAUDE.md`, and
  `.claude/rules/*.md`, at the root and in subfolders (`pkg/AGENTS.md`), and
  the docs they point to with a Markdown link or an `@path` import;
- the MCP configuration file `.mcp.json`;
- each host's model, including one the project's own host settings choose.

It writes two arms into `seatrial.toml`: `current` mounts all of that from
`HEAD`, and `no-setup` mounts none of it. Comparing them is the baseline: does
your setup beat no setup at all, on your own cases?

```sh
seatrial compare --base no-setup --head current --sequential --pilot --looks 5,10 --correction holm
```

Before it spends anything, `init` prints the plan: the cases, the hosts and
their models, the most trials the sequential compare can run, and a cost
estimate from the median trial cost of past runs. A new install has no past
runs, so the baseline starts with a pilot: one trial per arm and host. It
prints what they cost and the projected total, asks before the rest on a
terminal (unless you passed `--baseline` or `--yes`), and stops there when the
projection is above `--max-cost-usd`, which counts the hosts that report a cost. The
pilot trials are the first trials of the first look, so nothing is spent twice
and the statistics do not change. On a terminal `init` asks before the pilot
too; `--baseline` runs it without asking, `--no-baseline` skips it, and
`--max-cost-usd` caps it. Trials run each host's default model, the cheapest;
`init` writes the models your settings choose as commented `[hosts.models]`
lines to opt in. The baseline skips the example case `init` writes, because a
smoke case passes with or without the setup; until you write a case from real
work, `init` says so and prints the command to run later. An instruction file
or doc that a case fixture also holds, such as a linked `README.md`, stays out
of `current`: the fixture's copy belongs to the project the case builds. So do
files Git ignores and an MCP file seatrial cannot attach, each with a note.

On a terminal, `init` asks which skills folder, namespace, case folder, and
hosts to use. With `--yes` or without a terminal, it uses the detected values.
After the baseline, `seatrial check` grades each change against your base branch.

## Check a change

Edit a skill, an instruction file, an MCP configuration, or the model in
`seatrial.toml`, then run:

```sh
seatrial check
```

`check` takes no options for the common case:

1. It finds the base branch: the pull request base in GitHub Actions, else
   `origin/HEAD`, `main`, or `master`. `--base REF` names another.
2. It lists what changed since the merge base, uncommitted and untracked files
   included, and sorts it into the setup a trial mounts: a skill folder selects
   that skill's cases; an instruction file a host reads (`AGENTS.md`,
   `CLAUDE.md`, `.claude/rules/*.md`), `.mcp.json`, a file an arm mounts, or a
   model in `[hosts.models]` selects every case. An instruction file or a model
   runs trials only on the hosts that read it or use it.
3. It runs `check-case` on those cases, with no model calls, and stops with
   exit 3 if a grader is broken.
4. It compares the merge base with your working tree on each host's configured
   model: 5 trials per side, and 10 only for a case whose result is still open
   (a sequential compare with a Holm correction). `--n N` raises or lowers
   that most, up to `max_n`.
5. It prints the verdict as three plain sentences, then the tables, and exits 4
   on a `regressed` verdict.

When only cases changed, both sides would run the same setup, so `check` runs
`check-case` and no trials. When nothing relevant changed, it says so and
exits 0. `seatrial check --dry-run` shows what it found and the trial plan
without spending quota.

## Workflow

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/otaviobarros/seatrial/main/docs/images/workflow-dark.svg">
  <img alt="Diagram of the seatrial workflow in six steps: case, noise, compare, read, gate, track. Compare and read repeat for each edit to the setup; the noise measurement repeats when a case, the model, or the CLI changes." src="https://raw.githubusercontent.com/otaviobarros/seatrial/main/docs/images/workflow-light.svg">
</picture>

<details>
<summary>The six steps in text</summary>

1. **Case.** Write one case per behavior you want the agent to keep or gain,
   and check it with one trial:

   ```sh
   seatrial new-case --skill my-skill --id my-skill-001
   seatrial check-case --case my-skill-001   # no model calls
   seatrial run --case my-skill-001 --n 1
   ```

2. **Noise.** Compare the current setup with itself. The run is labelled
   `a/a`; a case that still gets `improved` or `regressed` is `noisy`, and
   needs a fix before you trust its verdicts:

   ```sh
   seatrial compare --base main --head main --n 10
   ```

3. **Compare.** Edit the setup, a skill, an instruction file, or an MCP
   configuration, then compare the edit with `main`, reading each change
   against the A/A run from step 2. Pass arm names instead of revisions when
   the arms are named in `seatrial.toml`:

   ```sh
   seatrial compare --base main --n 10 --noise-floor RUN_DIR
   ```

4. **Read.** Read each case verdict with its interval and effect, then the
   pooled verdict of each skill, and whether each change is `within noise` or
   `beyond noise`. Undecided results say how many trials would decide them.
   Repeat steps 3 and 4 for each edit.
5. **Gate.** On each pull request, run only the cases the change affects, on a
   cheap model, with a correction. `seatrial check` does this in one command;
   a clear case stops after 5 trials per revision, and only an unclear one runs
   to 10. Spelled out with `compare`:

   ```sh
   seatrial compare --base origin/main --changed origin/main --n 10 --sequential \
     --correction holm --format comment --fail-on-regression
   ```

6. **Track.** Each night, run every case on the model people use and keep the
   history. `seatrial trend` shows each case's pass rate across runs and marks
   when the arm's skills, instruction files, MCP servers, the case, the model,
   or the CLI changed.

Measure the noise again when you add or change a case, or move to another model
or CLI version. [Continuous integration](https://github.com/otaviobarros/seatrial/blob/main/docs/ci.md)
has a GitHub action and a reusable workflow for steps 5 and 6.

</details>

## Commands

| Command | Does |
|---|---|
| `init` | Take stock of the agent setup, write `seatrial.toml` with arms `current` and `no-setup` and a runnable example case, and offer to grade the baseline (asks first; `--baseline` runs it, `--no-baseline` skips it); `--example NAME` copies an [example project](https://github.com/otaviobarros/seatrial/tree/main/examples) instead |
| `doctor` | Check the environment; exits 3 when a check fails |
| `status` | Say where the project is (`no_config`, `no_cases`, `no_baseline`, `change_to_check`, `stale_baseline`, or `up_to_date`) and the command to run next; no model calls |
| `list` | List cases; accepts selectors |
| `check` | Find what the branch changed against its base, run `check-case` and then a sequential compare on the affected cases, and print a verdict; exits 4 on a regression, 0 when nothing changed |
| `check-case` | Check each case with no model calls: the untouched project fails the primary assertion, and `solve()`, when the case has one, passes every assertion; exits 3 when a case fails |
| `preregister [--claim ID]` | Lock the selected cases (version, grader and fixture hashes), which are claims and which are guards, and the trial plan in `preregistration.json` before writing the change they judge; `--verify` exits 3 when a locked case changed |
| `new-case --skill S --id NAME-001` | Create a case skeleton; prompts on a terminal |
| `new-case --from-commit REV` | Draft a case from a commit: the repository at its parent, the commit message as the request, and the commit's tests as the grader |
| `run [--rev ARM]` | Run cases against one arm: a named setup or a skill revision; `--model HOST=A,B` reports each model without a verdict |
| `compare --base ARM [--head ARM]` | Run both arms (named setups or revisions), interleaved, and give a verdict per case and host; the same arm twice measures the noise floor; `--base-model` and `--head-model` compare two models |
| `runs` | List retained run directories, newest first |
| `report [RUN_DIR\|latest]` | Print a run summary; `--format markdown` for a Markdown table, `--format comment` for a pull request comment or job summary, `--format badge` for a README badge, `--format html` for a shareable page, `--correction` to re-apply a method, `--noise-floor` to read it against an A/A run |
| `regrade [RUN_DIR\|latest]` | Grade retained trials again with the current case code; no host calls; `--correction` to change the run's method |
| `trend` | Show each case's results across runs, with arm, skill, case, fixture, model, and CLI changes marked, and test the latest run for drift; `--format markdown` for a compact job summary, `--format markdown-tables` for the per-run tables, `--fail-on-drift` to exit 6 on a significant decline |
| `hosts` | List host adapters, models, and CLI versions |
| `schema` | Print the configuration, case, evidence, and exit-code contract |
| `interactive` | Menu-driven mode; also the default with no arguments on a terminal |

Every command except `interactive` accepts `--json`. `seatrial COMMAND --help` lists all options.
For agents and CI, read [using seatrial from an agent](https://github.com/otaviobarros/seatrial/blob/main/docs/agents.md).

## Agent skill

[`skills/seatrial`](https://github.com/otaviobarros/seatrial/blob/main/skills/seatrial/SKILL.md) teaches an agent to set up seatrial,
write cases, choose the arms for a skill, instruction file, MCP, or model
change, run and compare within a budget, and read the results. Install it with
the [skills](https://skills.sh) CLI:

```sh
npx skills add otaviobarros/seatrial
```

## Run and compare

`run` and `compare` call host CLIs and spend quota. Before a native run:

1. Sign in to each CLI (`claude /login`, `codex login`).
2. Print the plan with `--dry-run`. It loads every selected `case.py` and stops
   with exit 2 if one fails to import.
3. Set a budget: `--n`, `--max-runs`, `--max-minutes`, and `--max-cost-usd` for
   hosts that report cost.

A revision is a Git revision, `WORKTREE` (the skill files in the checkout with
uncommitted changes), or `NONE`. `compare` defaults `--head` to `WORKTREE`, so
`seatrial compare --base main` measures uncommitted edits. Each revision mounts
as a whole skill folder; trials alternate between revisions so that time and load
affect both alike.

`NONE` is the baseline without the skill: it mounts no plugin, and the prompt is
the case request without the skill invocation. `seatrial compare --base NONE`
measures whether the skill helps at all; text reports label that arm `none`, and
JSON keeps the arm name with `revisions.<arm>.name` set to `NONE`. A `NONE`
trial that loads any skill gets status `contaminated` and is not graded; reading a
`SKILL.md` that is a file of the case's own project does not count. `NONE`
is reserved: it cannot name a Git ref. Hosts that cannot run without a plugin
reject it.

### Arms

An arm is a named setup in `seatrial.toml`. Name the revisions you compare
often, and pass the names instead of revisions:

```toml
[arms.current]
revision = "main"

[arms.candidate]
revision = "WORKTREE"
```

```sh
seatrial compare --base current --head candidate
```

Reports, `summary.json`, and the trend key each named arm on its name, and
`--dry-run` prints each arm's setup. A bare revision still works and keeps the
`base` and `head` keys. See [arms](https://github.com/otaviobarros/seatrial/blob/main/docs/configuration.md#arms).

An arm can also mount instruction files, such as `AGENTS.md` or a rules folder,
taken at its revision, with or without skills, so a compare measures an edit to
them as it measures a skill edit:

```toml
[arms.candidate]
revision = "WORKTREE"
skills = false
files = ["AGENTS.md", ".agents/rules"]
```

See [instruction files](https://github.com/otaviobarros/seatrial/blob/main/docs/configuration.md#instruction-files).

An arm can also attach MCP servers: `mcp = "evals/mcp.json"` loads the servers in
that `mcpServers` file, at the arm's revision, into each of its trials, and
`mcp = false` loads none. Compare the two to measure what a server, or a change to
its tool descriptions, does for the agent. See
[MCP servers per arm](https://github.com/otaviobarros/seatrial/blob/main/docs/configuration.md#mcp-servers-per-arm).

An arm can also set a model per host, so two arms on one revision compare two
models, such as a new release against the current one or a cheaper model
against the one you use. The same works from the command line:

```sh
seatrial compare --base main --head main \
  --base-model claude=claude-sonnet-5-5 --head-model claude=claude-haiku-5-5
```

Each case and host gets a verdict, and the report says the arms differ only in
model. A trial whose host reports a different model than the one requested is
marked `wrong_model` and left out. See
[compare two models](https://github.com/otaviobarros/seatrial/blob/main/docs/configuration.md#compare-two-models).

### Select cases

Selectors combine and repeat: `--case ID`, `--skill NAME`, `--rule ID`,
`--suite capability|regression`, `--host NAME`, `--changed REF`. Cases marked `holdout = true` run
only with `--holdout`, so you can tune a skill on some cases and check it on
others; see [held-out cases](https://github.com/otaviobarros/seatrial/blob/main/docs/cases.md#held-out-cases).
Cases marked `trigger = "auto"` test whether the agent loads the skill on its
own; see [trigger modes](https://github.com/otaviobarros/seatrial/blob/main/docs/cases.md#trigger-modes).

`--changed REF` selects the cases that files changed since `REF` affect, so CI
can run only the cases of the skills a pull request touches. It compares the
merge base of `REF` and `HEAD` with the working tree, untracked files included,
so `--changed origin/main` sees only the branch's own changes. It selects:

- the cases of a skill whose folder changed;
- a case whose own folder or `shared` path changed;
- every case when `seatrial.toml`, an `identity_files` or `python_path` file, a
  file in the skills folder outside any skill, or a `_` folder that cases of
  several skills share changed.

`seatrial.toml`, the skills, and the cases must share one Git repository. An
`identity_files` or `python_path` entry outside it gets a warning on stderr,
because its changes cannot be seen. A
skill change does not select the cases of other skills that invoke it; add
`--skill` for those. `list --json` and `run --dry-run --json` give each case's
reasons in `selected_because`. When no case is affected, seatrial prints `no affected cases`
and exits 5.

<details>
<summary>Options, defaults, and limits</summary>

| Option | Default | Maximum |
|---|---|---|
| `--n` trials per case, host, and revision | `[run] n`, 3 | `[limits] max_n`, 10 |
| `--jobs` parallel trials | `[run] jobs`, 1 | `max_jobs`, 4 |
| `--max-runs` trials in the plan | `max_runs`, 100 | `max_runs` |
| `--max-minutes`; a trial starts only if its timeout fits | `max_minutes`, 90 | `max_minutes` |
| `--timeout` seconds per trial | case value, else `[run] timeout`, 180 | `max_timeout`, 600 |
| `--max-cost-usd` total host-reported cost | none | none |
| `--budget-usd` per-trial cap (Claude only) | none | none |
| `--trigger explicit\|auto`; `auto` sends the request without the skill invocation | case `trigger`, `explicit` | none |
| `--correction none\|holm\|bh`; adjusts Fisher p-values across the run | `none` | none |
| `--sequential` with `--looks 5,10`; `compare` only | off; looks every 5 trials up to `--n` | last look at most `max_n` |
| `--pilot` with `--sequential`: one trial per arm and host first, then the projected cost; stops when above `--max-cost-usd`, asks on a terminal | off | none |
| `--noise-floor RUN_DIR`, repeatable; `compare` and `report` | none | none |

</details>

A usage-limit or authentication error stops the run. Finished trials are kept,
and the command exits 1.

## Verdicts

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/otaviobarros/seatrial/main/docs/images/compare-dark.svg">
  <img alt="compare: base main passes 4 of 10 trials, head WORKTREE passes 10 of 10, verdict improved with Fisher p = 0.011" src="https://raw.githubusercontent.com/otaviobarros/seatrial/main/docs/images/compare-light.svg">
</picture>

`compare` gives each case and host one advisory verdict:

| Verdict | Meaning |
|---|---|
| `regressed` | A zero-tolerance assertion newly fails, or an assertion is significantly worse (Fisher p < 0.05) |
| `improved` | The primary assertion is significantly better, and head has no zero-tolerance failure |
| `non-inferior` | No assertion drops by more than two trials' worth |
| `inconclusive` | Otherwise, or fewer than 80% of the trials in a revision are valid |

Ten trials per revision detect only changes of about 60 percentage points on
the primary assertion, and none from a 50% pass rate; 30 trials detect about 30
points. With 3 trials, `improved` is not possible. Report a non-significant
result as "no detected effect". Use `--fail-on-regression` to exit 4 on any
`regressed` verdict; it is the only exit code that reads verdicts.

Every report opens with three plain lines: what happened, how sure the run is,
and what to do next.

```text
Your change to skills helped: case greet-001 passed 9/10, up from 2/10.
Very likely real: a change this large would happen by chance less than 1% of the time.
Next: Keep the change.
```

A regression leads even when another case improved. A run with no detected
effect says what size of drop it could have missed, and how many trials would
show a gain. The statistics sit underneath.

Beside each verdict, the report shows:

- **Pass counts with 95% Wilson intervals**, such as `7/10 (40–89%)`: the true
  pass rates that fit the trials. Wide or overlapping intervals mean the run is
  too small to tell the revisions apart.
- **The effect**, head minus base on the primary assertion with its 95%
  interval, such as `−30 pp (−60 to +4)`. An interval that spans 0 fits no
  change; its far end is the largest change the run cannot rule out.
- **A cost note.** `non-inferior, cheaper` when head cost is lower with
  Mann-Whitney p < 0.05; `costlier` when it is higher. The report also shows
  pass^k, wall time, and per-arm medians of cost, turns, and tool errors.
- **A reading**: the evidence behind the verdict and, when the result is
  undecided, how many trials per revision would decide it. `summary.json`
  stores it under `interpretation`.

### Beyond one case

Four features read a run as a whole. The correction and the sequential
threshold can change a verdict; the pooled verdict and the noise floor only add
a line beside it.

| Option | What it does | Changes verdicts or exit codes |
|---|---|---|
| `--correction holm\|bh` | Adjusts the run's Fisher p-values so that false verdicts do not add up as cases grow. `holm` for a CI gate, `bh` to screen many cases | Yes; a changed verdict shows `*` |
| Pooled skill verdict, always on | Pools each skill's cases and hosts into one exact stratified test on each case's primary assertion, so five small gains that no single case can show add up to one `improved` | No |
| `--sequential --looks 5,10` | Checks every case after each batch and stops the ones that are decided, so trials go where the result is still open | Only through its stricter per-look threshold, such as 0.025 for two looks |
| `--noise-floor RUN_DIR` | Reads each change against the drift of an A/A run: `within noise` or `beyond noise` | No |

An A/A run compares a revision with itself, so every difference is noise:

```sh
seatrial compare --base main --head main --n 10       # labelled a/a; noisy cases listed first
seatrial compare --base main --noise-floor RUN_DIR    # a later change, read against that drift
```

A case where identical arms still gave `improved` or `regressed` is `noisy`:
fix it before you gate on it. A pooled `improved` never cancels a case
`regressed`; read both. [Statistics](https://github.com/otaviobarros/seatrial/blob/main/docs/statistics.md)
explains each method, its math, how the methods combine, and how to read the
results.

`--format comment` on `run`, `compare`, or `report` prints Markdown for a pull
request comment on any platform: the headline, verdict counts, then noisy cases, the cases
that need attention, and the pooled verdicts, then the full table in a
collapsed block. Progress goes to stderr, so stdout holds only the Markdown.
`--summary-file PATH` also appends that Markdown to a file, such as a CI job
summary. [Continuous integration](https://github.com/otaviobarros/seatrial/blob/main/docs/ci.md)
has recipes for GitHub Actions, GitLab CI, Azure Pipelines, and any other platform,
a GitHub Marketplace action, a reusable workflow, API key sign-in, and pull request and nightly lanes.

`--format badge` prints a shields.io endpoint document, so a README can show
the latest result of a repository's agent setup, such as `no regression` or
`regressed`. `--format html` prints one self-contained page to share a run:
the headline beside a sonar chart that places each case by its effect, each
pass rate before and after with its interval drawn as a band, every verdict
with its reading in a row you can open, and a guide to reading them. Both work on any saved run with
`seatrial report`. [Badge and shareable page](https://github.com/otaviobarros/seatrial/blob/main/docs/ci.md#badge-and-shareable-page)
shows how to publish them.

<p align="center">
  <img alt="Terminal output of seatrial compare: progress lines, then a table of valid trials, pass counts with intervals, pass^k, wall time, median cost, turns, tool errors, effect sizes, and verdicts for two cases on Claude and Codex, the reading of each verdict, and one pooled verdict for the skill" src="https://raw.githubusercontent.com/otaviobarros/seatrial/main/docs/images/terminal.svg" width="880">
</p>

## Results

Each invocation writes a run directory under `[run] state_dir` (default
`$SEATRIAL_STATE`, else `~/.cache/workspaces/<timestamp>/`). The path prints at
the end of the run. Keep it out of version control. Projects can share a state
directory: `runs`, `report latest`, and `regrade` show only the current project's runs.

<details>
<summary>Files in a run directory</summary>

| File | Content |
|---|---|
| `run.json` | The run settings and revisions, including `trigger_override` and `skill_trees` (each arm's skill hashes), written before the first trial |
| `records.jsonl` | One record per trial, written as each trial ends; `foreign_skills`, `unknown_skills`, and `outside_access` mark trials that used skills from outside the plugin, read a skill whose source the trace cannot show, or named the project path; `trigger` is the trial's trigger mode (`auto` for NONE), and `other_skills` lists other plugin skills it loaded, by resolved path |
| `summary.json` | Per-case, per-host, per-revision summaries with 95% pass-rate intervals, and verdicts with their `interpretation`; missing when the run was interrupted, until `seatrial regrade` builds `summary-regraded.json` |
| `trials/<random>/` | The trial project, `session.jsonl` trace, `stderr.txt`, `evidence.json`, `retained.json` |

</details>

Trial directories use random names so that no path the agent sees names the
evaluation. Private host state, including any copied login, is removed after each
trial.

<details>
<summary>Trial statuses</summary>

Only `completed` trials are graded. Other statuses are excluded from pass rates:

| Status | Meaning |
|---|---|
| `control` | The grader marked the trial as a control, not a measurement |
| `trace_incomplete` | The agent delegated, but at least one delegated session was not captured |
| `usage_limit`, `auth_error` | Host quota or sign-in problem; the run stops |
| `timeout`, `host_stall` | The time cap ended the trial; `host_stall` means the machine paused |
| `incomplete` | The host exited without a successful final turn |
| `harness_error` | seatrial failed; the record holds the exception |
| `grader_timeout` | The grader ran past 120 seconds and was stopped; fix it, then `regrade` grades the trial again |
| `contaminated` | A `NONE` trial loaded a skill, so it does not measure running without one |
| `stale` | From `regrade` only: the retained project files or `evidence.json` changed after the trial |

</details>

`regrade` writes `records-regraded.jsonl` and `summary-regraded.json`. Copy
retained trial files before you inspect them with tools that write.

### Trend across runs

Each finished `run` or `compare` also appends one line per case, host, and arm
to `history.jsonl` in the state directory. A dry run or `regrade` adds none. A
line holds the date, the revision, a hash of the skill as mounted, the case's
grader hash, the model, the CLI version, the pass counts with the primary 95%
interval, the cost, the verdict, and the run directory. The run directory can be
deleted; the history line stays.

`seatrial trend` prints one series per case, host, and arm, oldest first. The
`Changed` column marks a row whose arm setup, skill, instruction files, case grader, case fixture, model, or CLI version
differs from the run before it, so a drop that follows a model update reads
differently from one that follows a skill edit:

```sh
seatrial trend --skill my-skill --since 2026-11-01
seatrial trend --last 10 --format markdown >> "$GITHUB_STEP_SUMMARY"
seatrial trend --fail-on-drift   # exit 6 when a case's latest run declined beyond chance
seatrial trend --json   # the rows, each with `changes`; the latest with `drift`
```

Filter with `--case`, `--skill`, `--host`, `--arm` (an arm name, or `run`, `base`, or `head`),
`--since DATE`, and `--last N`. The skill hash covers the skill's folder and the
plugin's shared files as mounted, including non-skill folders under `skills/`, not other skills, so editing one skill marks
only its own cases. A `WORKTREE` mount copies untracked files too, so a scratch
file in the skills folder also marks a change. A `run` and the arms of a `compare` are separate series. Like `runs`,
`trend` shows only the current project's lines when projects share a state
directory.

Each series also gets a drift test: the latest run's primary pass count against
up to 10 earlier runs since the last change (`--window N`), with Fisher's exact
test, corrected across series (`--correction`, default `holm`), and read against
any A/A noise floor in the history or from `--noise-floor RUN_DIR`. When the
latest run is the first after a change, it is tested against the runs before
that change and the reading names it. `--format markdown` prints one row per
series, with significant drift first under "Needs attention" and the rest
collapsed, and writes the per-run tables to `trend.md` in the newest run
directory, so a nightly lane with hundreds of cases fits a job summary. Drift
is report-only; `--fail-on-drift` exits 6 on a corrected significant decline.
See [drift across runs](docs/statistics.md#drift-across-runs) for the method.
To test a change between two revisions, `compare` them.
Rows from an A/A run show their verdict as `A/A …`, and JSON rows carry
`label: "a/a"`: that verdict measures noise, not a change. The trend holds case
results only; pooled skill verdicts stay in each run's `summary.json`.

## Documentation

- [Configuration](https://github.com/otaviobarros/seatrial/blob/main/docs/configuration.md): `seatrial.toml` keys and defaults.
- [Writing cases](https://github.com/otaviobarros/seatrial/blob/main/docs/cases.md): `case.toml`, `case.py`, evidence, and grading helpers.
- [Hosts](https://github.com/otaviobarros/seatrial/blob/main/docs/hosts.md): built-in adapters and how to add one.
- [Using seatrial from an agent](https://github.com/otaviobarros/seatrial/blob/main/docs/agents.md): JSON output, exit codes, and a safe procedure.
- [Statistics](https://github.com/otaviobarros/seatrial/blob/main/docs/statistics.md): how verdicts, intervals, and trial estimates work, and how to read them.
- [Continuous integration](https://github.com/otaviobarros/seatrial/blob/main/docs/ci.md): pull request comments, job summaries, gates, API key sign-in, a GitHub Marketplace action, and a reusable workflow.

## License

MIT. See [LICENSE](LICENSE).
