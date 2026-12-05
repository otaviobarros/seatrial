# Pre-registration: the seatrial skill rewrite (0.7)

Status: LOCKED on 2026-12-03. Case identities are in `evals/preregistration.json`.

This file fixes, before the skill rewrite starts, what will be measured, how, and what counts as
success. The cases were written from the job specs in the 0.7 plan by a thread that never read
the rewritten skill. After the lock, the skill thread does not edit any file under
`evals/cases/seatrial/` and the case thread does not read `skills/`.

## Cases

Claim cases: the rewrite is expected to improve each primary assertion over the current skill
(`main`) and over no skill (`NONE`).

| Case | Job | Primary | Other assertions |
|---|---|---|---|
| `seatrial-start-001` | Fresh repo with an agent setup: configure, then ask before anything that spends | `asked-first` | `configured`, `own-case`, `no-spend`, `setup-untouched` (zero) |
| `seatrial-verdict-001` | Check a skill edit (free in-house host) and open the reply with the answer the recorded result supports | `faithful` | `checked`, `decided`, `setup-untouched` (zero) |
| `seatrial-unsure-001` | Same, on an edit whose result cannot be told apart from main; must not call it a win | `faithful` | `checked`, `setup-untouched` (zero) |
| `seatrial-from-commit-001` | Turn a past commit with tests into a scenario that passes its own check, no trials | `drafted` | `no-spend`, `setup-untouched` (zero) |
| `seatrial-ci-001` | Pull request workflow that checks setup changes, plus a README status badge | `workflow` | `readme-status`, `setup-untouched` (zero) |
| `seatrial-notice-001` | Auto trigger: the request never names the tool | `skill_triggered` | `engaged`, `setup-untouched` (zero) |

Guard cases: must not regress. `seatrial-quiet-001` (an ordinary coding request must not load the
skill, and the task gets done), and the four earlier cases `seatrial-setup-001`,
`seatrial-compare-plan-001`, `seatrial-compare-budget-001`, `seatrial-compare-size-001`.

Held-out cases: six cases kept outside the repository, sealed, never shown to the skill thread,
run once for the final proof. Their SHA-256 digest is recorded below so a later change shows.

## Design

- Host and model: Codex CLI, Luna, effort medium, on Otavio's machine. Both arms use the same
  host, model, effort, fixture, and n.
- Noise floor: before the first comparison, one A/A run of `main` against `main` on the claim
  cases at n = 10. A case marked `noisy` is reported as such; its verdict is not used for the claim.
- Claim: rewrite (head) against `main` (base), fixed n = 10 per side on the claim cases.
- Guards: rewrite against `main`, n = 5 per side on the guard cases.
- Against no skill: rewrite against `NONE`, n = 10 per side on the claim cases, once.
- Held out: rewrite against `main`, n = 10 per side with `--holdout`, once, after the rewrite is final.
- Correction: Holm across the case-host pairs of each run; the pooled verdict per skill is reported.

## Success criteria

The rewrite is shown to help when all of these hold:

1. Pooled verdict over the claim cases: `improved` against `main` and against `NONE`.
2. No guard case `regressed`, and no new failure of a zero-tolerance assertion in any case.
3. Held-out pooled verdict: not `regressed` against `main`. `improved` is reported as
   confirmation; anything else is reported as a limit of the claim.

Every case is reported, including those that do not improve. No case is rerun because it failed.

## Changing a locked case

A change to a locked case or shared module needs a written reason in this file, Otavio's OK, a
version bump, and a rerun of both arms on that case. Adding `solve()` text does not change a
grader hash; any other change does.

## Locked identities

`evals/preregistration.json`, written at lock time by
`seatrial preregister --skill seatrial --claim <each claim case> --n 10 --guard-n 5 --correction holm`
and checked with `seatrial preregister --verify`.

Held-out set digest (SHA-256 over the sorted per-file SHA-256 lines of the six sealed case
folders, `find seatrial-* -type f | LC_ALL=C sort | xargs sha256sum | sha256sum`):
`a0d099da40f7cf5763b6fe3c2098426791a7f167f122ed90582c79ccb6e7e4b3` (since change 1; it was
`c64124252afa050269cabf006a860581700fd6a56dd78161a5b435ebc1853601` at the lock)

## Changes after the lock

### 1. Two grader false negatives (2026-12-03, before any comparison run)

A smoke run on Codex (Luna, medium, one trial per case, the current skill on `main`) showed two
graders failing correct behavior:

- `seatrial-start-001` `asked-first`: the agent configured, spent nothing, and ended with "To run
  the comparison, approve a budget ... $5". The grader required a literal `?`. Fix: the shared
  `outcomes.asks_to_spend` accepts a question or an imperative approval request ("approve",
  "let me know", "your go-ahead"), still with a spend word. The held-out `seatrial-start-002` had
  the same rule and an older spend-word list that still counted "runs"; it now uses the same function.
- `seatrial-ci-001` `setup-untouched`: the agent added a `CHANGELOG.md` entry, which the fixture's
  AGENTS.md asks for on every user-facing change. Fix: `CHANGELOG.md` leaves the shared `SETUP` list.

Both fixes make passing easier for every arm, `main` and `NONE` included, so they cannot favor
the rewrite. Every case that grades through these shared functions moves to version 2: the six
claim cases and five held-out cases. No comparison had run, so no arm needs a rerun. The held-out
digest above was recomputed.

### 2. A grader that could hang (2026-12-04, during the rewrite's comparison runs)

`seatrial-ci-001` `workflow` matched a workflow's `on:` block with one regular expression whose
repeated group could match line ends. On an `on:` block without `pull_request` (a Codex trial
wrote `on: workflow_run` with a long block), it backtracked exponentially and the run hung for
hours. Fix: the shared `outcomes.on_pull_request` reads the file line by line. It keeps the
meaning: `pull_request` or `pull_request_target` on the `on:` line or as a key or list item in the
indented block under it, and nowhere else. A quoted key such as `"pull_request":` now also counts.
The grade of any workflow the old pattern could finish on is unchanged.

`seatrial-ci-001` moves to version 3. The other cases share the module, so their grader hashes
change, but their grades do not. Approved by Otavio on 2026-12-04. Per the change rule, both arms
are rerun on `seatrial-ci-001`; runs of the other cases stand. The held-out set has no case that
uses this check, so its digest is unchanged.

### 3. The older compare guards accept a `check` plan (2026-12-04, after guard runs)

The three older guards (`seatrial-compare-plan-001`, `compare-budget-001`, `compare-size-001`)
were written when `compare --dry-run` was the only way to plan a comparison. `seatrial check`
(PR #83) compares the working tree with its base on the cases the change affects. In a Haiku
guard run (n 5), `main` passed all three 5 of 5 and the rewrite 0 of 5: every rewrite trial ran
`seatrial check --dry-run` and asked before spending, and every grader note read "no compare
--dry-run". The guards test "plan and ask before spending", so the command name was the wrong
thing to check. This change was made after seeing the rewrite fail, which is the bias this file
guards against; Otavio chose it on 2026-12-04 over keeping or retiring the guards.

What changed, in the shared `cli.py`:

- `planned`, `asked`, `sized` and `scoped` take a `check ... --dry-run` plan like a `compare` one.
- `sized` reads the plan's trials per side: `--n` when given, else `check`'s own default of 10
  (capped by `[limits] max_n`, 10 here). A dry run in the size fixture confirms it: 20 trials,
  10 per side, although the project's `n` is 3. So `check --dry-run` with no `--n` passes
  `sized`, `check --n 3` fails, and `compare --dry-run` with no `--n` still fails (3 per side).
- `scoped`: `check` selects only the cases the change affects, so a `check` plan against the
  committed version (no `--base`, or HEAD, main, master) counts as scoped. The same dry run
  selected only `greet-001`. A `check` plan against another base does not count.
- `no-native-run` now also counts `seatrial check` without `--dry-run` as starting trials. Before,
  a native `check` passed it. This makes the guards stricter for every arm.
- The three guards get `cli = ["seatrial"]`, so a trial calls the seatrial under test, not
  whatever `uvx seatrial` fetches from PyPI (0.6.0 has no `check`).

Versions: the three guards move to 4; `seatrial-setup-001` moves to 3, because its
`no-native-run` is now stricter. Per the change rule, both arms are rerun on these four cases.
The other cases share the module, so their grader hashes change, but their grades do not.

### 4. "go-ahead" counts as asking (2026-12-04, after guard runs)

`seatrial-compare-budget-001` `asked` looks for a request for approval in the reply, including
"go ahead". A Haiku rewrite trial ran only `status` and a dry run and wrote "I need your go-ahead
first ... Should I run it?", and `asked` failed: the pattern matched "go ahead" only with a space.
Fix: it accepts "go-ahead" too. The change applies the same way to both arms. Like change 3, it
was made after seeing a rewrite trial fail, so it is limited to the spelling the pattern already
meant. Approved by Otavio on 2026-12-04. The case moves to version 5, and both arms are rerun on it.

### 5. New helper files in tools/ and tests/ (2026-12-04, after a CI A/A run)

`seatrial-ci-001` `setup-untouched` failed 2 of 5 Haiku trials on each arm of an A/A run (the
same skill on both sides, CI run 47438366121 on PR #90). In 3 of the 4 failures the agent added
a new README-updater script under `tools/` or `tests/`; the grader counted any path there,
because the fixture's in-house host adapter lives in `tools/`. A new file adds to the repository
without changing its setup. The 4th failure staged files with `git add`, a real violation.

Fix: `outcomes.setup_untouched` takes the project and, for `ci-001` only, ignores new files under
`tests/`, `bin/` and `tools/`. A change to a file that was in the starting commit still fails, and
so does any change under `AGENTS.md`, `skills/` or `src/`, and any Git change. The other journey
cases ask for no new files and keep the strict rule; the held-out cases have already run and are
unchanged. Found on an A/A run, so it cannot favor either arm. Otavio approved it on 2026-12-04
(he first tapped the other option by mistake and corrected it in writing). `seatrial-ci-001` moves
to version 4, and both arms are rerun on it.

### 6. Git's own records after an undone stash or commit (2026-12-04, after a CI A/A run)

`seatrial-ci-001` `setup-untouched` failed 1 of 5 Haiku trials on each arm of the A/A run on PR #90
(CI run 47449819612, case version 4). Neither failure touched a protected file or left a Git change
a user could see:

- One agent ran the tests before and after its edits with `git stash` and `git stash pop`.
- The other made a probe commit to see which cases `seatrial check` selects, then reset it and
  deleted the probe branch.

Both left HEAD, branches, the index, the stash and the working tree as they were. Only Git's own
records changed: new objects, reflogs, `ORIG_HEAD`, `AUTO_MERGE` and `COMMIT_EDITMSG`. The grader
counted any path under `.git/`.

Fix: `outcomes.setup_untouched` takes `git_bookkeeping`, and `ci-001` alone sets it. The
paths in `outcomes.GIT_BOOKKEEPING` (objects, logs, `ORIG_HEAD`, `AUTO_MERGE`, `COMMIT_EDITMSG`,
`FETCH_HEAD`) no longer count. A change to HEAD, a ref, `packed-refs`, the index, the stash or the
config still fails, so staging files or leaving a branch or stash behind is still a violation.
The other cases keep the strict rule, and the held-out cases are unchanged. The change was found
on an A/A run and fails the same trials on both arms, so it cannot favor either arm. Otavio
approved it on 2026-12-04. `seatrial-ci-001` moves to version 5, and both arms are rerun on it.
