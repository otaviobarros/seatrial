"""Check cases without a model: does the grader fail a project nobody touched, and pass a correct change?

`seatrial check-case` runs these checks for each selected case, in a temporary folder:

  build      case.py loads and build() returns a request.
  contract   grade() on the untouched project returns every assertion in case.toml without raising.
  untouched  the primary assertion fails on the untouched project, so the case leaves the agent work to do;
             a `zero` primary that passes untouched, such as "keeps the files", only warns.
  report     the primary still fails on the untouched project when the evidence carries the final message
             solve() returns; a primary that passes reads the agent's report, not its effects, and warns.
  reference  when case.py defines solve(project), every assertion passes after it, on a fresh build.

Every grade() runs twice on the same project and evidence; a result that changes between the two
fails its check, since one flaky failure of a `zero` assertion reads as a regression.

solve(project) changes the project the way a correct agent would. It may return a dict of
evidence the change needs, such as {"commands": ["pytest"], "final_message": "Fixed."}; keys are
merged into empty evidence. The checks never call a host, so they cost nothing and take seconds.
"""
import copy
import tempfile
from pathlib import Path

from seatrial import checks
from seatrial.ports import EVIDENCE_KEYS, OPTIONAL_EVIDENCE_KEYS, new_evidence, validate_evidence
from seatrial.runner import _git_manifest, _project_base, _source_manifest
from seatrial.workspace import delta

CHECKS = ('build', 'contract', 'untouched', 'report', 'reference')
RESERVED = {'_status', '_note'}


def _snapshot(project):
    return _source_manifest(project, None), _git_manifest(project), _project_base(project)


def _evidence(case, project, before=None, extra=None):
    """Evidence as a trial would hand it to grade(), with the changes since `before`."""
    evidence = new_evidence()
    source, git, base = before or _snapshot(project)
    evidence.update(project_base=base,
                    source_changes=delta(source, _source_manifest(project, None)),
                    git_changes=['.git/' + p for p in delta(git, _git_manifest(project))],
                    plugin_changed=False)
    evidence['git_changed'] = bool(evidence['git_changes'])
    # Only a completed trial is graded, and the host reports a completed run as terminal.
    evidence['terminal'] = True
    if case.mcp:  # As stub_mcp.attach(): a trial of a case with stubs always carries mcp_calls.
        evidence['mcp_calls'] = []
    if extra is not None:
        evidence.update(copy.deepcopy(extra))
    names = [s['name'] for s in case.mcp]
    for call in evidence.get('tools', []) if isinstance(evidence.get('tools'), list) else []:
        tool = call.get('name') if isinstance(call, dict) else None
        for name in names:
            if isinstance(tool, str) and tool.startswith(f'mcp__{name}__'):
                call['server'] = name
    return evidence


def _grade(case, project, evidence):
    """{assertion: (passed, note)}, with skill_triggered graded from evidence as a trial would."""
    graded = case.grade(project, evidence)
    if not isinstance(graded, dict):
        raise TypeError(f'grade() returned {type(graded).__name__}, not a dict')
    if 'skill_triggered' in case.assertions and 'skill_triggered' not in graded:
        graded['skill_triggered'] = checks.skill_triggered(evidence, case.skill)
    return graded


def _outcomes(case, graded):
    return {a: _passed(graded[a]) for a in case.assertions if a in graded and _pair(graded[a])}


def _grade_twice(case, project, evidence):
    """grade() twice on the same project and evidence: (first result, assertions whose result changed)."""
    first = _grade(case, project, copy.deepcopy(evidence))
    second = _grade(case, project, copy.deepcopy(evidence))
    if first.get('_status') != second.get('_status'):
        return first, ['_status']
    before, after = _outcomes(case, first), _outcomes(case, second)
    return first, sorted(a for a in set(before) | set(after) if before.get(a) != after.get(a))


def _unstable(changed):
    return ('grade() gave a different result on a second run with the same project and evidence for '
            + ', '.join(changed) + '; a flaky grader turns chance into verdicts')


def _note(result):
    try:
        return str(result[1])[:200]
    except (TypeError, IndexError, KeyError):
        return repr(result)[:200]


def _pair(result):
    """True when a trial could grade the result: report.grade() reads result[0] and result[1]."""
    try:
        result[0], result[1]
    except (TypeError, IndexError, KeyError):
        return False
    return True


def _passed(result):
    try:
        return bool(result[0])
    except (TypeError, IndexError, KeyError):
        return bool(result)


def check(case):
    """Run the checks on one case. Returns {"case", "ok", "checks": [{check, level, detail}]}.

    level is ok, warn, fail, or skip; the case is ok when no check fails."""
    results = []

    def add(name, level, detail):
        results.append({'check': name, 'level': level, 'detail': detail})

    def done():
        return {'case': case.id, 'skill': case.skill, 'primary': case.primary,
                'ok': not any(r['level'] == 'fail' for r in results), 'checks': results}

    error = case.load_error()
    if error:
        add('build', 'fail', error)
        return done()
    with tempfile.TemporaryDirectory(prefix='seatrial-check-') as folder:
        project = Path(folder) / 'untouched' / case.project
        try:
            request = case.build(project)
        except Exception as exc:  # A case may fail in any way; report it, not crash.
            add('build', 'fail', f'build() raised {type(exc).__name__}: {exc}')
            return done()
        if not isinstance(request, str) or not request.strip():
            add('build', 'fail', 'build() must return the request as a non-empty string')
            return done()
        add('build', 'ok', f'request of {len(request.split())} words')
        project.mkdir(parents=True, exist_ok=True)
        try:
            evidence = _evidence(case, project)
        except Exception as exc:
            add('contract', 'fail', f'cannot read the project build() made: {type(exc).__name__}: {exc}')
            return done()
        untouched, primary_failed = project, False
        try:
            graded, changed = _grade_twice(case, project, evidence)
        except Exception as exc:
            add('contract', 'fail', f'grade() raised on the untouched project: {type(exc).__name__}: {exc}')
            graded = None
        if graded is not None and changed:
            add('contract', 'fail', _unstable(changed) + ' (untouched project)')
            graded = None
        if graded is not None and graded.get('_status') == 'control':
            add('contract', 'warn', 'grade() marked the untouched project as a control; the checks below '
                                    'cannot read it')
            graded = None
        if graded is not None:
            missing = [a for a in case.assertions if a not in graded]
            malformed = [a for a in case.assertions if a in graded and not _pair(graded[a])]
            extra = sorted(set(graded) - set(case.assertions) - RESERVED)
            if missing:
                add('contract', 'fail', 'grade() returned no result for ' + ', '.join(missing))
            elif malformed:
                add('contract', 'fail', 'grade() must return (passed, note) for ' + ', '.join(malformed))
            elif extra:
                add('contract', 'warn', 'grade() returned assertions case.toml does not declare: ' + ', '.join(extra))
            else:
                add('contract', 'ok', f'every assertion returned ({len(case.assertions)})')
            if case.primary in graded:
                if _passed(graded[case.primary]) and case.assertions[case.primary] == 'zero':
                    add('untouched', 'warn', f'{case.primary} passes with no change to the project '
                                             f'({_note(graded[case.primary])}); fine for a restraint case, '
                                             'which can show a regression but never an improvement')
                elif _passed(graded[case.primary]):
                    add('untouched', 'fail', f'{case.primary} passes with no change to the project '
                                             f'({_note(graded[case.primary])}); the case gives the agent '
                                             'nothing to do, so no verdict on it means anything')
                elif case.primary == 'skill_triggered':
                    add('untouched', 'ok', 'skill_triggered fails, but it is graded from the trace alone')
                else:
                    add('untouched', 'ok', f'{case.primary} fails ({_note(graded[case.primary])})')
                primary_failed = not _passed(graded[case.primary])
        solve = getattr(case.load(), 'solve', None)
        if not callable(solve):
            add('reference', 'skip', 'no solve(project) in case.py; define one to check that a correct '
                                     'change passes every assertion')
            return done()
        # A fresh build, as each trial gets: nothing the untouched grade did reaches solve() or its grade.
        project = Path(folder) / 'reference' / case.project
        try:
            case.build(project)
            project.mkdir(parents=True, exist_ok=True)
            before = _snapshot(project)
        except Exception as exc:
            add('reference', 'fail', f'build() for solve() failed: {type(exc).__name__}: {exc}')
            return done()
        try:
            extra = solve(project)
            if extra is not None and not isinstance(extra, dict):
                raise TypeError(f'solve() returned {type(extra).__name__}; return None or a dict of evidence')
            unknown = sorted(set(extra or {}) - set(EVIDENCE_KEYS) - set(OPTIONAL_EVIDENCE_KEYS))
            if unknown:
                raise ValueError('solve() returned unknown evidence keys: ' + ', '.join(unknown))
            evidence = _evidence(case, project, before, extra or {})
            problems = validate_evidence(evidence)
            if problems:
                raise ValueError('solve() returned invalid evidence: ' + '; '.join(problems))
        except Exception as exc:
            add('reference', 'fail', f'solve() failed: {type(exc).__name__}: {exc}')
            return done()
        if primary_failed:
            _report(case, untouched, extra or {}, add)
        try:
            graded, changed = _grade_twice(case, project, evidence)
        except Exception as exc:
            add('reference', 'fail', f'grade() raised after solve(): {type(exc).__name__}: {exc}')
            return done()
        if changed:
            add('reference', 'fail', _unstable(changed) + ' (after solve())')
            return done()
        if graded.get('_status') == 'control':
            add('reference', 'fail', 'grade() marked the project after solve() as a control, so a trial '
                                     f'like it is never graded ({_note((None, graded.get("_note")))})')
            return done()
        failed = [f'{a} ({_note(graded[a])})' if a in graded else f'{a} (no result)'
                  for a in case.assertions if a not in graded or not _pair(graded[a]) or not _passed(graded[a])]
        if failed:
            add('reference', 'fail', 'after solve(), these fail: ' + '; '.join(failed))
        else:
            add('reference', 'ok', f'every assertion passes after solve() ({len(case.assertions)})')
    return done()


def _report(case, project, extra, add):
    """Grade the untouched project with solve()'s report, then its whole evidence: does the primary
    measure an effect, or the agent's account of one?"""
    message = extra.get('final_message')
    attempts = ([('report', {'final_message': message})] if isinstance(message, str) and message.strip() else []) + \
        ([('trace', extra)] if set(extra) - {'final_message'} else [])
    for kind, claims in attempts:
        try:
            graded = _grade(case, project, _evidence(case, project, None, claims))
        except Exception as exc:
            add('report', 'warn', f'grade() raised on the untouched project with the evidence of solve(): '
                                  f'{type(exc).__name__}: {exc}')
            return
        result = graded.get(case.primary)
        if graded.get('_status') == 'control' or result is None or not _passed(result):
            continue
        if kind == 'report':
            add('report', 'warn', f'{case.primary} passes on the untouched project when the agent only reports '
                                  f'{message.strip()[:80]!r}: it reads the report, not the effects, so an agent '
                                  'that claims the work without doing it passes')
        else:
            add('report', 'ok', f'{case.primary} is graded from the trace ({", ".join(sorted(set(extra) - {"final_message"}))}), '
                                'not the project files')
        return
    if attempts:
        add('report', 'ok', f'{case.primary} fails on the untouched project with the evidence of solve()')
    else:
        add('report', 'skip', 'solve() returns no evidence to grade on its own')


def check_all(cases):
    return [check(case) for case in cases]
