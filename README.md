<!-- markdownlint-disable-next-line MD041 -->
<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/otaviobarros/seatrial/main/docs/images/logo-dark.svg">
  <img alt="seatrial" src="https://raw.githubusercontent.com/otaviobarros/seatrial/main/docs/images/logo-light.svg" width="420">
</picture>
</p>

<p align="center">Prove that a change to your coding agent's setup helped.<br>
Skills, AGENTS.md, MCP servers, and models, tested on real agent CLIs and graded by code.</p>

<p align="center">
  <a href="https://github.com/otaviobarros/seatrial/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/otaviobarros/seatrial/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://pypi.org/project/seatrial/"><img alt="PyPI" src="https://img.shields.io/pypi/v/seatrial?color=4FD1FF&labelColor=0C1B2E"></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-7CF5C8?labelColor=0C1B2E">
  <img alt="No dependencies" src="https://img.shields.io/badge/dependencies-none-7CF5C8?labelColor=0C1B2E">
  <a href="https://github.com/otaviobarros/seatrial/blob/main/LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-8BA3C1?labelColor=0C1B2E"></a>
</p>

Your team keeps an agent setup in the repository: an `AGENTS.md`, a few
skills, an MCP server, a model choice. Every edit to it gets judged by trying
one prompt and seeing how it feels. Nobody can say whether the agent got
better, and a regression shows up weeks later as "the agent feels worse".

seatrial gives that edit a verdict you can defend. Ask your agent "did this
change help?". It runs the same tasks many times on both versions of the setup,
grades every run with code, and answers in plain words: what happened, how sure
that is, and what to do next.

```text
Your change to skills helped: case seatrial-unsure-001 passed 10/10, up from 4/10
(1 of 6 cases improved, none significantly worse).
```

That headline is real: it came from the run that tested seatrial's own agent
skill. [Proof on our own skill](#proof-on-our-own-skill) has the full numbers,
including the part that did not improve.

- **Real agents.** Each trial runs the actual CLI, Claude Code or Codex, in a
  fresh, isolated project. Other hosts plug in through a small
  [adapter](https://github.com/otaviobarros/seatrial/blob/main/docs/hosts.md).
- **Graded by code.** Each case checks files, Git state, commands, tool calls,
  and the final message in Python. No model judges the result.
- **A statistical verdict.** `improved`, `non-inferior`, `regressed`, or
  `inconclusive`, from exact tests with intervals, a correction for many
  cases, and a measured noise floor.
- **Built for CI.** A pull request comment, a gate exit code, a README badge,
  and a shareable report page, from the same run.
- **Nothing to install into your project.** Python 3.11+ standard library and Git.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/otaviobarros/seatrial/main/docs/images/journey-dark.svg">
  <img alt="The seatrial journey in six steps: install, take stock, cases, baseline, check, share. Check repeats for every change. You ask in plain words; your agent runs seatrial and reports the verdict." src="https://raw.githubusercontent.com/otaviobarros/seatrial/main/docs/images/journey-light.svg">
</picture>

You talk to your agent; the agent drives seatrial, and the CLI is its API.

1. **Install.** Add the seatrial plugin to Claude Code or Codex. It teaches your
   agent the journey below and installs nothing into your project.
2. **Take stock.** `seatrial init` finds the setup your repository already has:
   skills, instruction files such as `AGENTS.md` and `CLAUDE.md` and the docs
   they link, `.mcp.json`, and each host's model. It writes `seatrial.toml` with
   two arms: `current`, all of that setup, and `no-setup`, none of it.
3. **Cases.** A case is one task the agent should get right, graded by code.
   `seatrial new-case --from-commit REV` drafts one from a past commit in your
   own repository: the code before the commit, its message as the request, and
   the tests it added as the grader. `seatrial check-case` proves each grader
   works before any paid trial: the untouched project must fail, and a correct
   solution must pass.
4. **Baseline.** Your current setup against no setup, on your own cases: does
   the setup you have today earn its place? seatrial prints the plan and a cost
   estimate first, runs one pilot trial per arm, and asks before the rest.
5. **Check.** After each edit to the setup, `seatrial check` finds what changed
   against your base branch, picks the cases it affects, and compares the two
   versions: 5 trials per side, and 10 only where the result is still open. It
   opens with the plain-language verdict.
6. **Share.** The same run becomes a pull request comment, a README badge, and
   one HTML page you can send to anyone.

Every step that runs trials shows its plan and cost first, and waits for your
yes.

## Install

**As a plugin (recommended).** The plugin carries the seatrial skill, so your
agent knows the journey. In Claude Code:

```sh
claude plugin marketplace add otaviobarros/seatrial
claude plugin install seatrial@seatrial
```

Inside a Claude Code session, the same is
`/plugin install seatrial --marketplace otaviobarros/seatrial`. In Codex:

```sh
codex plugin marketplace add otaviobarros/seatrial
codex plugin add seatrial@seatrial
```

Or install only the skill, for any agent that reads skills, with the
[skills](https://skills.sh) CLI:

```sh
npx skills add otaviobarros/seatrial
```

**The CLI.** The skill runs `seatrial` when it is on your PATH, and
`uvx seatrial` otherwise, so [uv](https://docs.astral.sh/uv/) is enough. To keep
it on PATH:

```sh
uv tool install seatrial   # or: pipx install seatrial
```

You need Python 3.11+, Git, and at least one host CLI you are signed in to
(`claude` or `codex`). seatrial runs on macOS and Linux; on Windows, use WSL.

## Quick start

Open your agent in your repository and ask, in your own words:

> Set up seatrial here and tell me whether our agent setup actually helps.

The agent runs `seatrial init`, shows you what it found, helps you turn a few
recent commits into cases, and asks before it spends anything on the baseline.
Then, after you edit a skill, `AGENTS.md`, an MCP server, or the model:

> Did my change help?

The agent runs `seatrial check`, shows you the trial plan and its cost, waits
for your yes, and reports the verdict with its numbers.

Without an agent, the same journey is five commands:

```sh
seatrial init                          # take stock, write seatrial.toml, offer the baseline
seatrial new-case --from-commit HEAD~3 # draft a case from one of your commits
seatrial check-case                    # prove every grader works; no model calls
seatrial check --dry-run               # what changed, and the trial plan; no model calls
seatrial check                         # did the change help?
```

`seatrial status` says where your project is in the journey and which command
comes next.

## What you can test

An arm is one version of the agent's setup. A comparison runs the same cases on
two arms that differ in one thing:

| Change | Question it answers | Runnable example |
|---|---|---|
| Skill | Did this skill edit help? Does the skill help at all? | [`examples/skill`](https://github.com/otaviobarros/seatrial/tree/main/examples/skill) |
| Instruction files | Did this `AGENTS.md` or `CLAUDE.md` edit help? | [`examples/instructions`](https://github.com/otaviobarros/seatrial/tree/main/examples/instructions) |
| MCP server | Do these tool descriptions get the right tool called? | [`examples/mcp`](https://github.com/otaviobarros/seatrial/tree/main/examples/mcp) |
| Model | Does the cheaper or newer model hold up on our cases? | [`examples/model-upgrade`](https://github.com/otaviobarros/seatrial/tree/main/examples/model-upgrade) |

`seatrial init --example skill` copies one into an empty folder.

## Read a result

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/otaviobarros/seatrial/main/docs/images/compare-dark.svg">
  <img alt="A comparison: base main passes 4 of 10 trials, head WORKTREE passes 10 of 10, verdict improved with Fisher p = 0.011. The four verdicts: regressed, improved, non-inferior, inconclusive." src="https://raw.githubusercontent.com/otaviobarros/seatrial/main/docs/images/compare-light.svg">
</picture>

1. **Trials.** Both arms run the same case on the same host and model, many
   times, alternating so that time of day and load hit both alike.
2. **Counts.** Each arm gets a pass count on the case's primary check, such as
   4/10 before and 10/10 after.
3. **Verdict.** An exact test on those counts gives one of four verdicts, shown
   in the table below.

Every report opens with three plain lines: what happened, how sure the run is,
and the next step. The tables sit underneath. Each case and host gets one
verdict:

| Verdict | Meaning | What to do |
|---|---|---|
| `improved` | The primary check is significantly better, and nothing that must never fail did | Keep the change |
| `non-inferior` | No check dropped by more than two trials' worth | Safe to keep; it is not a gain |
| `regressed` | A must-pass check newly failed, or a check got significantly worse | Don't merge as is |
| `inconclusive` | Anything else, or too few valid trials | Run the number of trials the report suggests |

Beside each verdict the report shows the pass rates with their 95% intervals,
such as `7/10 (40–89%)`, and the change with its interval, such as `−30 pp
(−60 to +4)`. Wide or overlapping intervals mean the run is too small to tell
the two setups apart.

Read small runs honestly. Ten trials per side can only show a large change:
4/10 against 10/10 is significant (p = 0.011), but 7/10 against 9/10 is not.
`non-inferior` at 10 trials means "no large drop", not "the same". A result that
is not `improved` is never a win, and the report says how many trials would
decide it.

## The method

Agents are not deterministic: the same setup passes on one run and fails on the
next. seatrial treats every comparison as a small experiment and reports it
with the statistics that hold at 3 to 30 trials.

| Question | Method |
|---|---|
| Is the difference real? | Fisher's exact test per check, case, and host. It is exact at small sample sizes, where tests that assume a normal distribution are not. Only this test, the correction, and the sequential threshold can change a verdict |
| How precise is each pass rate? | Wilson score intervals, which stay inside 0–100% and keep a real width at 0/10 and 10/10 |
| How big is the change? | Newcombe intervals on the difference in pass rates |
| Many cases at once? | Holm (for a gate) or Benjamini-Hochberg (to screen) correction, so false verdicts do not add up as cases grow |
| Stop early when it is clear? | Sequential looks at 5 and 10 trials, each with a stricter threshold, so the total false-positive rate stays at 5% |
| Many small gains? | A pooled verdict per skill: an exact stratified test across its cases, so five small gains no single case can show add up to one result |
| How noisy is a case? | An A/A run compares a setup with itself. A case that still gets a verdict is `noisy`, and every later change is read as `within noise` or `beyond noise` |
| Did a model or CLI update move it? | Trend history per case, with each change to the setup, case, model, or CLI marked, and a drift test on the latest run |
| How many trials would settle it? | A sample-size estimate for every undecided result |

Every result is also machine-readable. `--json` on any command prints one
document, and each run writes `summary.json` with the verdict, the p-values
before and after correction, the intervals, the cost, and a plain `interpretation`
for each case and host. Agents and CI read those fields, never the text.

[Statistics](https://github.com/otaviobarros/seatrial/blob/main/docs/statistics.md)
gives the math for each method, how the methods combine, a guide to reading
results, and the assumptions and limits.

## Proof on our own skill

seatrial tests its own agent skill with seatrial. For the 0.7 rewrite of that
skill, the eval cases were written and locked before the rewrite began, by a
different session that never saw the new skill, and the skill's author never
edited a case. A separate held-out set stayed sealed outside the repository
until the end.

Final run, the rewrite against the previous skill: Codex on its cheapest model,
10 trials per side, Holm correction, read against an A/A noise floor.

| Case | Before | After | Verdict |
|---|---|---|---|
| unsure-001 | 4/10 | 10/10 | `improved` (p = 0.011) |
| start-001 | 5/10 | 9/10 | `non-inferior` (noisy in the A/A run) |
| ci-001 | 9/10 | 10/10 | `non-inferior` |
| verdict-001 | 9/10 | 10/10 | `non-inferior` |
| from-commit-001 | 10/10 | 10/10 | `non-inferior` |
| notice-001 | 10/10 | 10/10 | `non-inferior` |

- **Pooled across the six cases:** `improved`, 27/40 before and 39/40 after
  (p = 0.0004).
- **Guards:** five cases the rewrite must not break, one on Codex and four on
  Claude Haiku at 5 trials per side, passed every check on both versions.
- **Against no skill at all** (an earlier version of the rewrite): 4 of 6 cases
  improved, p < 1%.
- **Held-out set, run once:** six sealed cases the skill's author never saw.
  All six `non-inferior`, none regressed; pooled `inconclusive`, 17/30 before
  and 21/30 after (p = 0.37).

So the rewrite is shown better on the cases it was tuned on, and shown no worse
on cases it never saw, but not shown better there. That is the claim, and no
more. The [pull request](https://github.com/otaviobarros/seatrial/pull/92) has
every run.

## Share the result

`--format comment` prints Markdown for a pull request comment or a CI job
summary. `--format badge` prints a [shields.io endpoint](https://shields.io/badges/endpoint-badge)
document for your README, whose message follows the verdict:

<p>
  <img alt="seatrial: improved" src="https://img.shields.io/badge/seatrial-improved-4FD1FF?labelColor=0C1B2E">
  <img alt="seatrial: no regression" src="https://img.shields.io/badge/seatrial-no%20regression-7CF5C8?labelColor=0C1B2E">
  <img alt="seatrial: inconclusive" src="https://img.shields.io/badge/seatrial-inconclusive-FFD166?labelColor=0C1B2E">
  <img alt="seatrial: regressed" src="https://img.shields.io/badge/seatrial-regressed-FF7A59?labelColor=0C1B2E">
</p>

`--format html` prints one self-contained page: the headline beside a sonar
chart that places each case by its effect, each pass rate before and after with
its interval drawn as a band, and every verdict with its reading. It needs no
scripts or network, follows the reader's light or dark setting, and works on a
phone. Both formats work on any saved run:

```sh
seatrial report latest --format badge > .seatrial/badge.json
seatrial report latest --format html > seatrial-report.html
```

[Badge and shareable page](https://github.com/otaviobarros/seatrial/blob/main/docs/ci.md#badge-and-shareable-page)
shows how to publish them.

## Continuous integration

`seatrial check` is the same command on your laptop and in CI: on a pull
request it compares against the pull request's base, posts the headline, and
exits 4 on a regression. Ask your agent to set it up, or use the GitHub
Marketplace action `otaviobarros/seatrial`. A nightly lane runs every case and
keeps the trend, so a drop after a model or CLI update shows up the next
morning. [Continuous integration](https://github.com/otaviobarros/seatrial/blob/main/docs/ci.md)
has recipes for GitHub Actions, GitLab CI, Azure Pipelines, and any other
platform, plus API key sign-in.

## FAQ

**What does a check cost?** Trials run on each host's default model, the
cheapest, unless you choose another. Before anything spends, seatrial prints the
trial count and a cost estimate from your past runs; a new project starts with
one pilot trial per arm to measure it. `--max-cost-usd` caps the total, and a
clear case stops after 5 trials per side.

**Where does my code go?** Nowhere new. Trials run on your machine or your CI
runner, through the agent CLI you already use, signed in with your own account
or API key. seatrial itself makes no network calls and has no server.

**Why not let a model grade the result?** A model judge is another source of
noise and can be persuaded. Code grading is repeatable: the same trial always
gets the same grade, and `seatrial regrade` can grade old trials again after
you fix a grader.

**My agent CLI already has evals. Why this?** seatrial compares any two
versions of the setup, not only "with the plugin against without it", across
hosts and models, with a statistical verdict, a noise floor, and CI output
built in. [How seatrial compares](https://github.com/otaviobarros/seatrial/blob/main/docs/comparison.md)
has the details.

**Are my cases realistic?** Cases drafted from your own commits run on your
own code and are graded by your own tests. `check-case` proves each grader
fails the untouched project and passes a correct solution.

## Documentation

- [Command reference](https://github.com/otaviobarros/seatrial/blob/main/docs/cli.md): every command, options and limits, arms, case selection, run files, and trend.
- [Configuration](https://github.com/otaviobarros/seatrial/blob/main/docs/configuration.md): `seatrial.toml` keys and defaults.
- [Writing cases](https://github.com/otaviobarros/seatrial/blob/main/docs/cases.md): `case.toml`, `case.py`, evidence, grading helpers, and cases from commits.
- [Statistics](https://github.com/otaviobarros/seatrial/blob/main/docs/statistics.md): the method, the math, and how to read results.
- [Continuous integration](https://github.com/otaviobarros/seatrial/blob/main/docs/ci.md): comments, gates, badge, HTML page, the action, and a reusable workflow.
- [Using seatrial from an agent](https://github.com/otaviobarros/seatrial/blob/main/docs/agents.md): JSON output, exit codes, and a safe procedure.
- [Hosts](https://github.com/otaviobarros/seatrial/blob/main/docs/hosts.md): built-in adapters, isolation, and how to add one.

## License

MIT. See [LICENSE](LICENSE).
