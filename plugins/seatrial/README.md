# seatrial plugin

Prove your coding agent setup helps. This plugin gives your agent the seatrial
skill: ask *"did this change help?"* and it tests your `AGENTS.md`, skills, MCP
tools, or model on the real agent CLI, grades every run with Python code, and
gives you a statistical verdict you can gate merges on.

## Install

Claude Code:

```sh
claude plugin marketplace add seatrial-sh/seatrial
claude plugin install seatrial@seatrial
```

Codex:

```sh
codex plugin marketplace add seatrial-sh/seatrial
codex plugin add seatrial@seatrial
```

The skill runs the seatrial command-line tool. Install it as the
[seatrial README](https://github.com/seatrial-sh/seatrial#quick-start) describes.

## Use it

Open your agent in your repository and ask:

```text
Set up seatrial in this repo and tell me whether our agent setup actually helps.
```

After any edit to a skill, `AGENTS.md`, an MCP server, or a model, ask
*"Did my change help?"* The agent shows the trial plan and cost, and waits for
your approval before spending anything.

Docs, method, and source: <https://github.com/seatrial-sh/seatrial>. MIT license.
