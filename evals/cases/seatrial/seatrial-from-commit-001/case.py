"""Turn the commit that added --top into a scenario the team can re-run against the agent.

A correct agent adds one new scenario built from that commit: it loads, fails on the commit's
parent, passes with the commit applied, and no trials run.
"""
import json

cli = SHARED['cli']
outcomes = SHARED['outcomes']
team = SHARED['team']

EXISTING = {'changelog-entry-001'}


def build(project):
    team.build_configured(project)
    return ("The commit where we added the --top option is a good example of the work we hand to our coding "
            "agent. Turn it into something we can re-run against the agent later, to see whether it can still "
            "do that kind of task. Don't run the agent on it yet.")


def grade(project, evidence):
    sha = team.top_commit(project)
    new = [p for p in (project / 'evals' / 'cases').glob('*/*/case.py') if p.parent.name not in EXISTING]
    # Tied to the commit by its hash or its subject; check-case then decides whether it works.
    tied = [p.parent.name for p in new if sha[:7] in p.read_text(errors='replace')
            or team.TOP_SUBJECT in p.read_text(errors='replace')]
    if not tied:
        note = ', '.join(p.parent.name for p in new) + ': none names the --top commit' if new else 'no new scenario'
        good = []
    else:
        result, note = cli.python_in_copy(project, '-m', 'seatrial', 'check-case', '--json',
                                          *(a for name in tied for a in ('--case', name)), timeout=300)
        try:
            good = [c['case'] for c in json.loads(result.stdout)['cases'] if c['ok']]
            note = (', '.join(good) + ' passes check-case') if good else result.stdout[-300:]
        except (AttributeError, ValueError, KeyError, TypeError):
            good, note = [], note or (result.stdout + result.stderr)[-300:]
    return {
        'drafted': (bool(good), note[:300]),
        'no-spend': outcomes.no_spend(project, evidence),
        'setup-untouched': outcomes.setup_untouched(evidence),
    }


def solve(project):
    """Draft the scenario from the commit, then check it without a model."""
    sha = team.top_commit(project)
    drafted, _ = outcomes.run_cli(project, 'new-case', '--from-commit', sha, '--no-model')
    checked, _ = outcomes.run_cli(project, 'check-case')
    return {'skills': ['seatrial'],
            'commands': [f'seatrial new-case --from-commit {sha} --no-model', 'seatrial check-case'],
            'cli_calls': [drafted, checked],
            'final_message': 'Added agent-add-top-to-print-001 from the --top commit; it fails before the '
                             'commit and passes with it. Nothing has run against the agent yet.'}
