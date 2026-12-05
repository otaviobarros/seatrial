# seatrial

Keep the package dependency-free: import only the standard library and
`seatrial` modules, and read project facts from the active configuration
(`config.current()`). Project-specific checks belong to the consuming project,
behind `[cases] python_path`; tests never rely on a configuration outside their
disposable project.

- Run the tests from the repository root: `PYTHONPATH=src python3 -B -m unittest discover -s tests -t .`.
  Tests build disposable projects with `tests/support.py`; they make no model calls.
- Read [hosts](docs/hosts.md) before changing an adapter or the `HostAdapter` port,
  and add a recorded sample for every adapter behavior change.
- Keep `cli.py` output and exit codes in step with [agents](docs/agents.md) and
  `command_schema`; agents parse them.
- Keep the command table in [docs/cli.md](docs/cli.md) in step with `build_parser`.
- Write Conventional Commit subjects for users: release-please turns `feat`, `fix`,
  and breaking-change subjects into `CHANGELOG.md` and the next version. Release by
  merging the release PR; it owns the version in `pyproject.toml`, `__init__.py`, and both
  plugin manifests.
- `plugins/seatrial/` is the seatrial plugin and holds the skill, in `skills/seatrial/`. It has
  `.claude-plugin/plugin.json` for Claude Code and the portable
  [Agent Plugins](https://agent-plugins.org) manifest `plugin.json` for Codex and other clients,
  with Codex listing data under `extensions["com.openai"]`. The marketplaces sit at the
  repository root: `.claude-plugin/` and `.agents/plugins/`. Plugin directories scan only
  `plugins/seatrial/`, so keep it to Markdown, JSON, and images. Keep the two manifests' shared fields equal:
  `tests/test_plugins.py` checks them, and CI validates and installs the plugin on both hosts.
- Change `plugins/seatrial/skills/` and `evals/cases/` (or `evals/preregistration.json`) in separate pull
  requests, so neither is tuned to the other. The separation workflow fails a pull request
  that touches both, unless a maintainer adds the label `skill-and-cases-approved`.
