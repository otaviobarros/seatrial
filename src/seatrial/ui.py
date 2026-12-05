"""Terminal output: color, symbols, tables, panels, progress, and prompts.

Color and arrow-key menus turn on only for an interactive terminal. NO_COLOR,
--no-color, a pipe, or TERM=dumb turn them off; prompts then read plain lines,
so scripts and agents can drive every prompt through stdin.

Colors come from the seatrial Sonar tokens that the HTML report and badge use
(share.DARK and share.LIGHT): exact on a 24-bit terminal, the nearest of 256
colors on a 256-color one, and the basic ANSI colors elsewhere. The light
tokens are used when the terminal reports a light background.
"""
import os
import re
import select
import shutil
import sys
import time

# Old color names, kept so every caller reads the Sonar tokens: success is mint, failure is coral.
ALIASES = {'green': 'safe', 'red': 'bad', 'yellow': 'warn', 'cyan': 'accent', 'blue': 'accent',
           'magenta': 'accent', 'gray': 'muted'}
# Each token on a terminal of 16 colors.
BASIC = {'accent': '36', 'good': '36', 'safe': '32', 'warn': '33', 'bad': '31', 'hold': '39', 'soft': '39',
         'fg': '39', 'muted': '90', 'line': '90', 'on-color': '30'}
SGR = {'bold': '1', 'dim': '2', 'italic': '3', 'underline': '4'}
STATUS_STYLE = {'completed': 'safe', 'control': 'accent', 'usage_limit': 'bad', 'auth_error': 'bad',
                'harness_error': 'bad', 'timeout': 'warn', 'host_stall': 'warn', 'incomplete': 'warn',
                'trace_incomplete': 'warn', 'stale': 'warn', 'contaminated': 'bad', 'wrong_model': 'bad',
                'grader_timeout': 'bad'}
# The Sonar verdict tokens. Chips are filled for improved and regressed, outlined for the other two.
VERDICT_STYLE = {'improved': 'good', 'non-inferior': 'hold', 'regressed': 'bad', 'inconclusive': 'warn'}
FILLED = ('improved', 'regressed')
ANSI = re.compile(r'\x1b\[[0-9;]*m')
_color = None
_theme = None


def set_color(enabled):
    global _color
    _color = enabled


def color_enabled(stream=None):
    if _color is not None:
        return _color
    stream = stream or sys.stdout
    return (stream.isatty() and 'NO_COLOR' not in os.environ and os.environ.get('TERM') != 'dumb')


def interactive():
    return sys.stdin.isatty() and sys.stdout.isatty()


def depth():
    """Colors the terminal shows: 24 (true color), 8 (256 colors), or 4 (16 colors)."""
    env = os.environ
    if env.get('COLORTERM', '').lower() in ('truecolor', '24bit') or 'WT_SESSION' in env or \
            env.get('TERM_PROGRAM') in ('iTerm.app', 'vscode', 'WezTerm', 'ghostty'):
        return 24
    return 8 if '256' in env.get('TERM', '') else 4


def theme():
    """'light' when the terminal reports a light background, else 'dark' (the Sonar default)."""
    global _theme
    if _theme is None:
        _theme = _detect_theme()
    return _theme


def set_theme(name):
    global _theme
    _theme = name


def _detect_theme():
    fgbg = os.environ.get('COLORFGBG', '').split(';')[-1]  # Set by some terminals, such as iTerm2 and rxvt.
    if fgbg.isdigit():
        return 'light' if int(fgbg) in (7, 15) else 'dark'
    background = _query_background()
    if background:
        r, g, b = background
        return 'light' if 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.5 else 'dark'
    return 'dark'


def _query_background():
    """The terminal's background as (r, g, b) in 0..1, asked with OSC 11; None when it does not answer."""
    if not (interactive() and color_enabled()):
        return None
    try:
        import termios
        import tty
    except ImportError:
        return None
    fd = sys.stdin.fileno()
    try:
        # A background job that changed the terminal mode would be stopped by SIGTTOU.
        if os.getpgrp() != os.tcgetpgrp(fd):
            return None
        saved = termios.tcgetattr(fd)
    except (termios.error, OSError):
        return None
    answer = ''
    try:
        tty.setcbreak(fd)
        # Follow OSC 11 with a device-attributes query, which every terminal answers after it: reading up to
        # that answer leaves no late OSC 11 reply in the input for the shell or the next prompt to read.
        sys.stdout.write('\x1b]11;?\x1b\\\x1b[c')
        sys.stdout.flush()
        deadline = time.monotonic() + 1.0
        while not re.search(r'\x1b\[\?[0-9;]*c', answer):
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([fd], [], [], left)[0]:
                break
            answer += os.read(fd, 64).decode(errors='replace')
    except OSError:
        return None
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)
    found = re.search(r'rgb:([0-9a-f]+)/([0-9a-f]+)/([0-9a-f]+)', answer, re.I)
    return tuple(int(c, 16) / (16 ** len(c) - 1) for c in found.groups()) if found else None


def tokens(name=None):
    """The Sonar colors of one theme, by token without the --sr- prefix, such as {'accent': '#4FD1FF'}."""
    from seatrial import share
    css = share.LIGHT if (name or theme()) == 'light' else share.DARK
    pairs = (item.split(':', 1) for item in css.split(';'))
    return {key.removeprefix('--sr-'): value for key, value in pairs if value.startswith('#')}


def _rgb(hex_color):
    return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))


def _xterm256(rgb):
    """The nearest xterm 256-color index to an (r, g, b) of 0..255."""
    steps = (0, 95, 135, 175, 215, 255)
    cube = [min(range(6), key=lambda i: abs(steps[i] - c)) for c in rgb]
    cube_rgb = [steps[i] for i in cube]
    gray = min(range(24), key=lambda i: abs(8 + 10 * i - sum(rgb) / 3))
    gray_rgb = (8 + 10 * gray,) * 3
    distance = lambda a: sum((x - y) ** 2 for x, y in zip(a, rgb))
    if distance(gray_rgb) < distance(cube_rgb):
        return 232 + gray
    return 16 + 36 * cube[0] + 6 * cube[1] + cube[2]


def _code(token, background=False):
    """The SGR code that paints a Sonar token as the text or background color."""
    bits = depth()
    if bits == 4:
        code = BASIC.get(token, '39')
        return str(int(code) + 10) if background else code
    rgb = _rgb(tokens()[token])
    lead = '48' if background else '38'
    return f'{lead};2;{rgb[0]};{rgb[1]};{rgb[2]}' if bits == 24 else f'{lead};5;{_xterm256(rgb)}'


def style(text, *names):
    """Paint text with SGR attributes (bold, dim), Sonar tokens (accent, safe), or backgrounds (on-accent)."""
    if not color_enabled() or not names:
        return str(text)
    codes = []
    for name in names:
        name = ALIASES.get(name, name)
        if name == 'dim' and depth() > 4:
            name = 'muted'  # The Sonar muted ink reads better than faint text.
        if name in SGR:
            codes.append(SGR[name])
        elif name.startswith('on-') and name[3:] in BASIC:
            codes.append(_code(name[3:], background=True))
        elif name in BASIC:
            codes.append(_code(name))
    return f'\x1b[{";".join(codes)}m{text}\x1b[0m' if codes else str(text)


def width(text):
    return len(ANSI.sub('', str(text)))


def count(number, noun):
    return f"{number} {noun}{'' if number == 1 else 's'}"


def ok(text):
    return f"{style('✓', 'green')} {text}"


def bad(text):
    return f"{style('✗', 'red')} {text}"


def warn(text):
    return f"{style('!', 'yellow')} {text}"


def info(text):
    return f"{style('›', 'cyan')} {text}"


def chip(text, token='accent', filled=True):
    """A Sonar chip: the word on its color when filled, the word in its color when outlined.

    Without color both read as [word], so the chip stays a separate token in plain text."""
    if not color_enabled():
        return f'[{text}]'
    if filled and depth() == 4 and BASIC.get(token) in ('39', '90'):
        filled = False  # Black on the default or gray background of 16 colors would barely show.
    if filled:
        return style(f' {text} ', 'bold', f'on-{token}', 'on-color')
    return style(f'[{text}]', token)


def verdict_chip(word):
    """The chip of one verdict word: improved, non-inferior, inconclusive, or regressed."""
    return chip(word, VERDICT_STYLE.get(word, 'muted'), word in FILLED)


def banner(title, subtitle=''):
    return chip(title) + (f"  {style(subtitle, 'dim')}" if subtitle else '')


def term_width(limit=100):
    return min(limit, shutil.get_terminal_size((100, 20)).columns)


def rule(char='─'):
    return style(char * min(72, term_width()), 'line')


def wrap(text, size, indent=''):
    """Wrap text that may hold color codes at spaces, to at most size visible characters a line."""
    lines, line = [], ''
    for word in str(text).split(' '):
        if line and width(line) + 1 + width(word) > size:
            # A color open at the break carries on to the next line.
            codes = ANSI.findall(line)
            reset = max((i for i, c in enumerate(codes) if c == '\x1b[0m'), default=-1)
            carry = ''.join(codes[reset + 1:])
            lines.append(line + ('\x1b[0m' if carry else ''))
            line = indent + carry + word
        else:
            line = f'{line} {word}' if line else word
    return lines + [line]


def panel(lines, token=None, size=None):
    """A square Sonar card: a thin border in the line color and, given a token, a heavy top in that color.

    Without color the card is the bare lines, so logs and agents read only the words."""
    if not color_enabled():
        return '\n'.join(lines)
    size = size or term_width()
    inner = size - 4
    # A word wider than the card, such as a long path, is cut so the right border stays in place.
    body = [''] + [_clip(part, inner) for line in lines for part in (wrap(line, inner) if line else [''])] + ['']
    edge = style('│', 'line')
    top = (style('┍' + '━' * (size - 2) + '┑', token) if token else style('┌' + '─' * (size - 2) + '┐', 'line'))
    out = [top] + [f'{edge} {line}{" " * (inner - width(line))} {edge}' for line in body]
    return '\n'.join(out + [style('└' + '─' * (size - 2) + '┘', 'line')])


def section(title, size=None):
    """A section heading: the small uppercase label, then a rule to the edge."""
    size = size or term_width()
    label = str(title).upper()
    return style(label, 'bold', 'muted') + ' ' + style('─' * max(size - len(label) - 1, 3), 'line')


def rate_bar(rate, token, size=20):
    """A pass-rate track: the rate filled in a token's color, the rest in the line color."""
    filled = round(size * rate)
    return style('━' * filled, token) + style('─' * (size - filled), 'line')


def rows(pairs, indent=2, size=None):
    """Label and value lines with a hanging indent, wrapped to the width; values may span lines."""
    size = size or term_width()
    pad = max(width(label) for label, _ in pairs) + 2
    lines = []
    for label, value in pairs:
        parts = wrap(value, size - indent - pad, ' ' * 0)
        lines.append(' ' * indent + style(label, 'dim') + ' ' * (pad - width(label)) + parts[0])
        lines += [' ' * (indent + pad) + part for part in parts[1:]]
    return lines


def facts(pairs, size=None):
    """Label and value rows in a card, such as Changed: skills/tidy-files/SKILL.md."""
    pad = max(width(label) for label, _ in pairs) + 3
    if not color_enabled():
        return '\n'.join(f'{label}:{" " * (pad - width(label) - 1)}{value}' for label, value in pairs)
    size = size or term_width()
    lines = []
    for label, value in pairs:
        parts = wrap(value, size - 4 - pad)
        lines.append(style(label, 'dim') + ' ' * (pad - width(label)) + parts[0])
        lines += [' ' * pad + part for part in parts[1:]]
    return panel(lines, size=size)


def table(headers, rows, max_width=None):
    """Align rows in columns. Cells may hold color codes; the last column wraps by truncation.

    Headers are the small uppercase Sonar labels when color is on."""
    max_width = max_width or shutil.get_terminal_size((120, 20)).columns
    if color_enabled():
        headers = [str(h).upper() for h in headers]
    cells = [[str(c) for c in headers]] + [[str(c) for c in row] for row in rows]
    widths = [max(width(row[i]) for row in cells) for i in range(len(headers))]
    room = max_width - sum(widths[:-1]) - 2 * (len(widths) - 1)
    if widths and room > 10 and widths[-1] > room:
        widths[-1] = room
    lines = []
    for index, row in enumerate(cells):
        parts = []
        for i, cell in enumerate(row):
            if i == len(row) - 1 and width(cell) > widths[i]:
                cell = ANSI.sub('', cell)[:widths[i] - 1] + '…'
            parts.append(cell + ' ' * (widths[i] - width(cell)))
        text = '  '.join(parts).rstrip()
        lines.append(style(text, 'dim') if index == 0 and color_enabled() else
                     style(text, 'bold') if index == 0 else text)
        if index == 0:
            lines.append(style('  '.join('─' * w for w in widths), 'line'))
    return '\n'.join(lines)


def status(text):
    return style(text, STATUS_STYLE.get(text, 'warn'))


def verdict(text):
    """A verdict cell: the chip of the leading verdict word, then any qualifiers (costlier, noisy) as text."""
    if not color_enabled():
        return str(text)
    # The word may be followed by *, a sequential stop such as (n=9 significant), or comma-led notes.
    found = re.match(r'([a-z-]+)(\*?)[,\s]*(.*)$', str(text))
    word, star, rest = found.groups() if found else ('', '', '')
    if word not in VERDICT_STYLE:
        return style(text, 'dim')
    rest = rest.strip()
    tail = style(rest, 'warn' if 'costlier' in rest else 'safe' if 'cheaper' in rest else 'dim') if rest else ''
    return ' '.join(part for part in (verdict_chip(word) + star, tail) if part)


def _blend(a, b, t):
    return '#' + ''.join(f'{round(x + (y - x) * t):02X}' for x, y in zip(_rgb(a), _rgb(b)))


def bar(done, total, size=24):
    """A progress track: filled from the accent to mint, the rest in the line color."""
    filled = int(size * done / total) if total else size
    if not color_enabled():
        return '█' * filled + '░' * (size - filled)
    if depth() == 24:
        colors = tokens()
        cells = []
        for i in range(filled):
            r, g, b = _rgb(_blend(colors['accent'], colors['safe'], i / max(size - 1, 1)))
            cells.append(f'\x1b[38;2;{r};{g};{b}m━')
        return ''.join(cells) + '\x1b[0m' + style('━' * (size - filled), 'line')
    return style('━' * filled, 'accent') + style('━' * (size - filled), 'line')


def trial_line(record, finished, scheduled):
    """One progress line for a finished trial."""
    passed = record.get('pass')
    mark = style('✓', 'safe') if passed else style('✗', 'bad') if passed is False else style('•', 'warn')
    cost = record.get('cost_usd')
    extras = [f"{record['wall_s']}s" if record.get('wall_s') is not None else None,
              f'${cost:.3f}' if isinstance(cost, (int, float)) else None]
    state = record['status']
    shown = '' if state == 'completed' and color_enabled() else f' {status(state)}'
    return (f"{bar(finished, scheduled)} {style(f'{finished:>3}/{scheduled}', 'bold')} {mark} {record['case_id']} "
            f"{style(record['host'], 'accent')} {record['arm']} #{record['trial_index']}{shown} "
            + style(' '.join(e for e in extras if e), 'dim'))


_live = {}


def _clip(text, size):
    """Text that may hold color codes, cut to at most size visible characters with an ellipsis."""
    if width(text) <= size:
        return text
    out, shown = [], 0
    for piece in re.split(r'(\x1b\[[0-9;]*m)', text):
        if ANSI.fullmatch(piece):
            out.append(piece)
        elif shown < size - 1:
            out.append(piece[:size - 1 - shown])
            shown += len(out[-1])
    return ''.join(out) + '…\x1b[0m'


def live(line, stream, keep=False):
    """Show a progress line in place on a color terminal; keep=True leaves it in the scrollback.

    Elsewhere every line is printed, so logs and agents see each trial."""
    if not (color_enabled(stream) and stream.isatty()):
        print(line, file=stream, flush=True)
        return
    if not keep:
        # A line that wraps could not be cleared by the next one: clip it to the terminal.
        line = _clip(line, shutil.get_terminal_size((100, 20)).columns - 1)
    stream.write('\r\x1b[2K' + line + ('\n' if keep else ''))
    stream.flush()
    _live[id(stream)] = not keep


def end_live(stream):
    """Close an open progress line, so the next output starts on its own line."""
    if _live.pop(id(stream), False):
        stream.write('\n')
        stream.flush()


# Prompts. Each reads a plain line when no terminal is attached.

def ask(question, default=None, validate=None):
    hint = f" {style(f'[{default}]', 'dim')}" if default not in (None, '') else ''
    while True:
        try:
            answer = input(f"{style('?', 'accent')} {question}{hint} ").strip()
        except EOFError:
            answer = ''
        answer = answer or (str(default) if default is not None else '')
        problem = validate(answer) if validate else None
        if not problem:
            return answer
        print(bad(problem))
        if not sys.stdin.isatty():
            raise SystemExit(2)


def confirm(question, default=True):
    answer = ask(question + style(' (Y/n)' if default else ' (y/N)', 'dim'), '').lower()
    return default if not answer else answer.startswith('y')


def choose(question, options, default=0):
    """Pick one option; options are (value, label) pairs. Arrow keys on a terminal, numbers elsewhere."""
    if interactive() and color_enabled():
        picked = _arrow_menu(question, options, default)
        if picked is not None:
            return picked
    print(f"{style('?', 'accent')} {question}")
    for index, (_, label) in enumerate(options, 1):
        print(f"  {style(str(index), 'cyan')}. {label}")
    valid = lambda a: None if a.isdigit() and 1 <= int(a) <= len(options) else f'enter 1-{len(options)}'
    return options[int(ask('Choose', default + 1, valid)) - 1][0]


def choose_many(question, options, preselected=()):
    """Pick several options by number, comma separated; empty keeps the preselection, 'all' picks all."""
    print(f"{style('?', 'accent')} {question}")
    for index, (value, label) in enumerate(options, 1):
        mark = style('●', 'green') if value in preselected else style('○', 'gray')
        print(f"  {mark} {style(str(index), 'cyan')}. {label}")

    def parse(answer):
        if answer in ('', 'all'):
            return None
        parts = [p.strip() for p in answer.split(',') if p.strip()]
        if all(p.isdigit() and 1 <= int(p) <= len(options) for p in parts):
            return None
        return f'enter numbers 1-{len(options)} separated by commas, or all'
    answer = ask('Numbers (comma separated, "all")', ','.join(
        str(i) for i, (v, _) in enumerate(options, 1) if v in preselected) or 'all', parse)
    if answer == 'all':
        return [v for v, _ in options]
    return [options[int(p) - 1][0] for p in answer.split(',') if p.strip()]


def _arrow_menu(question, options, default):
    try:
        import termios
        import tty
    except ImportError:
        return None
    index, fd = default, sys.stdin.fileno()
    try:
        saved = termios.tcgetattr(fd)
    except termios.error:
        return None
    out = sys.stdout

    def draw(first=False):
        if not first:
            out.write(f'\x1b[{len(options)}A')
        for i, (_, label) in enumerate(options):
            pointer = style('❯', 'accent') if i == index else ' '
            text = style(label, 'bold') if i == index else label
            out.write(f'\r\x1b[2K {pointer} {text}\n')
        out.flush()

    out.write(f"{style('?', 'accent')} {question} {style('(↑/↓, enter)', 'dim')}\n")
    draw(first=True)
    try:
        tty.setcbreak(fd)
        while True:
            key = sys.stdin.read(1)
            if key in ('\r', '\n'):
                return options[index][0]
            if key == '\x1b':
                sequence = sys.stdin.read(2)
                index = (index - 1) % len(options) if sequence == '[A' else (
                    (index + 1) % len(options) if sequence == '[B' else index)
            elif key in ('k', 'K'):
                index = (index - 1) % len(options)
            elif key in ('j', 'J'):
                index = (index + 1) % len(options)
            elif key.isdigit() and 1 <= int(key) <= len(options):
                index = int(key) - 1
            elif key in ('q', '\x03', '\x04'):
                raise KeyboardInterrupt
            draw()
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)
