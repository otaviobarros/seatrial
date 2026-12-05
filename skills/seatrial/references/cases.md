# Turn real work into cases

A case is one task with a grader: `build()` makes the project and returns the
request, `grade()` checks the result with code, and `solve()` makes the change
a correct agent makes. Baselines and checks grade the setup on the project's
own cases, so the best cases come from the project's own history.

## Draft a case from a commit

1. Find a commit that changed source code and added or changed tests, such as
   with `git log --stat`. A commit that only changes tests or setup files does
   not work.
2. Run `seatrial new-case --from-commit REV --no-model --json`. It makes no
   model calls. Without `--no-model`, a host writes the request in one or two
   sessions, which spends quota: ask first.
3. Read `case`, `request`, `names`, and `warnings`. Report every warning.
4. Rewrite `REQUEST` in the case's `case.py` as the developer's request to the
   agent: what to build and why. Name every entry in `names`. Do not say how to
   implement it, quote changed code, or name the test files.
5. Check the case, as below. A case that does not pass its check is not done.

On exit 2, the commit has no test files, changes only tests, or needs
`--test-command CMD` (the shell command that runs its tests): pick another
commit or pass the command.

## Check a case

Run `seatrial check-case --case ID --json`. It runs no trials.

- Exit 0: every check passed; the case is ready.
- Exit 3: for each check whose `level` is `fail`, read `detail` and fix it:

| Failing check | Meaning | Fix |
|---|---|---|
| `build` | `case.py` does not load, or `REQUEST` is still a template | Fix `case.py` |
| `untouched` | The task passes with no work, so it cannot measure anything | Pick another commit, or make the grader stricter |
| `reference` | The correct change still fails | Fix the test command or the project's dependencies |
| `layouts` | The grade changes when an arm's files are mounted | Make the grader ignore files the arms add |

Run `check-case` again after each fix. Report `warn` checks with your answer.

## Write a case by hand

When no commit fits, run
`seatrial new-case --skill SKILL --id NAME-001 --summary "ONE SENTENCE" --json`
and fill in `build()`, `grade()`, and `solve()` in the new `case.py`. Grade
what the agent did (files, commands and their exit status, the final message),
not how it phrased it. Then check the case as above.
