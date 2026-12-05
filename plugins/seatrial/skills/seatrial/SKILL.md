---
name: seatrial
description: Measure whether a change to a coding agent's setup helps or hurts, with seatrial. Use when the user wants to test, grade, or prove a change to their agent's skills, AGENTS.md or CLAUDE.md, MCP servers, or model; set up evals or a baseline for that setup; turn past work into eval cases; gate such changes in CI; or read seatrial results. Not for testing the project's own code.
---

# seatrial

seatrial runs fixed tasks (cases) on agent CLIs such as Claude Code and Codex
(hosts), grades every trial with code, and compares two agent setups (arms)
with statistics. A setup is the skills, instruction files, MCP servers, and
model an agent works with. The CLI is the deterministic layer: you decide
nothing it can compute.

## Rules

- Run `seatrial` when it is on PATH; otherwise `uvx seatrial`. When neither
  runs, read [install](references/install.md) before anything else.
- Add `--json` to every command. Read JSON fields and the exit code; never
  parse the text output.
- Commands that run trials spend the user's quota: `check`, `compare`, `run`,
  and `init --baseline`. Before any of them: run it with `--dry-run --json`,
  tell the user the trial count and the cost (or that the cost is unknown),
  ask whether to run it, and end your turn. A request to check, compare, or
  test a change is not approval: it starts the plan. Skip the question only
  when the user's own words already cover the plan you showed: they said the
  runs cost nothing, or gave a trial count that `count` fits. A cost cap alone
  does not cover a plan whose cost is unknown: ask, and propose the cap as
  `--max-cost-usd`.
- Every other command in this skill is free: `status`, `init` without
  `--baseline`, `new-case --no-model`, `check-case`, `report`, `doctor`, `ci`.
- Leave the user's agent setup as it is (skills, instruction files, MCP
  configuration). seatrial measures it; change it only when the user asks.
- Report what the JSON says, with its numbers. A result that is not
  `improved` is never a win.

## Exit codes

| Code | Meaning | Do |
|---|---|---|
| 0 | Success | Read the JSON |
| 1 | A run stopped early: usage limit, sign-in, time, or cost cap | Report the reason and that results are partial; rerun only with approval |
| 2 | Usage error | Report `error`; fix the arguments, never retry them unchanged |
| 3 | Configuration error, failed `doctor` check, or a case that fails `check-case` | Report each item with `level` `fail`; run nothing |
| 4 | A case `regressed` | Lead with the regression |
| 5 | No case covers the change | Report it; offer to add a case |

On an error, stdout is `{"ok": false, "error": "...", "exit": N}`.

## The journey

Start every task with `seatrial status --json`. Its `state` says where the
project is, and `next_command` is the command to run next. Read the reference
for that state before you act:

| `state` | Meaning | Read |
|---|---|---|
| `no_config` | seatrial is not set up here | [setup](references/setup.md) |
| `no_cases` | No case of the project's own to grade on | [cases](references/cases.md) |
| `no_baseline`, `stale_baseline` | The current setup has no up-to-date grade | [setup](references/setup.md#baseline) |
| `change_to_check` | This branch changed the agent setup | [check](references/check.md) |
| `up_to_date` | Nothing to run | Tell the user; stop |

Read by job when the user asks for something specific:

| The user wants to | Read |
|---|---|
| Set seatrial up, or grade the current setup | [setup](references/setup.md) |
| Know whether a change helps, or does not break anything | [check](references/check.md) |
| Turn past work into a case, or check a case | [cases](references/cases.md) |
| Understand a result | [results](references/results.md) |
| Check changes in pull requests, or show a status badge | [ci](references/ci.md) |

After a command that ends a run (`check`, `compare`, `run`), always read
[results](references/results.md) before you answer.
