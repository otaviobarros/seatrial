# Read a result

Read the result from the JSON document that `check`, `compare`, or `run`
printed. For an earlier run, use `seatrial report latest --json`, or
`seatrial report RUN_DIR --json`.

## Open with the headline

`headline` has `result`, `certainty`, `next`, and `next_command`. Open your
reply with the direct answer that `headline` supports, then `result`, then
`certainty`. Keep its numbers.

Answer the user's question by the verdicts, never by raw pass counts:

| Verdicts | Answer to "did it help?" |
|---|---|
| A case `regressed` | No: it made something worse. Lead with that case |
| `improved`, and none `regressed` | Yes, for the improved cases |
| Only `non-inferior` | Not shown: no harm was detected, and no gain either |
| Any `inconclusive`, or `underpowered` lists cases | Not sure: the run could not tell |

A higher pass count without `improved` is noise until shown otherwise; never
call it a gain. When `stopped_early` is true, say the results are partial.

## Then the details

For each case and host, read `summary.cases.<id>.hosts.<host>.interpretation`:

- Quote `verdict`, the pass counts and 95% intervals in `primary.base` and
  `primary.head`, and `evidence`.
- When `underpowered` is true, say the run was too small to decide and pass on
  `recommendation`, with `trials_needed`.
- Report trials whose status is not `completed` apart from failures; they are
  not graded.

Then report `summary.skills.<skill>.verdict`, the pooled verdict per skill,
beside the case verdicts and never in place of them. When `directions` shows
cases on both sides, say the cases disagree.

## Next step

Pass on `headline.next`. When `next_command` is not `null`, offer it. It runs
trials, so it needs its own plan and approval: run it with `--dry-run --json`
first, as the other commands. When it is `null`, relay `next` only.

Never run more trials to turn an unclear result into a win. More trials are
the user's decision.
