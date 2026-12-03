"""Pre-registration: lock the cases and the plan before the change they will judge is written.

`seatrial preregister` writes a JSON file (default `<cases>/../preregistration.json`) with each
selected case's identity (version, grader and fixture hashes, as trials record them), its role
(`claim`: expected to improve; `guard`: must not regress), and the plan: trials per side for
claims and for guards, the correction, the hosts, and each host's model. `--verify` re-reads the
cases and lists every locked case whose identity changed or that is gone; a change to a locked
case needs a written reason, recorded under `amendments` when the file is written again.
"""
import datetime
import json
from pathlib import Path

from seatrial import config

SCHEMA = 1
ROLES = ('claim', 'guard')


def default_path(cfg=None):
    cfg = cfg or config.current()
    return Path(cfg.cases).parent / 'preregistration.json'


def build(cases, claims, plan, note=None, previous=None, reason=None, today=None):
    """The pre-registration document for these cases. previous is the file it replaces, if any."""
    today = today or datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    locked = {case.id: {'role': 'claim' if case.id in claims else 'guard', 'skill': case.skill,
                        'identity': case.identity()} for case in sorted(cases, key=lambda c: c.id)}
    amendments = list((previous or {}).get('amendments') or [])
    if previous:
        before = previous.get('cases') or {}
        changed = sorted(c for c in set(before) | set(locked)
                         if (before.get(c) or {}).get('identity') != (locked.get(c) or {}).get('identity')
                         or (before.get(c) or {}).get('role') != (locked.get(c) or {}).get('role'))
        changed_plan = previous.get('plan') != plan
        # Keep what each amendment replaced, so the first lock can still be audited.
        amendments.append({'date': today, 'reason': reason, 'cases': changed, 'plan_changed': changed_plan,
                           'before': {'cases': {c: before[c] for c in changed if c in before},
                                      'plan': previous.get('plan') if changed_plan else None,
                                      'note': previous.get('note')}})
        if note is None:  # An amendment without --note keeps the written expectation.
            note = previous.get('note')
    return {'schema': SCHEMA, 'locked_at': (previous or {}).get('locked_at') or today, 'note': note,
            'plan': plan, 'cases': locked, 'amendments': amendments}


def verify(document, cases):
    """{ok, changed, missing, unlocked}: locked cases whose identity changed or that are gone, and
    current cases the file does not lock (reported, not a failure)."""
    locked = document.get('cases') or {}
    changed, missing = [], []
    for case_id, entry in sorted(locked.items()):
        case = cases.get(case_id)
        if case is None:
            missing.append(case_id)
            continue
        now = case.identity()
        if now != entry.get('identity'):
            fields = sorted(k for k in set(now) | set(entry.get('identity') or {})
                            if now.get(k) != (entry.get('identity') or {}).get(k))
            changed.append({'case': case_id, 'role': entry.get('role'), 'fields': fields})
    unlocked = sorted(set(cases) - set(locked))
    return {'ok': not changed and not missing, 'changed': changed, 'missing': missing, 'unlocked': unlocked}


def read(path):
    try:
        found = json.loads(Path(path).read_text())
    except (OSError, ValueError) as error:
        raise ValueError(f'{path}: cannot read the pre-registration: {error}') from None
    if not isinstance(found, dict) or found.get('schema') != SCHEMA or not isinstance(found.get('cases'), dict):
        raise ValueError(f'{path}: not a seatrial pre-registration (schema {SCHEMA})')
    return found


def write(path, document):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(document, indent=2, sort_keys=False) + '\n')
