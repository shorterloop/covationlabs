"""Draws the charts of features/visuals.py as HTML and SVG, at publish time (not a feature: the loader skips _ files).

Every plot is drawn twice, wide and narrow, and the stylesheet shows the one that fits its container: an SVG that only
shrank would have unreadable words on a phone. Nothing here needs a script. Hovering a mark shows its numbers (<title>),
and every chart comes with its numbers as a table.
"""
import math
import re

from features._formkit import esc

TYPES = [
    ('column', 'Columns', 'Compare amounts side by side, or by month or year.'),
    ('bar', 'Bars', 'Compare amounts whose names are long.'),
    ('line', 'Line', 'Show change over time.'),
    ('area', 'Area', 'Change over time, with the amount filled in.'),
    ('pie', 'Pie', 'Parts of one whole, up to six.'),
    ('numbers', 'Numbers', 'A row of figures that stand on their own.'),
]
TYPE_IDS = [t[0] for t in TYPES]
# Colours for series, in this order, checked for colour-blind readers next to each other, on light and on dark pages.
LIGHT = ('#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647')
DARK = ('#338ced', '#e76624', '#00a888', '#d28e05', '#e24d8b', '#0aac23', '#9887ef', '#eb6263')
MAX_SERIES, MAX_ROWS, MAX_BARS, MAX_SLICES, MAX_NUMBERS = 8, 200, 40, 6, 8
WIDE, NARROW = (720, 340), (360, 280)
FONT = 12


# ================================================================ reading the table

def number(cell):
    """(value, decimals, currency sign, has %) of a typed cell. (None, ...) when it is empty; ValueError when it isn't a number."""
    s = re.sub(r"[\s\u00a0\u202f'’]", '', str(cell or ''))
    if s in ('', '-', '–', '—'):
        return None, 0, '', False
    s = s.replace('−', '-')
    sign = ''.join(re.findall(r'[$€£¥₹]', s))[:1]
    percent_ = s.endswith('%')
    s = re.sub(r'[$€£¥₹%]', '', s)
    if ',' in s and '.' in s:                        # the last one is the decimal mark: 1,234.50 or 1.234,50
        s = s.replace(',', '') if s.rfind('.') > s.rfind(',') else s.replace('.', '').replace(',', '.')
    elif ',' in s:
        s = s.replace(',', '') if re.fullmatch(r'[+-]?\d{1,3}(,\d{3})+', s) else s.replace(',', '.')
    if not re.fullmatch(r'[+-]?([0-9]{1,15}(\.[0-9]*)?|\.[0-9]+)', s):
        raise ValueError('not a number')
    return float(s), min(4, len(s.partition('.')[2])), sign, percent_


def table(cells):
    """(headings, rows) without the empty rows and columns around the data."""
    cells = [[str(c if c is not None else '').strip() for c in r] for r in cells or []]
    width = max((len(r) for r in cells), default=0)
    cells = [r + [''] * (width - len(r)) for r in cells]
    keep = [i for i in range(width) if i == 0 or any(r[i] for r in cells)]
    cells = [[r[i] for i in keep] for r in cells]
    return (cells[0] if cells else []), [r for r in cells[1:] if any(r)]


def read(v):
    """The numbers behind a chart: {'labels', 'series': [(name, values)], 'decimals', 'prefix', 'suffix', 'corner'}."""
    head, rows = table(v.get('cells'))
    if not rows or len(head) < 2:
        raise ValueError('Add at least one row with a label and a number')
    if len(head) - 1 > MAX_SERIES:
        raise ValueError(f'A chart shows up to {MAX_SERIES} series. Take out some columns, or make a second chart.')
    if len(rows) > MAX_ROWS:
        raise ValueError(f'A chart shows up to {MAX_ROWS} rows')
    if v['type'] in ('column', 'bar') and len(rows) > MAX_BARS:
        raise ValueError(f'Up to {MAX_BARS} bars can be read. Use a line chart for more rows.')
    if v['type'] == 'pie':
        head, rows = head[:2], [r[:2] for r in rows]
    series, places, signs, percents, seen = [], 0, set(), set(), set()
    for i, name in enumerate(head[1:], 1):
        values = []
        for r in rows:
            try:
                n, d, sign, pc = number(r[i])
            except ValueError:
                raise ValueError(f'“{r[i][:40]}” in the row “{r[0][:40]}” is not a number') from None
            values.append(n)
            if n is not None:
                places = max(places, d)
                signs.add(sign)
                percents.add(pc)
        name = name or f'Series {i}'
        while name in seen:
            name += ' (2)'
        seen.add(name)
        series.append((name, values))
    known = [x for _, vals in series for x in vals if x is not None]
    if not known:
        raise ValueError('There are no numbers yet')
    prefix, suffix = v.get('prefix') or '', v.get('suffix') or ''
    if not prefix and not suffix:                   # "$12" or "12%" in every cell: the axis says so too
        prefix = next(iter(signs)) if len(signs) == 1 else ''
        suffix = '%' if percents == {True} else ''
    if v['type'] == 'pie':
        if min(known) < 0:
            raise ValueError('A pie shows parts of a whole, so its numbers cannot be below zero')
        if not sum(known):
            raise ValueError('A pie needs at least one number above zero')
    if v['type'] in ('column', 'bar') and v.get('stacked') and min(known) < 0:
        raise ValueError('Stacked bars cannot show numbers below zero. Turn off stacking.')
    return {'labels': [r[0] for r in rows], 'series': series, 'decimals': places, 'prefix': prefix, 'suffix': suffix, 'corner': head[0]}


def read_numbers(v):
    _, rows = table(v.get('cells'))
    rows = [r + [''] * (3 - len(r)) for r in rows]
    if not rows:
        raise ValueError('Add at least one figure')
    if len(rows) > MAX_NUMBERS:
        raise ValueError(f'Up to {MAX_NUMBERS} figures fit in one row')
    return [(r[1], r[0], r[2]) for r in rows]


def check(v):
    """ValueError in plain words when the chart can't be drawn."""
    read_numbers(v) if v['type'] == 'numbers' else read(v)


# ================================================================ words and numbers

def fmt(x, d):
    if x is None:
        return '–'
    s = f'{abs(x):,.{d["decimals"]}f}'
    return f'{"−" if x < 0 else ""}{d["prefix"]}{s}{d["suffix"]}'


def tick_text(x, d, top, step):
    unit, mark = next(((u, m) for u, m in ((1e12, 'T'), (1e9, 'B'), (1e6, 'M'), (1e3, 'K')) if top >= max(u, 1e4)), (1, ''))
    n, s = abs(x) / unit, step / unit
    places = next((p for p in range(7) if abs(round(s, p) - s) < 1e-9 * max(1, s)), 6)
    suffix = d['suffix'] if len(d['suffix'].strip()) <= 2 else ''
    return f'{"−" if x < 0 else ""}{d["prefix"]}{n:,.{places}f}{mark if x else ""}{suffix}'


def wide(text, size=FONT):
    """About how wide a text is. A little generous: fonts differ."""
    w = 0
    for c in str(text):
        w += .32 if c in "iljtfr.,:;|!'()[] " else .88 if c in 'mwMW%@' else .68 if c.isupper() else .58 if ord(c) < 0x2e80 else 1
    return w * size


def cut(text, room):
    if wide(text) <= room:
        return text
    while text and wide(text + '…') > room:
        text = text[:-1]
    return text.rstrip() + '…' if text else ''


def wrap(text, room):
    """The text in one or two lines that fit, or None."""
    if wide(text) <= room:
        return [text]
    words = text.split(' ')
    for i in range(len(words) - 1, 0, -1):
        a, b = ' '.join(words[:i]), ' '.join(words[i:])
        if wide(a) <= room and wide(b) <= room:
            return [a, b]
    return None


def r1(x):
    """A coordinate: one decimal at most."""
    s = f'{x:.1f}'
    s = s[:-2] if s.endswith('.0') else s
    return '0' if s == '-0' else s


def text(x, y, words, anchor='middle', cls='cmsv__label'):
    return f'<text class="{cls}" x="{r1(x)}" y="{r1(y)}"' + (f' text-anchor="{anchor}"' if anchor != 'start' else '') + f'>{esc(words)}</text>'


def label_lines(x, y, words, anchor='middle'):
    return ''.join(text(x, y + i * 14, line, anchor) for i, line in enumerate(words))


def rule(x1, y1, x2, y2, cls='cmsv__grid'):
    return f'<line class="{cls}" x1="{r1(x1)}" y1="{r1(y1)}" x2="{r1(x2)}" y2="{r1(y2)}"/>'


def hit(x, y, w, h, title):
    return f'<rect class="cmsv__hit" x="{r1(x)}" y="{r1(y)}" width="{r1(w)}" height="{r1(h)}"><title>{esc(title)}</title></rect>'


# ================================================================ scales and marks

def ticks(low, high, want=5):
    if high <= low:
        high = low + (abs(low) or 1)
    raw = (high - low) / want
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw * .999)
    a, b = math.floor(low / step + 1e-9), math.ceil(high / step - 1e-9)
    return [round(i * step, 10) for i in range(a, b + 1)], step


def span(d, stacked, zero=True):
    if stacked:
        return 0, max(sum(vals[i] or 0 for _, vals in d['series']) for i in range(len(d['labels'])))
    known = [x for _, vals in d['series'] for x in vals if x is not None]
    low, high = min(known), max(known)
    if zero or low < .6 * high or low <= 0:            # bars always start at zero; a line need not when all its numbers are high
        low, high = min(0, low), max(0, high)
    return low, high


def bar(x, y, w, h, end, colour):
    """A bar with its data end ('up', 'down', 'right', 'left' or '') rounded and its foot square."""
    w, h = max(w, .5), max(h, .5)
    across, along = (w, h) if end in ('up', 'down') else (h, w)
    r = min(4, across / 2, along) if end else 0
    a, b, c, d = r1(x), r1(y), r1(x + w), r1(y + h)
    p = {'up': f'M{a} {d}V{r1(y + r)}Q{a} {b} {r1(x + r)} {b}H{r1(x + w - r)}Q{c} {b} {c} {r1(y + r)}V{d}Z',
         'down': f'M{a} {b}V{r1(y + h - r)}Q{a} {d} {r1(x + r)} {d}H{r1(x + w - r)}Q{c} {d} {c} {r1(y + h - r)}V{b}Z',
         'right': f'M{a} {b}H{r1(x + w - r)}Q{c} {b} {c} {r1(y + r)}V{r1(y + h - r)}Q{c} {d} {r1(x + w - r)} {d}H{a}Z',
         'left': f'M{c} {b}H{r1(x + r)}Q{a} {b} {a} {r1(y + r)}V{r1(y + h - r)}Q{a} {d} {r1(x + r)} {d}H{c}Z',
         '': f'M{a} {b}H{c}V{d}H{a}Z'}[end]
    return f'<path d="{p}" style="fill:{colour}"/>'


def row_title(d, i):
    label = d['labels'][i]
    if len(d['series']) == 1:
        return f'{label}: {fmt(d["series"][0][1][i], d)}'
    return label + '\n' + '\n'.join(f'{n}: {fmt(vals[i], d)}' for n, vals in d['series'])


def x_labels(d, xs, room):
    """(labels under a plot, lines they take): all of them when they fit on up to two lines, else every second, third…"""
    found = [wrap(t, room - 4) for t in d['labels']]
    if all(found):
        return ''.join(label_lines(x, 0, ln) for x, ln in zip(xs, found)), max(map(len, found))
    widest = max(wide(t) for t in d['labels']) + 12
    every = max(1, math.ceil(min(widest, 96) / room))  # long names are shortened: whole in the table and on hover
    return ''.join(text(x, 0, cut(t, every * room - 8)) for i, (x, t) in enumerate(zip(xs, d['labels'])) if i % every == 0), 1


def y_axis(d, marks, step, y_of, left, right):
    top = max(abs(marks[0]), abs(marks[-1]))
    return ''.join(rule(left, y_of(t), right, y_of(t), 'cmsv__axis' if t == 0 else 'cmsv__grid')
                   + text(left - 8, y_of(t) + 4, tick_text(t, d, top, step), 'end', 'cmsv__tick') for t in marks)


def axis_room(d, marks, step):
    top = max(abs(marks[0]), abs(marks[-1]))
    return max(wide(tick_text(t, d, top, step)) for t in marks) + 10


# ================================================================ the plots: each returns (svg contents, height)

def columns(d, colours, size, stacked):
    W, H = size
    n, k = len(d['labels']), len(d['series'])
    if W == NARROW[0] and n <= 12 and not all(wrap(t, (W - 44) / n - 4) for t in d['labels']):
        return bars(d, colours, size, stacked)         # names that don't fit under columns on a phone: bars instead
    low, high = span(d, stacked)
    marks, step = ticks(low, high)
    only = k == 1 and n <= 12 and all(wide(fmt(x, d)) <= (W - 8) / n - 4 for x in d['series'][0][1])
    left, right, top = 4 if only else axis_room(d, marks, step), W - 4, 22 if only else 10
    if only:                                           # every column carries its number: no axis, so the tallest fills the plot
        marks = [low, high]
    band = (right - left) / n
    xs = [left + band * (i + .5) for i in range(n)]
    under, rows = x_labels(d, xs, band)
    bottom = H - 12 - 14 * rows - (18 if only and low < 0 else 0)
    reach = (marks[-1] - marks[0]) or 1

    def y_of(value):
        return bottom - (value - marks[0]) / reach * (bottom - top)
    out = [rule(left, y_of(0), right, y_of(0), 'cmsv__axis') if only else y_axis(d, marks, step, y_of, left, right)]
    per = 1 if stacked else k
    w = min(24 if per > 1 else 40, (band * .72 - 2 * (per - 1)) / per)
    for i in range(n):
        if stacked:
            base, shown = 0, [(j, vals[i]) for j, (_, vals) in enumerate(d['series']) if vals[i]]
            for q, (j, value) in enumerate(shown):
                y0, y1 = y_of(base), y_of(base + value)
                gap = 2 if q and y0 - y1 > 3 else 0
                out.append(bar(xs[i] - w / 2, y1, w, y0 - y1 - gap, 'up' if q == len(shown) - 1 else '', colours[j]))
                base += value
        else:
            x = xs[i] - (w * k + 2 * (k - 1)) / 2
            for j, (_, vals) in enumerate(d['series']):
                value = vals[i]
                if value:
                    a, b = sorted((y_of(0), y_of(value)))
                    out.append(bar(x + j * (w + 2), a, w, b - a, 'up' if value > 0 else 'down', colours[j]))
                if only and value is not None:
                    out.append(text(xs[i], y_of(value) + (16 if value < 0 else -7), fmt(value, d), cls='cmsv__value'))
        out.append(hit(left + band * i, top, band, bottom - top, row_title(d, i)))
    out.append(f'<g transform="translate(0 {r1(H - 14 * rows + 6)})">{under}</g>')
    return ''.join(out), H


def bars(d, colours, size, stacked):
    W = size[0]
    n, k = len(d['labels']), len(d['series'])
    per = 1 if stacked else k
    thick = 20 if per == 1 else 14
    low, high = span(d, stacked)
    marks, step = ticks(low, high, 3 if W < 500 else 5)
    only = k == 1
    room = min(W * (.36 if W < 500 else .3), max(wide(t) for t in d['labels']) + 4)
    names = [wrap(t, room) or [cut(t, room)] for t in d['labels']]
    row = max(per * thick + 2 * (per - 1) + 14, 14 * max(map(len, names)) + 10)
    tip = max(wide(fmt(x, d)) for x in d['series'][0][1]) + 10 if only else 14
    left, right, top = room + 12 + (tip if only and low < 0 else 0), W - tip - 2, 4
    bottom = top + row * n
    lo, hi = (low, high) if only else (marks[0], marks[-1])
    reach = (hi - lo) or 1

    def x_of(value):
        return left + (value - lo) / reach * (right - left)
    out = []
    if only:
        out.append(rule(x_of(0), top, x_of(0), bottom, 'cmsv__axis'))
    else:
        peak = max(abs(lo), abs(hi))
        for t in marks:
            out.append(rule(x_of(t), top, x_of(t), bottom, 'cmsv__axis' if t == 0 else 'cmsv__grid'))
            out.append(text(x_of(t), bottom + 18, tick_text(t, d, peak, step), cls='cmsv__tick'))
    for i in range(n):
        mid = top + row * (i + .5)
        out.append(label_lines(room, mid + 4 - 7 * (len(names[i]) - 1), names[i], 'end'))
        if stacked:
            base, shown = 0, [(j, vals[i]) for j, (_, vals) in enumerate(d['series']) if vals[i]]
            for q, (j, value) in enumerate(shown):
                a, b = x_of(base), x_of(base + value)
                gap = 2 if q and b - a > 3 else 0
                out.append(bar(a + gap, mid - thick / 2, b - a - gap, thick, 'right' if q == len(shown) - 1 else '', colours[j]))
                base += value
        else:
            y = mid - (thick * k + 2 * (k - 1)) / 2
            for j, (_, vals) in enumerate(d['series']):
                value = vals[i]
                if value:
                    a, b = sorted((x_of(0), x_of(value)))
                    out.append(bar(a, y + j * (thick + 2), b - a, thick, 'right' if value > 0 else 'left', colours[j]))
                if only:
                    back = value is not None and value < 0
                    out.append(text(x_of(value or 0) + (-6 if back else 6), mid + 4, fmt(value, d), 'end' if back else 'start', 'cmsv__value'))
        out.append(hit(0, top + row * i, W, row, row_title(d, i)))
    return ''.join(out), bottom + (4 if only else 26)


def lines(d, colours, size, filled):
    W, H = size
    n, k = len(d['labels']), len(d['series'])
    marks, step = ticks(*span(d, False, zero=filled))
    left, top, right = axis_room(d, marks, step) + 4, 12, W - 12
    ends = [next((x for x in reversed(vals) if x is not None), None) for _, vals in d['series']]
    tags = []                                          # words at the line ends: the last number, or the names of a few lines
    if n > 1 and k == 1:
        tags = [fmt(ends[0], d)]
    elif n > 1 and k <= 4 and W > 500 and all(vals[-1] is not None for _, vals in d['series']):
        tags = [cut(name, 110) for name, _ in d['series']]
        spots = sorted((e - marks[0]) / (marks[-1] - marks[0]) * (H - 48) for e in ends)
        if any(b - a < 15 for a, b in zip(spots, spots[1:])):
            tags = []                                  # ends too close together to name there: the legend does it
    if tags:
        right = W - max(wide(t) for t in tags) - 14
    gap = (right - left) / max(1, n - 1)
    xs = [left + gap * i for i in range(n)] if n > 1 else [(left + right) / 2]
    under, rows = x_labels(d, xs, gap if n > 1 else right - left)
    bottom = H - 12 - 14 * rows

    def y_of(value):
        return bottom - (value - marks[0]) / (marks[-1] - marks[0]) * (bottom - top)
    out = [y_axis(d, marks, step, y_of, left, right)]
    for j, (_, vals) in enumerate(d['series']):
        runs, run = [], []
        for i, value in enumerate([*vals, None]):      # an empty cell is a gap in the line, never a zero
            if value is not None:
                run.append((xs[i], y_of(value)))
            elif run:
                runs.append(run)
                run = []
        for run in runs:
            if len(run) == 1:
                out.append(f'<circle cx="{r1(run[0][0])}" cy="{r1(run[0][1])}" r="4" style="fill:{colours[j]}"/>')
                continue
            path = 'M' + 'L'.join(f'{r1(x)} {r1(y)}' for x, y in run)
            if filled:
                out.append(f'<path d="{path}V{r1(y_of(0))}H{r1(run[0][0])}Z" style="fill:{colours[j]};fill-opacity:.12"/>')
            out.append(f'<path class="cmsv__line" d="{path}" style="stroke:{colours[j]}"/>')
    for j, (_, vals) in enumerate(d['series']):
        at = next((i for i in range(n - 1, -1, -1) if vals[i] is not None), None)
        if at is not None and n > 1:
            out.append(f'<circle class="cmsv__dot" cx="{r1(xs[at])}" cy="{r1(y_of(vals[at]))}" r="4" style="fill:{colours[j]}"/>')
            if tags:
                out.append(text(xs[at] + 9, y_of(vals[at]) + 4, tags[j], 'start', 'cmsv__value'))
    for i in range(n):
        a = left if i == 0 else xs[i] - gap / 2
        b = right if i == n - 1 else xs[i] + gap / 2
        out.append(hit(a, top, b - a, bottom - top, row_title(d, i)))
    out.append(f'<g transform="translate(0 {r1(H - 14 * rows + 6)})">{under}</g>')
    return ''.join(out), H


def slices(d):
    """(label, value) of a pie: the smallest ones become "Other" when there are too many."""
    parts = [(t, x) for t, x in zip(d['labels'], d['series'][0][1]) if x]
    if len(parts) > MAX_SLICES:
        big = sorted(range(len(parts)), key=lambda i: -parts[i][1])[:MAX_SLICES - 1]
        parts = [parts[i] for i in sorted(big)] + [('Other', sum(p[1] for i, p in enumerate(parts) if i not in big))]
    return parts


def pie(d, colours, total, parts):
    R, r, c = 98, 58, 100
    out, at = [], 0.0

    def point(radius, share):
        return f'{c + radius * math.sin(share * math.tau):.2f} {c - radius * math.cos(share * math.tau):.2f}'
    for (label, value), colour in zip(parts, colours):
        share = value / total
        title = f'<title>{esc(f"{label}: {fmt(value, d)} ({percent(share)})")}</title>'
        if share > .9999:
            return f'<circle cx="{c}" cy="{c}" r="{(R + r) // 2}" style="fill:none;stroke:{colour};stroke-width:{R - r}">{title}</circle>'
        a, b, big = at, at + share, int(share > .5)
        out.append(f'<path class="cmsv__slice" d="M{point(R, a)}A{R} {R} 0 {big} 1 {point(R, b)}L{point(r, b)}A{r} {r} 0 {big} 0 {point(r, a)}Z" '
                   f'style="fill:{colour}">{title}</path>')
        at = b
    return ''.join(out)


def percent(share):
    n = share * 100
    return '<1%' if 0 < n < .5 else f'{n:.0f}%'


# ================================================================ a whole chart

def colour_list(v, names, dark):
    chosen = v.get('colors') or {}
    slots = DARK if dark else LIGHT
    base = [f'var(--cms-accent,{slots[0]})'] if len(names) == 1 else slots
    return [chosen.get(n) or base[i % len(base)] for i, n in enumerate(names)]


def coloured(v):
    """The names that have a colour of their own: the series, or the slices of a pie."""
    if v['type'] == 'numbers':
        return []
    d = read(v)
    return [t for t, _ in slices(d)] if v['type'] == 'pie' else [n for n, _ in d['series']]


def legend(names, colours, notes=None):
    items = ''.join(f'<li><span class="cmsv__key" style="background:{c}"></span><span>{esc(n)}</span>'
                    + (f' <span class="cmsv__note">{esc(notes[i])}</span>' if notes else '') + '</li>'
                    for i, (n, c) in enumerate(zip(names, colours)))
    return f'<ul class="cmsv__legend">{items}</ul>'


def data_table(v):
    d = read(v)
    head = ''.join(f'<th scope="col">{esc(x)}</th>' for x in [d['corner'], *(n for n, _ in d['series'])])
    rows = ''.join(f'<tr><th scope="row">{esc(t)}</th>' + ''.join(f'<td>{esc(fmt(vals[i], d))}</td>' for _, vals in d['series']) + '</tr>'
                   for i, t in enumerate(d['labels']))
    return f'<table class="cmsv__table"><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>'


def figures(v):
    out = []
    for value, label, note in read_numbers(v):
        try:
            n, places, sign, pc = number(value)
            if n is not None:
                value = fmt(n, {'decimals': places, 'prefix': v.get('prefix') or sign, 'suffix': v.get('suffix') or ('%' if pc else '')})
        except ValueError:
            pass                                        # "24/7" or "4.8 out of 5" stays as it was typed
        out.append(f'<div class="cmsv__figure"><dt>{esc(label)}</dt><dd><span class="cmsv__big">{esc(value)}</span>'
                   + (f' <span class="cmsv__note">{esc(note)}</span>' if note else '') + '</dd></div>')
    return f'<dl class="cmsv__figures">{"".join(out)}</dl>'


def draw(v, dark=False):
    """The chart without its heading: plot, legend and table."""
    if v['type'] == 'numbers':
        return figures(v)
    d = read(v)
    name = esc(v.get('title') or v.get('name') or 'Chart')
    if v['type'] == 'pie':
        parts = slices(d)
        total = sum(x for _, x in parts)
        names = [t for t, _ in parts]
        colours = colour_list(v, names, dark)
        notes = [fmt(x, d) if d['suffix'] == '%' else f'{fmt(x, d)} ({percent(x / total)})' for _, x in parts]
        body = (f'<div class="cmsv__pie"><svg class="cmsv__round" viewBox="0 0 200 200" role="img" aria-label="{name}">{pie(d, colours, total, parts)}</svg>'
                + legend(names, colours, notes) + '</div>')
    else:
        names = [n for n, _ in d['series']]
        colours = colour_list(v, names, dark)
        stacked = bool(v.get('stacked')) and len(names) > 1
        plots = []
        for size, cls in ((WIDE, 'wide'), (NARROW, 'narrow')):
            inner, h = (columns(d, colours, size, stacked) if v['type'] == 'column' else bars(d, colours, size, stacked) if v['type'] == 'bar'
                        else lines(d, colours, size, v['type'] == 'area'))
            plots.append(f'<svg class="cmsv__svg cmsv__svg--{cls}" viewBox="0 0 {size[0]} {r1(h)}" role="img" aria-label="{name}">{inner}</svg>')
        body = (legend(names, colours) if len(names) > 1 else '') + f'<div class="cmsv__plot">{"".join(plots)}</div>'
    if v.get('showTable', True):
        return body + (f'<details class="cmsv__data"><summary>{esc(v.get("tableLabel") or "Show the data")}</summary>'
                       f'<div class="cmsv__scroll">{data_table(v)}</div></details>')
    return body + f'<div class="cmsv__unseen">{data_table(v)}</div>'
