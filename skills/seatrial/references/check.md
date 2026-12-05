# Check a change to the agent setup

`seatrial check` answers "does this branch's change to the agent setup help,
or break something?". It finds what changed against the base branch (skills,
instruction files, MCP files, models), picks the cases the change reaches,
validates them, and compares the merge base (base arm) with the working tree
(head arm), uncommitted edits included.

## Plan first

1. Run `seatrial check --n N --dry-run --json`, with `N` sized to the claim
   (table below). Without `--n`, `check` plans up to 10 per side, capped by
   the project's `max_n`; `compare` and `run` use the project's `n`, which may
   be smaller. Add `--base BRANCH` when the user names the branch to
   compare against; otherwise `check` finds it.
2. Read the plan:
   - `checked` is `false`: nothing needs trials. Report `message` and stop.
   - Exit 5: no case covers the change. Report it and offer to add a case:
     [cases](cases.md).
   - Exit 3: a case fails its own check. Report each case in `cases` whose
     `ok` is false, with its failing `checks`, and run nothing.
   - Otherwise report `check.changed` (what changed), `check.compared` (the
     cases that will run), `count` (the most trials), `per_model`, and the
     trials per side you chose and why.
3. Say the cost: the dry run gives no price, so say it is unknown unless the
   user gave a cap, and propose one with `--max-cost-usd`.
4. The user's request to check or compare is not approval to run. Run it
   now (see Run) only when the user's own words already cover this plan: they
   said the runs cost nothing, or gave a trial count that `count` fits. A cost
   cap alone does not cover a plan whose cost is unknown. Otherwise ask
   whether to run it, with the count and the cap you propose, and end your
   turn.

## Size the run to the claim

| The user wants to know | Run |
|---|---|
| Whether the change helps | `seatrial check --n 10 --json` |
| Only that the change breaks nothing | `seatrial check --n 5 --json` |
| Whether a case works at all | `seatrial check-case --case ID --json`, no trials: [cases](cases.md) |

With 5 trials per side, only a change from almost never to almost always
shows as `improved`. Never lower `--n` to save quota when the user wants to
know whether the change helps; say how many trials the claim needs instead.
When `--n` is above the project's cap, the dry run fails with exit 2: say
which cap in `seatrial.toml` limits it, and plan with the cap.

## Run

After the user agrees, run the same command without `--dry-run`, keeping
`--base` and `--n`, and add `--max-cost-usd USD` when the user named a cost cap.

| Exit | Do |
|---|---|
| 0 | Read [results](results.md) |
| 4 | A case regressed: read [results](results.md) and lead with it |
| 1 | The run stopped early: report the reason, then the partial results |

## Other comparisons

To compare two named revisions, or a skill against no skill, use
`seatrial compare --base REV --head REV --n N --dry-run --json` (`NONE` is
the arm with no skill; `--head` defaults to the working tree). The same rules
hold: size `--n` to the claim, plan, show `count`, ask unless the user already
agreed, then run it without `--dry-run`.
