"""Visualizations: a library of reusable ones, added to any page or post and customised there.

The library holds Charts, which comes with the CMS (features/_charts.py draws it as HTML and SVG, without a script), and what
people with code access upload (features/_custom_visuals.py). A page or a post keeps a marker with the settings made there:

    <figure data-cms-visual="charts" data-settings='{"kind": "column", "cells": [...]}'><figcaption>Sales</figcaption></figure>

Every build draws it from the marker and the library, so new files for one reach every place that shows it, and the words
and numbers stay with the page.
"""
import json
import re
import threading

from features import _charts as charts
from features import _custom_visuals as custom
from features import _formkit as kit
from features import _themekit as tk
from features._formkit import esc

ATTR, SETTINGS = 'data-cms-visual', 'data-settings'
CHARTS = {'id': 'charts', 'name': 'Charts', 'builtin': True,
          'description': 'Columns, bars, lines, areas, pies and rows of figures, made from a small table.'}
_lock = threading.RLock()

MONTHS = [['Month', 'Visitors'], ['Jan', '1200'], ['Feb', '1450'], ['Mar', '1380'], ['Apr', '1710'], ['May', '1960'], ['Jun', '2240']]
SAMPLES = {
    'column': [['Quarter', '2025', '2026'], ['Q1', '42', '51'], ['Q2', '48', '60'], ['Q3', '45', '66'], ['Q4', '57', '74']],
    'bar': [['Channel', 'Sign-ups'], ['Search', '480'], ['Recommended by a friend', '310'], ['Newsletter', '225'], ['Social media', '140']],
    'line': MONTHS, 'area': MONTHS,
    'pie': [['Plan', 'Customers'], ['Starter', '46'], ['Team', '34'], ['Enterprise', '20']],
    'numbers': [['Label', 'Figure', 'Note'], ['Customers', '1250', 'in 14 countries'], ['Average rating', '4.8/5', 'from 320 reviews'], ['Time saved', '30%', 'per project']],
}


def ctx():
    return kit.ctx()


def uploaded():
    """The ones people uploaded, from the store ('visuals/<id>')."""
    out = {}
    for k in ctx().store.keys('visuals/'):
        v = ctx().store.get(k)
        if v and 'files' in v:
            out[v['id']] = v
    return out


def library():
    return {'charts': CHARTS, **uploaded()}


def line(v, n):
    return re.sub(r'\s+', ' ', str(v if v is not None else '')).strip()[:n]


# ================================================================ the settings of one place

def settings_of(t, b, strict=True):
    """The settings b made for the visualization t, checked. Strict: what does not fit is an error, else it is the default."""
    b = b if isinstance(b, dict) else {}
    if t['id'] != 'charts':
        return {'title': line(b.get('title'), 160), 'description': line(b.get('description'), 400), 'values': custom.values(t['fields'], b.get('values'), strict)}
    kind = b.get('kind') if b.get('kind') in charts.TYPE_IDS else 'column'
    rows = b.get('cells') if isinstance(b.get('cells'), list) else SAMPLES[kind]
    if len(rows) > charts.MAX_ROWS + 1:
        raise ValueError(f'A chart shows up to {charts.MAX_ROWS} rows')
    colours = b.get('colors') if isinstance(b.get('colors'), dict) else {}
    s = {'kind': kind, 'title': line(b.get('title'), 160), 'intro': line(b.get('intro'), 300), 'source': line(b.get('source'), 200),
         'stacked': bool(b.get('stacked')), 'cells': [[line(c, 120) for c in r[:40]] for r in rows if isinstance(r, list)],
         'prefix': str(b.get('prefix') or '')[:8], 'suffix': str(b.get('suffix') or '')[:12],
         'showTable': bool(b.get('showTable', True)), 'tableLabel': line(b.get('tableLabel'), 60),
         'colors': {str(k)[:120]: c for k, c in list(colours.items())[:40] if re.fullmatch(r'#[0-9a-fA-F]{6}', str(c))}}
    charts.check(chart(s))
    return s


def chart(s):
    return {**s, 'type': s['kind']}


def placed(a, have):
    """(visualization, settings) of a marker's attributes, or None when it can't be drawn."""
    t = have.get(a.get(ATTR, ''))
    if not t:
        return None
    try:
        b = json.loads(a.get(SETTINGS) or '{}')
    except ValueError:
        b = {}
    try:
        return t, settings_of(t, b, strict=False)
    except ValueError:
        return None


def marker(t, s):
    """What a page or a post keeps: it is drawn in this place."""
    data = json.dumps(s, ensure_ascii=False, separators=(',', ':'))
    return f'<figure {ATTR}="{esc(t["id"])}" {SETTINGS}="{esc(data)}"><figcaption>{esc(s.get("title") or t["name"])}</figcaption></figure>'


# ================================================================ drawing

def is_dark(k):
    """The template's pages are dark, so the series get the colours made for that."""
    rgb = tk.to_rgb((k.get('resolved') or {}).get('bg') or '')
    return bool(rgb) and (.299 * rgb[0] + .587 * rgb[1] + .114 * rgb[2]) < 110


def render(t, s, env='preview', root='', site=''):
    """root: where a custom one's files are. site: put before the address of a picture of the site (the drafts' preview)."""
    head = foot = ''
    if s.get('title') or s.get('intro'):
        head = '<figcaption class="cmsv__head">' + (f'<span class="cmsv__title">{esc(s["title"])}</span> ' if s.get('title') else '') + \
               (f'<span class="cmsv__intro">{esc(s["intro"])}</span>' if s.get('intro') else '') + '</figcaption>'
    if s.get('source'):
        foot = f'<p class="cmsv__source">{esc(s["source"])}</p>'
    kind = s['kind'] if t['id'] == 'charts' else 'custom'
    drawing = charts.draw(chart(s), is_dark(tk.get(ctx(), env))) if t['id'] == 'charts' else custom.body(t, s, root, site)
    return f'<figure class="cmsv cmsv--{kind}" {ATTR}="{esc(t["id"])}">{head}{drawing}{foot}</figure>'


def css():
    return kit.min_css(kit.asset('visuals.css'))


def client_css():
    return tk.get(ctx())['bridge'] + css()


def transform_html(text, rel, env, c):
    if ATTR not in text or not kit.is_page(rel, text):
        return text
    have, used = library(), {}
    site = ctx().APP + '/preview' if env == 'preview' else ''

    def put(a):
        got = placed(a, have)
        if not got:
            return '<!-- a visualization that no longer exists was here -->'
        used[got[0]['id']] = got[0]
        return render(*got, env, custom.root_from(rel, got[0]['id']), site)

    text, _ = kit.replace_blocks(text, ATTR, put)
    if not used:
        return text
    text = tk.add_styles(text, tk.get(ctx(), env), f'<style data-cms-visuals>{css()}</style>')
    own = [(t, f'/{custom.ROOT}{t["id"]}/') for t in used.values() if t['id'] != 'charts']
    styles, scripts = ''.join(custom.style_tag(t, r) for t, r in own), ''.join(custom.script_tag(t, r) for t, r in own)
    text = kit.add_to_head(text, styles) if styles else text
    return kit.add_to_body_end(text, scripts) if scripts else text


def pages(c):
    """The files of the uploaded ones."""
    return custom.published(uploaded())


def for_feed(body):
    """A post's body for news readers, which show no SVG and run no script: the numbers as a table, the rest in words."""
    if ATTR not in body:
        return body
    have = library()

    def put(a):
        got = placed(a, have)
        if not got:
            return ''
        t, s = got
        if t['id'] != 'charts':
            return custom.feed(t, s)
        return (f'<p><strong>{esc(s["title"])}</strong></p>' if s['title'] else '') + \
               (charts.figures(chart(s)) if s['kind'] == 'numbers' else charts.data_table(chart(s))) + (f'<p>{esc(s["source"])}</p>' if s['source'] else '')
    return kit.replace_blocks(body, ATTR, put)[0]


# ================================================================ admin API

def used_on():
    """{id: [where]}: addresses of pages, and titles of posts, resources and glossary terms."""
    out, c = {}, ctx()

    def find(text):
        return set(re.findall(ATTR + r'="([^"]+)"', text or ''))
    for p in c.walk(c.SITE, c.PAGE_EXT):
        for vid in find(c.read(p)):
            out.setdefault(vid, []).append('/' + re.sub(r'(^|/)index[.]html?$|[.]html?$', '', c.rel_of(p)).strip('/'))
    from features import blog
    for coll in blog.COLLS:
        for it in blog.items(coll):
            for vid in find(it.get('body')) | find(it.get('definition')):
                out.setdefault(vid, []).append(f'“{it.get("title") or "Untitled"}”')
    return out


def accent():
    c = (tk.get(ctx()).get('resolved') or {}).get('accent') or ''
    return c if tk.to_rgb(c) else charts.LIGHT[0]


def client(t):
    """A visualization without its HTML, which can be long."""
    return {**{k: x for k, x in t.items() if k not in ('static', 'page')}, 'framed': bool(t.get('page'))}


def api_list(h, login):
    up = sorted(uploaded().values(), key=lambda t: t['name'].lower())
    h.json({'visuals': [CHARTS] + [client(t) for t in up], 'usedOn': used_on(), 'canUpload': ctx().can(login, 'code.edit'), 'samples': SAMPLES,
            'kinds': [{'id': i, 'name': n, 'description': d} for i, n, d in charts.TYPES], 'theme': tk.to_client(tk.get(ctx()))})


def api_preview(h, login):
    """{id, settings}: how it looks with these settings, and the marker to keep. "live" also runs a custom one's script."""
    b = h.body_json()
    t = library().get(str(b.get('id') or ''))
    if not t:
        return h.fail('No such visualization', 404)
    s = settings_of(t, b.get('settings'))
    out = {'css': client_css(), 'styles': css(), 'accent': accent(), 'marker': marker(t, s), 'settings': s, 'name': t['name'], 'series': []}
    if t['id'] == 'charts':
        names, dark = charts.coloured(chart(s)), is_dark(tk.get(ctx()))
        html = live = render(t, s)
        out['series'] = [{'name': n, 'color': c} for n, c in zip(names, charts.colour_list({}, names, dark))]
    else:
        root = f'{ctx().APP}/preview/{custom.ROOT}{t["id"]}/'
        html = render(t, s, root=root, site=ctx().APP + '/preview').replace('>', '>' + custom.style_tag(t, root), 1)
        live = html + custom.script_tag(t, root)
    h.json({**out, 'html': html, 'live': live})


def api_upload(h, login):
    """Body: a zip with the built files, or one .html file. Query: file (its name), and name for a new one or id to replace
    the files of one. Needs code access: what is uploaded runs on the site."""
    q = h.query()
    d, files, left = custom.unpack(h.body_bytes(custom.MAX_ZIP), q.get('file') or '')
    with _lock:
        have, vid = uploaded(), q.get('id') or ''
        old = have.get(vid)
        if vid and not old:
            raise ValueError('No such uploaded visualization')
        if old:
            t = {**old, **{k: d[k] for k in ('script', 'style', 'static', 'page', 'fields', 'files', 'height')},
                 'description': d['description'] or old['description']}
        else:
            name = line(q.get('name'), 80) or d['name'] or 'Visualization'
            t = {**d, 'id': kit.new_id(name, set(have) | {'charts'}), 'name': name}
        custom.save_files(t['id'], files)
        ctx().store.put(f'visuals/{t["id"]}', t)
    h.json({**client(t), 'left': left})


def api_save(h, login):
    """{id, name, description} of an uploaded one."""
    b = h.body_json()
    with _lock:
        t = uploaded().get(str(b.get('id') or ''))
        if not t:
            raise ValueError('No such uploaded visualization')
        t = {**t, 'name': line(b.get('name'), 80) or t['name'], 'description': line(b.get('description'), 400)}
        ctx().store.put(f'visuals/{t["id"]}', t)
    h.json(client(t))


def api_delete(h, login):
    vid = str(h.body_json().get('id', ''))
    with _lock:
        if vid not in uploaded():
            raise ValueError('No such uploaded visualization')
        used = used_on().get(vid)
        if used:
            raise ValueError(f'It is on {", ".join(used[:3])}. Take it off there first.')
        ctx().store.delete(f'visuals/{vid}')
        custom.drop_files(vid)
    h.json({'ok': True})


ROUTES = {
    ('GET', 'visuals'): ('site.view', api_list),
    ('POST', 'visuals/preview'): ('site.view', api_preview),
    ('POST', 'visuals/upload'): ('code.edit', api_upload),
    ('POST', 'visuals/save'): ('code.edit', api_save),
    ('POST', 'visuals/delete'): ('code.edit', api_delete),
}


def on_start(c):
    kit.CTX['ctx'] = c
