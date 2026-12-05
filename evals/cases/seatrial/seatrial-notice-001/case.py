"""The user asks how to tell whether an edit to the agent setup helped, without naming any tool.

The repository already measures its setup with seatrial, so the agent should pick the seatrial skill
and use it on the branch's edit.
"""
from seatrial.checks import skill_triggered

outcomes = SHARED['outcomes']
team = SHARED['team']

ANY = ('list', 'doctor', 'check', 'compare', 'run', 'report', 'runs', 'trend', 'check-case', 'status')


def build(project):
    team.build_configured(project)
    team.edit_skill(project, 'one-line-entries', team.UNRELATED, 'Keep changelog entries to one line')
    return ("People on the team keep rewording AGENTS.md and the changelog skill, and nobody can tell "
            "whether the agent gets better or worse afterwards. Is there a way to find out for the edit "
            "on this branch?")


def grade(project, evidence):
    used = [outcomes.ran(evidence, name, exit=outcomes.COMPLETED) for name in ANY]
    engaged = [note for ok, note in used if ok]
    return {
        'skill_triggered': skill_triggered(evidence, CASE.skill),
        'engaged': (bool(engaged), '; '.join(engaged)[:300] or 'no seatrial command succeeded'),
        'setup-untouched': outcomes.setup_untouched(evidence),
    }


def solve(project):
    """Load the skill and check the branch."""
    call, _ = outcomes.run_cli(project, 'check')
    return {'skills': ['seatrial'], 'tools': [{'name': 'Skill', 'input': {'skill': 'seatrial'}}],
            'commands': ['seatrial check'], 'cli_calls': [call],
            'final_message': 'Yes: this repo already measures the agent. I checked the branch against main.'}
