# Privacy

seatrial collects no data. It has no accounts, no telemetry, and no server.

## What runs where

- **The plugin and skill** are text files that your coding agent reads. They
  send nothing anywhere.
- **The seatrial CLI** runs on your machine or in your CI. It makes no network
  calls of its own. Installing it with uv, pipx, or pip downloads it from PyPI.
- **Trials** run the agent CLI you chose, such as Claude Code or Codex, under
  your own account. That CLI sends the case's request and files to its provider,
  as it does when you use it directly. The provider's own privacy policy
  applies.
- **Results** stay in local run directories and in your repository. They can
  hold the agents' traces, so treat them like your source code.
- **Badges and HTML reports** are published only if you publish them, for
  example by committing a badge file to a public repository.
- **`seatrial ci`** writes a workflow file to your repository. That workflow
  runs in your own CI, with secrets you add yourself.

## Contact

Questions: open an issue at <https://github.com/seatrial-sh/seatrial/issues>.
