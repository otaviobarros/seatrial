# MCP server example

**Question:** do clearer tool descriptions make the agent call the right MCP
tool?

The project attaches a `tracker` server, the stub that ships with seatrial,
answering from canned issues. Its two tools both take one string: `search`
matches words in issue text, and `query` takes filters such as
`status:open label:bug`. `server/current.json` describes them as "Search
issues." and "Query issues."; `server/edited.json` says what each one does
and when to use it. One case describes a bug in the user's words and needs
`search`; the other asks for a count by status and label and needs `query`.
Each case checks the agent's first call to the tracker.

Each arm loads one MCP configuration: `current` loads `mcp/current.json` and
`edited` loads `mcp/edited.json`. Both run the same server with a different
response file, so only the descriptions differ.

```sh
uvx seatrial init --example mcp
uvx seatrial compare --base current --head edited --n 10
```

Add `--dry-run` to see the plan and the trial count before you spend quota.
Paths in `mcp/*.json` resolve from the repository root; in a Git repository,
keep the example at its root or prefix the paths.

## Read the result

- `first-call` is the primary assertion: the agent's first call to the
  tracker went to the tool the case needs, with input that tool accepts, such
  as `status:open label:bug` for `query`. A vague description can fail it
  either way: the wrong tool, or the right tool in the wrong syntax. An
  `improved` verdict means the new descriptions raised its pass rate beyond
  chance.
- The search case is the harder one to move: the name `search` alone often
  tells the agent which tool reads free text.
- `answer` checks that the reply names the right issue or count.
- Each trial's evidence under the run directory holds `mcp_calls`: every
  call the agent made to the server, and whether a canned response fit it.
