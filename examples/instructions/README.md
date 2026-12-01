# Instruction file example

**Question:** does a rule added to `AGENTS.md` change what the agent does?

The project is Tally, a one-file word counter with a `CHANGELOG.md` that has
no `## Unreleased` section yet. The committed `AGENTS.md` says nothing about
the changelog; `edits/AGENTS.md` adds a rule to record every change there.
Two cases ask for a fix and a new option without mentioning the changelog,
and check both the change and a new changelog line. `CLAUDE.md` imports
`AGENTS.md`, so Claude Code and Codex read the same file.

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
  Raise `--n`, or make the edit stronger. A strong model may keep a
  changelog unprompted; then both arms pass and no edit can show a gain.
