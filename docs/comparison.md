# How seatrial compares

Other tools evaluate agents too. This table reflects their public documentation
in December 2026.

| | seatrial | [`agent-eval-loop`](https://github.com/relai-ai/agent-eval-loop) | [`claude plugin eval`](https://code.claude.com/docs/en/plugin-evals) | [promptfoo](https://www.promptfoo.dev/docs/guides/test-agent-skills/) | [Inspect](https://inspect.aisi.org.uk) + [inspect_swe](https://meridianlabs-ai.github.io/inspect_swe) |
|---|---|---|---|---|---|
| Agents | Claude Code and Codex CLIs; others through an adapter | Claude Code, Codex, OpenHands, or custom agents (via Harbor or your own runner) | Claude Code | Claude Agent SDK, Codex SDK, OpenCode SDK | Claude Code and Codex CLI as Inspect agents, with any model |
| Compares | Two setups that differ in skills, instruction files, MCP servers, or model, at Git revisions including uncommitted edits; or a revision against no setup | Coding agent setups (models, instruction files, skills) and custom AI agents; includes an `improve` loop that edits setup or code on a branch | The plugin loaded against no plugin | Skill versions in separate fixture folders, side by side | Models and agents on a task set |
| Grading | Your Python code over files, Git state, commands, MCP calls, and the final message | Hidden tests and process checks plus LLM code-review judges (Solved, Merge-ready, Codebase fit, Trustworthy) | Regex, tool use, and file checks, plus model-judged rubrics | Assertions such as skill used, custom JavaScript, plus model-graded | Code or model scorers |
| Statistics | Fisher exact test per assertion and a verdict per case and agent, with Wilson and effect-size intervals, Holm or Benjamini-Hochberg correction, sequential stopping, a pooled verdict per skill, cost tests, and an A/A noise floor | Reported with run-to-run noise/uncertainty; keeps improvements that clear noise | Three runs per case by default, mean scores against a threshold | `--repeat`; no significance test | Metrics such as accuracy and standard error |
| Isolation | Fresh Git project per trial, filtered environment, flags skills from outside the plugin | Containerized Harbor workspaces (Docker or Podman) or your own runner | Fresh home, working folder, and config per run | A `working_dir` per provider | Docker sandbox |
| Runtime | Python 3.11+ standard library; no dependencies | Python 3.11+, `uv`, container engine (Docker/Podman), plus judge model calls | Built into Claude Code 2.1.269+ | Node and the agent SDK packages | Python packages; Docker for the sandbox |

Choose **seatrial** to gate coding-agent setup changes (skills, `AGENTS.md` /
`CLAUDE.md`, MCP tool descriptions, or models) on the real CLIs with
zero-Docker local isolation, deterministic code grading, statistical PR gates,
and no LLM-judge fees. Choose **agent-eval-loop** when you want an autonomous
discover-eval-improve loop with Harbor containers and LLM code-review judges for
both coding setups and custom AI agents you build. Choose `claude plugin eval`
to check that a plugin helps compared with no plugin inside Claude Code. Choose
promptfoo when your evals already live in promptfoo or need model-graded
rubrics. Choose Inspect for benchmark-scale runs in sandboxes or across many
models.
