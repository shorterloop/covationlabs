"""The blog's and resources' home pages, category pages, resource type pages and their feeds (features/blog.py calls pages()).

Home page settings are the store document 'blog/home': {'posts': {design, featured, perPage, form}, 'resources': {...}}.
The intro under each title is the blog's own setting (blog/settings intros), so it lives in one place.

    /blog/                         home: a design (grid, featured post and grid, magazine, simple list), category row, RSS, sign-up form
    /blog/page/2/                  further pages of the home list
    /blog/category/<slug>/         a category: title, description, cover, posts, pages, its own feed (feed.xml)
    /resources/  /resources/page/2/  /resources/category/<slug>/  /resources/type/<type>/  /resources/feed.xml

Every page is framed by the site's own page (blog.page) and styled with the template's kit, like the posts.
An empty category, or one set to noindex, carries robots noindex, so the URL registry leaves it out of the sitemap.
"""
import html as htmllib
import math
import re

from features import _categories as cats
from features import _themekit as tk

HOME_KEY = 'blog/home'
DESIGNS = {
    'posts': [('grid', 'Grid', 'Every post, newest first, laid out as Blog list in Design and settings. Nothing featured at the top.'),
              ('featured', 'Featured post and grid', 'One post large at the top, the rest in a grid.'),
              ('magazine', 'Magazine', 'A lead story with four more beside it, then a grid.'),
              ('list', 'Simple list', 'Titles, summaries and dates, newest first.')],
    'resources': [('grid', 'Grid', 'Every resource, newest first, laid out as Blog list in Design and settings. Nothing featured at the top.'),
                  ('featured', 'Featured row and grid', 'Up to three featured resources in a row, then everything else.'),
                  ('magazine', 'Magazine', 'A lead resource with four more beside it, then a grid.'),
                  ('list', 'Simple list', 'Titles, summaries and types, newest first.')],
}
HOME_DEFAULTS = {'design': 'grid', 'featured': [], 'perPage': 0, 'form': '', 'showCategories': True,
                 'recorded': ''}            # 'kept' / 'new': the design was recorded when the feature first ran, not chosen


def B():
    from features import blog
    return blog


def esc(s):
    return htmllib.escape(str(s or ''), quote=True)


# ---------------------------------------------------------------- settings

def home_conf(coll):
    d = (B().sget(HOME_KEY, {}) or {}).get(coll) or {}
    out = {**HOME_DEFAULTS, **{k: v for k, v in d.items() if k in HOME_DEFAULTS}}
    if out['design'] not in [x[0] for x in DESIGNS[coll]]:
        out['design'] = 'grid'
    out['featured'] = [str(x) for x in out['featured'] or []][:12]
    return out


def record_design():
    """Once, when the feature first runs: each home page's design is written to the store, so it never changes by itself.
    A site that already has posts or resources keeps the plain grid it had; a brand-new one starts with the featured design."""
    blog = B()
    d = blog.sget(HOME_KEY, {}) or {}
    missing = [c for c in DESIGNS if not (d.get(c) or {}).get('design')]
    if not missing:
        return
    fresh = not any(blog.items(c) for c in DESIGNS)
    for c in missing:
        d[c] = {**(d.get(c) or {}), 'design': 'featured' if fresh else 'grid', 'recorded': 'new' if fresh else 'kept'}
    blog.ctx.store.put(HOME_KEY, d, note='Home page designs recorded: ' + ('featured (new site)' if fresh else 'grid, as before'))


def save_home(coll, data):
    blog = B()
    cats.check(coll)
    cur = home_conf(coll)
    if 'design' in data:
        if data['design'] not in [x[0] for x in DESIGNS[coll]]:
            raise ValueError('Choose one of the designs')
        if data['design'] != cur['design']:
            cur['recorded'] = ''
        cur['design'] = data['design']
    if 'featured' in data:
        ids = {i['id'] for i in blog.items(coll)}
        cur['featured'] = [str(x) for x in dict.fromkeys(data['featured'] or []) if str(x) in ids][:12]
    if 'perPage' in data:
        cur['perPage'] = max(0, min(60, int(data['perPage'] or 0)))
    if 'form' in data:
        f = str(data['form'] or '')
        if f and f not in forms():
            raise ValueError('That form no longer exists')
        cur['form'] = f
    if 'showCategories' in data:
        cur['showCategories'] = bool(data['showCategories'])
    doc = dict(blog.sget(HOME_KEY, {}) or {})
    doc[coll] = cur
    blog.sput(HOME_KEY, doc, f'{blog.COLLS[coll]["label"]} home page')
    if 'intro' in data or 'title' in data:
        s = dict(blog.sget('blog/settings', {}) or {})
        st = blog.settings()
        for k, field in (('intros', 'intro'), ('titles', 'title')):
            if field in data:
                v = re.sub(r'\s+', ' ', str(data[field] or '')).strip()[:300]
                if field == 'title' and not v:
                    raise ValueError('Give the page a title')
                s[k] = {**st[k], coll: v}
        blog.sput('blog/settings', s, f'{blog.COLLS[coll]["label"]} home page')
    return cur


def forms():
    """Forms people can put on the home page or in front of a download: {id: name}. Empty when there is no forms feature."""
    try:
        from features import forms as f
        return {k: (v.get('name') or v.get('title') or k) for k, v in f.all_forms().items() if not v.get('site')}
    except Exception:
        return {}


def per_page(coll, st, h=None):
    return max(1, min(60, int((h or home_conf(coll))['perPage'] or st.get('perPage') or 12)))


# ---------------------------------------------------------------- parts

def chips(coll, st, live_cats, current=''):
    """The row of categories that hold something, linking to their pages."""
    b = st['bases'][coll]
    if not live_cats:
        return ''
    cur = lambda x: ' aria-current="page"' if x == current else ''
    return (f'<nav class="blg-chips" aria-label="Categories"><a class="blg-chip" href="/{b}/"{cur("")}>All</a>'
            + ''.join(f'<a class="blg-chip" href="/{b}/category/{esc(c["slug"])}/"{cur(c["slug"])}>{esc(c["name"])}</a>' for c in live_cats)
            + '</nav>')


def type_chips(st, res, current=''):
    blog = B()
    b = st['bases']['resources']
    types = [t for t in blog.RESOURCE_TYPES if any(r.get('type') == t for r in res)]
    if len(types) < 2:
        return ''
    cur = lambda x: ' aria-current="page"' if x == current else ''
    return (f'<nav class="blg-chips blg-chips--types" aria-label="Types"><span class="blg-chips__label">Type</span>'
            + ''.join(f'<a class="blg-chip" href="/{b}/type/{t}/"{cur(t)}>{esc(blog.RESOURCE_TYPES[t])}s</a>' for t in types) + '</nav>')


RSS_ICON = ('<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">'
            '<path d="M5 11a8 8 0 0 1 8 8M5 5a14 14 0 0 1 14 14"/><circle cx="6" cy="18" r="1.4" fill="currentColor"/></svg>')


def rss_link(path, label='RSS feed'):
    return f'<a class="blg-rss" href="{esc(path)}" type="application/rss+xml">{RSS_ICON}<span>{esc(label)}</span></a>'


def bar(coll, st, h, live_cats, current='', lst=(), rss='', type_current=''):
    blog = B()
    row = chips(coll, st, live_cats, current) if h['showCategories'] else ''
    search = blog.search_form(f'/{st["bases"]["posts"]}/search/', 'Search', 'Search') if coll == 'posts' and st['show']['search'] else ''
    types = type_chips(st, lst, type_current) if coll == 'resources' else ''
    if not (row or search or types or rss):
        return ''
    return (f'<div class="blg-bar">{row or "<span></span>"}<div class="blg-bar__end">{search}{rss_link(rss) if rss else ""}</div></div>'
            + (f'<div class="blg-bar blg-bar--types">{types}</div>' if types else ''))


def mini(coll, it, st):
    """A small entry for the magazine's side column."""
    blog = B()
    u = blog.url_of(coll, it, st)
    img = (f'<a class="blg-mini__img" href="{esc(u)}" tabindex="-1" aria-hidden="true"><img src="{esc(it["cover"])}" alt=""{blog.size_attrs(it["cover"])} loading="lazy" decoding="async"></a>'
           if it.get('cover') else '')
    kick = kicker(coll, it, st)
    when = (f'<time datetime="{esc(it.get("publishAt"))}">{blog.fmt_date(it.get("publishAt"))}</time>' if coll == 'posts' and st['show']['date'] else '')
    return (f'<article class="blg-mini">{img}<div class="blg-mini__body">{kick}<h3 class="blg-mini__title"><a href="{esc(u)}">{esc(it["title"])}</a></h3>'
            f'{f"<div class=blg-meta>{when}</div>" if when else ""}</div></article>')


def kicker(coll, it, st):
    blog = B()
    if coll == 'resources':
        return f'<span class="blg-kicker">{esc(blog.RESOURCE_TYPES.get(it.get("type"), "Resource"))}</span>'
    if st['show']['category'] and it.get('categories'):
        c = it['categories'][0]
        return f'<a class="blg-kicker" href="/{st["bases"]["posts"]}/category/{esc(c)}/">{esc(cats.name_of("posts", c))}</a>'
    return ''


def featured_of(coll, lst, h):
    by = {i['id']: i for i in lst}
    f = [by[i] for i in h['featured'] if i in by]
    return f or [i for i in lst if i.get('featured')]


def lead_block(coll, lst, st, h, per=12):
    """(html shown above the list on the first page, items it shows). They count towards the first page's share."""
    blog = B()
    design = h['design']
    feats = featured_of(coll, lst, h)
    if not lst or design in ('list', 'grid'):
        return '', []
    if design == 'featured' and coll == 'posts':
        top = (feats or lst)[0]
        return f'<div class="blg-lead">{blog.card(coll, top, st, eager=True)}</div>', [top]
    if design == 'featured':
        row = feats[:min(3, per)]
        if not row:
            return '', []
        return (f'<section class="blg-featured" aria-labelledby="blg-featured-h"><h2 id="blg-featured-h" class="blg-section-title{blog._heading("h2")}">Featured</h2>'
                + blog.card_list(coll, row, st, layout='grid3') + '</section>'), row
    lead = (feats or lst)[0]
    side = []
    for x in feats[1:] + lst:
        if len(side) >= min(4, per - 1):
            break
        if x['id'] != lead['id'] and x not in side:
            side.append(x)
    return (f'<div class="blg-mag"><div class="blg-lead blg-mag__lead">{blog.card(coll, lead, st, eager=True)}</div>'
            + (f'<ul class="blg-mag__side" role="list">{"".join(f"<li>{mini(coll, x, st)}</li>" for x in side)}</ul>' if side else '')
            + '</div>'), [lead] + side


def form_block(h):
    if not h.get('form') or h['form'] not in forms():
        return ''
    return f'<section class="blg-signup"><div data-cms-form="{esc(h["form"])}"></div></section>'


def head_links(path, n, total, base_path, feed=None, feed_title=''):
    blog = B()
    link = lambda i: base_path if i == 1 else f'{base_path}page/{i}/'
    out = ''
    if n > 1:
        out += f'<link rel="prev" href="{esc(blog.absu(link(n - 1)))}">'
    if n < total:
        out += f'<link rel="next" href="{esc(blog.absu(link(n + 1)))}">'
    if feed:
        out += f'<link rel="alternate" type="application/rss+xml" title="{esc(feed_title)}" href="{esc(feed)}">'
    return out


def item_ld(coll, it, st):
    blog = B()
    d = {'@type': 'BlogPosting' if coll == 'posts' else 'CreativeWork', 'headline' if coll == 'posts' else 'name': it['title'],
         'url': blog.absu(blog.url_of(coll, it, st))}
    if it.get('publishAt'):
        d['datePublished'] = it['publishAt']
    if it.get('cover'):
        d['image'] = blog.absu(it['cover'])
    return d


def paged(sh, coll, rest, st, base_path, *, per, title, intro, trail, head_html, bar_html, lead_html='', lead_items=(), after_first='',
          noindex=False, description='', og_image='', feed='', feed_title='', layout=None, kind='CollectionPage', about=None):
    """The pages of a list: {rel: html}, with real addresses for each page (base_path, then base_path/page/2/)."""
    blog = B()
    first = max(0, per - len(lead_items))          # the lead block takes its share of the first page
    total = 1 + max(0, math.ceil((len(rest) - first) / per))
    out = {}
    for n in range(1, total + 1):
        chunk = rest[:first] if n == 1 else rest[first + (n - 2) * per:first + (n - 1) * per]
        path = base_path if n == 1 else f'{base_path}page/{n}/'
        t = trail if n == 1 else trail[:-1] + [(trail[-1][0], base_path), (f'Page {n}', path)]
        shown = (list(lead_items) if n == 1 else []) + chunk
        empty = not shown
        listing = ''
        if chunk:
            if n == 1 and lead_items:
                listing += f'<h2 class="blg-section-title blg-latest-h{blog._heading("h2")}">{"Latest" if coll == "posts" else "All " + st["titles"][coll].lower()}</h2>'
            listing += blog.card_list(coll, chunk, st, layout=layout, eager_first=(n > 1 or not lead_html))
        body = (f'<div class="blg-wrap">{blog.crumbs(t) if len(t) > 1 else ""}<header class="blg-head">{head_html}'
                f'<h1 class="blg-title{blog._heading("h1")}">{esc(title)}{f" <span class=blg-sr>page {n}</span>" if n > 1 else ""}</h1>'
                + (f'<p class="blg-lede">{esc(intro)}</p>' if intro and n == 1 else '') + bar_html + '</header>'
                + (lead_html if n == 1 else '') + listing
                + ('<p class="blg-empty">Nothing here yet.</p>' if empty else '')
                + blog.pager(base_path, n, total) + (after_first if n == 1 else '') + '</div>')
        entity = ({'@type': 'Blog', 'name': title, 'url': blog.absu(base_path), 'blogPost': [item_ld(coll, i, st) for i in shown]}
                  if kind == 'Blog' else
                  {'@type': 'ItemList', 'numberOfItems': len(shown), 'itemListElement': [
                      {'@type': 'ListItem', 'position': i + 1, 'url': blog.absu(blog.url_of(coll, it, st))} for i, it in enumerate(shown)]})
        page_ld = {'@context': 'https://schema.org', '@type': 'CollectionPage', 'name': title if n == 1 else f'{title}, page {n}',
                   'url': blog.absu(path), 'mainEntity': entity}
        if description or intro:
            page_ld['description'] = description or intro
        if about:
            page_ld['about'] = about
        if n > 1:
            page_ld['isPartOf'] = {'@type': 'CollectionPage', 'url': blog.absu(base_path)}
        ld = [page_ld, blog.crumbs_ld(t) if len(t) > 1 else None]
        out[path.lstrip('/') + 'index.html'] = blog.page(
            sh, title=title if n == 1 else f'{title}, page {n}', description=description or intro or title, path=path, content=body,
            ld=ld, main_class=f'blg-index blg-index--{coll}', st=st, noindex=noindex,
            og_image=og_image or (shown[0].get('cover') if shown else ''),
            extra_head=head_links(path, n, total, base_path, feed, feed_title))
    return out


# ---------------------------------------------------------------- feeds

def feed_xml(coll, lst, st, title, path, desc):
    blog = B()
    x = lambda s: htmllib.escape(str(s or ''), quote=False)
    cdata = lambda s: '<![CDATA[' + str(s or '').replace(']]>', ']]]]><![CDATA[>') + ']]>'
    site = blog.ctx.settings().get('siteName', '')
    full = f'{title} | {site}' if site and site.lower() not in title.lower() else title
    rows = []
    for it in lst[:30]:
        t = blog.parse_time(it.get('publishAt')) or blog.now_utc()
        u = blog.absu(blog.url_of(coll, it, st))
        rows.append(f'<item><title>{x(it["title"])}</title><link>{x(u)}</link><guid isPermaLink="true">{x(u)}</guid>'
                    f'<pubDate>{t.strftime("%a, %d %b %Y %H:%M:%S +0000")}</pubDate>'
                    + ''.join(f'<category>{x(cats.name_of(coll, c))}</category>' for c in it.get('categories') or [])
                    + (f'<dc:creator>{x(blog.author_of(it["authors"][0])["name"])}</dc:creator>' if coll == 'posts' and it.get('authors') else '')
                    + f'<description>{x(it.get("excerpt") or blog.clip(it.get("body"), 300))}</description>'
                    + (f'<content:encoded>{cdata(blog.feed_body(it))}</content:encoded>' if coll == 'posts' else '')
                    + '</item>')
    built = (blog.parse_time(lst[0].get('updatedAt')) if lst else None) or blog.now_utc()
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
            f'<title>{x(full)}</title><link>{x(blog.absu(path))}</link><description>{x(desc or full)}</description>'
            f'<language>en</language><lastBuildDate>{built.strftime("%a, %d %b %Y %H:%M:%S +0000")}</lastBuildDate>'
            f'<atom:link href="{x(blog.absu(path + "feed.xml"))}" rel="self" type="application/rss+xml"/>' + ''.join(rows) + '</channel></rss>\n')


# ---------------------------------------------------------------- the pages

def collection_pages(sh, coll, lst, st, h=None):
    """Home, its pages, every category's pages and feed, resource types, and the old category addresses' redirects."""
    blog = B()
    b = st['bases'][coll]
    h = h or home_conf(coll)
    per = per_page(coll, st, h)
    title, intro = st['titles'][coll], st['intros'][coll]
    known = cats.listing(coll)
    used = {s for it in lst for s in it.get('categories') or []}
    every = known + [cats.norm({'slug': s}) for s in sorted(used) if s not in {c['slug'] for c in known}]
    live_cats = [c for c in every if c['slug'] in used]
    out = {}
    home_feed = f'/{b}/feed.xml'
    trail = [('Home', '/'), (title, f'/{b}/')]

    # home
    lead_html, lead_items = lead_block(coll, lst, st, h, per)
    ids = {i['id'] for i in lead_items}
    rest = [i for i in lst if i['id'] not in ids]
    out.update(paged(sh, coll, rest, st, f'/{b}/', per=per, title=title, intro=intro, trail=trail, head_html='',
                     bar_html=bar(coll, st, h, live_cats, '', lst, home_feed), lead_html=lead_html, lead_items=lead_items,
                     after_first=form_block(h), layout='minimal' if h['design'] == 'list' else None,
                     feed=home_feed if coll == 'resources' else '', feed_title=title, kind='Blog' if coll == 'posts' else 'CollectionPage'))
    if coll == 'resources':
        out[f'{b}/feed.xml'] = feed_xml(coll, lst, st, title, f'/{b}/', intro)

    # categories
    for c in every:
        cl = [i for i in lst if c['slug'] in (i.get('categories') or [])]
        path = f'/{b}/category/{c["slug"]}/'
        feed = f'{path}feed.xml'
        cover = (f'<figure class="blg-catcover"><img src="{esc(c["cover"])}" alt="{esc(c.get("coverAlt"))}"{blog.size_attrs(c["cover"])} '
                 f'fetchpriority="high" decoding="async"></figure>') if c.get('cover') else ''
        desc = c.get('description') or (f'{"Posts" if coll == "posts" else st["titles"][coll]} about {c["name"].lower()}.' if c['name'] else '')
        out.update(paged(sh, coll, cl, st, path, per=per, title=c.get('seoTitle') or c['name'], intro=desc,
                         trail=trail + [(c['name'], path)], head_html='', bar_html=bar(coll, st, h, live_cats, c['slug'], lst, feed),
                         lead_html=cover, noindex=bool(c.get('noindex')) or not cl, description=c.get('seoDescription') or desc,
                         og_image=c.get('cover') or '', feed=feed, feed_title=f'{c["name"]} | {title}',
                         about={'@type': 'Thing', 'name': c['name']}))
        # the visible title stays the category's name even with an SEO title
        if c.get('seoTitle'):
            for rel in [k for k in out if k.startswith(path.lstrip('/')) and k.endswith('index.html')]:
                out[rel] = out[rel].replace(f'{esc(c["seoTitle"])}</h1>', f'{esc(c["name"])}</h1>', 1).replace(
                    f'{esc(c["seoTitle"])} <span class=blg-sr>', f'{esc(c["name"])} <span class=blg-sr>', 1)
        if cl:
            out[f'{b}/category/{c["slug"]}/feed.xml'] = feed_xml(coll, cl, st, f'{c["name"]} | {title}', path, desc)

    # resource types (their addresses are older than categories and stay)
    if coll == 'resources':
        for t in [t for t in blog.RESOURCE_TYPES if any(r.get('type') == t for r in lst)]:
            path = f'/{b}/type/{t}/'
            name = f'{blog.RESOURCE_TYPES[t]}s'
            out.update(paged(sh, coll, [r for r in lst if r.get('type') == t], st, path, per=per, title=name, intro='',
                             trail=trail + [(name, path)], head_html='', bar_html=bar(coll, st, h, live_cats, None, lst, home_feed, t)))

    for rel, text in cats.stubs(coll, st).items():
        out.setdefault(rel, text)
    return out


def preview(coll, design, st):
    """The home page with another design, for the admin's thumbnails (sample posts when there is nothing published)."""
    blog = B()
    lst = blog.sorted_live(coll)
    if not lst:
        lst = [{**blog.blank(coll), 'id': f's{n}', 'slug': f'sample-{n}', 'title': t, 'excerpt': e, 'categories': [c],
                'authors': ['sample-author'], 'publishAt': blog.iso(blog.now_utc()), 'status': 'published'}
               for n, (t, e, c) in enumerate(blog.SAMPLE * 2)]
    pages_ = collection_pages(blog.shell(), coll, lst, st, h={**home_conf(coll), 'design': design})
    return pages_[f'{st["bases"][coll]}/index.html']


CSS = re.sub(r'\s*\n\s*', '', """
.blg-bar__end{display:flex;flex-wrap:wrap;gap:10px 16px;align-items:center;justify-content:flex-end;flex:0 1 auto;min-width:0}
.blg-bar--types{margin-top:10px}
.blg-chips__label{font-size:.8rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--blg-muted);align-self:center;margin-right:4px}
.blg-rss{display:inline-flex;align-items:center;gap:6px;font-size:.875rem;color:var(--blg-muted);text-decoration:none;white-space:nowrap}
.blg-rss:hover{color:var(--blg-accent)}
.blg-lead{margin:0 0 clamp(28px,4vw,48px)}
.blg-lead .blg-card{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr);align-items:stretch}
.blg-lead .blg-card__img{position:relative;height:auto;aspect-ratio:auto;min-height:clamp(260px,32vw,440px)}
.blg-lead .blg-card__img img{position:absolute;inset:0;width:100%;height:100%}
.blg-lead .blg-card__img--none{position:relative}
.blg-lead .blg-card__body{padding:clamp(20px,3vw,40px);justify-content:center}
:where(.blg-lead .blg-card__title){font-size:clamp(1.6rem,3vw,2.3rem);line-height:1.15}
.blg-mag{display:grid;grid-template-columns:minmax(0,1.6fr) minmax(0,1fr);gap:clamp(18px,3vw,36px);margin:0 0 clamp(28px,4vw,48px);align-items:start}
.blg-mag .blg-lead{margin:0}.blg-mag .blg-lead .blg-card{grid-template-columns:1fr}.blg-mag .blg-lead .blg-card__img{min-height:0;aspect-ratio:__RATIO__}.blg-mag .blg-lead .blg-card__img img{position:static}
.blg-mag__side{list-style:none;margin:0;padding:0;display:grid;gap:0}
.blg-mag__side>li{border-bottom:1px solid var(--blg-border);padding:14px 0}.blg-mag__side>li:first-child{padding-top:0}
.blg-mini{position:relative;display:grid;grid-template-columns:96px minmax(0,1fr);gap:14px;align-items:start}
.blg-mini:not(:has(.blg-mini__img)){grid-template-columns:1fr}
.blg-mini__img{display:block;aspect-ratio:4/3;border-radius:calc(var(--blg-radius) * .6);overflow:hidden;background:var(--blg-tint)}
.blg-mini__img img{width:100%;height:100%;object-fit:cover;display:block}
.blg-mini__body{display:flex;flex-direction:column;gap:4px;min-width:0}
:where(.blg-mini__title){font-family:var(--blg-serif);font-size:1.05rem;line-height:1.3;margin:0;color:var(--blg-text);font-weight:500}
.blg-mini__title a{color:inherit;text-decoration:none}.blg-mini__title a::after{content:"";position:absolute;inset:0}
.blg-mini__title a:hover{color:var(--blg-accent)}.blg-mini .blg-kicker{position:relative;z-index:1}
.blg-mini .blg-meta{margin-top:2px}
.blg-featured{margin:0 0 clamp(28px,4vw,48px)}.blg-featured .blg-section-title{margin:0 0 clamp(14px,2vw,20px)}
.blg-latest-h{margin-top:0;margin-bottom:clamp(14px,2vw,20px)}
.blg-catcover{margin:0 0 clamp(24px,4vw,40px);border-radius:var(--blg-radius);overflow:hidden;aspect-ratio:21 / 8;background:var(--blg-tint)}
.blg-catcover img{width:100%;height:100%;object-fit:cover;display:block}
.blg-signup{margin-top:clamp(40px,6vw,72px)}
.blg-gate{margin:32px 0 0;padding:clamp(18px,3vw,28px);border:1px solid var(--blg-border);border-radius:var(--blg-radius);background:var(--blg-tint)}
@media (max-width:820px){
.blg-lead .blg-card,.blg-mag{grid-template-columns:1fr}.blg-lead .blg-card__img{min-height:0;aspect-ratio:__RATIO__}.blg-lead .blg-card__img img{position:static}
.blg-bar__end{justify-content:flex-start;width:100%}.blg-bar__end .blg-search{flex:1 1 220px}
.blg-catcover{aspect-ratio:16 / 9}}
""")
