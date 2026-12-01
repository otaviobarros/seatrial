# Model upgrade example

**Question:** does the agent still follow the project's `AGENTS.md` after you
move to a newer model?

It reuses the [instruction file example](../instructions): Tally, its
`AGENTS.md` with the changelog rule, and the same two cases. Both arms mount
the same files from the working tree. `current` runs `claude-haiku-4-5` and
`upgraded` runs `claude-haiku-5-5`; edit the `model` tables in
`seatrial.toml` to compare your own pair.

```sh
uvx seatrial init --example model-upgrade
uvx seatrial compare --base current --head upgraded --n 10
```

Add `--dry-run` to see the plan and the trial count before you spend quota.

## Read the result

- The report says the arms differ only in model, so each verdict compares
  the models.
- `changelog` is the primary assertion: does the new model follow the rule as
  often? `fixed` and `works` check that it still does the task.
- `regressed` on a case means the new model is worse on it beyond chance; read
  its traces under the run directory before you switch.
- A trial whose host reports another model than the arm asked for gets status
  `wrong_model` and is left out of the verdicts.
