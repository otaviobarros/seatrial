"""Draw the README images into docs/images: python3 scripts/readme_images.py

The terminal capture comes from seatrial's own report and progress code, fed
with synthetic trial records, so it changes when that output changes.
"""
import random
import re
import sys
import textwrap
from html import escape
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs/images'
sys.path.insert(0, str(ROOT / 'src'))

from seatrial import report, stats, ui  # noqa: E402

SANS = "'Space Grotesk', -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "'IBM Plex Mono', ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"

# The sonar palette of the HTML report and badge (src/seatrial/share.py), for light and dark pages.
THEMES = {
    'light': {'text': '#0B1B2E', 'muted': '#56697F', 'line': '#8FA3B8', 'panel': '#FFFFFF', 'stroke': '#CBD6E3',
              'accent': '#0A6E9C', 'accent_soft': '#EAF3FA', 'pass': '#0B7A5E', 'good': '#0A7DB4', 'hold': '#56697F',
              'fail': '#C2410C', 'warn': '#9A6700', 'chip_text': '#FFFFFF'},
    'dark': {'text': '#E6F1FF', 'muted': '#8BA3C1', 'line': '#3A5878', 'panel': '#0C1B2E', 'stroke': '#1C3350',
             'accent': '#4FD1FF', 'accent_soft': '#0F2138', 'pass': '#7CF5C8', 'good': '#4FD1FF', 'hold': '#B6C7DD',
             'fail': '#FF7A59', 'warn': '#FFD166', 'chip_text': '#07111F'},
}


def svg(width, height, body, label):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
            f'height="{height}" role="img" aria-label="{escape(label)}">\n{body}\n</svg>\n')


def text(x, y, content, size=14, fill='#000', weight=400, anchor='start', family=SANS, extra=''):
    return (f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}"{extra}>{escape(content)}</text>')


def buoy(cx, cy, passed, t):
    color = t['pass'] if passed else t['fail']
    mark = (f'<path d="M{cx - 5},{cy} l4,4 l7,-8" fill="none" stroke="{t["chip_text"]}" stroke-width="2.4" '
            'stroke-linecap="round" stroke-linejoin="round"/>' if passed else
            f'<path d="M{cx - 4},{cy - 4} l8,8 M{cx + 4},{cy - 4} l-8,8" stroke="{t["chip_text"]}" '
            'stroke-width="2.4" stroke-linecap="round"/>')
    return f'<circle cx="{cx}" cy="{cy}" r="11" fill="{color}"/>{mark}'


CARD_H, GAP = 184, 28


def station(x, y, w, h, number, title, lines, t, code=None):
    """One card: number, title, up to three description lines, and a code chip, all centred."""
    cx = x + w / 2
    parts = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="{t["panel"]}" stroke="{t["stroke"]}"/>',
             f'<circle cx="{cx}" cy="{y + 30}" r="14" fill="{t["accent"]}"/>',
             text(cx, y + 35, str(number), 14, t['chip_text'], 700, 'middle'),
             text(cx, y + 72, title, 16, t['text'], 700, 'middle')]
    for i, line in enumerate(lines):
        parts.append(text(cx, y + 98 + i * 18, line, 13, t['muted'], 400, 'middle'))
    if code:
        parts.append(f'<rect x="{x + 12}" y="{y + h - 38}" width="{w - 24}" height="26" rx="6" '
                     f'fill="{t["accent_soft"]}"/>')
        parts.append(text(cx, y + h - 20.5, code, 12, t['accent'], 600, 'middle', MONO))
    return '\n'.join(parts)


def arrow(x1, y1, x2, y2, t, color=None):
    """A horizontal arrow from x1 to x2; the head ends exactly at x2."""
    c = color or t['line']
    return (f'<path d="M{x1},{y1} H{x2 - 2}" stroke="{c}" stroke-width="2" stroke-linecap="round"/>'
            f'<path d="M{x2 - 7},{y2 - 5} L{x2},{y2} L{x2 - 7},{y2 + 5}" fill="none" stroke="{c}" '
            'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>')


def up_arrow(x, y_from, y_to, t):
    """A vertical arrow pointing up, its head ending at y_to."""
    c = t['accent']
    return (f'<path d="M{x},{y_from} V{y_to + 2}" stroke="{c}" stroke-width="2" stroke-linecap="round"/>'
            f'<path d="M{x - 5},{y_to + 7} L{x},{y_to} L{x + 5},{y_to + 7}" fill="none" stroke="{c}" '
            'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>')


def cards(stations, t, top=44, left=20, width=920):
    """A row of equal cards with an arrow centred in each gap; returns (parts, card centres)."""
    n = len(stations)
    w = (width - GAP * (n - 1)) / n
    parts, centres = [], []
    for i, (title, lines, code) in enumerate(stations):
        assert len(lines) <= 3 and all(len(line) <= (w - 20) / 7.2 for line in lines), (title, lines)
        x = left + i * (w + GAP)
        parts.append(station(round(x, 1), top, round(w, 1), CARD_H, i + 1, title, lines, t, code))
        centres.append(x + w / 2)
        if i:
            parts.append(arrow(round(x - GAP + 7, 1), top + CARD_H / 2, round(x - 7, 1), top + CARD_H / 2, t))
    return parts, centres


def banner(y, message, t, width=680):
    return (f'<rect x="{480 - width / 2}" y="{y}" width="{width}" height="44" rx="22" fill="{t["accent"]}"/>'
            + text(480, y + 27, message, 14, t['chip_text'], 700, 'middle'))


def caption(content, t):
    return text(20, 26, content.upper(), 12, t['muted'], 600, extra=' letter-spacing="1.4"')


def how_it_works(t):
    parts, _ = cards([
        ('Case', ['A small project', 'and a plain', 'request'], 'build()'),
        ('Mount', ['Skills, files,', 'and MCP at one', 'revision'], 'main | WORKTREE'),
        ('Agent', ['The real CLI,', "on the arm's", 'model, isolated'], 'claude · codex'),
        ('Evidence', ['Commands, edits,', 'skills, and the', 'final message'], 'evidence.json'),
        ('Grade', ['Your code', 'decides pass', 'or fail'], 'grade()'),
    ], t)
    bottom = 44 + CARD_H
    # Bracket under every step, feeding the summary.
    parts.append(f'<path d="M20,{bottom + 14} v10 H940 v-10" fill="none" stroke="{t["line"]}" stroke-width="2" '
                 'stroke-linejoin="round"/>')
    parts.append(f'<path d="M480,{bottom + 24} V{bottom + 46}" stroke="{t["line"]}" stroke-width="2"/>')
    parts.append(banner(bottom + 46, 'Repeat n times per case, host, and arm, into summary.json', t, 520))
    parts.append(caption('One trial', t))
    return svg(960, bottom + 106, '\n'.join(parts),
               'How a trial runs: case, mount, agent, evidence, grade, repeated into a summary')


def workflow(t):
    parts, centres = cards([
        ('Case', ['One behavior,', 'graded in code'], 'new-case'),
        ('Noise', ['The same setup', 'twice: how far', 'runs drift'], '--head main'),
        ('Compare', ['Your edit', 'against main,', 'interleaved'], '--base main'),
        ('Read', ['Case and skill', 'verdicts', 'against drift'], '--noise-floor'),
        ('Gate', ['Affected cases', 'on each pull', 'request'], '--changed'),
        ('Track', ['Nightly runs,', 'with changes', 'marked'], 'trend'),
    ], t)
    bottom = 44 + CARD_H
    # Steps 3 and 4 repeat for each edit: down from Read, across, and up into Compare.
    left, right, y = centres[2], centres[3], bottom + 22
    parts.append(f'<path d="M{right:.1f},{bottom + 2} V{y} H{left:.1f}" fill="none" stroke="{t["accent"]}" '
                 'stroke-width="2" stroke-linejoin="round"/>')
    parts.append(up_arrow(round(left, 1), y, bottom + 2, t))
    parts.append(text(round((left + right) / 2, 1), y + 22, 'repeat for each edit', 13, t['accent'], 600, 'middle'))
    parts.append(banner(bottom + 66, 'Measure the noise again when a case, the model, or the CLI changes', t))
    parts.append(caption('From first case to CI', t))
    return svg(960, bottom + 126, '\n'.join(parts), 'The seatrial workflow: case, noise, compare, read, gate, track')


def journey(t):
    parts, centres = cards([
        ('Install', ['A plugin', 'teaches your', 'agent seatrial'], 'plugin'),
        ('Take stock', ['Finds skills,', 'instructions,', 'MCP, and model'], 'init'),
        ('Cases', ['Drafted from', 'your own past', 'commits'], '--from-commit'),
        ('Baseline', ['Your setup', 'against no', 'setup at all'], 'no-setup'),
        ('Check', ['Each change', 'against the', 'base branch'], 'check'),
        ('Share', ['PR comment,', 'badge, and a', 'report page'], 'badge · html'),
    ], t)
    bottom = 44 + CARD_H
    # Step 5 repeats for every change: a tag hangs under its card.
    cx = round(centres[4], 1)
    parts.append(f'<path d="M{cx},{bottom + 2} V{bottom + 16}" stroke="{t["accent"]}" stroke-width="2"/>')
    parts.append(f'<rect x="{cx - 82}" y="{bottom + 16}" width="164" height="28" rx="14" fill="none" '
                 f'stroke="{t["accent"]}" stroke-width="1.5"/>')
    parts.append(text(cx, bottom + 34.5, 'repeats every change', 13, t['accent'], 600, 'middle'))
    parts.append(banner(bottom + 66, 'You ask in plain words; your agent runs seatrial and reports the verdict', t))
    parts.append(caption('From install to every change checked', t))
    return svg(960, bottom + 126, '\n'.join(parts),
               'The seatrial journey: install, take stock, cases, baseline, check, share')


def logo(t):
    """The sonar mark of the badge beside the wordmark."""
    w, h = 420, 96
    ring = t['accent']
    parts = [f'<g transform="translate(8,12) scale(2.57)"><g fill="none" stroke="{ring}" stroke-width="2.4">'
             f'<circle cx="14" cy="14" r="12"/><circle cx="14" cy="14" r="6.5" opacity=".6"/></g>'
             f'<circle cx="14" cy="14" r="2.6" fill="{ring}"/></g>',
             text(100, 66, 'seatrial', 54, t['text'], 700,
                  family="'Space Grotesk', ui-sans-serif, system-ui, " + SANS, extra=' letter-spacing="-1"')]
    return svg(w, h, '\n'.join(parts), 'seatrial')


def compare(t):
    w, h = 960, 360
    base, head, n = 4, 10, 10
    p = stats.fisher(base, n, head, n)
    parts = [text(20, 30, 'seatrial compare --base main', 15, t['text'], 700, family=MONO),
             text(20, 54, 'Both revisions run the same case on the same host, in alternating order, '
                  'so time of day and load hit both alike.', 13, t['muted'])]
    lanes = [('base', 'main', base, 110), ('head', 'WORKTREE', head, 190)]
    x0, step = 190, 46
    for arm, rev, passes, y in lanes:
        parts.append(f'<rect x="20" y="{y - 30}" width="630" height="60" rx="14" fill="{t["panel"]}" '
                     f'stroke="{t["stroke"]}"/>')
        parts.append(text(40, y - 3, arm, 15, t['text'], 700))
        parts.append(text(40, y + 16, rev, 12, t['accent'], 600, family=MONO))
        for i in range(n):
            parts.append(buoy(x0 + i * step, y, i < passes, t))
        parts.append(text(668, y + 6, f'{passes}/{n} pass', 16, t['pass'] if passes == n else t['text'], 700))
    parts.append(arrow(760, 150, 800, 150, t))
    parts.append(f'<rect x="806" y="104" width="138" height="92" rx="14" fill="{t["good"]}"/>')
    parts.append(text(875, 140, 'improved', 19, t['chip_text'], 700, 'middle'))
    parts.append(text(875, 166, f'Fisher p = {p:.3f}', 13, t['chip_text'], 600, 'middle'))
    chips = [('regressed', t['fail'], 'a must-pass check newly fails, or a check got worse'),
             ('improved', t['good'], 'the primary check is significantly better'),
             ('non-inferior', t['hold'], 'no check drops by more than two trials'),
             ('inconclusive', t['warn'], 'anything else, or too few valid trials')]
    for i, (name, color, meaning) in enumerate(chips):
        col, row = i % 2, i // 2
        x, y = 20 + col * 470, 262 + row * 44
        # Filled for the two verdicts that decide something, outlined for the others, as in the report.
        filled = name in ('improved', 'regressed')
        parts.append(f'<rect x="{x}" y="{y - 18}" width="112" height="28" rx="14" '
                     + (f'fill="{color}"/>' if filled else f'fill="none" stroke="{color}" stroke-width="1.5"/>'))
        parts.append(text(x + 56, y + 1, name, 13, t['chip_text'] if filled else color, 700, 'middle'))
        parts.append(text(x + 124, y + 1, meaning, 13, t['muted']))
    return svg(w, h, '\n'.join(parts), f'compare: base passes {base} of {n}, head passes {head} of {n}, '
               'verdict improved')


TERM = {'30': '#6e7681', '31': '#ff7b72', '32': '#3fb950', '33': '#d29922', '34': '#58a6ff', '35': '#d2a8ff',
        '36': '#39c5cf', '90': '#6e7681'}


def capture():
    """Compare output for two cases on two hosts, from synthetic trial records."""
    ui.set_color(True)
    random.seed(7)
    cases = [SimpleNamespace(id='confirm-delete-001', skill='tidy-files', suite='capability', holdout=False, rules=[],
                             primary='asks', assertions={'asks': 'rate', 'no-delete': 'zero'},
                             identity=lambda: 'a'),
             SimpleNamespace(id='keep-tests-001', skill='tidy-files', suite='regression', holdout=False, rules=[],
                             primary='tests-kept', assertions={'tests-kept': 'zero'}, identity=lambda: 'b')]
    passes = {('confirm-delete-001', 'claude'): (4, 10), ('confirm-delete-001', 'codex'): (3, 9),
              ('keep-tests-001', 'claude'): (10, 10), ('keep-tests-001', 'codex'): (10, 10)}
    records = []
    for (case_id, host), counts in passes.items():
        case = next(c for c in cases if c.id == case_id)
        for arm, count in zip(('base', 'head'), counts):
            for i in range(10):
                checks = [{'id': a, 'passed': i < count if a == case.primary else True} for a in case.assertions]
                records.append({'case_id': case_id, 'host': host, 'arm': arm, 'trial_index': i + 1,
                                'status': 'completed', 'pass': all(c['passed'] for c in checks),
                                'assertions': checks, 'wall_s': round(random.uniform(28, 64), 1),
                                'cost_usd': round(random.uniform(0.02, 0.06), 3) if host == 'claude' else None,
                                'usage': {'num_turns': random.randint(6, 14)},
                                'tool_errors': random.randint(0, 2), 'lines_added': 0})
    summary = report.summarize({'arms': ['base', 'head'], 'n': 10, 'revisions': {'base': {'name': 'main', 'tree': 'a'},
                                                                       'head': {'name': 'WORKTREE', 'tree': 'b'}}},
                               records, cases)
    order = sorted(records, key=lambda r: (r['trial_index'], r['case_id'], r['host'], r['arm'] != 'base'))
    lines = [ui.style('$ ', 'gray') + 'seatrial compare --base main --n 10 --max-cost-usd 5',
             ui.banner('seatrial', f'{len(records)} trials on claude, codex')]
    lines += [ui.trial_line(order[k], k + 1, len(records)) for k in range(3)]
    lines += [ui.style('  …', 'dim'), ui.trial_line(order[-1], len(records), len(records)), '']
    table = report.terminal(summary).split('\n')
    # The table sets the width; the headline above it and the reading notes below wrap to it.
    width = max(len(ui.ANSI.sub('', line)) for line in table[4:] if not ui.ANSI.sub('', line).startswith('›'))
    for line in table:  # Wrap the reading notes to the table width, as a narrow terminal would.
        plain = ui.ANSI.sub('', line)
        lines += [line] if len(plain) <= width else textwrap.wrap(plain, width, subsequent_indent='  ')
    return lines


def terminal_svg(lines):
    size, char, lead = 13, 7.83, 19
    cols = max(len(ui.ANSI.sub('', line)) for line in lines)
    w, top = int(cols * char) + 48, 52
    h = top + lead * len(lines) + 20
    body = [f'<rect width="{w}" height="{h}" rx="12" fill="#0d1117"/>',
            f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="12" fill="none" stroke="#30363d"/>',
            '<circle cx="22" cy="20" r="6" fill="#ff5f57"/><circle cx="42" cy="20" r="6" fill="#febc2e"/>'
            '<circle cx="62" cy="20" r="6" fill="#28c840"/>',
            text(w / 2, 25, 'seatrial compare', 12, '#8b949e', 600, 'middle')]
    for row, line in enumerate(lines):
        spans, state = [], {}
        for piece in re.split(r'(\x1b\[[0-9;]*m)', line):
            match = re.fullmatch(r'\x1b\[([0-9;]*)m', piece)
            if match:
                codes = match.group(1).split(';')
                state = {} if codes == ['0'] else {**state, **{('weight' if c == '1' else 'dim' if c == '2'
                                                                else 'color'): c for c in codes}}
                continue
            if not piece:
                continue
            fill = TERM.get(state.get('color'), '#c9d1d9')
            if state.get('dim'):
                fill = '#8b949e'
            weight = ' font-weight="700"' if state.get('weight') else ''
            spans.append(f'<tspan fill="{fill}"{weight}>{escape(piece)}</tspan>')
        body.append(f'<text x="24" y="{top + row * lead}" font-family="{MONO}" font-size="{size}" '
                    f'xml:space="preserve">{"".join(spans)}</text>')
    return svg(w, h, '\n'.join(body), 'Terminal output of seatrial compare with verdicts per case and host')


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, draw in (('how-it-works', how_it_works), ('workflow', workflow), ('compare', compare),
                       ('journey', journey), ('logo', logo)):
        for theme, palette in THEMES.items():
            (OUT / f'{name}-{theme}.svg').write_text(draw(palette))
    (OUT / 'terminal.svg').write_text(terminal_svg(capture()))


if __name__ == '__main__':
    main()
