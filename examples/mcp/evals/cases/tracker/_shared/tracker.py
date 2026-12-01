"""Checks shared by the tracker cases."""
from seatrial.checks import tool_calls

PREFIX = 'mcp__tracker__'


def first_call(evidence, tool, matching):
    """(passed, note): the agent's first call to the tracker server is `tool`, with input that fits `matching`."""
    calls = [c for c in evidence.get('tools', []) if c['name'].startswith(PREFIX)]
    if not calls:
        return False, 'no call to the tracker'
    first = calls[0]
    ok = first['name'] == PREFIX + tool and bool(tool_calls({'tools': [first]}, first['name'], matching))
    return ok, f"first call {first['name'].removeprefix(PREFIX)} {first['input']}"[:200]
