# Instruction file example

**Question:** does an edit to `AGENTS.md` make the agent follow a rule it tends to miss?

The project is Tally, a one-file word counter. `AGENTS.md` says "We keep a
changelog", and agents often fix a bug without adding a changelog line.
`edits/AGENTS.md` rewrites the rule as an instruction. Two cases ask for a fix
and a new option without mentioning the changelog, and check both the change
and the changelog line. `CLAUDE.md` imports `AGENTS.md`, so Claude Code and
Codex read the same rule.

The `current` arm mounts the committed `AGENTS.md`; the `edited` arm mounts
the file in your working tree.

```sh
uvx seatrial init --example instructions
git init -q && git add -A && git commit -qm "Current instructions"
cp edits/AGENTS.md AGENTS.md
uvx seatrial compare --base current --head edited --n 10
```

Add `--dry-run` to see the plan and the trial count before you spend quota.

## Read the result

- `changelog` is the primary assertion. An `improved` verdict on a case means
  the edit raised its pass rate beyond chance.
- `fixed` and `works` check that the agent still does the task. A
  `regressed` verdict there means the edit costs more than it gains.
- `non-inferior (not significant)` means the run cannot tell the files apart.
  Raise `--n`, or make the edit stronger.
