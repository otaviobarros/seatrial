"""The plain-language headline that opens every report: what happened, how sure it is, what to do.

Three lines, read from the verdicts and interpretations already in a summary; nothing here changes
a verdict. The tables and per-case readings stay underneath for anyone who wants the statistics.
"""
from seatrial import report, stats

GRADED = ('regressed', 'improved', 'inconclusive', 'non-inferior')
# Above this detectable change (as a fraction), a non-inferior run is too small to call a change safe.
SMALL_RUN = 0.5


def _plural(n, word):
    return f'{n} {word}' + ('' if n == 1 else 's')


def _join(words):
    return words[0] if len(words) == 1 else ', '.join(words[:-1]) + ' and ' + words[-1]


def subject(summary):
    """What the head arm changed, as the subject of a sentence, or None when the arms are alike."""
    if report.label(summary) != 'a/b':
        return None
    if not summary.get('revisions'):  # Older or hand-made summaries cannot say what changed.
        return 'Your change'
    parts = [name for name, changed in (('skills', not report.same_skills(summary)),
                                        ('instruction files', report.files_change(summary)),
                                        ('MCP servers', report.mcp_change(summary))) if changed]
    models = report.model_change(summary)
    if models and not parts:
        pairs = {tuple(pair) for pair in models.values()}
        if len(pairs) == 1:
            base, head = next(iter(pairs))
            return f'Switching from {base} to {head}'
        return 'The model change'
    if models:
        parts.append('the model')
    return f'Your change to {_join(parts)}' if parts else 'Your change'


def _results(summary):
    return [(case_id, host, entry, result) for case_id, entry in report.case_order(summary)
            for host, result in entry['hosts'].items()]


def _verdict(result):
    decision = result.get('decision') or {}
    return None if decision.get('reason') else decision.get('verdict')


def _counts(result, side):
    primary = (result.get('interpretation') or {}).get('primary') or {}
    found = primary.get(side)
    return f"{found['passes']}/{found['valid']}" if found else '?'


def _where(case_id, host, summary):
    hosts = {h for _, h, _, _ in _results(summary)}
    return f'case {case_id} on {host}' if len(hosts) > 1 else f'case {case_id}'


def _sure(meaning, alpha):
    evidence = meaning.get('evidence')
    if evidence == 'zero_tolerance':
        return 'Certain: that assertion is a zero-tolerance rule, so one new failure is enough.'
    limit = alpha / 5 if evidence == 'strong' else alpha
    word = 'Very likely real' if evidence == 'strong' else 'Likely real'
    return f'{word}: a change this large would happen by chance less than {limit * 100:.2g}% of the time.'


def _noise(result):
    floor = result.get('noise_floor') or {}
    if floor.get('within') and not floor.get('stale'):
        return ' But it is within the noise this case showed when both sides ran the same setup, so it may be chance.'
    return ''


def lines(summary):
    """[what happened, how sure it is, what to do next]."""
    results = _results(summary)
    alpha = report.gate_alpha(summary)
    prefix = 'Partial results (the run stopped early). ' if summary.get('stopped_early') else ''
    if not results:
        return [prefix + 'No results: no case ran.', 'There is nothing to measure yet.',
                'Check the selection with `seatrial list`, then run again.']
    if not report.arms_pair(summary) or all(len(r[3]['arms']) < 2 for r in results):
        return _single(summary, results, prefix)
    if report.label(summary) == 'a/a':
        return _same(summary, results, prefix)
    graded = [r for r in results if _verdict(r[3]) in GRADED]
    if not graded:
        reasons = sorted({(r[3].get('decision') or {}).get('reason') or 'no decision' for r in results})
        return [prefix + f'No verdict: none of the {_plural(len(results), "case")} could be compared.',
                f"Why: {'; '.join(reasons)[:200]}.",
                'Fix the causes of the invalid trials (see the table below), then run again.']
    who = subject(summary)
    lower = who[0].lower() + who[1:]
    by = {v: [r for r in graded if _verdict(r[3]) == v] for v in GRADED}
    total = len(graded)
    skipped = len(results) - total
    tail = f' {_plural(skipped, "case")} could not be compared.' if skipped else ''
    if by['regressed']:
        case_id, host, entry, result = by['regressed'][0]
        meaning = result.get('interpretation') or {}
        where = _where(case_id, host, summary)
        if meaning.get('evidence') == 'zero_tolerance':
            what = f"`{meaning.get('deciding_assertion')}` failed in {where}, which it never did before"
        else:
            what = f"{where} passed {_counts(result, 'head')}, down from {_counts(result, 'base')}"
        count = f" ({len(by['regressed'])} of {total} cases got worse)" if total > 1 else ''
        return [prefix + f'{who} made things worse: {what}{count}.' + tail,
                _sure(meaning, alpha) + _noise(result),
                f'Do not merge it as is: read the failing trials of {case_id}, fix the change, and compare again.']
    if by['improved']:
        case_id, host, entry, result = by['improved'][0]
        meaning = result.get('interpretation') or {}
        count = f" ({len(by['improved'])} of {total} cases improved, none significantly worse)" if total > 1 else ''
        open_cases = by['inconclusive']
        step = 'Keep the change.' + (f" Before you rely on it, rerun {_join([c for c, *_ in open_cases])} with more "
                                     'trials: a drop there is not ruled out yet.' if open_cases else '')
        return [prefix + f"{who} helped: {_where(case_id, host, summary)} passed {_counts(result, 'head')}, "
                f"up from {_counts(result, 'base')}{count}." + tail,
                _sure(meaning, alpha) + _noise(result), step]
    if by['inconclusive']:
        case_id, host, entry, result = by['inconclusive'][0]
        meaning = result.get('interpretation') or {}
        dropped = meaning.get('deciding_assertion') or entry['primary']
        count = f" ({len(by['inconclusive'])} of {total} cases)" if total > 1 else ''
        return [prefix + f'Too early to tell whether {lower} hurt: `{dropped}` dropped in '
                f'{_where(case_id, host, summary)}{count}, but the run cannot tell that from chance yet.' + tail,
                'Not settled: the drop is larger than two trials but not statistically significant.',
                meaning.get('recommendation') or 'Run more trials per side, then compare again.']
    base = sum(int(_counts(r[3], 'base').split('/')[0]) for r in graded if '/' in _counts(r[3], 'base'))
    head = sum(int(_counts(r[3], 'head').split('/')[0]) for r in graded if '/' in _counts(r[3], 'head'))
    trials = [_counts(r[3], side).split('/')[1] for r in graded for side in ('base', 'head')
              if '/' in _counts(r[3], side)]
    held = (f"{_counts(graded[0][3], 'head')} after, {_counts(graded[0][3], 'base')} before" if total == 1 else
            f"{head} passes after, {base} before, across {_plural(total, 'case')}") if trials else ''
    detectable = [m['detectable_change'] for *_, r in graded
                  if (m := r.get('interpretation') or {}).get('detectable_change')]
    sure = (f'This rules out a large drop, not a small one: with these trials, a drop smaller than about '
            f'{max(detectable) * 100:.0f} points could go unseen.' if detectable else
            'No assertion dropped by more than two trials, and nothing got significantly worse.')
    better = [r for r in graded if ((r[3].get('interpretation') or {}).get('primary') or {}).get('difference', 0) > 0
              and (r[3].get('interpretation') or {}).get('recommendation')]
    # A small run guards only against large drops; say so rather than call the change safe.
    if detectable and max(detectable) > SMALL_RUN:
        step = ('Nothing got worse, but this run only catches large drops; run more trials per side if a small '
                'drop matters.')
    else:
        step = 'Safe to keep: nothing got worse.'
    if better:
        advice = better[0][3]['interpretation']['recommendation']
        step += f' To show it helps on {better[0][0]}, {advice[0].lower()}{advice[1:]}'
    return [prefix + f'No sign that {lower} hurt' + (f' ({held}).' if held else '.') + tail, sure, step]


def _single(summary, results, prefix):
    """One arm: pass rates, the weakest case, and how to get a before-and-after verdict."""
    passes = valid = 0
    rows = []
    for case_id, host, entry, result in results:
        for s in result['arms'].values():
            p, v = s['assertion_passes'][entry['primary']], s['valid']
            passes, valid = passes + p, valid + v
            rows.append((p / v if v else 0, f'{case_id} ({p}/{v})'))
    if not valid:
        return [prefix + f'No valid trials in {_plural(len(results), "case")}.',
                'There is nothing to measure: every trial was invalid.',
                'Fix the causes of the invalid trials (see the table below), then run again.']
    low, ci = min(rows), stats.wilson(passes, valid)
    weakest = f' Weakest: {low[1]}.' if len(rows) > 1 and low[0] < 1 else ''
    return [prefix + f'{_plural(len(results), "case")} ran: the main check passed {passes} of {valid} trials.'
            + weakest,
            f'One setup only, so this is a pass rate ({ci[0] * 100:.0f}–{ci[1] * 100:.0f}% with 95% confidence), '
            'not a before-and-after verdict.',
            'To see whether a change helps, compare it with this baseline: `seatrial compare --dry-run`.']


def _same(summary, results, prefix):
    """An A/A run: both sides ran the same setup, so any verdict is noise."""
    noisy = [c for c, _, _, r in results if (r.get('noise') or {}).get('noisy')]
    n = len(results)
    if noisy:
        return [prefix + f"Both sides ran the same setup, and {len(noisy)} of {n} cases still disagreed: "
                f"{', '.join(noisy)}.",
                'An A/A run measures noise, so these differences are chance, and they are large enough to fake '
                'a verdict.',
                'Do not gate on the noisy cases until they are stable: tighten their graders or fixtures.']
    return [prefix + 'Both sides ran the same setup, and ' + ('the case agreed.' if n == 1 else f'all {n} cases agreed.'),
            'An A/A run measures noise; none showed enough to fake a verdict.',
            'These cases are stable enough to gate on. Keep this run as their noise floor.']


def as_dict(summary):
    """The headline for JSON output: {result, certainty, next}."""
    return dict(zip(('result', 'certainty', 'next'), lines(summary)))
