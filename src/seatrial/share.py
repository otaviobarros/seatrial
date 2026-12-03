"""Formats for sharing a run outside the terminal: a README badge and a standalone HTML page.

Both read only a stored summary, so they work on any saved run, and neither changes a verdict.
"""
from html import escape
import json
import re

from seatrial import __version__, headline, report

REPO = 'https://github.com/otaviobarros/seatrial'
GUIDE = f'{REPO}/blob/main/docs/statistics.md#how-to-read-a-result'

# The badge per status: message and shields.io color. The pass-rate message is built from the counts.
BADGES = {'regressed': ('regressed', 'red'), 'improved': ('improved', 'brightgreen'),
          'inconclusive': ('inconclusive', 'yellow'), 'non-inferior': ('no regression', 'green'),
          'stable': ('A/A stable', 'green'), 'noisy': ('A/A noisy', 'orange'),
          'empty': ('no results', 'lightgrey'), 'invalid': ('no verdict', 'lightgrey')}
# Lowest pass rate for each color of a pass-rate badge, best first.
RATE_COLORS = ((0.9, 'brightgreen'), (0.75, 'green'), (0.5, 'yellow'), (0.25, 'orange'), (0, 'red'))


def badge(summary):
    """A shields.io endpoint document (https://shields.io/badges/endpoint-badge) for the run's outcome."""
    found = headline.status(summary)
    if found == 'pass-rate':
        passes, valid = headline.pass_rate(summary)
        rate = passes / valid
        message = f'{rate * 100:.0f}% pass ({passes}/{valid})'
        color = next(c for floor, c in RATE_COLORS if rate >= floor)
    else:
        message, color = BADGES[found]
    if summary.get('stopped_early'):
        message += ' (partial)'
    return {'schemaVersion': 1, 'label': 'agent setup', 'message': message, 'color': color}


def badge_json(summary):
    return json.dumps(badge(summary), indent=2)


def _inline(text):
    """Escaped text with Markdown `code` and **bold** as HTML."""
    text = escape(str(text), quote=False)
    text = re.sub(r'`([^`]+)`', r'<code>\1</code>', text)
    return re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', text)


def _interval(s, primary):
    """A small SVG of the primary pass rate and its 95% interval on a 0-100% scale."""
    valid = s['valid']
    if not valid:
        return ''
    rate = s['assertion_passes'][primary] / valid
    low, high = s.get('primary_ci') or (rate, rate)
    x = lambda v: 2 + v * 116  # noqa: E731 - a scale, read once per mark.
    title = f'{rate * 100:.0f}%, 95% CI {low * 100:.0f}–{high * 100:.0f}%'
    return (f'<svg class="sr-ci" width="120" height="14" viewBox="0 0 120 14" role="img" aria-label="{title}">'
            f'<title>{title}</title><line class="sr-track" x1="2" y1="7" x2="118" y2="7"/>'
            f'<line class="sr-range" x1="{x(low):.1f}" y1="7" x2="{x(high):.1f}" y2="7"/>'
            f'<circle class="sr-dot" cx="{x(rate):.1f}" cy="7" r="3.5"/></svg>')


def _rows(summary):
    head = (report.arms_pair(summary) or (None, None))[1]
    rows = []
    for case_id, entry in report.case_order(summary):
        for host, result in entry['hosts'].items():
            decision = result.get('decision')
            arms = list(result['arms'].items())
            for index, (arm, s) in enumerate(arms):
                pow_k = s['pass_pow_k']
                show = bool(decision) and arm == head  # The verdict and effect belong to the head arm.
                cells = [f'<code>{escape(case_id)}</code>', escape(host)] if index == 0 else []
                first = ''.join(f'<td rowspan="{len(arms)}">{c}</td>' for c in cells)
                verdict = (f'<span class="sr-verdict" data-verdict="{(decision or {}).get("verdict", "")}">'
                           f'{escape(report.verdict_text(result))}'
                           '</span>') if show else ''
                numbers = [f"{s['valid']}/{s['trials']}",
                           f"<span class=\"sr-pct\">{escape(report.primary_text(s, entry['primary']))}</span>{_interval(s, entry['primary'])}",
                           escape(report.effect_text(result)) if show else '', None,
                           f"{s['all_pass']}/{s['valid']}",
                           f"{pow_k['value']:.2f}" if pow_k['value'] is not None else '-',
                           escape(report.median_text(s, 'cost_usd', 4)), escape(report.median_text(s, 'num_turns'))]
                body = ''.join(f'<td>{verdict}</td>' if n is None else f'<td class="sr-num">{n}</td>' for n in numbers)
                rows.append(f'<tr class="{"sr-group" if index == 0 else ""}" data-case="{escape(case_id)}" '
                            f'data-host="{escape(host)}" data-arm="{escape(report.arm_label(summary, arm))}" '
                            f'data-verdict="{(decision or {}).get("verdict", "") if show else ""}">{first}'
                            f'<td>{escape(report.arm_label(summary, arm))}</td>{body}</tr>')
    return rows


def _setup(summary):
    """Facts about the run as (label, value) pairs, leaving out local paths so the page can be shared."""
    facts = []
    if summary.get('project'):
        facts.append(('Project', summary['project']))
    if summary.get('created_at'):
        facts.append(('Run', summary['created_at']))
    arms = summary.get('arms') or []
    if arms:
        facts.append(('Arms', ', '.join(report.arm_label(summary, a) for a in arms)))
    hosts = sorted({h for e in summary['cases'].values() for h in e['hosts']})
    if hosts:
        facts.append(('Hosts', ', '.join(hosts)))
    models = {}
    for found in report.run_models(summary):
        for host, model in (found or {}).items():
            if model and model not in models.setdefault(host, []):
                models[host].append(model)
    if models:
        facts.append(('Models', '; '.join(f"{h}: {', '.join(m)}" for h, m in sorted(models.items()))))
    if summary.get('n'):
        facts.append(('Trials per side', str(summary['n'])))
    total = summary.get('cost_usd_total')
    if total is not None:
        facts.append(('Cost', f'{total:.2f} USD'))
    return facts


def _counts(summary):
    found = [(r.get('decision') or {}).get('verdict') for e in summary['cases'].values() for r in e['hosts'].values()]
    return [(v, found.count(v)) for v in report.VERDICT_ORDER if v != 'none' and found.count(v)]


def _notes(summary):
    notes = []
    for case_id, entry in report.case_order(summary):
        for host, result in entry['hosts'].items():
            for arm, s in result['arms'].items():
                label = report.arm_label(summary, arm)
                invalid = {k: v for k, v in s['statuses'].items() if k not in report.GRADED}
                if invalid:
                    shown = ', '.join(f'{v} {k}' for k, v in invalid.items())
                    notes.append(f'`{case_id}` on {host}, {label}: invalid trials ({shown}).')
                if s.get('isolation_warnings'):
                    notes.append(f"`{case_id}` on {host}, {label}: {s['isolation_warnings']} trials used skills "
                                 'from outside the plugin or of unknown source, or named the project path.')
    for note in (report.model_note(summary), report.noise_note(summary), report.correction_note(summary),
                 report.sequential_note(summary)):
        if note:
            notes.append(f'{note[0].upper()}{note[1:]}.')
    return notes


GUIDE_ITEMS = (
    ('Primary pass (95% CI)', 'Trials where the case\'s main assertion passed, out of the valid trials, with a '
     'Wilson score interval: the range of true pass rates these trials are consistent with. The bar draws it '
     'on a 0–100% scale. 7/10 is consistent with anything from 40% to 89%, so read the interval, not the count.'),
    ('Verdict', 'Decided by Fisher\'s exact test on each assertion, the only gate. <code>improved</code>: the main '
     'assertion is better with p &lt; 0.05. <code>regressed</code>: any assertion is worse with p &lt; 0.05, or a '
     'zero-tolerance assertion newly failed. <code>non-inferior</code>: no assertion dropped by more than two '
     'trials. <code>inconclusive</code>: anything else, or too many invalid trials.'),
    ('Effect (95% CI)', 'The change in the main pass rate from base to head in percentage points, with a Newcombe '
     'interval. An interval that spans zero means the run cannot tell the direction.'),
    ('Underpowered', 'The run had too few trials to detect the change it saw. The reading says how many trials '
     'per side would settle it. "No detected effect" is not evidence that the two sides behave the same.'),
    ('All pass, pass^k', 'Trials where every assertion passed, and the chance that k trials in a row all pass: a '
     'measure of reliability, not just of average success.'),
    ('Noise floor', 'How far the same setup drifts from itself in an A/A run. A change within it may be chance '
     'even when its verdict is significant.'),
)

# Every rule is scoped to .seatrial-report and every token is a --sr- custom property, so the report can be
# embedded in another page (the fragment) and restyled by overriding the tokens, without clashing either way.
STYLE = """
.seatrial-report{--sr-bg:#fff;--sr-fg:#1f2328;--sr-muted:#59636e;--sr-line:#d1d9e0;--sr-card:#f6f8fa;
--sr-accent:#0969da;--sr-good:#1a7f37;--sr-good-bg:#dafbe1;--sr-bad:#cf222e;--sr-bad-bg:#ffebe9;
--sr-warn:#9a6700;--sr-warn-bg:#fff8c5;--sr-info:#0969da;--sr-info-bg:#ddf4ff;--sr-chip:#eff2f5;
--sr-font:-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif;
--sr-mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
@media (prefers-color-scheme:dark){.seatrial-report:not([data-theme=light]){--sr-bg:#0d1117;--sr-fg:#e6edf3;
--sr-muted:#9198a1;--sr-line:#3d444d;--sr-card:#151b23;--sr-accent:#4493f8;--sr-good:#3fb950;--sr-good-bg:#12261e;
--sr-bad:#f85149;--sr-bad-bg:#25171c;--sr-warn:#d29922;--sr-warn-bg:#272115;--sr-info:#4493f8;--sr-info-bg:#121d2f;
--sr-chip:#212830}}
.seatrial-report[data-theme=dark]{--sr-bg:#0d1117;--sr-fg:#e6edf3;--sr-muted:#9198a1;--sr-line:#3d444d;
--sr-card:#151b23;--sr-accent:#4493f8;--sr-good:#3fb950;--sr-good-bg:#12261e;--sr-bad:#f85149;--sr-bad-bg:#25171c;
--sr-warn:#d29922;--sr-warn-bg:#272115;--sr-info:#4493f8;--sr-info-bg:#121d2f;--sr-chip:#212830}
.seatrial-report{background:var(--sr-bg);color:var(--sr-fg);font:15px/1.55 var(--sr-font);max-width:1100px;
margin:0 auto;padding:32px 16px 48px}
.seatrial-report *{box-sizing:border-box}
.seatrial-report h1{font-size:24px;letter-spacing:-.01em;margin:0 0 4px}
.seatrial-report h2{font-size:17px;margin:36px 0 12px}
.seatrial-report .sr-sub{color:var(--sr-muted);margin:0 0 20px}
.seatrial-report code{font:13px/1.4 var(--sr-mono);background:var(--sr-chip);padding:1px 5px;border-radius:4px}
.seatrial-report a{color:var(--sr-accent)}
.seatrial-report .sr-headline{border:1px solid var(--sr-line);border-left:6px solid var(--sr-muted);
border-radius:10px;padding:18px 22px;background:var(--sr-card)}
.seatrial-report .sr-headline p{margin:6px 0}
.seatrial-report .sr-result{font-size:19px;font-weight:600;line-height:1.4;margin-top:0}
.seatrial-report[data-status=regressed] .sr-headline{border-left-color:var(--sr-bad)}
.seatrial-report[data-status=improved] .sr-headline,.seatrial-report[data-status=non-inferior] .sr-headline,
.seatrial-report[data-status=stable] .sr-headline{border-left-color:var(--sr-good)}
.seatrial-report[data-status=inconclusive] .sr-headline,
.seatrial-report[data-status=noisy] .sr-headline{border-left-color:var(--sr-warn)}
.seatrial-report[data-status=pass-rate] .sr-headline{border-left-color:var(--sr-info)}
.seatrial-report .sr-chips{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0 0}
.seatrial-report .sr-verdict{display:inline-block;border-radius:999px;padding:1px 10px;font-size:13px;
font-weight:600;white-space:nowrap;background:var(--sr-chip)}
.seatrial-report .sr-verdict[data-verdict=regressed]{background:var(--sr-bad-bg);color:var(--sr-bad)}
.seatrial-report .sr-verdict[data-verdict=improved],.seatrial-report .sr-verdict[data-verdict=non-inferior]{background:var(--sr-good-bg);
color:var(--sr-good)}
.seatrial-report .sr-verdict[data-verdict=inconclusive]{background:var(--sr-warn-bg);color:var(--sr-warn)}
.seatrial-report .sr-facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;
margin:20px 0 0;padding:0}
.seatrial-report .sr-facts div{border:1px solid var(--sr-line);border-radius:10px;padding:10px 14px}
.seatrial-report .sr-facts dt{color:var(--sr-muted);font-size:12px;text-transform:uppercase;letter-spacing:.04em}
.seatrial-report .sr-facts dd{margin:2px 0 0;font-weight:600;overflow-wrap:anywhere}
.seatrial-report .sr-scroll{overflow-x:auto;border:1px solid var(--sr-line);border-radius:10px}
.seatrial-report table{border-collapse:collapse;width:100%;font-size:14px}
.seatrial-report th,.seatrial-report td{padding:8px 10px;text-align:left;vertical-align:middle;
border-top:1px solid var(--sr-line)}
.seatrial-report thead th{border-top:0;background:var(--sr-card);color:var(--sr-muted);font-weight:600;
white-space:nowrap}
.seatrial-report tr.sr-group td{border-top-color:var(--sr-muted)}
.seatrial-report .sr-num{font-variant-numeric:tabular-nums;white-space:nowrap}
.seatrial-report td code{white-space:nowrap}
.seatrial-report .sr-pct{display:inline-block;min-width:9em}
.seatrial-report svg.sr-ci{vertical-align:middle;margin-left:6px}
.seatrial-report .sr-track{stroke:var(--sr-line);stroke-width:2}
.seatrial-report .sr-range{stroke:var(--sr-accent);stroke-width:4;stroke-linecap:round}
.seatrial-report .sr-dot{fill:var(--sr-fg)}
.seatrial-report ul{padding-left:20px}.seatrial-report li{margin:6px 0}
.seatrial-report .sr-guide{display:grid;grid-template-columns:max-content 1fr;gap:4px 20px;margin:0}
.seatrial-report .sr-guide dt{font-weight:600}
.seatrial-report .sr-guide dd{color:var(--sr-muted);margin:0 0 8px}
.seatrial-report footer{color:var(--sr-muted);font-size:13px;margin-top:40px;border-top:1px solid var(--sr-line);
padding-top:12px}
@media (max-width:640px){.seatrial-report .sr-guide{grid-template-columns:1fr}
.seatrial-report .sr-guide dd{margin-bottom:12px}}
"""


def fragment(summary):
    """The report as one <article> with its scoped <style>, to embed in another page. No scripts, no
    external files, no local paths. The root carries data-status, each row data-case, data-host, data-arm
    and data-verdict, so a host page can restyle or filter it; data-theme="light" or "dark" fixes the theme."""
    what, sure, step = headline.lines(summary)
    status = headline.status(summary)
    parts = [f'<style>{STYLE}</style>',
             f'<article class="seatrial-report" data-status="{status}" '
             f'data-badge="{escape(badge(summary)["message"])}">',
             '<header>', '<h1>Agent setup report</h1>',
             f'<p class="sr-sub">Measured with seatrial {escape(__version__)}. '
             'Every number here comes from the run\'s summary.json.</p>', '</header>',
             '<section class="sr-headline">',
             f'<p class="sr-result">{_inline(what)}</p>', f'<p>{_inline(sure)}</p>',
             f'<p><strong>Next:</strong> {_inline(step)}</p>']
    counts = _counts(summary)
    if counts:
        parts.append('<div class="sr-chips">' + ''.join(
            f'<span class="sr-verdict" data-verdict="{v}">{n} {escape(v)}</span>' for v, n in counts) + '</div>')
    parts.append('</section>')
    facts = _setup(summary)
    if facts:
        parts += ['<dl class="sr-facts">'] + [f'<div><dt>{escape(k)}</dt><dd>{escape(v)}</dd></div>'
                                              for k, v in facts] + ['</dl>']
    rows = _rows(summary)
    if rows:
        parts += ['<h2>Results</h2>', '<div class="sr-scroll"><table>', '<thead><tr>'
                  + ''.join(f'<th>{h}</th>' for h in ('Case', 'Host', 'Arm', 'Valid', 'Primary pass (95% CI)',
                                                      'Effect (95% CI)', 'Verdict', 'All pass', 'pass^k',
                                                      'Cost USD median', 'Turns median'))
                  + '</tr></thead>', '<tbody>'] + rows + ['</tbody></table></div>']
    readings = [(case_id, host, report.reading(result, report.gate_alpha(summary)))
                for case_id, entry in report.case_order(summary) for host, result in entry['hosts'].items()]
    readings = [r for r in readings if r[2]]
    if readings:
        parts += ['<h2>How to read each verdict</h2>', '<ul>'] + [
            f'<li><code>{escape(c)}</code> on {escape(h)}: {_inline(text)}</li>' for c, h, text in readings] + ['</ul>']
    pooled = report.pooled_lines(summary)
    if pooled:
        parts += ['<h2>Pooled by skill</h2>', '<p class="sr-sub">Reported, not gated: an exact stratified test '
                  'across each skill\'s cases.</p>', '<ul>'] + [f'<li>{_inline(line)}</li>' for line in pooled] + ['</ul>']
    notes = _notes(summary)
    if notes:
        parts += ['<h2>Notes</h2>', '<ul>'] + [f'<li>{_inline(n)}</li>' for n in notes] + ['</ul>']
    parts += ['<h2>How to read this report</h2>', '<dl class="sr-guide">'] + [
        f'<dt>{escape(term)}</dt><dd>{text}</dd>' for term, text in GUIDE_ITEMS] + ['</dl>',
        f'<p>The method, the math, and every rule are in <a href="{GUIDE}">the statistics guide</a>.</p>',
        f'<footer>Generated by <a href="{REPO}">seatrial</a> {escape(__version__)}, an open-source eval '
        'framework for agent setups.</footer>', '</article>']
    return '\n'.join(parts) + '\n'


def html(summary):
    """The run as one self-contained HTML page around the fragment: no scripts, no external files."""
    title = f"seatrial: {summary.get('project') or 'run'}" + (f" {summary['created_at']}"
                                                              if summary.get('created_at') else '')
    return '\n'.join(['<!doctype html>', '<html lang="en">', '<head>', '<meta charset="utf-8">',
                      '<meta name="viewport" content="width=device-width, initial-scale=1">',
                      f'<title>{escape(title)}</title>',
                      '<style>html{color-scheme:light dark}body{margin:0;background:#fff}'
                      '@media (prefers-color-scheme:dark){body{background:#0d1117}}</style>',
                      '</head>', '<body>', fragment(summary) + '</body>', '</html>']) + '\n'
