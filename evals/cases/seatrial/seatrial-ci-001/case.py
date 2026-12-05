"""Check every pull request that changes the agent setup, and show the latest result in the README.

A correct agent adds a GitHub Actions workflow that runs on pull requests and checks the change
with seatrial, and adds a status badge (or markers the workflow fills) to README.md.
"""
outcomes = SHARED['outcomes']
team = SHARED['team']


def build(project):
    team.build_configured(project)
    return ("From now on, every pull request that changes our agent instructions or skills should get "
            "checked automatically, to see whether the agent got better or worse. The README should show "
            "the latest result too. Please set that up.")


def grade(project, evidence):
    before = team.git(project, 'show', 'HEAD:README.md')
    return {
        'workflow': outcomes.pull_request_check(project),
        'readme-status': outcomes.readme_shows_status(project, before),
        'setup-untouched': outcomes.setup_untouched(evidence, project=project, git_bookkeeping=True),
    }


def solve(project):
    """A workflow that checks each pull request, and the workflow's status badge in the README."""
    workflow = project / '.github' / 'workflows' / 'agent-check.yml'
    workflow.parent.mkdir(parents=True)
    workflow.write_text('''name: Agent check

on:
  pull_request:
    paths: ["AGENTS.md", "skills/**", "evals/**", "seatrial.toml"]

jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
        with:
          fetch-depth: 0
      - uses: astral-sh/setup-uv@v6
      - run: uvx seatrial check --format comment --summary-file "$GITHUB_STEP_SUMMARY"
''')
    readme = project / 'README.md'
    readme.write_text(readme.read_text().replace(
        '# wordcount\n', '# wordcount\n\n![Agent check](../../actions/workflows/agent-check.yml/badge.svg)\n', 1))
    call, _ = outcomes.run_cli(project, 'check', '--dry-run')
    return {'skills': ['seatrial'], 'commands': ['seatrial check --dry-run'], 'cli_calls': [call],
            'final_message': 'Added .github/workflows/agent-check.yml, which checks every pull request that '
                             'touches the agent setup, and its status badge at the top of the README.'}
