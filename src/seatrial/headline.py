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
    if _bare_base(summary):  # The baseline `init` writes: the whole setup against none of it.
        return 'Your agent setup'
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


def _bare_base(summary):
    """True when the base is a named arm that mounts no skills, files, or MCP servers, such as init's
    `no-setup`, and the head arm mounts some. A bare NONE revision keeps naming what the head changed."""
    from seatrial import arms
    pair = arms.pair(summary)
    setups = summary.get('setups') or {}
    if not pair or not all(key in setups for key in pair):
        return False
    base, head = (setups[key] for key in pair)
    if not base.get('name'):
        return False
    def mounts(setup):
        return arms.mounts_skills(setup) or bool(setup.get('files')) or bool(setup.get('mcp'))
    return not mounts(base) and mounts(head) and (base.get('model') or None) == (head.get('model') or None)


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


def _assertion_counts(summary, result, assertion, side):
    """Passes/valid of one assertion in the base or head arm, or '?' when the summary lacks them."""
    pair = report.arms_pair(summary)
    s = (result.get('arms') or {}).get(pair[0 if side == 'base' else 1]) if pair else None
    if not s or assertion not in (s.get('assertion_passes') or {}):
        return '?'
    return f"{s['assertion_passes'][assertion]}/{s['valid']}"


def _where(case_id, host, summary):
    hosts = {h for _, h, _, _ in _results(summary)}
    return f'case {case_id} on {host}' if len(hosts) > 1 else f'case {case_id}'


def _names(found, summary):
    """Case names for a list of results, once each, with the host when the run used several."""
    hosts = {h for _, h, _, _ in _results(summary)}
    names = [f'{c} on {h}' if len(hosts) > 1 else c for c, h, *_ in found]
    return list(dict.fromkeys(names))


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
    # An A/A run whose every comparison had a reason, such as too few valid trials, measured no noise.
    if report.label(summary) == 'a/a' and any(_verdict(r[3]) for r in results):
        return _same(summary, results, prefix)
    graded = [r for r in results if _verdict(r[3]) in GRADED]
    if not graded:
        reasons = sorted({(r[3].get('decision') or {}).get('reason') or 'no decision' for r in results})
        none = 'the case could not' if len(results) == 1 else f'none of the {len(results)} cases could'
        return [prefix + f'No verdict: {none} be compared.',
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
        worse = meaning.get('deciding_assertion')
        if meaning.get('evidence') == 'zero_tolerance':
            what = f"`{worse}` failed in {where}, which it never did before"
        elif worse and worse != entry['primary']:  # The regression is on another assertion than the primary.
            what = (f"`{worse}` passed {_assertion_counts(summary, result, worse, 'head')} in {where}, down from "
                    f"{_assertion_counts(summary, result, worse, 'base')}")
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
        open_cases = _names(by['inconclusive'], summary)
        noise = _noise(result)
        step = ('Keep the change only if a rerun with more trials confirms it.' if noise else 'Keep the change.') \
            + (f" Before you rely on it, rerun {_join(open_cases)} with more "
               'trials: a drop there is not ruled out yet.' if open_cases else '')
        return [prefix + f"{who} helped: {_where(case_id, host, summary)} passed {_counts(result, 'head')}, "
                f"up from {_counts(result, 'base')}{count}." + tail,
                _sure(meaning, alpha) + noise, step]
    if by['inconclusive']:
        case_id, host, entry, result = by['inconclusive'][0]
        meaning = result.get('interpretation') or {}
        dropped = meaning.get('deciding_assertion') or entry['primary']
        count = f" ({len(by['inconclusive'])} of {total} cases)" if total > 1 else ''
        if meaning.get('evidence') == 'zero_tolerance':  # Failed on both sides: no drop, and more trials do not help.
            return [prefix + f'Cannot call {lower} safe: `{dropped}` failed in {_where(case_id, host, summary)} '
                    f'with and without it{count}.' + tail,
                    'Settled for now: that assertion is a zero-tolerance rule, and it already failed before the change.',
                    meaning.get('recommendation') or f'Fix `{dropped}` first, then compare again.']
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
    # A compared case with no detectable change is too small to detect any drop at all.
    blind = [r for *_, r in graded if (m := r.get('interpretation') or {}).get('detectable_change') is None
             and (m.get('primary') or {}).get('difference') is not None]
    if blind:
        sure = ('This run is too small to rule out a drop: at these pass rates and trial counts, even a large '
                'drop could go unseen.')
    elif detectable:
        sure = (f'This rules out a large drop, not a small one: with these trials, a drop smaller than about '
                f'{max(detectable) * 100:.0f} points could go unseen.')
    else:
        sure = 'No assertion dropped by more than two trials, and nothing got significantly worse.'
    better = [r for r in graded if ((r[3].get('interpretation') or {}).get('primary') or {}).get('difference', 0) > 0
              and (r[3].get('interpretation') or {}).get('recommendation')]
    # A small run guards only against large drops; say so rather than call the change safe.
    if blind:
        step = 'Nothing got worse, but this run is too small to show a drop; run more trials per side before you rely on it.'
    elif detectable and max(detectable) > SMALL_RUN:
        step = ('Nothing got worse, but this run only catches large drops; run more trials per side if a small '
                'drop matters.')
    else:
        step = 'Safe to keep: nothing got worse.'
    if better:
        advice = better[0][3]['interpretation']['recommendation']
        if advice.startswith('Run '):
            step += f' To show it helps on {better[0][0]}, {advice[0].lower()}{advice[1:]}'
        else:  # Such as "A +5-point change needs more than 1000 trials ...".
            step += f' It may help on {better[0][0]}, but showing it is costly: {advice}'
    return [prefix + f'No sign that {lower} hurt' + (f' ({held}).' if held else '.') + tail, sure, step]


def _single(summary, results, prefix):
    """One arm: pass rates, the weakest case, and how to get a before-and-after verdict."""
    passes = valid = 0
    rows = []
    setups = {arm for *_, result in results for arm in result['arms']}
    for case_id, host, entry, result in results:
        for arm, s in result['arms'].items():
            p, v = s['assertion_passes'][entry['primary']], s['valid']
            passes, valid = passes + p, valid + v
            where = f'{case_id} {report.arm_label(summary, arm)}' if len(setups) > 1 else case_id
            rows.append((p / v if v else 0, f'{where} ({p}/{v})'))
    if not valid:
        return [prefix + f'No valid trials in {_plural(len(results), "case")}.',
                'There is nothing to measure: every trial was invalid.',
                'Fix the causes of the invalid trials (see the table below), then run again.']
    low, ci = min(rows), stats.wilson(passes, valid)
    weakest = f' Weakest: {low[1]}.' if len(rows) > 1 and low[0] < 1 else ''
    sure = (f'{len(setups)} setups ran side by side without a base, so these are pass rates (see each setup in '
            'the table below), not a before-and-after verdict.' if len(setups) > 1 else
            f'One setup only, so this is a pass rate ({ci[0] * 100:.0f}–{ci[1] * 100:.0f}% with 95% confidence), '
            'not a before-and-after verdict.')
    return [prefix + f'{_plural(len(results), "case")} ran: the main check passed {passes} of {valid} trials.'
            + weakest, sure,
            'To see whether a change helps, compare it with this baseline: `seatrial compare --dry-run`.']


def _same(summary, results, prefix):
    """An A/A run: both sides ran the same setup, so any verdict is noise."""
    found = [r for r in results if (r[3].get('noise') or {}).get('noisy')]
    noisy = _names(found, summary)
    n = len(results)
    if noisy:
        return [prefix + f"Both sides ran the same setup, and {len(found)} of {n} cases still disagreed: "
                f"{', '.join(noisy)}.",
                ('An A/A run measures noise, so these differences are chance, and they are large enough to fake '
                 'a verdict.'),
                'Do not gate on the noisy cases until they are stable: tighten their graders or fixtures.']
    return [prefix + 'Both sides ran the same setup, and ' + ('the case agreed.' if n == 1 else f'all {n} cases agreed.'),
            'An A/A run measures noise; none showed enough to fake a verdict.',
            'These cases are stable enough to gate on. Keep this run as their noise floor.']


def as_dict(summary):
    """The headline for JSON output: {result, certainty, next}."""
    return dict(zip(('result', 'certainty', 'next'), lines(summary)))


def status(summary):
    """The run's outcome as one word, following the same order as the headline.

    One of: empty (no case ran), invalid (no valid trial or no comparison), pass-rate (one arm, or
    several arms without a base), stable or noisy (an A/A run), regressed, improved, inconclusive,
    or non-inferior (the worst verdict of an A/B run, regressed first)."""
    results = _results(summary)
    if not results:
        return 'empty'
    if not report.arms_pair(summary) or all(len(r[3]['arms']) < 2 for r in results):
        valid = sum(s['valid'] for *_, r in results for s in r['arms'].values())
        return 'pass-rate' if valid else 'invalid'
    if report.label(summary) == 'a/a' and any(_verdict(r[3]) for r in results):
        return 'noisy' if any((r[3].get('noise') or {}).get('noisy') for r in results) else 'stable'
    found = {_verdict(r[3]) for r in results}
    return next((v for v in GRADED if v in found), 'invalid')


def pass_rate(summary):
    """(passes, valid) of the primary assertion over every case, host, and arm."""
    passes = valid = 0
    for _, _, entry, result in _results(summary):
        for s in result['arms'].values():
            passes, valid = passes + s['assertion_passes'][entry['primary']], valid + s['valid']
    return passes, valid
