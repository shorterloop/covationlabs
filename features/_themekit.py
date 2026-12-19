"""The theme kit: the uploaded template's own buttons, fields, headings, colours and fonts, read from its CSS and pages,
so everything the CMS adds to a site (forms, FAQs, the cookie banner, blog pages, library blocks) wears the template's
look instead of a look of its own. Not a feature (the loader skips _ files); themekit.py is its admin side.

    kit = get(ctx, folder)          # cached: worked out again only when a stylesheet, a page or an override changes
    kit['buttons']['primary']       # 'btn btn-primary': the classes our main buttons get. '' = the template styles bare
                                    # <button>s (nothing to add). None = the template has no buttons: our own look,
                                    # in the template's colours (the cms-btn classes in the bridge).
    kit['input']                    # {'class': 'form-control', 'select': 'form-select', 'field': 'field', 'form': '', ...}
    kit['bridge']                   # :root{--cms-accent:var(--accent-crimson);...} plus the fallback looks

How the template wins: our markup carries the template's own classes, our stylesheets come before the template's in
<head>, and every look of ours (colours, borders, fonts, sizes) sits in :where(...), which has no weight at all.
Overrides chosen in Design > From your template are kept in the store at 'design/themekit'.
"""
import html as htmllib
import json
import re
import threading
import time
import urllib.parse
from html.parser import HTMLParser

STORE_KEY = 'design/themekit'
OURS = re.compile(r'^(lib-|cmsf|cmsq|cmsc|cmsp|cmsv|blg-|cms-|fx-|ds-)')
SIZE = re.compile(r'(?:^|[-_])(xs|sm|small|lg|large|xl|big|mini|tiny|wide|block|full)$', re.I)
BTN_NAME = re.compile(r'(?:^|[-_])(btn|button|cta)(?:$|[-_])|^(btn|button|cta)', re.I)
CLASS = re.compile(r'^-?[_a-zA-Z][\w-]{0,60}$')
SAFE = re.compile(r'^[^;{}<>\\]{1,240}$')
TEXT_INPUT = {'', 'text', 'email', 'tel', 'url', 'number', 'date', 'search', 'password', 'datetime-local', 'month', 'week', 'time'}
NAMED = {'black', 'white', 'red', 'green', 'blue', 'navy', 'teal', 'crimson', 'orange', 'purple', 'gray', 'grey', 'silver', 'maroon',
         'olive', 'lime', 'aqua', 'fuchsia', 'yellow', 'gold', 'indigo', 'violet', 'tomato', 'coral', 'salmon', 'tan', 'brown', 'pink',
         'darkblue', 'darkred', 'darkgreen', 'royalblue', 'steelblue', 'slategray', 'dimgray', 'whitesmoke', 'ivory', 'beige'}
_lock = threading.RLock()
_cache = {}          # folder -> {'checked': t, 'sig': ..., 'kit': ...}
THROTTLE = 2.0       # seconds between checks of the files' sizes and times (a build calls this once per page)


# ================================================================ CSS, read just well enough

def _strip_comments(css):
    return re.sub(r'/\*.*?\*/', '', css, flags=re.S)


def _block_end(css, i):
    """Index after the } that closes the { at css[i]."""
    depth, n, q = 0, len(css), None
    while i < n:
        c = css[i]
        if q:
            if c == '\\':
                i += 1
            elif c == q:
                q = None
        elif c in '"\'':
            q = c
        elif c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return n


def split_top(text, sep):
    """Split on sep outside brackets and quotes."""
    out, depth, q, cur = [], 0, None, []
    for c in text:
        if q:
            cur.append(c)
            if c == q:
                q = None
            continue
        if c in '"\'':
            q = c
        elif c in '([':
            depth += 1
        elif c in ')]':
            depth = max(0, depth - 1)
        elif c == sep and depth == 0:
            out.append(''.join(cur))
            cur = []
            continue
        cur.append(c)
    out.append(''.join(cur))
    return out


def decls_of(body):
    out = {}
    for d in split_top(body, ';'):
        k, _, v = d.partition(':')
        k, v = k.strip().lower(), v.strip()
        if k and v and ('{' not in v):
            out[k] = re.sub(r'\s*!important\s*$', '', v, flags=re.I).strip()
    return out


def parse_css(css, media=''):
    """[(selector, {prop: value}, media)] of style rules, and [@import urls]. @media blocks are kept with their condition;
    @font-face, @keyframes and the like are skipped."""
    css = _strip_comments(css)
    rules, imports, i, n = [], [], 0, len(css)
    while i < n:
        while i < n and css[i] in ' \t\r\n;}':
            i += 1
        if i >= n:
            break
        if css[i] == '@':
            semi, brace = css.find(';', i), css.find('{', i)
            if semi != -1 and (brace == -1 or semi < brace):
                m = re.match(r'@import\s+(?:url\()?\s*["\']?([^"\')\s;]+)', css[i:semi + 1], re.I)
                if m:
                    imports.append(m.group(1))
                i = semi + 1
                continue
            if brace == -1:
                break
            prelude = css[i:brace].strip()
            end = _block_end(css, brace)
            name = prelude.split(None, 1)[0].lower()
            if name in ('@media', '@supports', '@layer', '@container', '@document'):
                cond = prelude[len(name):].strip() if name == '@media' else ''
                r2, i2 = parse_css(css[brace + 1:end - 1], media=(media + ' and ' + cond).strip(' and') if cond else media)
                rules += r2
                imports += i2
            i = end
            continue
        brace = css.find('{', i)
        if brace == -1:
            break
        sel = css[i:brace].strip()
        end = _block_end(css, brace)
        body = css[brace + 1:end - 1]
        if '{' in body:                    # CSS nesting: keep the outer declarations only
            body = re.sub(r'[^;{}]*\{[^{}]*\}', '', body)
        if sel:
            rules.append((sel, decls_of(body), media))
        i = end
    return rules, imports


SIMPLE = re.compile(r'^(?P<tag>[a-zA-Z][\w-]*|\*)?(?P<rest>(?:\.[_a-zA-Z-][\w-]*|\[[^\]]*\]|:[\w-]+(?:\([^)]*\))?)*)$')


def compound(sel):
    """(tag, {classes}, pseudo list, has attrs) of a single compound selector, or None."""
    sel = sel.strip()
    m = SIMPLE.match(sel)
    if not m:
        return None
    rest = m.group('rest') or ''
    classes = set(re.findall(r'\.([_a-zA-Z-][\w-]*)', rest))
    pseudo = re.findall(r':([\w-]+(?:\([^)]*\))?)', re.sub(r'\[[^\]]*\]', '', rest))
    attrs = re.findall(r'\[([^\]]*)\]', rest)
    return (m.group('tag') or '').lower(), classes, pseudo, attrs


def selectors(sel):
    return [s.strip() for s in split_top(sel, ',') if s.strip()]


def last_compound(sel):
    """(ancestors text, subject compound text) split at the last descendant or child combinator."""
    parts = re.split(r'\s*[>+~]\s*|\s+', sel.strip())
    parts = [p for p in parts if p]
    return parts[:-1], parts[-1] if parts else ''


# ================================================================ colours and values

def is_color(v):
    v = (v or '').strip().lower()
    return bool(re.fullmatch(r'#[0-9a-f]{3,8}', v) or re.match(r'(rgba?|hsla?|oklch|oklab|lab|lch|hwb|color|color-mix)\(', v) or v in NAMED)


def transparent(v):
    v = (v or '').strip().lower()
    if not v or v in ('transparent', 'none', 'inherit', 'initial', 'unset', 'currentcolor'):
        return True
    m = re.match(r'rgba?\(([^)]*)\)', v)
    if m:
        parts = re.split(r'[\s,/]+', m.group(1).strip())
        if len(parts) >= 4:
            try:
                a = parts[3]
                return float(a[:-1]) / 100 < .05 if a.endswith('%') else float(a) < .05
            except ValueError:
                return False
    return bool(re.fullmatch(r'#[0-9a-f]{3}0|#[0-9a-f]{6}00', v))


def safe(v):
    v = (v or '').strip()
    return v if SAFE.match(v) and 'url(' not in v.lower() and 'expression' not in v.lower() else ''


def to_rgb(v):
    v = (v or '').strip().lower()
    m = re.fullmatch(r'#([0-9a-f]{3,8})', v)
    if m:
        h = m.group(1)
        if len(h) in (3, 4):
            h = ''.join(c * 2 for c in h[:3])
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    m = re.match(r'rgba?\(\s*([\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)', v)
    if m:
        return tuple(int(float(x)) for x in m.groups())
    return {'white': (255, 255, 255), 'black': (0, 0, 0)}.get(v)


def bg_color(decls):
    """The colour a background declaration paints (the first colour of a gradient), raw."""
    for k in ('background-color', 'background'):
        v = decls.get(k, '')
        if not v:
            continue
        if k == 'background-color':
            return v
        if re.match(r'^(var\(--[\w-]+(?:,[^()]*)?\)|#[0-9a-fA-F]{3,8}|[a-zA-Z]+|(?:rgba?|hsla?|oklch|color-mix)\([^()]*(?:\([^()]*\)[^()]*)*\))$', v.strip()):
            return v.strip()
        m = re.search(r'(var\(--[\w-]+\)|#[0-9a-fA-F]{3,8}\b|(?:rgba?|hsla?|oklch)\([^)]*\))', v)
        if m and 'gradient' in v:
            return m.group(1)
        if v.strip().lower() in ('none', 'transparent'):
            return 'transparent'
    return ''


def font_family(decls):
    if decls.get('font-family'):
        return decls['font-family']
    f = re.sub(r'\s*/\s*', '/', decls.get('font', '').strip())
    toks = [t for t in split_top(f, ' ') if t]
    for i in range(len(toks) - 2, -1, -1):           # the family follows the size (or size/line-height)
        t = toks[i]
        if '/' in t or re.fullmatch(r'[\d.]+(px|rem|em|%|pt|vw|vh|ch|ex)|xx?-small|small|medium|large|xx?-large|smaller|larger', t):
            return ' '.join(toks[i + 1:]).strip()
    return ''


# ================================================================ pages, read for the classes they use

class _Scan(HTMLParser):
    VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.buttons, self.inputs, self.heads, self.sheets, self.styles = [], [], [], [], [], []
        self._btn, self._style = None, None

    def handle_starttag(self, tag, attrs):
        a = {k: (v or '') for k, v in attrs}
        cls = [c for c in a.get('class', '').split() if c]
        if tag == 'link' and 'stylesheet' in a.get('rel', '').lower() and a.get('href'):
            self.sheets.append(a['href'])
        if tag == 'style' and not any(k.startswith('data-cms') or k == 'data-cms-style' for k in a) and a.get('id') not in ('cms-design', 'blog-css'):
            self._style = []
        typ = a.get('type', '').lower()
        if tag in ('a', 'button') or (tag == 'input' and typ in ('submit', 'button')):
            self._btn = {'tag': tag, 'cls': cls, 'text': a.get('value', ''), 'depth': len(self.stack)}
            if tag == 'input':
                self.buttons.append(self._btn)
                self._btn = None
        elif tag in ('input', 'select', 'textarea') and (tag != 'input' or typ in TEXT_INPUT):
            anc = [(t, c) for t, c in reversed(self.stack)]
            self.inputs.append({'tag': tag, 'cls': cls, 'anc': anc[:4]})
        if tag in ('h1', 'h2', 'h3'):
            self.heads.append((tag, cls))
        if tag not in self.VOID:
            self.stack.append((tag, cls))

    def handle_endtag(self, tag):
        if tag == 'style' and self._style is not None:
            self.styles.append(''.join(self._style))
            self._style = None
        if self._btn and tag == self._btn['tag']:
            self.buttons.append(self._btn)
            self._btn = None
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self._style is not None:
            self._style.append(data)
        if self._btn is not None and len(self._btn['text']) < 60:
            self._btn['text'] = (self._btn['text'] + ' ' + data.strip()).strip()


def page_files(ctx, folder):
    """The frame page first (index.html), then up to 40 other pages."""
    try:                                            # pages features made (cookie policy, blog...) are ours, not the theme's
        made = ctx.made_in(folder) if hasattr(ctx, 'made_in') else set()
    except Exception:
        made = set()
    pages = [p for p in ctx.walk(folder, ctx.PAGE_EXT) if '/_cms/' not in p.as_posix()
             and p.relative_to(folder).as_posix() not in made]
    first = [p for p in pages if p.relative_to(folder).as_posix() == 'index.html']
    return first + [p for p in pages if p not in first][:40]


def css_files(ctx, folder):
    return [p for p in ctx.walk(folder, {'.css'}) if p.name not in ('cms-design.css', 'cms-library.css')]


def signature(ctx, folder):
    out = []
    for p in page_files(ctx, folder) + css_files(ctx, folder):
        try:
            st = p.stat()
            out.append((p.as_posix(), st.st_mtime_ns, st.st_size))
        except OSError:
            pass
    return tuple(out)


def resolve_href(folder, page, href):
    href = href.split('#')[0].split('?')[0].strip()
    if not href or re.match(r'^[a-z]+:|^//', href, re.I):
        return None
    href = urllib.parse.unquote(href)
    base = folder if href.startswith('/') else page.parent
    p = (base / href.lstrip('/')).resolve()
    try:
        p.relative_to(folder.resolve())
    except ValueError:
        return None
    return p if p.is_file() else None


# ================================================================ working out the kit

def analyse(ctx, folder):
    scan_pages = page_files(ctx, folder)
    buttons, inputs, heads, sheets, inline = [], [], [], [], []
    for i, p in enumerate(scan_pages):
        s = _Scan()
        try:
            s.feed(ctx.read(p))
            s.close()
        except Exception:
            continue
        buttons += s.buttons
        inputs += s.inputs
        heads += s.heads
        if i < 8:                                  # the stylesheets of the frame page and a few others
            for h in s.sheets:
                f = resolve_href(folder, p, h)
                if f and f not in sheets and f.name not in ('cms-design.css', 'cms-library.css'):
                    sheets.append(f)
            inline += s.styles
    if not sheets:
        sheets = css_files(ctx, folder)[:6]
    rules = []
    seen = set()

    def add_sheet(f, depth=0):
        if f in seen or depth > 2:
            return
        seen.add(f)
        try:
            r, imps = parse_css(ctx.read(f))
        except Exception:
            return
        for imp in imps:
            g = resolve_href(folder, f, imp)
            if g:
                add_sheet(g, depth + 1)
        rules.extend(r)
    for f in sheets:
        add_sheet(f)
    for css in inline:
        rules.extend(parse_css(css)[0])
    return build_kit(rules, buttons, inputs, heads)


def build_kit(rules, buttons, inputs, heads):
    # ---- the template's variables, and the rules that style one compound selector
    vars_ = {}
    for sel, d, media in rules:
        if media:
            continue
        if any(s in (':root', 'html', 'body', ':root,html') for s in selectors(sel)):
            for k, v in d.items():
                if k.startswith('--') and k not in vars_:
                    vars_[k] = v

    def resolve(v, depth=0):
        if depth > 6 or not v:
            return v
        def rep(m):
            name, fb = m.group(1), (m.group(2) or '').strip()
            return resolve(vars_.get(name) or fb, depth + 1) or ''
        return re.sub(r'var\(\s*(--[\w-]+)\s*(?:,([^()]*(?:\([^()]*\)[^()]*)*))?\)', rep, v)

    simple = []        # (tag, classes, decls, order) for base rules (no pseudo-classes, no media)
    for n, (sel, d, media) in enumerate(rules):
        if media and not re.search(r'min-width|screen|all', media):
            continue
        for s in selectors(sel):
            c = compound(s)
            if not c:
                continue
            tag, classes, pseudo, attrs = c
            if pseudo and not all(p.startswith(('not(', 'where(', 'is(')) for p in pseudo):
                continue
            if any(re.match(r'\s*(aria-(expanded|current|selected|pressed|checked)|data-(state|active|open)|open|selected|checked|disabled)\b', a, re.I)
                   for a in attrs):
                continue                           # a state (open menu, current page), not how the element normally looks
            simple.append((tag, classes, d, n if not media else n + 100000, s))
    styled_classes = {c for _, cl, _, _, _ in simple for c in cl}

    by_weight = sorted(simple, key=lambda x: (len(x[1]) + (1 if x[0] else 0), x[3]))   # sorted once, not per call
    by_order = sorted(simple, key=lambda x: x[3])
    merged_seen, element_seen = {}, {}

    def merged(classes, tag):
        key = (frozenset(classes), tag)
        if key not in merged_seen:
            out = {}
            for t, cl, d, order, s in by_weight:
                if not cl or not cl <= classes or (t and t not in (tag, '*')):
                    continue
                out.update(d)
            merged_seen[key] = out
        return dict(merged_seen[key])

    def element_rule(tag):
        if tag not in element_seen:
            out = {}
            for t, cl, d, order, s in by_order:
                if t == tag and not cl:
                    out.update(d)
            element_seen[tag] = out
        return dict(element_seen[tag])

    def looks_like_button(d):
        bg = bg_color(d)
        filled = bg and not transparent(resolve(bg))
        bordered = bool(re.search(r'\d', d.get('border', '') + d.get('border-width', '') + d.get('border-color', ''))) or \
            bool(d.get('border-color')) or (d.get('border', '') not in ('', '0', 'none') and 'none' not in d.get('border', ''))
        padded = any(k in d for k in ('padding', 'padding-inline', 'padding-left', 'min-height', 'height', 'padding-block'))
        return (filled or bordered) and padded

    def holds_words(name, d):
        """False for a button made for a picture only (a menu, close or arrow button): a fixed square, or named so. Words
        in it would run over the edges."""
        if re.search(r'(?:^|[\s_-])(?:icon|close|burger|hamburger|menu|toggle|switch|arrow|chevron|prev|next|dot|tab|play|social)(?:$|[\s_-]|btn|button)', name, re.I):
            return False
        px = lambda v: re.fullmatch(r'\s*([\d.]+)(px|rem|em)\s*', resolve(v) or '') if v else None
        w = px(d.get('width') or d.get('inline-size'))
        return not (w and float(w.group(1)) * (1 if w.group(2) == 'px' else 16) <= 72)

    def kind_of(d):
        bg = bg_color(d)
        if bg and not transparent(resolve(bg)):
            return 'filled'
        if d.get('border') or d.get('border-width') or d.get('border-color'):
            return 'outline'
        return 'text'

    # ---- buttons
    combos = {}
    for b in buttons:
        cls = [c for c in b['cls'] if not OURS.match(c) and c in styled_classes]
        sizes = [c for c in cls if SIZE.search(c) and len(cls) > 1]
        base = tuple(c for c in cls if c not in sizes)
        if not base:
            continue
        d = merged(set(base), b['tag'])
        if not looks_like_button(d) or not holds_words(' '.join(base), d):
            continue
        k = ' '.join(base)
        e = combos.setdefault(k, {'classes': k, 'count': 0, 'kind': kind_of(d), 'tags': set(), 'sample': '', 'sizes': set(), 'decls': d})
        e['count'] += 1
        e['tags'].add(b['tag'])
        e['sizes'].update(sizes)
        if not e['sample'] and b['text']:
            e['sample'] = b['text'][:40]
    found = sorted(combos.values(), key=lambda e: -e['count'])

    def score_primary(e):
        name = e['classes'].lower()
        # named like a button counts for more than being everywhere: a menu item is on every page too
        return (e['kind'] == 'filled') * 100 + min(e['count'], 12) * 3 + (8 if re.search(r'primary|solid|main|accent|brand|cta|fill', name) else 0) + \
            (40 if BTN_NAME.search(name) else 0) + (2 if 'button' in e['tags'] else 0) - (6 if re.search(r'secondary|outline|ghost|light|alt|link', name) else 0)
    primary = max(found, key=score_primary) if found else None
    if primary and primary['kind'] != 'filled' and any(e['kind'] == 'filled' for e in found):
        primary = max((e for e in found if e['kind'] == 'filled'), key=score_primary)
    secondary = None
    if primary:
        pbase = set(primary['classes'].split())
        cands = [e for e in found if e is not primary]

        def score_secondary(e):
            name = e['classes'].lower()
            shared = len(pbase & set(e['classes'].split()))
            return (shared > 0) * 20 + (e['kind'] in ('outline', 'text')) * 10 + min(e['count'], 12) + \
                (12 if re.search(r'secondary|outline|ghost|alt|border|light|line', name) else 0)
        if cands:
            secondary = max(cands, key=score_secondary)
            if not set(secondary['classes'].split()) & pbase and not re.search(r'secondary|outline|ghost|alt|border|light|line', secondary['classes']) \
                    and secondary['kind'] == 'filled':
                secondary = None
        if not secondary:                          # a variant the stylesheet has but no page uses: .btn-outline-primary, .btn-secondary
            base_cls = [c for c in primary['classes'].split() if BTN_NAME.search(c)][:1]
            for c in sorted(styled_classes):
                if base_cls and c.startswith(base_cls[0]) and c != base_cls[0] and re.search(r'outline|secondary|ghost|light', c) \
                        and not re.search(r'outline-(?!primary)|light|dark|link', c.replace('outline-primary', '')):
                    k = f'{base_cls[0]} {c}'
                    d = merged({base_cls[0], c}, 'a')
                    if looks_like_button(d) or kind_of(d) == 'outline':
                        secondary = {'classes': k, 'count': 0, 'kind': kind_of(d), 'tags': set(), 'sample': '', 'sizes': set(), 'decls': d}
                        found.append(secondary)
                        break
    small = large = ''
    if primary:
        sizes = set()
        for e in found:
            if set(e['classes'].split()) & set(primary['classes'].split()):
                sizes |= e['sizes']
        base_cls = [c for c in primary['classes'].split() if BTN_NAME.search(c)][:1]
        if base_cls:
            sizes |= {c for c in styled_classes if c.startswith(base_cls[0]) and SIZE.search(c)}
        small = next((c for c in sorted(sizes) if re.search(r'(?:^|[-_])(sm|small)$', c)), '')
        large = next((c for c in sorted(sizes) if re.search(r'(?:^|[-_])(lg|large)$', c)), '')
    bare_button = element_rule('button')
    bare_ok = looks_like_button(bare_button) and not primary

    # ---- inputs: a class on the fields, a class on what holds them, or the bare elements
    in_counts, wrap_counts = {}, {}
    for f in inputs:
        cls = tuple(c for c in f['cls'] if not OURS.match(c) and c in styled_classes)
        if cls:
            d = merged(set(cls), f['tag'])
            if any(k.startswith(('border', 'padding', 'background')) for k in d):
                in_counts.setdefault(f['tag'], {}).setdefault(' '.join(cls), 0)
                in_counts[f['tag']][' '.join(cls)] += 1
    for sel, d, media in rules:
        if media or not any(k.startswith(('border', 'padding', 'background')) for k in d):
            continue
        for s in selectors(sel):
            anc, subj = last_compound(s)
            c = compound(subj)
            if not anc or not c or c[0] not in ('input', 'select', 'textarea') or c[1] or any(not p.startswith(('not(', 'focus')) for p in c[2]):
                continue
            if ':focus' in subj:
                continue
            a = compound(anc[-1])
            if not a or a[0] not in ('', 'div', 'form', 'p', 'label', 'fieldset') or len(a[1]) != 1 or a[2]:
                continue
            x = next(iter(a[1]))
            if OURS.match(x):
                continue
            # where does the template put x: on the form or on the field around each input?
            for f in inputs:
                for depth, (t, cl) in enumerate(f['anc']):
                    if x in cl:
                        where = 'form' if t == 'form' else 'field' if depth <= 1 else ''
                        if where:
                            wrap_counts[(x, where)] = wrap_counts.get((x, where), 0) + 1
                        break
    pick = lambda tag: max((in_counts.get(tag) or {}).items(), key=lambda kv: kv[1])[0] if in_counts.get(tag) else ''
    in_cls = pick('input') or pick('textarea')
    sel_cls = pick('select') or in_cls
    ta_cls = pick('textarea') or in_cls
    field_cls = form_cls = ''
    if not in_cls and wrap_counts:
        (x, where), _ = max(wrap_counts.items(), key=lambda kv: kv[1])
        field_cls, form_cls = (x, '') if where == 'field' else ('', x)
    bare_input = {}
    for t, cl, d, order, s in sorted(simple, key=lambda x: x[3]):
        if t in ('input', 'textarea', 'select') and not cl and any(k.startswith(('border', 'padding', 'background')) for k in d):
            bare_input.update(d)
    input_found = sorted({k for v in in_counts.values() for k in v} | {x for (x, _w) in wrap_counts})

    # ---- headings: the class the template puts on its section headings
    hcount = {}
    for tag, cls in heads:
        cl = tuple(c for c in cls if not OURS.match(c) and c in styled_classes)
        if cl:
            d = merged(set(cl), tag)
            if font_family(d) or 'font-size' in d or 'font-weight' in d:
                hcount.setdefault(tag, {}).setdefault(' '.join(cl), 0)
                hcount[tag][' '.join(cl)] += 1
    heading = {t: max(v.items(), key=lambda kv: kv[1])[0] for t, v in hcount.items()}

    # ---- colours and fonts, as the template writes them (its variables where it has them)
    body = element_rule('body')
    html_ = element_rule('html')
    link = element_rule('a')

    def var_named(pattern, want='color', avoid=None):
        best = None
        for k, v in vars_.items():
            name = k[2:].lower()
            if not re.search(pattern, name) or (avoid and re.search(avoid, name)):
                continue
            r = resolve(v)
            ok = is_color(r) and not transparent(r) if want == 'color' else bool(re.search(r'[a-z]', r, re.I) and not re.search(r'\d(px|rem|em)\b', r)) if want == 'font' else bool(re.match(r'^[\d.]+(px|rem|em|%)?$', r.strip()))
            if ok and (best is None or len(name) < len(best[2:])):
                best = k
        return f'var({best})' if best else ''

    def raw_color(v):
        v = (v or '').strip()
        return v if v and (v.startswith('var(') or is_color(v)) and safe(v) and not transparent(resolve(v)) else ''
    pd = primary['decls'] if primary else {}
    accent = raw_color(bg_color(pd)) or var_named(r'^(color-)?(primary|accent|brand)(-color)?$') or \
        var_named(r'accent|primary|brand', avoid=r'text|bg|background|tint|light|soft|hover|border') or raw_color(link.get('color')) or ''
    on_accent = raw_color(pd.get('color')) if primary and primary['kind'] == 'filled' else ''
    if not on_accent:
        on_accent = var_named(r'^on-(primary|accent|brand)$|^(primary|accent|brand)-(contrast|foreground|fg|text)$')
    text = raw_color(body.get('color')) or raw_color(html_.get('color')) or var_named(r'^(color-)?(text|ink|fg|foreground|body-color|text-color)$') or \
        var_named(r'text|ink|foreground', avoid=r'muted|light|soft|inverse|on-|secondary|faint')
    bgv = raw_color(bg_color(body)) or raw_color(bg_color(html_)) or var_named(r'^(color-)?(bg|background|surface|page|canvas)$') or \
        var_named(r'^bg|background', avoid=r'dark|alt|tint|hover|inverse')
    muted = var_named(r'muted|subtle|secondary-text|text-2|text-secondary|quiet|caption', avoid=r'bg|background|border')
    border = var_named(r'^(color-)?(border|line|divider|rule|stroke)$') or var_named(r'border|line|divider|stroke', avoid=r'radius|width|strong')
    link_c = raw_color(link.get('color')) or accent
    fonts_body = safe(font_family(body)) or safe(font_family(html_)) or var_named(r'^font(-family)?-(sans|body|base|ui|text)$|^(body|base|ui)-font$', want='font')
    head_rule = {}
    for t in ('h1', 'h2', 'h3'):
        d = element_rule(t)
        if font_family(d):
            head_rule = d
            break
    heading_font = safe(font_family(head_rule))
    if not heading_font:
        for t in ('h2', 'h1', 'h3'):
            if heading.get(t):
                heading_font = safe(font_family(merged(set(heading[t].split()), t)))
                if heading_font:
                    break
    heading_font = heading_font or var_named(r'heading|display|serif|editorial|title', want='font', avoid=r'mono|size|weight') or fonts_body
    radius = safe(pd.get('border-radius', '')) or ('0' if primary else '') or var_named(r'^(btn-|button-)?radius$|radius', want='len') or ''
    in_decls = merged(set(in_cls.split()), 'input') if in_cls else bare_input
    rr = resolve(radius).strip() if radius else ''
    pill = bool(re.match(r'^(\d{3,}px|50%|\d+(\.\d+)?(em|rem)$)', rr)) and not re.match(r'^0?\.?\d(\.\d+)?(em|rem)$', rr) or \
        (rr.endswith('px') and rr[:-2].replace('.', '').isdigit() and float(rr[:-2]) >= 40)
    card_radius = var_named(r'card.*radius|radius-(md|lg)|^radius$', want='len') or (radius if radius and not pill else '') or '12px'
    in_radius = safe(in_decls.get('border-radius', ''))

    def describe(e):
        if not e:
            return None
        d = e['decls']
        return {'classes': e['classes'], 'count': e['count'], 'kind': e['kind'], 'sample': e['sample'],
                'background': safe(bg_color(d)), 'color': safe(d.get('color', '')), 'radius': safe(d.get('border-radius', ''))}
    kit = {
        'buttons': {'primary': primary['classes'] if primary else ('' if bare_ok else None),
                    'secondary': secondary['classes'] if secondary else (primary['classes'] if primary else ('' if bare_ok else None)),
                    'small': small, 'large': large,
                    'found': [describe(e) for e in found][:24]},
        'input': {'class': in_cls, 'select': sel_cls, 'textarea': ta_cls, 'field': field_cls, 'form': form_cls,
                  'bare': bool(bare_input) and not in_cls and not field_cls and not form_cls, 'found': input_found[:24]},
        'heading': {k: v for k, v in heading.items() if k in ('h1', 'h2', 'h3')},
        'headingFound': sorted({k for v in hcount.values() for k in v})[:24],
        'colors': {'accent': accent, 'onAccent': on_accent, 'text': text, 'bg': bgv, 'muted': muted, 'border': border, 'link': link_c},
        'fonts': {'body': fonts_body, 'heading': heading_font},
        'radius': radius, 'inputRadius': in_radius, 'cardRadius': card_radius,
        'container': container_width(simple, resolve, vars_),
        'gutter': gutter_width(resolve, vars_),
        'resolved': {},
    }
    for k, v in kit['colors'].items():
        r = resolve(v) if v else ''
        kit['resolved'][k] = r if is_color(r) else ''
    kit['resolved']['font'] = resolve(fonts_body) if fonts_body else ''
    kit['resolved']['headingFont'] = resolve(heading_font) if heading_font else ''
    kit['resolved']['radius'] = resolve(radius) if radius else ''
    return kit


# ================================================================ overrides, the bridge, the cache

def clean_classes(v):
    if v is None:
        return None
    v = str(v).strip()
    if v == 'none':
        return 'none'
    toks = [t for t in v.split() if CLASS.match(t)]
    return ' '.join(toks[:6])


def apply_overrides(kit, over):
    k = json.loads(json.dumps(kit))
    k['detected'] = {'buttons': {x: kit['buttons'][x] for x in ('primary', 'secondary', 'small', 'large')},
                     'input': {x: kit['input'][x] for x in ('class', 'select', 'textarea', 'field', 'form')},
                     'heading': dict(kit['heading']), 'colors': dict(kit['colors']), 'fonts': dict(kit['fonts']), 'radius': kit['radius']}
    over = over or {}
    for x, v in (over.get('buttons') or {}).items():
        if x in ('primary', 'secondary', 'small', 'large') and v is not None:
            v = clean_classes(v)
            k['buttons'][x] = None if v == 'none' else v
    for x, v in (over.get('input') or {}).items():
        if x in ('class', 'select', 'textarea', 'field', 'form') and v is not None:
            v = clean_classes(v)
            k['input'][x] = '' if v == 'none' else v
            if x == 'class' and v and v != 'none':
                k['input']['select'] = k['input']['textarea'] = v if not (over.get('input') or {}).get('select') else k['input']['select']
            if v == 'none' and x == 'class':
                k['input']['bare'] = False
                k['input']['own'] = True
    for x, v in (over.get('heading') or {}).items():
        if x in ('h1', 'h2', 'h3') and v is not None:
            v = clean_classes(v)
            k['heading'][x] = '' if v == 'none' else v
    for x, v in (over.get('colors') or {}).items():
        if x in k['colors'] and v:
            v = safe(str(v))
            if v and (v.startswith('var(') or is_color(v)):
                k['colors'][x] = v
                if is_color(v):
                    k['resolved'][x] = v
    for x, v in (over.get('fonts') or {}).items():
        if x in k['fonts'] and v and re.fullmatch(r'[\w\s,\'"().-]{1,200}', str(v)):
            k['fonts'][x] = str(v)
    k['overrides'] = over
    return k


FALLBACK_CSS = (
    ':where(.cms-btn){display:inline-flex;align-items:center;justify-content:center;gap:.5em;min-height:2.75em;padding:.65em 1.4em;'
    'border:1px solid var(--cms-accent);border-radius:var(--cms-radius);font:inherit;font-family:var(--cms-font);font-weight:600;line-height:1.2;'
    'text-decoration:none;cursor:pointer;background:var(--cms-accent);color:var(--cms-on-accent)}'
    ':where(.cms-btn:hover){filter:brightness(1.08)}'
    ':where(.cms-btn--secondary){background:transparent;color:var(--cms-text);border-color:var(--cms-border)}'
    ':where(.cms-btn--secondary:hover){border-color:var(--cms-accent);color:var(--cms-accent);filter:none}'
    ':where(.cms-btn--sm){min-height:2.2em;padding:.4em 1em}:where(.cms-btn--lg){min-height:3.2em;padding:.8em 1.8em}'
    ':where(.cms-input){font:inherit;font-family:var(--cms-font);color:var(--cms-text);background:var(--cms-bg);border:1px solid var(--cms-border);'
    'border-radius:var(--cms-input-radius);padding:.65em .8em;min-height:2.75em;line-height:1.4}'
    ':where(textarea.cms-input){min-height:8em}'
    ':where(.cms-btn:focus-visible,.cms-input:focus-visible){outline:2px solid var(--cms-accent);outline-offset:2px}'
)


CONTAINER = re.compile(r'^(container|wrapper|wrap|inner|content-wrap|site-width|page-width|max-width|l-container|o-container)$', re.I)


def container_width(simple, resolve, vars_=None):
    """The width of the template's page container (.container { max-width: 1200px }), so library blocks line up
    with the template's own sections. '' when the template has none or it is not a plain length."""
    best = ''
    for name in ('--container', '--container-width', '--container-max', '--max-width', '--content-width', '--site-width', '--page-width'):
        v = resolve((vars_ or {}).get(name, '') or '').strip()
        if re.fullmatch(r'\d{3,4}(?:\.\d+)?px|\d{2,3}(?:\.\d+)?(?:rem|em)', v):
            return v
    for tag, classes, d, order, s in sorted(simple, key=lambda x: x[3]):
        if len(classes) != 1 or not CONTAINER.match(next(iter(classes))):
            continue
        mw = resolve(d.get('max-width', '') or '').strip()
        m = re.fullmatch(r'(\d{3,4}(?:\.\d+)?)px|(\d{2,3}(?:\.\d+)?)(rem|em)', mw)
        if m and (not m.group(1) or 640 <= float(m.group(1)) <= 1800):
            best = mw
    return best


def gutter_width(resolve, vars_):
    """The space the template keeps at the sides of its container (--gutter: clamp(16px, 4vw, 40px))."""
    for name in ('--gutter', '--container-padding', '--page-gutter', '--gutter-x', '--pad-x', '--side-padding'):
        v = resolve(vars_.get(name, '') or '').strip()
        if re.fullmatch(r'\d{1,3}(?:\.\d+)?(?:px|rem|em|vw)|(?:clamp|min|max|calc)\([\w\s.,%+*/()-]{3,120}\)', v) and v.count('(') == v.count(')'):
            return v
    return ''


def bridge_css(kit):
    c, f = kit['colors'], kit['fonts']
    v = {'--cms-accent': c['accent'] or '#1f2937', '--cms-on-accent': c['onAccent'] or '#fff', '--cms-text': c['text'] or 'CanvasText',
         '--cms-bg': c['bg'] or 'Canvas', '--cms-muted': c['muted'] or 'color-mix(in srgb, var(--cms-text) 68%, transparent)',
         '--cms-border': c['border'] or 'color-mix(in srgb, var(--cms-text) 20%, transparent)', '--cms-link': c['link'] or 'var(--cms-accent)',
         '--cms-radius': kit['radius'] or '8px', '--cms-input-radius': kit.get('inputRadius') or kit.get('cardRadius') or '8px',
         '--cms-card-radius': kit.get('cardRadius') or '12px',
         '--cms-font': f['body'] or 'inherit', '--cms-heading-font': f['heading'] or 'var(--cms-font)'}
    if kit.get('container'):
        v['--cms-container'] = kit['container']
    if kit.get('gutter'):
        v['--cms-gutter'] = kit['gutter']
    root = ';'.join(f'{k}:{safe(x) or "initial"}' for k, x in v.items())
    return f':root,body{{{root}}}' + FALLBACK_CSS


def detect(ctx, folder):
    """The kit for folder (site/ or an environment's copy), worked out again only when something changed."""
    now = time.time()
    key = str(folder)
    with _lock:
        e = _cache.get(key)
        if e and now - e['checked'] < THROTTLE:
            return e['kit']
    sig = signature(ctx, folder)
    over = (ctx.store.get(STORE_KEY, {}) or {}) if hasattr(ctx, 'store') else {}
    full = (sig, json.dumps(over, sort_keys=True))
    with _lock:
        e = _cache.get(key)
        if e and e['sig'] == full:
            e['checked'] = now
            return e['kit']
    try:
        raw = analyse(ctx, folder)
    except Exception:
        import traceback, sys
        sys.stderr.write(f'theme kit failed:\n{traceback.format_exc()}\n')
        raw = build_kit([], [], [], [])
    kit = apply_overrides(raw, over)
    kit['bridge'] = bridge_css(kit)
    kit['sig'] = str(abs(hash(full)))[:10]
    with _lock:
        _cache[key] = {'checked': now, 'sig': full, 'kit': kit}
    return kit


def forget():
    with _lock:
        _cache.clear()


def get(ctx, env='preview'):
    folder = ctx.SITE
    if env not in ('preview', None, '') and hasattr(ctx, 'env_src'):
        try:
            f = ctx.env_src(env)
            if f.exists() and any(f.glob('*.html')):
                folder = f
        except Exception:
            pass
    return detect(ctx, folder)


# ================================================================ helpers for features

def btn(kit, kind='primary', size=''):
    """The classes a button of ours gets: the template's own, or our fallback look."""
    b = kit['buttons']
    v = b.get(kind) if kind in ('primary', 'secondary') else b.get('primary')
    if v is None:
        return f'cms-btn cms-btn--{kind}' + (f' cms-btn--{size}' if size in ('sm', 'lg') else '')
    extra = b.get('small') if size == 'sm' else b.get('large') if size == 'lg' else ''
    return ' '.join(x for x in (v, extra or '') if x)


def themed(kit, kind='primary'):
    """True when buttons of this kind wear the template's look (not our fallback)."""
    return kit['buttons'].get(kind) is not None


def field_input(kit, tag='input'):
    """Classes for an input, select or textarea of ours."""
    i = kit['input']
    if i.get('own') or (not i.get('class') and not i.get('field') and not i.get('form') and not i.get('bare')):
        return 'cms-input'
    return i.get('select' if tag == 'select' else 'textarea' if tag == 'textarea' else 'class') or ''


def field_wrap(kit):
    return kit['input'].get('field') or ''


def form_wrap(kit):
    return kit['input'].get('form') or ''


def heading(kit, level='h2'):
    return kit['heading'].get(level) or ''


def join(*cls):
    return ' '.join(c for c in cls if c)


THEME_CSS = re.compile(r'<link\b[^>]*rel=["\']?stylesheet[^>]*>|<style\b(?![^>]*(?:data-cms|id=["\']cms-design|id=["\']blog-css))[^>]*>', re.I)


def before_theme(text, snippet):
    """Put snippet in <head> before the template's first stylesheet, so the template wins every tie."""
    hm = re.search(r'<head\b[^>]*>', text, re.I)
    he = re.search(r'</head\s*>', text, re.I)
    if not hm or not he:
        return snippet + text
    m = THEME_CSS.search(text, hm.end(), he.start())
    i = m.start() if m else he.start()
    return text[:i] + snippet + text[i:]


def add_bridge(text, kit):
    if 'data-cms-theme' in text:
        return text
    return before_theme(text, f'<style data-cms-theme>{kit["bridge"]}</style>')


def add_styles(text, kit, snippet):
    """Our stylesheet for a feature, after the bridge and before the template's own stylesheets."""
    text = add_bridge(text, kit)
    m = re.search(r'<style data-cms-theme>.*?</style>', text, re.S)
    if m:
        return text[:m.end()] + snippet + text[m.end():]
    return before_theme(text, snippet)


def to_client(kit):
    """What the admin and the editor need: the picks, what was found, and the bridge."""
    return {k: kit[k] for k in ('buttons', 'input', 'heading', 'headingFound', 'colors', 'fonts', 'radius', 'resolved', 'bridge', 'detected', 'overrides', 'sig')
            if k in kit}


def esc(s):
    return htmllib.escape(str(s or ''), quote=True)
