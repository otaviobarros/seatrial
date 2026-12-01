"""Drift: whether the latest run of a trend series moved more than chance allows.

Each series (one case, host, and arm) tests its latest run's primary pass count against a
baseline pooled from earlier runs of the same series, with Fisher's exact test. The baseline
is the earlier runs since the last change marker, at most `window` of them. When the latest
run is itself the first after a change, the baseline is the window before that change, and
the result names the change. P-values are adjusted across every series tested, as `compare`
adjusts them across cases. Drift is report-only unless the caller gates on it.
"""
from seatrial import stats

WINDOW = 10
DIRECTIONS = ('decline', 'rise', 'none')
CORRECTION_NAMES = {'holm': 'Holm', 'bh': 'Benjamini-Hochberg'}


def baseline(group, window=WINDOW):
    """The baseline rows of a series and the change the latest row straddles, or None.

    Return (rows, boundary): rows oldest first, at most `window`; boundary is the latest
    row's `changes` when it is the first run after a change, else None."""
    latest = len(group) - 1
    markers = [i for i in range(1, len(group)) if group[i].get('changes')]
    if latest in markers:
        start = max([i for i in markers if i < latest], default=0)
        return group[start:latest][-window:], group[latest]['changes']
    start = max(markers, default=0)
    return group[start:latest][-window:], None


def floors_from_history(found, skip_runs=()):
    """The noise floor of each case and host from the A/A runs in the history rows.

    An A/A compare writes one row per arm; the floor is the largest primary difference
    between the two arms of one run, per case, host, and grader version. A comparison with
    fewer than 80% valid trials in an arm is left out, as the A/A report leaves it out. Runs
    named in skip_runs (run directory names, such as --noise-floor runs read on their own)
    are left out, so one run never counts twice."""
    from math import ceil
    from pathlib import Path
    skipped = set(skip_runs)
    runs = {}
    for row in found:
        if row.get('label') == 'a/a' and row.get('valid') and Path(str(row.get('run_dir') or '')).name not in skipped:
            runs.setdefault((row.get('run_dir'), row['case_id'], row['host']), []).append(row)
    floors = {}
    for (_, case_id, host), pair in runs.items():
        if len(pair) != 2:
            continue
        a, b = pair
        if a.get('grader_sha256') != b.get('grader_sha256'):
            continue
        minimum = max(1, ceil(0.8 * max(r.get('trials') or 0 for r in pair)))
        if any(r['valid'] < minimum for r in pair):  # The A/A decision has a reason: not compared.
            continue
        difference = round(abs(a['primary_passes'] / a['valid'] - b['primary_passes'] / b['valid']), 4)
        verdict = next((r.get('verdict') for r in pair if r.get('verdict')), None)
        slot = floors.setdefault((case_id, host, a.get('grader_sha256')),
                                 {'difference': 0.0, 'noisy': False, 'runs': 0, 'source': 'history'})
        slot.update(difference=max(slot['difference'], difference), runs=slot['runs'] + 1,
                    noisy=slot['noisy'] or verdict not in (None, 'non-inferior', 'inconclusive'))
    return floors


def floors_from_reference(reference):
    """The noise floor of each case and host from `report.noise_reference()` of --noise-floor runs."""
    floors = {}
    for case_id, hosts in (reference or {}).get('cases', {}).items():
        for host, slot in hosts.items():
            floors[(case_id, host, slot.get('grader_sha256'))] = {
                'difference': slot['difference'], 'noisy': slot['noisy'], 'runs': slot['runs'], 'source': 'runs'}
    return floors


def merge_floors(*sources):
    """Floors from several sources; per case, host, and grader the largest difference wins."""
    merged = {}
    for source in sources:
        for key, slot in source.items():
            if key not in merged:
                merged[key] = dict(slot)
                continue
            have = merged[key]
            have.update(difference=max(have['difference'], slot['difference']), runs=have['runs'] + slot['runs'],
                        noisy=have['noisy'] or slot['noisy'],
                        source=have['source'] if have['source'] == slot['source'] else 'history+runs')
    return merged


def _test(group, window):
    rows, boundary = baseline(group, window)
    latest = group[-1]
    passes, valid = sum(r['primary_passes'] for r in rows), sum(r['valid'] for r in rows)
    result = {'baseline_runs': len(rows), 'baseline_passes': passes, 'baseline_valid': valid,
              'latest_passes': latest['primary_passes'], 'latest_valid': latest['valid'],
              'p_value': None, 'adjusted_p_value': None, 'effect': None, 'significant': False,
              'direction': None, 'boundary': boundary, 'reason': None, 'corrected': False, 'noise_floor': None,
              'current': None}
    if not rows:
        result['reason'] = 'no_baseline'
    elif not valid or not latest['valid']:
        result['reason'] = 'no_valid_trials'
    else:
        result['p_value'] = stats.fisher(passes, valid, latest['primary_passes'], latest['valid'])
        result['effect'] = stats.effect(passes, valid, latest['primary_passes'], latest['valid'])
        estimate = result['effect']['estimate']
        result['direction'] = 'decline' if estimate < 0 else 'rise' if estimate > 0 else 'none'
    return result


def analyze(grouped, window=WINDOW, correction='holm', floors=None, alpha=stats.ALPHA):
    """The drift object of each series, keyed as `grouped` is, and the family size.

    The correction family is every tested series whose margins allow p < alpha (Tarone, as in
    `compare`); a test that cannot reach significance keeps its raw p-value."""
    found = {key: _test(group, window) for key, group in grouped.items()}
    family = [key for key, d in found.items() if d['p_value'] is not None and stats.min_attainable_p(
        d['baseline_passes'], d['baseline_valid'], d['latest_passes'], d['latest_valid']) < alpha]
    adjusted = dict(zip(family, stats.adjust([found[k]['p_value'] for k in family], correction)))
    for key, d in found.items():
        if d['p_value'] is None:
            continue
        d['adjusted_p_value'] = adjusted.get(key, d['p_value'])
        d['corrected'] = correction != 'none' and key in adjusted
        d['significant'] = d['adjusted_p_value'] < alpha and d['direction'] != 'none'
        case_id, host, _ = key
        floor = (floors or {}).get((case_id, host, grouped[key][-1].get('grader_sha256')))
        if floor:
            observed = round(abs(d['effect']['estimate']), 4)
            d['noise_floor'] = dict(floor, observed=observed, within=observed <= floor['difference'])
        else:
            d['noise_floor'] = None
        d['reading'] = reading(d, correction)
    for d in found.values():
        d.setdefault('reading', reading(d, correction))
    return found, len(family)


def _count(passes, valid):
    return f'{passes}/{valid} ({passes / valid * 100:.0f}%)' if valid else f'{passes}/{valid}'


def boundary_text(changes):
    from seatrial import history
    return history.change_text({'changes': changes})


def reading(d, correction):
    """One paragraph a person can act on: what moved, against what, how surely, and against the noise floor."""
    runs = f"{d['baseline_runs']} run{'s' if d['baseline_runs'] != 1 else ''}"
    if d['reason'] == 'no_baseline':
        if d['boundary']:
            return f"First run after {boundary_text(d['boundary'])} with no earlier run to test against."
        return 'No earlier run in this series to test against.'
    if d['reason'] == 'no_valid_trials':
        return 'Not tested: the latest run or its baseline has no valid trials.'
    where = (f"the {runs} before {boundary_text(d['boundary'])}" if d['boundary']
             else f"the {runs} before it")
    verb = {'decline': 'Declined', 'rise': 'Rose', 'none': 'Unchanged'}[d['direction']]
    text = (f"{verb if d['significant'] else 'No significant drift'}: "
            f"{_count(d['latest_passes'], d['latest_valid'])} in the latest run against "
            f"{_count(d['baseline_passes'], d['baseline_valid'])} over {where}, "
            f"{stats.effect_text(d['effect'])}, Fisher p = {d['p_value']:.3g}")
    if d['corrected']:
        text += f", {CORRECTION_NAMES[correction]}-adjusted p = {d['adjusted_p_value']:.3g}"
    text += '.'
    if d['boundary'] and d['significant']:
        text += (f" This is the first run after {boundary_text(d['boundary'])}, so that change is the first "
                 'suspect.')
    floor = d.get('noise_floor')
    if floor:
        aa = 'an A/A run' if floor['runs'] == 1 else f"{floor['runs']} A/A runs"
        text += (f" In {aa} the primary pass rate moved up to {floor['difference'] * 100:.0f} points with no "
                 f"change; this {floor['observed'] * 100:.0f}-point move is "
                 f"{'within' if floor['within'] else 'beyond'} that noise floor.")
        if floor['noisy']:
            text += ' An A/A run marked this case noisy, so its drift results are unreliable.'
    elif d['significant']:
        text += (' No A/A run measured the noise floor of this case on this host, so the test assumes runs '
                 'differ by chance alone; measure it with `seatrial compare --base REV --head REV`.')
    return text


def short(d, correction):
    """The drift cell of a summary row."""
    if d['p_value'] is None:
        return 'no baseline' if d['reason'] == 'no_baseline' else 'not tested'
    p = d['adjusted_p_value']
    label = 'p adj' if d['corrected'] else 'p'
    change = stats.effect_text(d['effect']).split(' (')[0]
    mark = {'decline': '▼ declined', 'rise': '▲ rose'}.get(d['direction'], '') if d['significant'] else 'stable'
    floor = d.get('noise_floor')
    noise = '' if not floor else ', within noise' if floor['within'] else ', beyond noise'
    older = ', older run' if d.get('current') is False else ''
    return f'{mark}, {change}, {label} {p:.3g}{noise}{older}'


def mark_current(found, grouped, run_dir):
    """Set `current` on each drift object: its series' latest row is from the newest run (run_dir).

    A series that did not run in the newest run, such as a retired case or a dropped host, keeps its
    last result in the summary but never fails --fail-on-drift."""
    for key, d in found.items():
        d['current'] = bool(run_dir) and grouped[key][-1].get('run_dir') == run_dir
        if d['significant'] and d['direction'] == 'decline' and not d['current']:
            d['reading'] += (' This series did not run in the newest run, so `--fail-on-drift` does not gate on '
                             'it.')


def declined(found):
    """The keys of current series with a corrected significant decline: what --fail-on-drift gates on."""
    return [key for key, d in found.items()
            if d['significant'] and d['direction'] == 'decline' and d.get('current', True)]
