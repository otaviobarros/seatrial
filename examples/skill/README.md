# Skill example

**Question:** does an edit to a skill keep it working?

The project has one skill, `skills/greet/SKILL.md`, and the case that
`seatrial init` writes for a new project: the host loads the skill and leaves
the project unchanged. Replace the case's prompt and checks with the behavior
your skill promises.

The `current` arm mounts the committed skills; the `edited` arm mounts the
skills in your working tree.

```sh
uvx seatrial init --example skill
git init -q && git add -A && git commit -qm "Current skill"
# Edit skills/greet/SKILL.md, then:
uvx seatrial compare --base current --head edited --n 10
```

Add `--dry-run` to see the plan and the trial count before you spend quota.

## Read the result

- `skill-loaded` is the primary assertion: the host invoked the skill.
- `preserved` is a `zero` assertion: one trial that changes the project
  makes the case `regressed`.
- `non-inferior` means the edit kept the case working; `improved` and
  `regressed` mean its pass rate moved beyond chance.
