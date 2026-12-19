"""Custom visualizations (features/visuals.py): built files someone with code access uploads, such as a React component.

Two ways to show one:
  in the page   a script, usually a stylesheet, and a piece of HTML that shows until the script has run;
  in a frame    a whole HTML document, kept apart from the page's own styles in an <iframe>.

The script, styles, pictures and fonts are kept in cms-data/visual-files/<id>/ and published under /_cms/visuals/<id>/. The HTML
is kept in the record: it is part of the page that shows it, never a page of its own. The words and settings an editor may
change are the manifest's "fields"; the HTML gets them as {{key}}, the script as JSON. They are set where it is placed.
"""
import html as htmllib
import io
import json
import pathlib
import posixpath
import re
import shutil
import zipfile

from features import _formkit as kit
from features._formkit import esc

MANIFEST = 'visual.json'
MAX_ZIP, MAX_BYTES, MAX_FILES, MAX_HTML = 15 * 1024 * 1024, 30 * 1024 * 1024, 200, 600_000
KEPT = {'.js', '.mjs', '.css', '.json', '.png', '.jpg', '.jpeg', '.gif', '.webp', '.avif', '.svg', '.ico', '.woff2', '.woff',
        '.mp4', '.webm', '.mp3', '.wasm', '.riv', '.glb', '.lottie'}
PAGES = {'.html', '.htm'}
FIELD_TYPES = ('text', 'long', 'number', 'link', 'image', 'color', 'check', 'choice', 'table')
KEY = re.compile(r'[A-Za-z][A-Za-z0-9_]{0,39}')
HOLE = re.compile(r'\{\{\s*([A-Za-z][A-Za-z0-9_]{0,39})\s*\}\}')
CODE = re.compile(r'(<(script|style)\b[^>]*>.*?</\2\s*>)', re.I | re.S)
DOCUMENT = re.compile(r'<!doctype\s+html|<html\b|<body\b', re.I)
ROOT = '_cms/visuals/'


def folder(vid):
    return kit.ctx().DATA / 'visual-files' / vid          # not in visuals/, where the file store keeps its records


# ================================================================ reading an upload

def unpack(data, filename=''):
    """(definition, {name: bytes}, [names left out]) from a zip, or from one .html file."""
    if not data:
        raise ValueError('The file is empty')
    if data[:2] == b'PK':
        files = _unzip(data)
    elif filename.lower().endswith(tuple(PAGES)):
        files = {'index.html': data}
    else:
        raise ValueError('Upload a .zip with the built files, or one .html file')
    man = {}
    if MANIFEST in files:
        try:
            man = json.loads(files.pop(MANIFEST).decode('utf-8-sig'))
        except ValueError:
            raise ValueError(f'{MANIFEST} is not valid JSON')
        if not isinstance(man, dict):
            raise ValueError(f'{MANIFEST} must hold an object')
    pages = {n: b for n, b in files.items() if pathlib.PurePosixPath(n).suffix.lower() in PAGES}
    keep = {n: b for n, b in files.items() if pathlib.PurePosixPath(n).suffix.lower() in KEPT}
    left = sorted(set(files) - set(pages) - set(keep))
    d = {'script': '', 'style': '', 'static': '', 'page': '', 'fields': _fields(man.get('fields')), 'files': sorted(keep)}

    def named(key, where, exts):
        n = man.get(key)
        if n:
            n = str(n).removeprefix('./').lstrip('/')
            if n not in where:
                raise ValueError(f'{MANIFEST} names {n}, which is not in the upload')
            return n
        found = [x for x in where if pathlib.PurePosixPath(x).suffix.lower() in exts]
        if len(found) > 1:
            raise ValueError(f'There are {len(found)} {exts[0]} files. Name the one to use in {MANIFEST}: {{"{key}": "{sorted(found)[0]}"}}')
        return found[0] if found else ''

    shown = named('html', pages, ('.html', '.htm'))
    left += sorted(set(pages) - {shown})
    text = pages[shown].decode('utf-8-sig', 'replace') if shown else ''
    if len(text) > MAX_HTML:
        raise ValueError('The HTML is larger than 600 KB. Put pictures and data in files of their own.')
    if DOCUMENT.search(text):
        if man.get('script') or man.get('style'):
            raise ValueError(f'{shown} is a whole document, which loads its own script and styles. Take "script" and "style" out of {MANIFEST}, '
                             'or leave only the HTML that belongs inside the page.')
        d['page'] = text
    else:
        d['script'] = named('script', keep, ('.js',))
        d['style'] = named('style', keep, ('.css',))
        if re.search(r'<script\b', text, re.I):
            raise ValueError(f'Take the <script> out of {shown}: the script goes in a file of its own')
        if not d['script'] and not text.strip():
            raise ValueError('There is no script and no HTML in the upload')
        d['static'] = text.strip()
    _check_holes(text, d['fields'])
    d['height'] = height_of(man.get('height'))
    d['name'] = kit_line(man.get('name'), 80)
    d['description'] = kit_line(man.get('description'), 400)
    return d, keep, left


def kit_line(v, n):
    return re.sub(r'\s+', ' ', str(v if v is not None else '')).strip()[:n]


def height_of(v):
    try:
        n = int(float(v or 0))
    except (TypeError, ValueError, OverflowError):
        return 0
    return n if 40 <= n <= 4000 else 0


def _unzip(data):
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ValueError('That is not a zip file')
    infos = [i for i in z.infolist() if not i.is_dir()
             and not any(p.startswith(('.', '__MACOSX')) for p in pathlib.PurePosixPath(i.filename).parts if p not in ('.', '..'))]
    if len(infos) > MAX_FILES:
        raise ValueError(f'The zip has more than {MAX_FILES} files. Upload the built files only, without node_modules.')
    names = [pathlib.PurePosixPath(i.filename) for i in infos]
    strip = 1 if names and len({n.parts[0] for n in names}) == 1 and all(len(n.parts) > 1 for n in names) else 0
    out, total = {}, 0
    for info, n in zip(infos, names):
        parts = [p for p in n.parts[strip:] if p != '.']
        if n.is_absolute() or any(not re.fullmatch(r'[A-Za-z0-9_@$~+()\[\]-][A-Za-z0-9_.@$~+()\[\] -]*', p) for p in parts):
            raise ValueError(f'The file name {n} cannot be used. Use letters, numbers, dashes, dots and underscores.')
        try:
            with z.open(info) as f:
                body = f.read(MAX_BYTES - total + 1)
        except (RuntimeError, NotImplementedError, zipfile.BadZipFile, OSError, ValueError):
            raise ValueError(f'{n.name} in the zip cannot be read')
        total += len(body)
        if total > MAX_BYTES:
            raise ValueError('The files are larger than 30 MB together')
        out['/'.join(parts)] = body
    return out


def _fields(rows):
    if rows in (None, ''):
        return []
    if not isinstance(rows, list) or len(rows) > 40:
        raise ValueError('"fields" must be a list of up to 40 fields')
    out = []
    for r in rows:
        key = str((r if isinstance(r, dict) else {}).get('key') or '')
        if not KEY.fullmatch(key) or key in {f['key'] for f in out}:
            raise ValueError(f'Every field needs a "key" of its own, made of letters and numbers: {key or r}')
        kind = r.get('type') or 'text'
        if kind not in FIELD_TYPES:
            raise ValueError(f'The field {key} has the type {kind}. Use one of: {", ".join(FIELD_TYPES)}')
        f = {'key': key, 'label': kit_line(r.get('label'), 80) or key, 'type': kind, 'help': kit_line(r.get('help'), 200)}
        if kind == 'choice':
            f['options'] = [kit_line(o, 80) for o in r.get('options') or [] if kit_line(o, 80)][:40] if isinstance(r.get('options'), list) else []
            if not f['options']:
                raise ValueError(f'The field {key} needs "options", a list of choices')
        try:
            f['default'] = value(f, r.get('default'))
        except ValueError as e:
            raise ValueError(f'The default of {key}: {e}')
        out.append(f)
    return out


def _check_holes(text, fields):
    """{{key}} is written as text, so it may not stand where it would run as code or choose an address unchecked."""
    kinds = {f['key']: f['type'] for f in fields}
    for m in re.finditer(r'<[a-z][^>]*>', CODE.sub('', text), re.I):
        for hole in HOLE.findall(m.group(0)):
            if kinds.get(hole) == 'table':
                raise ValueError(f'The field {hole} is a table: put {{{{{hole}}}}} between two tags, not inside one')
    for m in re.finditer(r'''\son\w+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)''', CODE.sub('', text), re.I):
        if HOLE.search(m.group(0)):
            raise ValueError('A {{field}} cannot stand inside an event handler such as onclick. Read it in the script instead.')
    for m in re.finditer(r'''\s(?:href|src|action|formaction|xlink:href|data|srcdoc)\s*=\s*["']?\s*''' + HOLE.pattern, CODE.sub('', text), re.I):
        if kinds.get(m.group(1), 'link') not in ('link', 'image'):
            raise ValueError(f'The field {m.group(1)} is used as an address, so its type must be "link" or "image"')


# ================================================================ the values of the fields

def value(f, v):
    kind = f['type']
    if kind == 'check':
        return v is True or v == 'true'
    if kind == 'table':
        rows = [[kit_line(c, 500) for c in r[:40]] for r in v if isinstance(r, list)] if isinstance(v, list) else []
        if len(rows) > 201:
            raise ValueError('a table holds up to 200 rows')
        return rows
    if v is None or v == '':
        return f['options'][0] if kind == 'choice' else ''
    if kind == 'long':
        return re.sub(r'\r\n?', '\n', str(v)).strip()[:5000]
    v = kit_line(v, 1000)
    if kind == 'number':
        if not re.fullmatch(r'-?\d{1,15}([.]\d{1,10})?', v):
            raise ValueError(f'“{v[:40]}” is not a number')
        n = float(v)
        return int(n) if n == int(n) else n
    if kind in ('link', 'image'):
        ok = r'https?://[^\s"<>]+|/(?![/\\])[^\s"<>]*' + ('' if kind == 'image' else r'|#[^\s"<>]*|(mailto|tel):[^\s"<>]+')
        if not re.fullmatch(ok, v, re.I):
            raise ValueError(f'“{v[:60]}” is not an address. Start it with https:// or /')
    if kind == 'color' and not re.fullmatch(r'#[0-9a-fA-F]{6}', v):
        raise ValueError(f'“{v[:40]}” is not a colour such as #3355cc')
    if kind == 'choice' and v not in f['options']:
        raise ValueError(f'“{v[:40]}” is not one of the choices')
    return v


def values(fields, given, strict=True):
    """Every field's value: what was given, else its default. Not strict: a value that no longer fits is the default again."""
    given, out = given if isinstance(given, dict) else {}, {}
    for f in fields:
        if f['key'] not in given:
            out[f['key']] = f['default']
            continue
        try:
            out[f['key']] = value(f, given[f['key']])
        except ValueError as e:
            if strict:
                raise ValueError(f'{f["label"]}: {e}')
            out[f['key']] = f['default']
    return out


# ================================================================ drawing

def _table(rows):
    cells = lambda r, t: '<tr>' + ''.join(f'<{t}>{esc(c)}</{t}>' for c in r) + '</tr>'
    return f'<table><thead>{cells(rows[0], "th")}</thead><tbody>{"".join(cells(r, "td") for r in rows[1:])}</tbody></table>' if rows else ''


def _fill(text, vals):
    """{{key}} in the HTML, as text (a table field as a table). Scripts and styles keep theirs: a script reads the values as JSON."""

    def one(m):
        if m.group(1) not in vals:
            return m.group(0)
        x = vals[m.group(1)]
        if isinstance(x, list):
            return _table(x)
        return esc(('true' if x else '') if isinstance(x, bool) else x)
    parts = CODE.split(text)                   # text, block, tag name, text, …
    return ''.join(HOLE.sub(one, p) if i % 3 == 0 else p if i % 3 == 1 else '' for i, p in enumerate(parts))


def _own_files(text, v, root):
    """Addresses of the upload's own files, written as in the build ("./logo.png", "/assets/x.js"), where they are published."""
    have = set(v.get('files') or [])

    def one(m):
        name = re.sub(r'^(\./|/)', '', m.group(3))
        path = re.split(r'[?#]', name)[0]
        return f'{m.group(1)}{m.group(2)}{root}{name}{m.group(2)}' if path in have else m.group(0)
    return re.sub(r'''(\s(?:src|href|poster|data|xlink:href)\s*=\s*)(["'])([^"']+)\2''', one, text, flags=re.I)


# Runs inside the frame: the frame is as tall as what is in it. Stops when the content only grows because the frame does.
FIT = ("(function(){var f=window.frameElement,n=0,w=0;if(!f)return;function fit(){if(w!==innerWidth){w=innerWidth;n=0}"
       "var h=Math.ceil(document.documentElement.getBoundingClientRect().height);"
       "if(h>0&&Math.abs(h-f.clientHeight)>1&&n++<40)f.style.height=Math.min(h,6000)+'px'}"
       "new ResizeObserver(fit).observe(document.documentElement);addEventListener('load',fit)})()")


def root_from(rel, vid):
    """The published files, as seen from the page rel: relative, so it also holds in a frame and in a test environment."""
    if posixpath.basename(rel or '') == '404.html':          # shown at any address
        return f'/{ROOT}{vid}/'
    return posixpath.relpath(ROOT + vid, posixpath.dirname(rel or '') or '.') + '/'


def _json(data):
    return json.dumps(data, ensure_ascii=False, separators=(',', ':'))


def body(v, s, root, site=''):
    """What stands in the figure, with the settings s. root: the address of the published files, with a / at the end."""
    pictures = {f['key'] for f in v['fields'] if f['type'] == 'image'}
    vals = {k: site + x if k in pictures and str(x).startswith('/') else x for k, x in s['values'].items()}
    words = s.get('description') or v.get('description')
    said = f'<p class="cmsv__said">{esc(words)}</p>' if words else ''
    if v.get('page'):
        doc = _own_files(_fill(v['page'], vals), v, root)
        head = f'<script type="application/json" id="visual-values" data-files="{esc(root)}">{_json(vals).replace("<", chr(92) + "u003c")}</script>'
        if not v.get('height'):
            head += f'<script>{FIT}</script>'
        m = re.search(r'<head\b[^>]*>', doc, re.I) or re.search(r'<html\b[^>]*>', doc, re.I) or re.search(r'<!doctype[^>]*>', doc, re.I)
        doc = doc[:m.end()] + head + doc[m.end():] if m else head + doc
        return (f'<iframe class="cmsv__frame" title="{esc(s.get("title") or v["name"])}" loading="lazy" style="height:{v.get("height") or 480}px" '
                f'srcdoc="{htmllib.escape(doc, quote=True)}"></iframe>{said}')
    size = f' style="min-height:{v["height"]}px"' if v.get('height') else ''
    return (f'<div class="cmsv__custom" data-visual="{esc(v["id"])}" data-files="{esc(root)}" data-values="{esc(_json(vals))}"{size}>'
            f'{_own_files(_fill(v.get("static") or "", vals), v, root)}</div>{said}')


def style_tag(v, root):
    return f'<link rel="stylesheet" href="{esc(root + v["style"])}">' if v.get('style') else ''


def script_tag(v, root):
    return f'<script src="{esc(root + v["script"])}" data-visual="{esc(v["id"])}" defer></script>' if v.get('script') else ''


def feed(v, s):
    """For news readers, which run no script."""
    return ''.join(f'<p>{x}</p>' for x in (f'<strong>{esc(s["title"])}</strong>' if s['title'] else '', esc(s['description'] or v['description'])) if x)


# ================================================================ files

def save_files(vid, files):
    """The new files in place of the old ones, which go to the trash."""
    d = folder(vid)
    new = d.with_name(f'.new-{vid}')
    shutil.rmtree(new, ignore_errors=True)
    new.mkdir(parents=True)
    for name, data in files.items():
        p = new / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    drop_files(vid)
    new.rename(d)


def drop_files(vid):
    c, d = kit.ctx(), folder(vid)
    if d.exists():
        bin_ = c.DATA / 'trash' / 'visuals' / f'{c.now().strftime("%Y%m%d-%H%M%S-%f")}__{vid}'
        bin_.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(d), bin_)


def published(visuals):
    """{path: bytes}: the files every build writes."""
    out = {}
    for v in visuals.values():
        for name in v['files']:
            p = folder(v['id']) / name
            if p.is_file():
                out[f'{ROOT}{v["id"]}/{name}'] = p.read_bytes()
    return out
