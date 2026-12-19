"""Blog, resources and glossary: write in the admin, publish as static pages.

Content lives in the CMS store (ctx.store: JSON files or MySQL): 'blog/posts/<id>', 'collections/resources/<id>',
'collections/glossary/<id>', with every saved version under 'blog/revisions/' and settings in 'blog/settings',
'blog/categories' and 'blog/authors'. Every change is in the activity log too. Published items become pages through pages(ctx): /blog/, /blog/<slug>/, archives by
category, tag and author, feeds, a search index, /resources/ and /glossary/. They are framed by a page of the site
(its head, shared header and footer), so they look like the rest of it, and are published like any other page.

Posts and resources the theme brought as finished pages are items here too, each linked to its page (_theme_posts.py), and
the theme's own lists follow the CMS when the site is built (_theme_lists.py).
"""
import apppath  # noqa: E402  (the admin's address: /admin or ADMIN_PATH)
import contextlib
import datetime
import html as htmllib
import http.client
import ipaddress
import json
import math
import pathlib
import re
import secrets
import socket
import ssl
import struct
import sys
import threading
import time
import traceback
import urllib.parse
from html.parser import HTMLParser

from features import _themekit as tk
from features import _categories as cats
from features import _collection_pages as cp
from features import _gate as gate
from features import _theme_posts as tp
from features import _theme_lists as tl

PERMS = {
    'blog.write': 'Write blog posts, resources and glossary terms, and submit them for review',
    'blog.publish': 'Publish, schedule, edit and delete any post, resource or glossary term',
    'blog.manage': 'Change the blog design, categories, authors and settings, and import content',
}
ROLE_PERMS = {
    'author': {'blog.write'},
    'editor': {'blog.write', 'blog.publish'},
    'designer': {'blog.write', 'blog.publish'},
}

COLLS = {
    'posts': {'label': 'Blog', 'one': 'post', 'base': 'blog'},
    'resources': {'label': 'Resources', 'one': 'resource', 'base': 'resources'},
    'glossary': {'label': 'Glossary', 'one': 'term', 'base': 'glossary'},
}
STATUSES = ('draft', 'review', 'scheduled', 'published')
RESOURCE_TYPES = {'guide': 'Guide', 'ebook': 'E-book', 'template': 'Template', 'webinar': 'Webinar', 'report': 'Report', 'whitepaper': 'White paper',
                  'checklist': 'Checklist', 'case-study': 'Case study', 'video': 'Video', 'tool': 'Tool'}
DEFAULTS = {
    'titles': {'posts': 'Blog', 'resources': 'Resources', 'glossary': 'Glossary'},
    'intros': {'posts': 'Ideas, guides and news from the team.', 'resources': 'Guides, templates and other things to download.',
               'glossary': 'The words we use, explained.'},
    'bases': {'posts': 'blog', 'resources': 'resources', 'glossary': 'glossary'},
    'listLayout': 'grid3',          # grid2 grid3 list magazine minimal overlay
    'postLayout': 'classic',        # classic sidebar hero minimal
    'cardStyle': 'bordered',        # bordered shadow flat
    'imageRatio': '16/9',           # 16/9 3/2 4/3 1/1
    'show': {'author': True, 'date': True, 'readingTime': True, 'excerpt': True, 'tags': True, 'category': True,
             'share': True, 'toc': True, 'related': True, 'prevNext': True, 'search': True},
    'accent': '',                   # empty: the site's brand colour
    'perPage': 12,
    'shellPage': 'index.html',      # the page whose head, header and footer frame the blog
    'autoPublish': True,            # when a scheduled post's time comes, publish just the blog to autoPublishEnv
    'autoPublishEnv': 'production',
    'legacyRedirects': False,       # pages at imported posts' old addresses that send readers to the new one
    'notifyReview': False,          # email people who can publish when a post is submitted for review
}
LIST_LAYOUTS = ('grid2', 'grid3', 'list', 'magazine', 'minimal', 'overlay')
POST_LAYOUTS = ('classic', 'sidebar', 'hero', 'minimal')
CARD_STYLES = ('bordered', 'shadow', 'flat')
RATIOS = ('16/9', '3/2', '4/3', '1/1')

ctx = None
lock = threading.RLock()


@contextlib.contextmanager
def both():
    """The server's lock, then ours: for work that may write a theme page. Publishing takes them in this order too."""
    with ctx.lock, lock:
        yield


_items = {}                 # coll -> {id: item}
_version = [0]
_cache = {'key': None, 'pages': {}}
_sched = {'last': '', 'log': []}


# ================================================================ storage

KEYS = {'posts': 'blog/posts/', 'resources': 'collections/resources/', 'glossary': 'collections/glossary/'}


def sget(key, default=None):
    return ctx.store.get(key, default)


def sput(key, value, note=''):
    ctx.store.put(key, value, note=note)
    bump()


def now_utc():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)


def iso(t=None):
    return (t or now_utc()).strftime('%Y-%m-%dT%H:%M:%SZ')


def parse_time(s):
    if not s:
        return None
    s = str(s).strip()
    try:
        t = datetime.datetime.fromisoformat(s.replace('Z', '+00:00').replace('.000+', '+'))
    except ValueError:
        try:      # 'Mon Feb 12 2024 01:33:04 GMT+0000 (Coordinated Universal Time)'
            t = datetime.datetime.strptime(' '.join(s.split()[:5]), '%a %b %d %Y %H:%M:%S')
        except ValueError:
            return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=datetime.timezone.utc)
    return t.astimezone(datetime.timezone.utc)


def load_all():
    with lock:
        _items.clear()
        for coll in COLLS:
            _items[coll] = {}
            for key in ctx.store.keys(KEYS[coll]):
                it = sget(key)
                if isinstance(it, dict) and it.get('id') == key[len(KEYS[coll]):]:
                    _items[coll][it['id']] = normalize(coll, it)
        bump()


def reload_key(key):
    """Read one item again (after the activity log put back an earlier version, for example)."""
    for coll, prefix in KEYS.items():
        if key.startswith(prefix) and '/' not in key[len(prefix):]:
            it = sget(key)
            iid = key[len(prefix):]
            if isinstance(it, dict) and it.get('id') == iid:
                _items.setdefault(coll, {})[iid] = normalize(coll, it)
                tp.saved(coll, _items[coll][iid])           # an undo: its theme page says the same again
            else:
                gone = _items.setdefault(coll, {}).pop(iid, None)
                if gone:
                    tp.removed(coll, gone)
            bump()
            return True
    if key.startswith('blog/'):
        bump()
    return False


_seen = {'id': None}


def follow_activity():
    """Changes made outside this module (undo in the activity log) reach the in-memory copy."""
    try:
        rows = ctx.store.activity(limit=20)
    except Exception:
        return
    if not rows:
        return
    top = max(r['id'] for r in rows)
    if _seen['id'] is None:
        _seen['id'] = top
        return
    with both():
        for r in sorted(rows, key=lambda r: r['id']):
            if r['id'] > _seen['id'] and str(r.get('target', '')).startswith('doc:'):
                reload_key(r['target'][4:])
    _seen['id'] = top


def bump():
    _version[0] += 1


def items(coll):
    return list(_items.get(coll, {}).values())


def get_item(coll, iid):
    it = _items.get(coll, {}).get(iid)
    if not it:
        raise ValueError('That item no longer exists')
    return it


def default_category(coll, it):
    """A post or resource saved with no category, by any path (editor, API, bulk, import), is put in Uncategorised."""
    if coll in cats.KEYS and not it.get('categories'):
        it['categories'] = [cats.ensure_default(coll)['slug']]
    return it


def write_item(coll, it, note=''):
    default_category(coll, it)
    tp.saved(coll, it)                      # a post that is a page of the theme: the page follows
    sput(KEYS[coll] + it['id'], it, note)
    _items.setdefault(coll, {})[it['id']] = it
    bump()


def settings():
    s = json.loads(json.dumps(DEFAULTS))
    saved = sget('blog/settings', {}) or {}
    for k, v in saved.items():
        if isinstance(s.get(k), dict) and isinstance(v, dict):
            s[k].update(v)
        elif k in s:
            s[k] = v
    return s


def categories():
    return sget('blog/categories', []) or []


def authors():
    return sget('blog/authors', []) or []


def blank(coll, login=''):
    t = iso()
    it = {'id': secrets.token_hex(6), 'title': '', 'slug': '', 'excerpt': '', 'body': '', 'cover': '', 'coverAlt': '',
          'categories': [], 'tags': [], 'authors': [], 'status': 'draft', 'publishAt': '', 'createdAt': t, 'updatedAt': t,
          'createdBy': login, 'updatedBy': login, 'featured': False, 'related': [], 'oldSlugs': [], 'legacyPath': '',
          'seo': {'title': '', 'description': '', 'canonical': '', 'ogImage': '', 'noindex': False, 'keywords': ''},
          'reviewNote': '', 'bodyDoc': None}
    if coll == 'resources':
        it.update({'type': 'guide', 'link': '', 'cta': '', 'gate': ''})
    if coll == 'glossary':
        it.update({'definition': ''})
    return it


def normalize(coll, it):
    base = blank(coll)
    out = {**base, **it}
    out['seo'] = {**base['seo'], **(it.get('seo') or {})}
    if out['status'] not in STATUSES:
        out['status'] = 'draft'
    return out


# ================================================================ cleaning HTML

ALLOWED = {
    'p': (), 'br': (), 'h2': (), 'h3': (), 'h4': (), 'h5': (), 'h6': (), 'strong': (), 'b': (), 'em': (), 'i': (), 'u': (),
    's': (), 'del': (), 'ins': (), 'mark': (), 'sub': (), 'sup': (), 'small': (), 'kbd': (), 'abbr': (), 'cite': (),
    'a': ('href', 'target', 'rel', 'download', 'data-type', 'data-id'), 'ul': (), 'ol': ('start', 'reversed', 'type'), 'li': (),
    'blockquote': ('cite',), 'pre': (), 'code': (), 'hr': (),
    'img': ('src', 'alt', 'width', 'height', 'srcset', 'sizes', 'data-id', 'data-object-fit', 'data-object-position'), 'figure': ('data-cms-visual', 'data-settings'),
    'figcaption': (), 'table': (), 'thead': (), 'tbody': (), 'tfoot': (), 'tr': (), 'caption': (),
    'th': ('colspan', 'rowspan', 'scope', 'data-align'), 'td': ('colspan', 'rowspan', 'data-align'), 'div': ('data-callout',), 'span': (),
    'aside': ('data-callout',), 'details': ('open',), 'summary': (), 'dl': (), 'dt': (), 'dd': (), 'time': ('datetime',),
    'iframe': ('src', 'width', 'height', 'allow', 'allowfullscreen', 'frameborder', 'loading', 'referrerpolicy'),
    'video': ('src', 'controls', 'poster', 'width', 'height', 'muted', 'loop', 'playsinline', 'autoplay', 'preload',
              'data-object-fit', 'data-object-position'),
    'audio': ('src', 'controls', 'autoplay', 'loop', 'preload'), 'source': ('src', 'type'), 'section': (), 'h1': (),
    'header': (), 'footer': (), 'article': (), 'main': (), 'object': ('data', 'type'),
}
VOID = {'br', 'hr', 'img', 'source'}
DROP = {'script', 'style', 'noscript', 'template', 'title', 'textarea', 'select', 'svg', 'math', 'embed',
        'head', 'iframe-blocked', 'form', 'button', 'canvas', 'map'}
GLOBAL_ATTRS = ('class', 'id', 'title', 'lang', 'dir', 'style', 'aria-hidden', 'aria-label', 'aria-describedby', 'role')
BOOL_ATTRS = ('allowfullscreen', 'controls', 'muted', 'loop', 'playsinline', 'reversed', 'open', 'autoplay', 'download')
EMBED_HOSTS = ('youtube.com', 'youtube-nocookie.com', 'player.vimeo.com', 'loom.com', 'figma.com', 'docs.google.com',
               'google.com', 'open.spotify.com', 'codepen.io', 'w.soundcloud.com', 'fast.wistia.net', 'slideshare.net',
               'airtable.com', 'miro.com', 'calendly.com', 'typeform.com', 'app.supademo.com', 'app.arcade.software',
               'platform.twitter.com')
# Classes kept on text elements in older block markup (elsewhere every class is kept).
BLOCK_CLASS = re.compile(r'^(wp-|has-|is-|align|items-|are-|blocks-|columns-|screen-reader-text$|fn$)')
# Older block markup's comments: <!-- wp:name {"json":"attrs"} --> … <!-- /wp:name -->, or <!-- wp:name /--> for a block without HTML.
BLOCK_COMMENT = re.compile(r'^\s*(/)?wp:((?:[a-z][a-z0-9_-]*/)?[a-z][a-z0-9_-]*)(?:\s+(\{.*\}))?\s*(/)?\s*$', re.S)
URL_KEYS = re.compile(r'(?i)^(url|href|src|link|mediaLink|mediaUrl|poster|textLinkHref|linkTo|fileUrl|backgroundImage)$')


def safe_url(v, embed=False):
    v = (v or '').strip()
    low = re.sub(r'[\s\x00-\x1f]', '', v.lower())
    if embed:
        host = urllib.parse.urlparse(v).hostname or ''
        return v if low.startswith('https://') and any(host == h or host.endswith('.' + h) for h in EMBED_HOSTS) else None
    if re.match(r'^[a-z][a-z0-9+.-]*:', low) and not re.match(r'^(https?|mailto|tel):', low):
        return None
    return v


def safe_style(v):
    """Inline CSS without anything that can run code or load from elsewhere: no expression(), url() other than this site's
    or https, @import, behaviors or bindings. Kept exactly as written when every declaration is fine (older block markup checks it)."""
    v = str(v or '')
    if re.search(r'[<>\\]|expression\s*\(|javascript:|vbscript:|@import|behavior\s*:|-moz-binding', v, re.I):
        return None
    for u in re.findall(r'url\(\s*([^)]*)\)', v, re.I):
        u = u.strip().strip('\'"')
        if not (u.startswith('/') and not u.startswith('//') or u.startswith('https://') or u.startswith('#')):
            return None
    return v.strip() or None


def clean_block_attrs(v):
    """A block comment's JSON attributes, with unsafe addresses removed."""
    if isinstance(v, dict):
        out = {}
        for k, x in v.items():
            if isinstance(x, str) and URL_KEYS.match(str(k)):
                x = safe_url(x)
                if x is None:
                    continue
            elif isinstance(x, str) and k == 'style':
                x = safe_style(x) or ''
            out[k] = clean_block_attrs(x)
        return out
    if isinstance(v, list):
        return [clean_block_attrs(x) for x in v]
    return v


def block_comment(data):
    """The comment as the older block editor wrote it, or None when it is not a valid block comment."""
    m = BLOCK_COMMENT.match(data)
    if not m:
        return None
    closing, name, attrs, void = m.groups()
    if closing:
        return None if attrs or void else f'<!-- /wp:{name} -->'
    js = ''
    if attrs:
        try:
            a = json.loads(attrs)
        except ValueError:
            return None
        if not isinstance(a, dict):
            return None
        # Serialised like the block editor's serializeAttributes, so nothing in it can end the comment.
        js = ' ' + (json.dumps(clean_block_attrs(a), ensure_ascii=False, separators=(',', ':'))
                    .replace('--', '\\u002d\\u002d').replace('<', '\\u003c').replace('>', '\\u003e')
                    .replace('&', '\\u0026').replace('\\"', '\\u0022'))
    return f'<!-- wp:{name}{js} {"/" if void else ""}-->'


class Cleaner(HTMLParser):
    """Keeps a safe subset of HTML: no scripts, event handlers or javascript: links; inline styles only without url()s
    from elsewhere. Older block content (with <!-- wp:… --> comments) is kept exactly as it was written, so stored posts
    stay as they are until someone edits them: faithful=True adds nothing and renames nothing."""

    def __init__(self, faithful=False):
        super().__init__(convert_charrefs=True)
        self.out, self.stack, self.skip, self.faithful = [], [], 0, faithful

    def handle_comment(self, data):
        if not self.skip:
            c = block_comment(data)
            if c:
                self.out.append(c)

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if self.skip:
            if tag in DROP and tag not in VOID:
                self.skip += 1
            return
        if tag == 'iframe':
            src = safe_url(dict(attrs).get('src'), embed=True)
            if not src:
                self.skip = 1
                self.stack.append('#skip-iframe')
                return
        if tag == 'object':                    # the older file block shows a PDF inline with <object data="….pdf">
            d = dict(attrs)
            data = safe_url(d.get('data'))
            if not data or (d.get('type') or '') != 'application/pdf' or not urllib.parse.urlparse(data).path.lower().endswith('.pdf'):
                self.skip = 1
                self.stack.append('#skip-object')
                return
        if tag in DROP:
            self.skip = 1
            return
        if tag not in ALLOWED:
            return                      # unknown tags are dropped, their text kept
        name = 'h2' if tag == 'h1' and not self.faithful else tag
        keep = []
        for k, v in attrs:
            k = k.lower()
            if v is None:
                v = ''
            if k not in GLOBAL_ATTRS and k not in ALLOWED[tag]:
                continue
            if k in ('href', 'src', 'poster', 'cite', 'data'):
                v = safe_url(v, embed=(tag == 'iframe' and k == 'src'))
                if v is None:
                    continue
            if k == 'srcset' and re.search(r'javascript:', v, re.I):
                continue
            if k == 'style':
                v = safe_style(v)
                if v is None:
                    continue
            if k == 'id':
                v = re.sub(r'[^A-Za-z0-9_-]', '', v)[:100]
                if not v:
                    continue
            if k == 'class':
                cls = [c for c in re.split(r'\s+', v) if re.fullmatch(r'[A-Za-z0-9_-]{1,80}', c)]
                if self.faithful and name in ('p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'li', 'span', 'strong', 'em', 'mark', 'a', 'code', 'sup', 'sub'):
                    cls = [c for c in cls if BLOCK_CLASS.match(c)]
                elif not self.faithful and name in ('p', 'h2', 'h3', 'h4', 'li', 'span', 'strong', 'em'):
                    cls = [c for c in cls if c.startswith('cms-')]      # the editor's card parts (cms-bookmark__title …)
                v = ' '.join(cls)
                if not v:
                    continue
            keep.append((k, v))
        d = dict(keep)
        if name == 'a' and d.get('target') == '_blank':
            if not self.faithful:
                d['rel'] = 'noopener noreferrer'
            elif 'noopener' not in (d.get('rel') or ''):
                d['rel'] = ((d.get('rel') or '') + ' noopener').strip()
        if not self.faithful:                  # block markup gets these when the page is made (render_body)
            if name == 'img':
                d.setdefault('loading', 'lazy')
                d.setdefault('decoding', 'async')
            if name == 'iframe':
                d.setdefault('loading', 'lazy')
                d.setdefault('title', 'Embedded content')
        attr = ''.join(f' {k}' if (v == '' and k in BOOL_ATTRS)
                       else f' {k}="{htmllib.escape(str(v), quote=True)}"' for k, v in d.items())
        self.out.append(f'<{name}{attr}>')
        if name not in VOID:
            self.stack.append(name)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        tag = 'h2' if tag.lower() == 'h1' and not self.faithful else tag.lower()
        if tag not in VOID and self.stack and self.stack[-1] == tag and not self.skip:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if self.skip:
            if tag in ('iframe', 'object') and self.stack and self.stack[-1] == f'#skip-{tag}':
                self.stack.pop()
                self.skip = 0
            elif tag in DROP:
                self.skip -= 1
            return
        name = 'h2' if tag == 'h1' and not self.faithful else tag
        if name not in self.stack:
            return
        while self.stack:
            t = self.stack.pop()
            self.out.append(f'</{t}>')
            if t == name:
                break

    def handle_data(self, data):
        if not self.skip:
            self.out.append(htmllib.escape(data, quote=False))

    def result(self):
        self.close()
        while self.stack:
            t = self.stack.pop()
            if not t.startswith('#'):
                self.out.append(f'</{t}>')
        return ''.join(self.out)


def is_blocks(text):
    return '<!-- wp:' in str(text or '')


def clean_html(text):
    if not text:
        return ''
    faithful = is_blocks(text)
    c = Cleaner(faithful)
    # the editor shows drafts' files from /admin/preview/… (or the older /preview/…); what is stored is the site's own address
    text = apppath.PREVIEW_IN_HTML.sub(r'\1/', str(text))
    try:
        c.feed(str(text))
        out = c.result()
    except Exception:
        out = htmllib.escape(plain(text))
    if not faithful:                           # an empty paragraph block is a block: keep it
        out = re.sub(r'<p>(\s|&nbsp;|<br>)*</p>', '', out)
    return out.strip()


# ================================================================ block content on published pages

# Styles for the older block markup (blog_assets/blocks-front.css, made by blog_assets/make-front-css.py). Its classes
# are written under neutral names (cms-block-image for wp-block-image): render_body renames stored bodies' classes so.
FRONT_CSS = pathlib.Path(__file__).resolve().parent / 'blog_assets' / 'blocks-front.css'
_front_css = {}
PALETTE = {'accent': 'var(--cms-accent,var(--blg-accent,#445dad))', 'contrast': 'var(--cms-text,#111827)', 'muted': 'var(--cms-muted,#6b7280)',
           'subtle': 'color-mix(in srgb,var(--cms-text,#111827) 6%,transparent)', 'accent-soft': 'color-mix(in srgb,var(--cms-accent,var(--blg-accent,#445dad)) 10%,transparent)',
           'base': 'var(--cms-bg,#fff)', 'red': '#dc2626', 'orange': '#ea580c', 'green': '#16a34a', 'blue': '#2563eb', 'purple': '#7c3aed'}
FONT_SIZES = {'small': '.875rem', 'medium': '1.125rem', 'large': '1.5rem', 'x-large': '2.25rem'}
LAYOUT_DEFAULT = {'buttons': {'type': 'flex'}, 'columns': {'type': 'flex'}, 'gallery': {'type': 'flex'}}


def front_css_parts():
    if not _front_css and FRONT_CSS.is_file():
        text = FRONT_CSS.read_text(encoding='utf-8')
        for m in re.finditer(r'/\*@block ([a-z-]+)\*/\n(.*?)(?=\n/\*@block |\Z)', text, re.S):
            _front_css[m.group(1)] = m.group(2).strip()
        _front_css['palette'] = ''.join(
            f':where(.cms-blocks .has-{k}-color){{color:{v}!important}}:where(.cms-blocks .has-{k}-background-color){{background-color:{v}!important}}'
            f':where(.cms-blocks .has-{k}-border-color){{border-color:{v}!important}}' for k, v in PALETTE.items()) + ''.join(
            f':where(.cms-blocks .has-{k}-font-size){{font-size:{v}}}' for k, v in FONT_SIZES.items())
    return _front_css


def has_blocks(body):
    """Older block markup: with its comments, or kept in an HTML card by the editor (cms-block-… classes)."""
    body = str(body or '')
    return is_blocks(body) or bool(re.search(r'class="[^"]*\b(?:wp|cms)-block-', body))


def block_css(body):
    """The older block styles a stored body needs, as a <style> for the page head ('' when it has none).
    The editor's own cards (cms-card …) are styled by CSS, always on blog pages."""
    body = str(body or '')
    if not has_blocks(body):
        return ''
    parts = front_css_parts()
    used = {m.split('/')[-1] for m in re.findall(r'<!-- wp:([a-z0-9/_-]+)', body) if m.startswith('core/') or '/' not in m}
    used |= {m for m in re.findall(r'\b(?:wp|cms)-block-([a-z]+(?:-[a-z]+)*)', body) if m in parts}
    if 'gallery' in used:
        used.add('image')
    css = parts.get('common', '') + parts.get('palette', '') + ''.join(parts.get(b, '') for b in sorted(used))
    return f'\n<style id="cms-blocks-css">{css}</style>' if css else ''


def embed_iframe(url):
    """An embed block's address as a player, only from the embed hosts (YouTube, Vimeo, Loom, Spotify, X, Google Maps, CodePen…)."""
    try:
        u = urllib.parse.urlparse(url.strip())
    except ValueError:
        return ''
    if u.scheme != 'https':
        return ''
    host = (u.hostname or '').removeprefix('www.')
    q = urllib.parse.parse_qs(u.query)
    path = u.path
    src, w, h, title = '', 560, 315, host
    m = re.search(r'/status(?:es)?/(\d+)', path)
    if host in ('twitter.com', 'x.com') and m:
        src, w, h, title = f'https://platform.twitter.com/embed/Tweet.html?id={m.group(1)}', 550, 600, 'Post on X'
    elif host == 'youtu.be' and path.strip('/'):
        src, title = f'https://www.youtube-nocookie.com/embed/{urllib.parse.quote(path.strip("/").split("/")[0])}', 'YouTube video'
    elif host.endswith('youtube.com') and q.get('v'):
        src, title = f'https://www.youtube-nocookie.com/embed/{urllib.parse.quote(q["v"][0])}', 'YouTube video'
    elif host.endswith('youtube.com') and re.match(r'^/(embed|shorts)/[\w-]+', path):
        src, title = f'https://www.youtube-nocookie.com/embed/{path.split("/")[2]}', 'YouTube video'
    elif host == 'vimeo.com' and re.match(r'^/\d+', path):
        src, title = f'https://player.vimeo.com/video/{path.split("/")[1]}', 'Vimeo video'
    elif host == 'loom.com' and path.startswith('/share/'):
        src, title = f'https://www.loom.com/embed/{path.split("/")[2]}', 'Loom video'
    elif host == 'open.spotify.com':
        p = path if path.startswith('/embed/') else '/embed' + path
        src, w, h, title = 'https://open.spotify.com' + p, 600, 152 if '/track/' in path else 352, 'Spotify'
    elif host == 'codepen.io' and re.search(r'/(pen|embed)/', path):
        src, w, h, title = 'https://codepen.io' + path.replace('/pen/', '/embed/') + '?default-tab=result', 600, 400, 'CodePen'
    elif host == 'google.com' and path.startswith('/maps/embed') or host == 'maps.google.com' and 'output=embed' in u.query:
        src, w, h, title = url.strip(), 600, 450, 'Map'
    if not src or not safe_url(src, embed=True):
        return ''
    return (f'<iframe src="{htmllib.escape(src, quote=True)}" width="{w}" height="{h}" title="{htmllib.escape(title)}" loading="lazy" '
            f'allow="fullscreen; picture-in-picture; encrypted-media" allowfullscreen></iframe>')


def _layout_classes(name, attrs):
    lay = attrs.get('layout') or LAYOUT_DEFAULT.get(name)
    if not isinstance(lay, dict):
        return ['is-layout-flow'] if name in ('group', 'column', 'cover') else []
    t = lay.get('type') or ('flex' if name in LAYOUT_DEFAULT else 'flow')
    if t == 'flex':
        out = ['is-layout-flex', 'is-vertical' if lay.get('orientation') == 'vertical' else 'is-horizontal']
        if lay.get('flexWrap') == 'nowrap':
            out.append('is-nowrap')
        if lay.get('justifyContent') in ('left', 'center', 'right', 'space-between', 'stretch'):
            out.append(f'is-content-justification-{lay["justifyContent"]}')
        return out
    return ['is-layout-constrained' if t == 'constrained' else 'is-layout-grid' if t == 'grid' else 'is-layout-flow']


def neutral_classes(body):
    """Older block markup's wp-… class names (and the ids they point to) under neutral names: wp-block-image → cms-block-image."""
    def fix(m):
        return m.group(1) + ' '.join(re.sub(r'^wp-', 'cms-', c) for c in m.group(2).split(' ')) + '"'
    return re.sub(r'(\s(?:class|id|aria-describedby)=")([^"]*)"', fix, body)


def render_body(body):
    """A stored body as it goes on a page, in a feed or in search: older block comments become the layout classes the
    blocks had, embed blocks become their players, then the comments go; old class names get neutral ones. Other HTML
    (the editor's own, and HTML written before blocks) is returned as it is, apart from those class names."""
    body = str(body or '')
    if not is_blocks(body):
        return neutral_classes(body) if 'wp-' in body else body

    def add_classes(m):
        name, js, tag, attrs = m.group(1).split('/')[-1], m.group(2), m.group(3), m.group(4)
        try:
            a = json.loads(js) if js else {}
        except ValueError:
            a = {}
        extra = _layout_classes(name, a if isinstance(a, dict) else {})
        if not extra:
            return m.group(0)
        cm = re.search(r'\sclass="([^"]*)"', attrs)
        if cm:
            attrs = attrs.replace(cm.group(0), f' class="{cm.group(1)} {" ".join(extra)}"', 1)
        else:
            attrs += f' class="{" ".join(extra)}"'
        return m.group(0)[:m.start(3) - m.start(0)] + tag + attrs + '>'
    body = re.sub(r'<!-- wp:((?:core/)?(?:group|buttons|columns|column|cover|details|gallery)) (?:(\{.*?\}) )?-->\s*<(div|section|header|footer|article|main|aside|details|figure)((?:\s[^>]*)?)>',
                  add_classes, body)

    def embed(m):
        player = embed_iframe(htmllib.unescape(m.group(2)))
        return m.group(1) + (player or f'<a href="{htmllib.escape(htmllib.unescape(m.group(2)), quote=True)}">{m.group(2)}</a>') + '</div>'
    body = re.sub(r'(<div class="wp-block-embed__wrapper">)\s*(https://[^\s<]+)\s*</div>', embed, body)
    body = re.sub(r'<!--\s*/?wp:[\s\S]*?-->\n?', '', body)
    body = re.sub(r'<img\b(?![^>]*\sloading=)', '<img loading="lazy" decoding="async"', body)
    return neutral_classes(body).strip()


def feed_body(it):
    """The body for news readers: charts as tables of their numbers."""
    from features import visuals
    return visuals.for_feed(render_body(it.get('body')))


def theme_cards(body):
    """The editor's buttons (button and header cards) in the template's own button classes."""
    if 'cms-button__link' not in body and 'cms-header__button' not in body:
        return body
    cls = _btn('primary')
    return re.sub(r'class="(cms-button__link|cms-header__button)"', lambda m: f'class="{m.group(1)} {cls}"', body)


def plain(text):
    t = re.sub(r'<(script|style)[^>]*>.*?</\1>', ' ', str(text or ''), flags=re.S | re.I)
    t = re.sub(r'<[^>]+>', ' ', t)
    return re.sub(r'\s+', ' ', htmllib.unescape(t)).strip()


def words(text):
    return len(plain(text).split())


def reading_minutes(it):
    if it.get('page') and it.get('minutes'):
        return it['minutes']                # as its page says, until its text changes here
    return max(1, math.ceil(words(it.get('body', '')) / 225))


def clip(text, n):
    t = plain(text)
    if len(t) <= n:
        return t
    return t[:n].rsplit(' ', 1)[0].rstrip(',.;:') + '…'


def slugify(text, n=120):
    return re.sub(r'[^a-z0-9]+', '-', str(text).lower()).strip('-')[:n].strip('-')


# ================================================================ image sizes (for width and height, so nothing jumps)

def image_size(url):
    if not url or not url.startswith('/') or url.startswith('//'):
        return None
    p = (ctx.SITE / urllib.parse.unquote(url.split('?')[0]).lstrip('/'))
    try:
        p = p.resolve()
        if ctx.SITE.resolve() not in p.parents or not p.is_file():
            return None
        with open(p, 'rb') as f:
            head = f.read(64 * 1024)
    except OSError:
        return None
    try:
        if head[:8] == b'\x89PNG\r\n\x1a\n':
            return struct.unpack('>II', head[16:24])
        if head[:6] in (b'GIF87a', b'GIF89a'):
            return struct.unpack('<HH', head[6:10])
        if head[:4] == b'RIFF' and head[8:12] == b'WEBP':
            kind = head[12:16]
            if kind == b'VP8 ':
                w, hh = struct.unpack('<HH', head[26:30])
                return w & 0x3fff, hh & 0x3fff
            if kind == b'VP8L':
                b = head[21:25]
                return 1 + (((b[1] & 0x3F) << 8) | b[0]), 1 + (((b[3] & 0xF) << 10) | (b[2] << 2) | ((b[1] & 0xC0) >> 6))
            if kind == b'VP8X':
                return 1 + int.from_bytes(head[24:27], 'little'), 1 + int.from_bytes(head[27:30], 'little')
        if head[:2] == b'\xff\xd8':
            i = 2
            while i < len(head) - 9:
                if head[i] != 0xFF:
                    i += 1
                    continue
                marker = head[i + 1]
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    hh, w = struct.unpack('>HH', head[i + 5:i + 9])
                    return w, hh
                i += 2 + struct.unpack('>H', head[i + 2:i + 4])[0]
    except (struct.error, IndexError):
        return None
    return None


def size_attrs(url):
    s = image_size(url)
    return f' width="{s[0]}" height="{s[1]}"' if s else ''


def fill_image_sizes(body):
    def fix(m):
        tag = m.group(0)
        if ' width=' in tag:
            return tag
        src = re.search(r'\ssrc="([^"]+)"', tag)
        return tag[:-1] + size_attrs(htmllib.unescape(src.group(1))) + '>' if src else tag
    return re.sub(r'<img\b[^>]*>', fix, body)


# ================================================================ the page frame

def shell_page():
    s = settings()
    p = ctx.SITE / s['shellPage']
    if not p.is_file():
        p = ctx.SITE / 'index.html'
    if not p.is_file():
        pages = ctx.pages()
        p = pages[0] if pages else None
    return p


def shell():
    """(html_attrs, head, body_attrs, before, main_id, after) from the frame page."""
    p = shell_page()
    if not p:
        return ' lang="en"', '<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">', '', '', 'main', ''
    text = tp.rooted(ctx.read(p), ctx.rel_of(p))       # a theme's relative links are from its own page, not from ours
    html_attrs = (re.search(r'<html\b([^>]*)>', text, re.I) or [None, ' lang="en"'])[1]
    head = (re.search(r'<head\b[^>]*>(.*?)</head>', text, re.S | re.I) or [None, ''])[1]
    drops = [r'<title\b[^>]*>.*?</title>', r'<script\b[^>]*application/ld\+json[^>]*>.*?</script>',
             r'<meta\b[^>]*(?:name|property)=["\'](?:description|robots|keywords|og:[^"\']*|twitter:[^"\']*|article:[^"\']*)["\'][^>]*>',
             r'<link\b[^>]*rel=["\'](?:canonical|alternate|prev|next)["\'][^>]*>',
             r'<link\b[^>]*rel=["\']preload["\'][^>]*as=["\']image["\'][^>]*>', r'<link\b[^>]*as=["\']image["\'][^>]*rel=["\']preload["\'][^>]*>',
             r'<meta\b[^>]*data-cms-env[^>]*>']
    for d in drops:
        head = re.sub(d, '', head, flags=re.S | re.I)
    head = re.sub(r'\n\s*\n+', '\n', head).strip()
    bm = re.search(r'<body\b([^>]*)>(.*)</body>', text, re.S | re.I)
    body_attrs, body = (bm.group(1), bm.group(2)) if bm else ('', '')
    mm = re.search(r'<main\b([^>]*)>', body, re.I)
    home = ctx.page_url(ctx.rel_of(p))
    if mm and '</main>' in body[mm.end():]:
        end = body.rindex('</main>')
        mid = re.search(r'\bid=["\']([^"\']+)["\']', mm.group(1))
        mid = mid.group(1) if mid else 'main'
        before, after = body[:mm.start()], body[end + len('</main>'):]
        return html_attrs, head, body_attrs, *frame_links(before, after, mid, home)
    # no <main>: keep the shared parts and scripts, around the content
    parts = sorted(ctx.find_parts(body).values())
    first_other = None
    for m in re.finditer(r'<([a-zA-Z][\w-]*)\b', body):
        if any(s <= m.start() < e for s, e in parts) or m.group(1).lower() in ('script', 'svg', 'link', 'style', 'noscript'):
            continue
        first_other = m.start()
        break
    before = ''.join(body[s:e] + '\n' for s, e in parts if first_other is None or s < first_other)
    after = ''.join(body[s:e] + '\n' for s, e in parts if first_other is not None and s >= first_other)
    after += ''.join(re.findall(r'<script\b[^>]*>.*?</script>', body, re.S | re.I))
    return html_attrs, head, body_attrs, *frame_links(before, after, 'main', home)


def frame_links(before, after, main_id, home):
    """A frame link to a section of the frame page ("#catalogue") that is not in the frame itself points at that
    section on the frame page ("/#catalogue"); a theme router's in-page hooks (data-route, data-anchor) come off it,
    so the click leaves the blog page and the theme routes there."""
    ids = set(re.findall(r'\bid=["\']([^"\']+)["\']', before + after)) | {main_id}

    def fix(m):
        tag = m.group(0)
        h = re.search(r'\bhref=(["\'])#([^"\']+)\1', tag)
        if not h or h.group(2) in ids:
            return tag
        tag = tag.replace(h.group(0), f'href="{home}#{h.group(2)}"', 1)
        return re.sub(r'\s+data-(?:route|anchor)=(["\'])[^"\']*\1', '', tag)
    link = re.compile(r'<a\b[^>]*>', re.I)
    return link.sub(fix, before), main_id, link.sub(fix, after)


def esc(s):
    return htmllib.escape(str(s or ''), quote=True)


def live():
    return ctx.settings().get('liveUrl', '')


def absu(path):
    return live() + path if path.startswith('/') else path


def jsonld(data):
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False).replace('</', '<\\/') + '</script>'


def page(sh, *, title, description, path, content, og_image='', og_type='website', noindex=False, extra_head='', ld=(),
         main_class='', st=None):
    html_attrs, head, body_attrs, before, main_id, after = sh
    st = st or settings()
    site = ctx.settings().get('siteName', '')
    canon = absu(path)
    full_title = title if (not site or site.lower() in title.lower()) else f'{title} | {site}'
    meta = [f'<title>{esc(full_title)}</title>']
    if description:
        meta.append(f'<meta name="description" content="{esc(description)}">')
    if noindex:
        meta.append('<meta name="robots" content="noindex, follow">')
    meta.append(f'<link rel="canonical" href="{esc(canon)}">')
    meta += [f'<meta property="og:type" content="{og_type}">', f'<meta property="og:title" content="{esc(title)}">',
             f'<meta property="og:url" content="{esc(canon)}">']
    if site:
        meta.append(f'<meta property="og:site_name" content="{esc(site)}">')
    if description:
        meta.append(f'<meta property="og:description" content="{esc(description)}">')
    if og_image:
        meta += [f'<meta property="og:image" content="{esc(absu(og_image))}">', '<meta name="twitter:card" content="summary_large_image">']
    else:
        meta.append('<meta name="twitter:card" content="summary">')
    base = st['bases']['posts']
    if any(i['status'] == 'published' for i in items('posts')):
        meta.append(f'<link rel="alternate" type="application/rss+xml" title="{esc(st["titles"]["posts"])}" href="/{base}/feed.xml">')
        meta.append(f'<link rel="alternate" type="application/feed+json" title="{esc(st["titles"]["posts"])}" href="/{base}/feed.json">')
    meta += [jsonld(x) for x in ld if x]
    out = (f'<!doctype html>\n<html{html_attrs}>\n<head>\n{head}\n' + '\n'.join(meta) + extra_head +
           f'\n</head>\n<body{body_attrs}>\n{before}<main id="{esc(main_id)}" class="blog {main_class}" tabindex="-1">\n{content}\n</main>\n{after}\n</body>\n</html>\n')
    # the template's look wins: the theme bridge and our styles go before the template's own stylesheets
    return tk.add_styles(out, _kit(), f'<style id="blog-css">{css(st)}</style>')


def _kit():
    """The template's own buttons, fields, headings and colours (features/_themekit.py)."""
    return tk.get(ctx)


def _btn(kind='primary', size=''):
    return tk.btn(_kit(), kind, size)


def _heading(level):
    c = tk.heading(_kit(), level)
    return f' {c}' if c else ''


def search_form(action, label, placeholder, extra_input=''):
    """The search box, in the template's own field and button."""
    k = _kit()
    inp = tk.field_input(k, 'input')
    return (f'<form class="{tk.join("blg-search", tk.form_wrap(k))}" role="search" action="{action}">'
            f'<div class="{tk.join("blg-field", tk.field_wrap(k))}"><label class="blg-sr" for="blg-q">{label}</label>'
            f'<input id="blg-q"{f" class={chr(34)}{inp}{chr(34)}" if inp else ""} name="q" type="search" placeholder="{placeholder}"{extra_input}></div>'
            f'<button type="submit" class="{tk.join("blg-btn", tk.btn(k, "primary"))}">Search</button></form>')


def css(st):
    accent = st.get('accent') or ''
    accent = accent if re.fullmatch(r'#[0-9a-fA-F]{3,8}', accent) else 'var(--cms-accent, var(--brand, #445dad))'
    ratio = st.get('imageRatio') if st.get('imageRatio') in RATIOS else '16/9'
    return (CSS + cp.CSS).replace('__ACCENT__', accent).replace('__RATIO__', ratio.replace('/', ' / '))


CSS = re.sub(r'\s*\n\s*', '', """
.blog{--blg-accent:__ACCENT__;--blg-text:var(--text-strong,var(--cms-text,#1d2229));--blg-body:var(--cms-text,#31363d);--blg-muted:var(--cms-muted,#5a5e65);
--blg-border:var(--cms-border,#dde0e4);--blg-surface:var(--surface,var(--cms-bg,#fff));--blg-tint:var(--tint,color-mix(in srgb,var(--blg-accent) 7%,var(--blg-surface)));
--blg-radius:var(--card-radius,var(--cms-card-radius,10px));--blg-serif:var(--cms-heading-font,var(--font-serif,inherit));--blg-wrap:min(var(--container,1200px),100%);--blg-gut:var(--gutter,clamp(16px,4vw,40px));
display:block;color:var(--blg-body);padding:clamp(28px,5vw,56px) 0 clamp(48px,7vw,96px)}
.blog *{box-sizing:border-box}
.blg-wrap{width:var(--blg-wrap);margin:0 auto;padding:0 var(--blg-gut)}
.blg-narrow{max-width:760px}
.blg-head{margin-bottom:clamp(24px,4vw,40px)}
.blg-crumbs{font-size:.875rem;color:var(--blg-muted);margin:0 0 14px;display:flex;flex-wrap:wrap;gap:6px;list-style:none;padding:0}
.blg-crumbs li+li::before{content:"/";margin-right:6px;opacity:.6}
.blg-crumbs a{color:inherit;text-decoration:none}.blg-crumbs a:hover{color:var(--blg-accent);text-decoration:underline}
:where(.blg-title){font-family:var(--blg-serif);color:var(--blg-text);font-size:clamp(2rem,4.4vw,3.1rem);line-height:1.1;letter-spacing:-.01em;margin:0 0 12px;font-weight:500}
.blg-lede{font-size:clamp(1.02rem,1.6vw,1.2rem);color:var(--blg-muted);max-width:62ch;margin:0;line-height:1.55}
.blg-bar{display:flex;flex-wrap:wrap;gap:12px 24px;align-items:flex-start;justify-content:space-between;margin:22px 0 0}
.blg-chips{display:flex;flex-wrap:wrap;gap:8px;flex:1 1 420px;min-width:0}
.blg-chip{display:inline-flex;align-items:center;height:32px;padding:0 13px;border-radius:99px;border:1px solid var(--blg-border);color:var(--blg-body);text-decoration:none;font-size:.875rem;background:var(--blg-surface)}
.blg-chip:hover{border-color:var(--blg-accent);color:var(--blg-accent)}.blg-chip[aria-current]{background:var(--blg-accent);border-color:var(--blg-accent);color:var(--cms-on-accent,#fff)}
.blg-search{display:flex;gap:8px;flex:0 1 380px;min-width:0;margin:0;align-items:stretch}.blg-search .blg-field{flex:1;min-width:0;margin:0}
.blg-search input{width:100%;min-width:min(200px,100%)}:where(.blg-search input.cms-input){min-height:0;height:100%;padding:.45em .8em}
.blg-btn{cursor:pointer;white-space:nowrap}:where(.blg-btn){text-decoration:none}
.blg-list{display:grid;gap:clamp(18px,2.4vw,28px);list-style:none;margin:0;padding:0}
.blg-list--grid3{grid-template-columns:repeat(auto-fill,minmax(min(300px,100%),1fr))}
.blg-list--grid2{grid-template-columns:repeat(auto-fill,minmax(min(420px,100%),1fr))}
.blg-list--overlay{grid-template-columns:repeat(auto-fill,minmax(min(320px,100%),1fr))}
.blg-list--magazine{grid-template-columns:repeat(auto-fill,minmax(min(300px,100%),1fr))}
.blg-list--magazine>li:first-child{grid-column:1/-1}
.blg-card{position:relative;display:flex;flex-direction:column;height:100%;background:var(--blg-surface);border-radius:var(--blg-radius);overflow:hidden}
.blg-cards--bordered .blg-card{border:1px solid var(--blg-border)}
.blg-cards--shadow .blg-card{box-shadow:var(--shadow-card,0 1px 2px rgb(16 24 40/.05),0 6px 20px rgb(16 24 40/.07))}
.blg-cards--flat .blg-card{background:transparent;border-radius:0}
.blg-card__img{display:block;aspect-ratio:__RATIO__;background:var(--blg-tint);overflow:hidden}
.blg-cards--flat .blg-card__img{border-radius:var(--blg-radius)}
.blg-card__img img{width:100%;height:100%;object-fit:cover;display:block;transition:transform .4s ease}
.blg-card:hover .blg-card__img img{transform:scale(1.03)}
.blg-card__body{display:flex;flex-direction:column;gap:8px;padding:18px 20px 20px;flex:1}
.blg-cards--flat .blg-card__body{padding:14px 0 0}
.blg-kicker{font-size:.75rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--blg-accent);text-decoration:none}
.blg-card__title{font-family:var(--blg-serif);font-size:1.3rem;line-height:1.25;margin:0;color:var(--blg-text);font-weight:500}
.blg-card__title a{color:inherit;text-decoration:none}.blg-card__title a::after{content:"";position:absolute;inset:0}
.blg-card__title a:hover{color:var(--blg-accent)}.blg-card:focus-within{outline:2px solid var(--blg-accent);outline-offset:2px}
.blg-card__ex{margin:0;color:var(--blg-muted);line-height:1.55;font-size:.95rem}
.blg-meta{display:flex;flex-wrap:wrap;gap:4px 12px;align-items:center;color:var(--blg-muted);font-size:.85rem;margin-top:auto}
.blg-meta{column-gap:0;margin-left:-18px;clip-path:inset(-4px 0 -4px 18px)}.blg-meta>*{white-space:nowrap}
.blg-meta>*::before{content:"·";display:inline-block;width:18px;text-align:center;opacity:.7}
.blg-card__img--none{position:relative;display:flex;align-items:flex-end;justify-content:space-between;padding:16px 18px;text-decoration:none;
background:radial-gradient(120% 90% at 100% 0%,color-mix(in srgb,var(--blg-accent) 30%,transparent),transparent 60%),linear-gradient(135deg,color-mix(in srgb,var(--blg-accent) 10%,var(--blg-surface)),color-mix(in srgb,var(--blg-accent) 22%,var(--blg-surface)))}
.blg-card__mark{position:absolute;right:18px;top:6px;font:700 clamp(64px,9vw,108px)/1 var(--font-serif,Georgia,serif);color:color-mix(in srgb,var(--blg-accent) 35%,transparent)}
.blg-card__label{position:relative;font-size:.75rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--blg-accent);background:var(--blg-surface);padding:4px 10px;border-radius:99px}
.blg-meta a{color:inherit;position:relative;z-index:1}
.blg-list--magazine>li:first-child .blg-card{display:grid;grid-template-columns:1.3fr 1fr;align-items:center}
.blg-list--magazine>li:first-child .blg-card__img{height:100%;aspect-ratio:auto;min-height:300px}
.blg-list--magazine>li:first-child .blg-card__title{font-size:clamp(1.6rem,3vw,2.2rem)}
.blg-list--magazine>li:first-child .blg-card__body{padding:clamp(20px,3vw,40px)}
.blg-list--list{gap:0}.blg-list--list>li{border-bottom:1px solid var(--blg-border)}
.blg-list--list .blg-card{display:grid;grid-template-columns:minmax(0,280px) 1fr;gap:clamp(16px,3vw,32px);background:transparent;border:0;box-shadow:none;border-radius:0;padding:24px 0}
.blg-list--list .blg-card__img{border-radius:var(--blg-radius)}.blg-list--list .blg-card__body{padding:0}
.blg-list--minimal{gap:0}.blg-list--minimal>li{border-bottom:1px solid var(--blg-border)}
.blg-list--minimal .blg-card{background:transparent;border:0;box-shadow:none;border-radius:0;padding:20px 0;display:grid;grid-template-columns:150px 1fr;gap:20px}
.blg-list--minimal .blg-card__img{display:none}.blg-list--minimal .blg-card__body{padding:0;display:contents}
.blg-list--minimal .blg-meta{grid-column:1;grid-row:1 / span 3;margin:0;align-self:start;flex-direction:column;align-items:flex-start;gap:2px}
.blg-list--minimal .blg-meta>*::before{display:none}.blg-list--minimal .blg-meta{margin-left:0;clip-path:none;column-gap:12px}
.blg-list--minimal .blg-kicker,.blg-list--minimal .blg-card__title,.blg-list--minimal .blg-card__ex{grid-column:2}
.blg-list--overlay .blg-card{min-height:340px;justify-content:flex-end;color:#fff;background:#1d2229}
.blg-list--overlay .blg-card__img{position:absolute;inset:0;aspect-ratio:auto;height:100%}
.blg-list--overlay .blg-card__label,.blg-list--list .blg-card__label{display:none}.blg-list--list .blg-card__mark{font-size:56px;top:4px;right:12px}
.blg-list--overlay .blg-card__img::after{content:"";position:absolute;inset:0;background:linear-gradient(180deg,rgb(0 0 0/0) 25%,rgb(0 0 0/.78))}
.blg-list--overlay .blg-card__body{position:relative;flex:0;padding:22px}
.blg-list--overlay .blg-card__title,.blg-list--overlay .blg-card__ex,.blg-list--overlay .blg-meta,.blg-list--overlay .blg-kicker{color:#fff}
.blg-list--overlay .blg-card__ex{opacity:.88}
.blg-pages{display:flex;gap:8px;justify-content:center;align-items:center;margin-top:40px;flex-wrap:wrap}
.blg-pages .blg-num{min-width:38px;height:38px;display:inline-grid;place-items:center;padding:0 12px;text-decoration:none}
:where(.blg-pages .blg-num){border-radius:min(var(--cms-radius,8px),999px);border:1px solid var(--blg-border);color:inherit}
:where(.blg-pages .blg-num[aria-current]){background:var(--blg-accent);color:var(--cms-on-accent,#fff);border-color:var(--blg-accent)}
.blg-empty{padding:48px 0;color:var(--blg-muted)}
.blg-post__head{margin-bottom:28px}
.blg-post__meta{display:flex;flex-wrap:wrap;align-items:center;gap:12px;color:var(--blg-muted);font-size:.92rem;margin-top:18px}
.blg-byline{display:flex;align-items:center;gap:10px;color:var(--blg-text);text-decoration:none;font-weight:600}
.blg-av{width:40px;height:40px;border-radius:50%;object-fit:cover;background:var(--blg-tint);display:inline-grid;place-items:center;font-weight:700;color:var(--blg-accent);flex:none}
.blg-cover{margin:0 0 clamp(24px,4vw,40px);border-radius:var(--blg-radius);overflow:hidden;aspect-ratio:__RATIO__;background:var(--blg-tint)}
.blg-cover img{width:100%;height:100%;object-fit:cover;display:block}
.blg-layout{display:block}
.blg-prose{font-size:1.075rem;line-height:1.65;color:var(--blg-body);overflow-wrap:break-word}
.blg-prose>*{margin:0 0 .85em}.blg-prose>*:last-child{margin-bottom:0}
.blg-prose>*+:is(h2,h3,h4){margin-top:1.4em}.blg-prose>:is(h2,h3,h4){margin-bottom:.45em}
.blg-prose h2,.blg-prose h3,.blg-prose h4{scroll-margin-top:calc(var(--header-h,64px) + 16px)}
:where(.blg-prose h2,.blg-prose h3,.blg-prose h4){font-family:var(--blg-serif);color:var(--blg-text);line-height:1.25;margin:1.4em 0 .45em;font-weight:500}
:where(.blg-prose h2){font-size:1.75rem}:where(.blg-prose h3){font-size:1.35rem}:where(.blg-prose h4){font-size:1.12rem}
:where(.blg-prose a){color:var(--blg-accent);text-underline-offset:3px}
.blg-prose img,.blg-prose video,.blg-prose iframe{max-width:100%;height:auto;border-radius:8px}
.blg-prose figure{margin:1.4em 0}.blg-prose figcaption{font-size:.875rem;color:var(--blg-muted);margin-top:8px;text-align:center}
.blg-prose figure.embed iframe,.blg-prose iframe{width:100%;aspect-ratio:16/9;border:0;height:auto}
.blg-prose blockquote{border-left:3px solid var(--blg-accent);margin-left:0;padding:.2em 0 .2em 1.2em;font-family:var(--blg-serif);font-size:1.2rem;color:var(--blg-text)}
.blg-prose pre{background:#151b26;color:#e6edf3;padding:16px 18px;border-radius:10px;overflow:auto;font-size:.9rem;line-height:1.6}
.blg-prose code{font-family:var(--font-mono,ui-monospace,monospace);font-size:.9em;background:var(--blg-tint);padding:.1em .35em;border-radius:4px}
.blg-prose pre code{background:none;padding:0;color:inherit}
.blg-prose table{width:100%;border-collapse:collapse;font-size:.95rem;display:block;overflow-x:auto}
.blg-prose th,.blg-prose td{border:1px solid var(--blg-border);padding:9px 12px;text-align:left;vertical-align:top}.blg-prose th{background:var(--blg-tint)}
.blg-prose ul,.blg-prose ol{padding-left:1.3em}.blg-prose li+li{margin-top:.25em}
.blg-prose hr{border:0;border-top:1px solid var(--blg-border);margin:2.4em 0}
.blg-prose .callout,.blg-prose aside{background:var(--blg-tint);border-left:3px solid var(--blg-accent);border-radius:8px;padding:14px 18px}
/* The editor's cards (admin/blog/convert.js writes them): tinted with the blog's accent, sized by the template's type */
.blog{overflow-x:clip}
.blg-prose .cms-card{margin:1.8em 0}
.blg-prose .cms-card--wide{margin-inline:calc(-1 * min(120px, max(0px, (100vw - 100%) / 2 - var(--blg-gut))))}
.blg-prose .cms-card--full{margin-inline:calc(-1 * max(0px, (100vw - 100%) / 2))}
.blg-prose .cms-card--full img,.blg-prose .cms-card--full video{border-radius:0;width:100%}
.blg-prose .cms-image img{display:block;margin:0 auto}
.blg-prose .cms-gallery__rows{display:flex;flex-direction:column;gap:10px}
.blg-prose .cms-gallery__row{display:flex;gap:10px}
.blg-prose .cms-gallery__image{min-width:0}
.blg-prose .cms-gallery__image img{display:block;width:100%;height:100%;object-fit:cover;margin:0;border-radius:6px}
.blg-prose .cms-embed iframe{display:block;width:100%;aspect-ratio:16/9;height:auto;border:0}
.blg-prose .cms-embed iframe[src*="spotify.com"]{aspect-ratio:auto;height:352px}.blg-prose .cms-embed iframe[height="152"]{height:152px}
.blg-prose .cms-embed iframe[src*="twitter.com"]{aspect-ratio:auto;height:600px;max-width:550px;margin:0 auto}
.blg-prose .cms-embed iframe[src*="codepen.io"]{aspect-ratio:auto;height:400px}
.blg-prose .cms-video video{display:block;width:100%;height:auto}
.blg-prose .cms-audio audio{display:block;width:100%}
.blg-prose .cms-bookmark__link{display:flex;min-height:148px;border:1px solid var(--blg-border);border-radius:var(--blg-radius);overflow:hidden;color:inherit;text-decoration:none;background:var(--blg-surface)}
.blg-prose .cms-bookmark__link:hover{border-color:color-mix(in srgb,var(--blg-accent) 45%,var(--blg-border))}
.blg-prose .cms-bookmark__content{flex:1;min-width:0;padding:18px 20px;display:flex;flex-direction:column;gap:6px}
.blg-prose .cms-bookmark__title{font-weight:600;color:var(--blg-text);line-height:1.35}
.blg-prose .cms-bookmark__desc{font-size:.9rem;color:var(--blg-muted);line-height:1.5;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.blg-prose .cms-bookmark__meta{display:flex;align-items:center;gap:8px;margin-top:auto;font-size:.82rem;color:var(--blg-body);min-width:0}
.blg-prose .cms-bookmark__meta>span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.blg-prose .cms-bookmark__author::before{content:"•";margin-right:8px;color:var(--blg-muted)}
.blg-prose .cms-bookmark__icon{width:18px;height:18px;border-radius:3px;margin:0;flex:none}
.blg-prose .cms-bookmark__thumb{flex:0 0 33%;max-width:240px;position:relative}
.blg-prose .cms-bookmark__thumb img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;border-radius:0;margin:0}
.blg-prose .cms-file__link{display:flex;align-items:center;gap:16px;padding:14px 18px;border:1px solid var(--blg-border);border-radius:var(--blg-radius);color:inherit;text-decoration:none;background:var(--blg-surface)}
.blg-prose .cms-file__link:hover{border-color:color-mix(in srgb,var(--blg-accent) 45%,var(--blg-border))}
.blg-prose .cms-file__text{flex:1;min-width:0;display:flex;flex-direction:column;gap:2px}
.blg-prose .cms-file__title{font-weight:600;color:var(--blg-text)}
.blg-prose .cms-file__caption{color:var(--blg-muted);font-size:.92rem}
.blg-prose .cms-file__meta{font-size:.82rem;color:var(--blg-muted);overflow-wrap:anywhere}
.blg-prose .cms-file__icon{flex:none;width:40px;height:40px;border-radius:50%;background:var(--blg-tint);display:grid;place-items:center;color:var(--blg-accent)}
.blg-prose .cms-file__icon::before{content:"\\2193";font-weight:700}
.blg-prose .cms-callout{display:flex;gap:12px;align-items:flex-start;padding:16px 20px;border-radius:var(--blg-radius);background:color-mix(in srgb,var(--cms-callout,var(--blg-accent)) 9%,var(--blg-surface));border:1px solid color-mix(in srgb,var(--cms-callout,var(--blg-accent)) 20%,transparent)}
.blg-prose .cms-callout__emoji{flex:none;font-size:1.2em;line-height:1.5}
.blg-prose .cms-callout__text{flex:1;min-width:0}
.blg-prose .cms-callout--grey{--cms-callout:var(--blg-muted)}.blg-prose .cms-callout--white{--cms-callout:var(--blg-border);background:var(--blg-surface)}
.blg-prose .cms-callout--blue{--cms-callout:#3b82f6}.blg-prose .cms-callout--green{--cms-callout:#22a55b}.blg-prose .cms-callout--yellow{--cms-callout:#e0a800}
.blg-prose .cms-callout--red{--cms-callout:#e0473e}.blg-prose .cms-callout--pink{--cms-callout:#e0518f}.blg-prose .cms-callout--purple{--cms-callout:#8b5cf6}
.blg-prose .cms-callout--accent{--cms-callout:var(--blg-accent)}
.blg-prose .cms-toggle{border:1px solid var(--blg-border);border-radius:var(--blg-radius);padding:0 18px}
.blg-prose .cms-toggle__heading{cursor:pointer;font-weight:600;color:var(--blg-text);padding:14px 0;list-style-position:outside}
.blg-prose .cms-toggle__content{padding:0 0 14px}.blg-prose .cms-toggle__content>*{margin:0 0 .8em}.blg-prose .cms-toggle__content>*:last-child{margin-bottom:0}
.blg-prose .cms-button--center{text-align:center}
.blg-prose .cms-button__link{text-decoration:none}
.blg-prose .cms-header{padding:clamp(28px,6vw,64px) clamp(20px,5vw,56px);border-radius:var(--blg-radius);background-color:var(--blg-tint);color:var(--blg-text);display:grid;gap:24px;align-items:center}
.blg-prose .cms-header--center{text-align:center}
.blg-prose .cms-header--image{background-size:cover;background-position:center}
.blg-prose .cms-header__title{margin:0 0 .3em;color:inherit}.blg-prose .cms-header__subtitle{margin:0 0 1em;opacity:.85}
.blg-prose .cms-header__button{text-decoration:none;display:inline-block}
.blg-prose .cms-header__image img{display:block;width:100%;margin:0}
@media (min-width:700px){.blg-prose .cms-header--split{grid-template-columns:1fr 1fr}}
.blg-prose .cms-quote-alt{border:0;padding:0 1em;text-align:center;font-size:1.45rem;line-height:1.45}
.blg-prose .cms-markdown>*,.blg-prose .cms-html>*{margin:0 0 1.15em}.blg-prose .cms-markdown>*:last-child,.blg-prose .cms-html>*:last-child{margin-bottom:0}
@media (max-width:600px){.blg-prose .cms-bookmark__thumb{display:none}.blg-prose .cms-gallery__row{gap:6px}.blg-prose .cms-gallery__rows{gap:6px}}

.blg-toc{font-size:.92rem;border:1px solid var(--blg-border);border-radius:var(--blg-radius);padding:16px 18px;margin:0 0 28px;background:var(--blg-surface)}
.blg-toc p{font-weight:700;margin:0 0 8px;color:var(--blg-text)}.blg-toc ol{margin:0;padding-left:1.1em;display:grid;gap:6px}
.blg-toc a{color:var(--blg-body);text-decoration:none}.blg-toc a:hover{color:var(--blg-accent)}.blg-toc .l3{margin-left:12px;list-style:circle}
.blg-tags{display:flex;flex-wrap:wrap;gap:8px;margin:32px 0 0}
.blg-share{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:28px 0 0;color:var(--blg-muted);font-size:.9rem}
.blg-author{display:flex;gap:16px;align-items:flex-start;border-top:1px solid var(--blg-border);margin-top:40px;padding-top:28px}
.blg-author .blg-av{width:64px;height:64px;font-size:1.3rem}.blg-author h2{font-size:1.1rem;margin:0 0 4px;color:var(--blg-text)}
.blg-author p{margin:0;color:var(--blg-muted);line-height:1.55}
.blg-nav{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-top:40px}
.blg-nav a{display:block;border:1px solid var(--blg-border);border-radius:var(--blg-radius);padding:14px 16px;text-decoration:none;color:var(--blg-text)}
.blg-nav a:hover{border-color:var(--blg-accent)}.blg-nav small{display:block;color:var(--blg-muted);margin-bottom:4px}.blg-nav .next{text-align:right;grid-column:2}
.blg-related{margin-top:clamp(40px,6vw,72px)}:where(.blg-related h2,.blg-section-title){font-family:var(--blg-serif);font-size:1.6rem;color:var(--blg-text);margin:0 0 20px;font-weight:500}
.post--classic .blg-post,.post--minimal .blg-post{max-width:760px;margin:0 auto}
.post--classic .blg-post__head,.post--minimal .blg-post__head{text-align:left}
.post--minimal .blg-cover{display:none}.post--minimal .blg-title{font-size:clamp(1.8rem,3.6vw,2.5rem)}
.post--sidebar .blg-layout{display:grid;grid-template-columns:240px minmax(0,1fr);gap:clamp(24px,4vw,56px);align-items:start}
.post--sidebar .blg-toc{position:sticky;top:calc(var(--header-h,64px) + 20px);margin:0;max-height:calc(100vh - 120px);overflow:auto}
.post--sidebar .blg-post__body{max-width:760px}
.post--hero .blg-hero{position:relative;min-height:clamp(360px,56vh,560px);display:flex;align-items:flex-end;color:#fff;margin:calc(-1*clamp(28px,5vw,56px)) 0 clamp(28px,5vw,48px);background:#1d2229}
.post--hero .blg-hero img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.post--hero .blg-hero::after{content:"";position:absolute;inset:0;background:linear-gradient(180deg,rgb(0 0 0/.1),rgb(0 0 0/.72))}
.post--hero .blg-hero .blg-wrap{position:relative;z-index:1;padding-bottom:clamp(28px,5vw,56px);max-width:900px}
.post--hero .blg-hero .blg-title,.post--hero .blg-hero .blg-post__meta,.post--hero .blg-hero .blg-byline,.post--hero .blg-hero .blg-crumbs,.post--hero .blg-hero .blg-kicker{color:#fff}
.post--hero .blg-post{max-width:760px;margin:0 auto}
.blg-az{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 28px;position:sticky;top:var(--header-h,0px);background:var(--bg,#fff);padding:10px 0;z-index:2}
.blg-az a,.blg-az span{width:34px;height:34px;display:inline-grid;place-items:center;border-radius:7px;border:1px solid var(--blg-border);text-decoration:none;color:var(--blg-text);font-weight:600;font-size:.9rem}
.blg-az span{opacity:.35}
.blg-letter{scroll-margin-top:calc(var(--header-h,64px) + 70px);margin-bottom:36px}
.blg-letter h2{font-family:var(--blg-serif);font-size:2rem;color:var(--blg-accent);margin:0 0 12px;font-weight:500;border-bottom:1px solid var(--blg-border);padding-bottom:8px}
.blg-terms{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(min(320px,100%),1fr));gap:10px 28px}
.blg-terms a{font-weight:600;color:var(--blg-text);text-decoration:none}.blg-terms a:hover{color:var(--blg-accent)}
.blg-terms p{margin:2px 0 0;color:var(--blg-muted);font-size:.9rem;line-height:1.5}
.blg-def{font-size:1.2rem;line-height:1.6;border-left:3px solid var(--blg-accent);padding:4px 0 4px 18px;margin:0 0 32px;color:var(--blg-text)}
.blg-def>*{margin:0}.blg-def>*+*{margin-top:.5em}
.blg-res-cta{display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin:24px 0 32px}
.blg-draft{background:#fff4d6;color:#7a4b00;border:1px solid #f0d58a;border-radius:8px;padding:10px 14px;margin:0 0 24px;font-size:.9rem}
.blg-sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.blg-results{list-style:none;padding:0;margin:24px 0 0;display:grid;gap:18px}
.blg-results a{font-weight:600;font-size:1.15rem;color:var(--blg-text)}.blg-results p{margin:4px 0 0;color:var(--blg-muted)}
.blg-results small{color:var(--blg-accent);font-weight:700;text-transform:uppercase;letter-spacing:.05em;font-size:.72rem}
@media (max-width:820px){
.post--sidebar .blg-layout{grid-template-columns:1fr}.post--sidebar .blg-toc{position:static;max-height:none}
.blg-list--magazine>li:first-child .blg-card{grid-template-columns:1fr}.blg-list--magazine>li:first-child .blg-card__img{min-height:0;aspect-ratio:__RATIO__}
.blg-list--list .blg-card{grid-template-columns:120px 1fr}.blg-list--list .blg-card__ex{display:none}
.blg-list--minimal .blg-card{grid-template-columns:1fr;gap:6px}.blg-list--minimal .blg-meta{grid-row:auto;flex-direction:row;grid-column:1}
.blg-list--minimal .blg-kicker,.blg-list--minimal .blg-card__title,.blg-list--minimal .blg-card__ex{grid-column:1}
.blg-search{margin-left:0;width:100%}.blg-search input{flex:1}.blg-nav{grid-template-columns:1fr}.blg-nav .next{grid-column:1}}
""")


# ================================================================ rendering

def fmt_date(t):
    t = parse_time(t)
    return f'{t.day} {t.strftime("%b %Y")}' if t else ''


def cat_name(slug_):
    for c in categories():
        if c['slug'] == slug_:
            return c['name']
    return nice_name(slug_)


ACRONYMS = {'ux': 'UX', 'ui': 'UI', 'ai': 'AI', 'pm': 'PM', 'okr': 'OKR', 'okrs': 'OKRs', 'saas': 'SaaS', 'b2b': 'B2B', 'api': 'API', 'kpi': 'KPI'}


def nice_name(slug_, title_case=False):
    ws = str(slug_).replace('-', ' ').replace('_', ' ').split()
    out = []
    for i, w in enumerate(ws):
        if w.lower() in ACRONYMS:
            out.append(ACRONYMS[w.lower()])
        elif i == 0 or title_case:
            out.append(w[:1].upper() + w[1:])
        else:
            out.append(w)
    return ' '.join(out)


def author_of(slug_):
    for a in authors():
        if a['slug'] == slug_:
            return a
    return {'slug': slug_, 'name': nice_name(slug_, True), 'bio': '', 'avatar': '', 'title': ''}


def avatar(a, size=40):
    if a.get('avatar'):
        return f'<img class="blg-av" src="{esc(a["avatar"])}" alt="" width="{size}" height="{size}" loading="lazy" decoding="async">'
    initials = ''.join(w[0] for w in a.get('name', '?').split()[:2]).upper()
    return f'<span class="blg-av" aria-hidden="true">{esc(initials)}</span>'


def url_of(coll, it, st):
    if it.get('page'):
        return ctx.page_url(it['page'])
    return f'/{st["bases"][coll]}/{it["slug"]}/'


def sorted_live(coll):
    lst = [i for i in items(coll) if i['status'] == 'published' and i.get('slug')]
    if coll == 'glossary':
        return sorted(lst, key=lambda i: (i['title'].lower(), i['id']))
    # newest first; items published in the same second keep one order (created, then id), so a restart never
    # reorders lists, feeds and pages and makes them look changed
    return sorted(lst, key=lambda i: (i.get('publishAt') or i['createdAt'], i.get('createdAt') or '', i['id']), reverse=True)


def card(coll, it, st, eager=False):
    show = st['show']
    u = url_of(coll, it, st)
    img = ''
    if it.get('cover'):
        load = 'fetchpriority="high"' if eager else 'loading="lazy"'
        img = (f'<a class="blg-card__img" href="{esc(u)}" tabindex="-1" aria-hidden="true"><img src="{esc(it["cover"])}" alt=""'
               f'{size_attrs(it["cover"])} {load} decoding="async"></a>')
    elif coll != 'glossary':
        img = (f'<a class="blg-card__img blg-card__img--none" href="{esc(u)}" tabindex="-1" aria-hidden="true">'
               f'<span class="blg-card__mark">{esc((it["title"] or "·")[0].upper())}</span></a>')
    kicker = ''
    if coll == 'posts' and show['category'] and it['categories']:
        c = it['categories'][0]
        kicker = f'<a class="blg-kicker" href="/{st["bases"]["posts"]}/category/{esc(c)}/">{esc(cat_name(c))}</a>'
    if coll == 'resources':
        kicker = f'<span class="blg-kicker">{esc(RESOURCE_TYPES.get(it.get("type"), "Resource"))}</span>'
    ex = it.get('excerpt') or clip(it.get('definition') or it.get('body'), 180)
    meta = []
    if coll == 'posts':
        if show['author'] and it['authors']:
            meta.append(f'<span>{esc(author_of(it["authors"][0])["name"])}</span>')
        if show['date']:
            meta.append(f'<time datetime="{esc(it.get("publishAt"))}">{fmt_date(it.get("publishAt"))}</time>')
        if show['readingTime']:
            meta.append(f'<span>{reading_minutes(it)} min read</span>')
    return (f'<article class="blg-card">{img}<div class="blg-card__body">{kicker}<h2 class="blg-card__title"><a href="{esc(u)}">{esc(it["title"])}</a></h2>'
            + (f'<p class="blg-card__ex">{esc(ex)}</p>' if show['excerpt'] and ex else '')
            + (f'<div class="blg-meta">{"".join(meta)}</div>' if meta else '') + '</div></article>')


def card_list(coll, lst, st, layout=None, eager_first=True):
    layout = layout or st['listLayout']
    layout = layout if layout in LIST_LAYOUTS else 'grid3'
    style = st['cardStyle'] if st['cardStyle'] in CARD_STYLES else 'bordered'
    lis = ''.join(f'<li>{card(coll, it, st, eager=(eager_first and n == 0))}</li>' for n, it in enumerate(lst))
    return f'<ul class="blg-list blg-list--{layout} blg-cards--{style}" role="list">{lis}</ul>'


def crumbs(trail):
    """trail: [(name, path)], the last one is the page itself."""
    lis = ''.join(f'<li><a href="{esc(p)}">{esc(n)}</a></li>' if i < len(trail) - 1 else f'<li aria-current="page">{esc(n)}</li>'
                  for i, (n, p) in enumerate(trail))
    return f'<nav aria-label="Breadcrumb"><ol class="blg-crumbs">{lis}</ol></nav>'


def crumbs_ld(trail):
    return {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': i + 1, 'name': n, 'item': absu(p)} for i, (n, p) in enumerate(trail)]}


def pager(base_path, n, total):
    if total <= 1:
        return ''
    link = lambda i: base_path if i == 1 else f'{base_path}page/{i}/'
    out = []
    if n > 1:
        out.append(f'<a class="{_btn("secondary", "sm")}" href="{link(n - 1)}" rel="prev">← Newer</a>')
    for i in range(1, total + 1):
        if i == 1 or i == total or abs(i - n) <= 2:
            out.append(f'<span class="blg-num" aria-current="page">{i}</span>' if i == n else f'<a class="blg-num" href="{link(i)}">{i}</a>')
        elif abs(i - n) == 3:
            out.append('<span class="blg-num" aria-hidden="true">…</span>')
    if n < total:
        out.append(f'<a class="{_btn("secondary", "sm")}" href="{link(n + 1)}" rel="next">Older →</a>')
    return f'<nav class="blg-pages" aria-label="Pages">{"".join(out)}</nav>'


def list_pages(sh, coll, lst, st, base_path, title, intro, trail, bar=''):
    """Paginated list: {rel: html}."""
    per = max(1, min(60, int(st.get('perPage') or 12)))
    total = max(1, math.ceil(len(lst) / per))
    out = {}
    for n in range(1, total + 1):
        chunk = lst[(n - 1) * per:n * per]
        path = base_path if n == 1 else f'{base_path}page/{n}/'
        t = trail if n == 1 else trail[:-1] + [(trail[-1][0], base_path), (f'Page {n}', path)]
        body = (f'<div class="blg-wrap">{crumbs(t) if len(t) > 1 else ""}<header class="blg-head"><h1 class="blg-title{_heading("h1")}">{esc(title)}'
                f'{f" <span class=blg-sr>page {n}</span>" if n > 1 else ""}</h1>'
                + (f'<p class="blg-lede">{esc(intro)}</p>' if intro else '') + bar + '</header>'
                + (card_list(coll, chunk, st) if chunk else '<p class="blg-empty">Nothing here yet.</p>')
                + pager(base_path, n, total) + '</div>')
        ld = [crumbs_ld(t) if len(t) > 1 else None,
              {'@context': 'https://schema.org', '@type': 'CollectionPage', 'name': title, 'url': absu(path),
               'mainEntity': {'@type': 'ItemList', 'itemListElement': [
                   {'@type': 'ListItem', 'position': i + 1, 'url': absu(url_of(coll, it, st))} for i, it in enumerate(chunk)]}}]
        desc = intro or title
        out[path.lstrip('/') + 'index.html'] = page(sh, title=title if n == 1 else f'{title}, page {n}', description=desc, path=path,
                                                   content=body, ld=ld, main_class='blg-index', st=st,
                                                   extra_head=cp.head_links(path, n, total, base_path),
                                                   og_image=(chunk[0].get('cover') if chunk else ''))
    return out


def heading_ids(body):
    """Give h2 and h3 ids; returns (body, [(level, id, text)])."""
    used, toc = set(), []

    def fix(m):
        level, attrs, inner = m.group(1), m.group(2), m.group(3)
        if 'cms-header__title' in attrs:
            return m.group(0)
        text = plain(inner)
        idm = re.search(r'\sid="([^"]+)"', attrs)
        hid = idm.group(1) if idm else (slugify(text)[:60] or 'section')
        base, n = hid, 2
        while hid in used:
            hid, n = f'{base}-{n}', n + 1
        used.add(hid)
        if text:
            toc.append((int(level), hid, text))
        if idm:
            attrs = attrs.replace(idm.group(0), f' id="{hid}"')
        else:
            attrs += f' id="{hid}"'
        return f'<h{level}{attrs}>{inner}</h{level}>'
    body = re.sub(r'<h([23])((?:\s[^>]*)?)>(.*?)</h\1>', fix, body, flags=re.S)
    return body, toc


def toc_html(toc):
    if len(toc) < 3:
        return ''
    lis = ''.join(f'<li class="l{lvl}"><a href="#{esc(i)}">{esc(t)}</a></li>' for lvl, i, t in toc)
    return f'<nav class="blg-toc" aria-label="On this page"><p>On this page</p><ol>{lis}</ol></nav>'


def related_of(it, lst, n=3):
    by_id = {i['id']: i for i in lst}
    out = [by_id[r] for r in it.get('related') or [] if r in by_id and r != it['id']]
    if len(out) < n:
        cats, tags = set(it['categories']), set(it['tags'])
        scored = sorted((i for i in lst if i['id'] != it['id'] and i not in out),
                        key=lambda i: (-(2 * len(cats & set(i['categories'])) + len(tags & set(i['tags']))),
                                       -(parse_time(i.get('publishAt')) or now_utc()).timestamp(), i['id']))
        out += scored[:n - len(out)]
    return out[:n]


def post_ld(it, st, url, desc=''):
    """What search engines and assistants read about a post: BlogPosting, with its authors as people."""
    seo, site = it['seo'], ctx.settings().get('siteName', '')
    people = []
    for a in [author_of(x) for x in it['authors']]:
        same_as = [u for u in (a.get('links') or {}).values() if str(u).startswith('http')]
        people.append({'@type': 'Person', 'name': a['name'], 'url': absu(tp.author_url(a['slug'])), **({'jobTitle': a['title']} if a.get('title') else {}),
                       **({'sameAs': same_as} if same_as else {})})
    image = seo.get('ogImage') or it.get('cover')
    ld = {'@context': 'https://schema.org', '@type': 'BlogPosting', 'headline': it['title'][:110],
          'description': desc or seo.get('description') or it.get('excerpt') or clip(it.get('body'), 158),
          'datePublished': it.get('publishAt') or it['createdAt'], 'dateModified': it.get('updatedAt') or it.get('publishAt'),
          'mainEntityOfPage': url, 'url': url, 'wordCount': words(it.get('body')), 'author': people or None,
          'publisher': {'@type': 'Organization', 'name': site} if site else None,
          'articleSection': cat_name(it['categories'][0]) if it['categories'] else None,
          'keywords': ', '.join(it['tags']) or seo.get('keywords') or None, 'image': absu(image) if image else None}
    return {k: v for k, v in ld.items() if v}


def post_page(sh, it, st, lst, draft=False):
    show = st['show']
    b = st['bases']['posts']
    u = url_of('posts', it, st)
    layout = st['postLayout'] if st['postLayout'] in POST_LAYOUTS else 'classic'
    body, toc = heading_ids(fill_image_sizes(theme_cards(render_body(it.get('body') or ''))))
    trail = [('Home', '/'), (st['titles']['posts'], f'/{b}/')]
    if it['categories']:
        trail.append((cat_name(it['categories'][0]), f'/{b}/category/{it["categories"][0]}/'))
    trail.append((it['title'], u))
    auths = [author_of(a) for a in it['authors']]
    meta = []
    if show['author'] and auths:
        a = auths[0]
        names = ', '.join(esc(x['name']) for x in auths)
        meta.append(f'<a class="blg-byline" href="/{b}/author/{esc(a["slug"])}/">{avatar(a)}<span>{names}</span></a>')
    if show['date']:
        meta.append(f'<time datetime="{esc(it.get("publishAt"))}">{fmt_date(it.get("publishAt"))}</time>')
        upd = parse_time(it.get('updatedAt')) and parse_time(it.get('publishAt'))
        if upd and (parse_time(it['updatedAt']) - parse_time(it['publishAt'])).days >= 2:
            meta.append(f'<span>Updated {fmt_date(it["updatedAt"])}</span>')
    if show['readingTime']:
        meta.append(f'<span>{reading_minutes(it)} min read</span>')
    kicker = (f'<a class="blg-kicker" href="/{b}/category/{esc(it["categories"][0])}/">{esc(cat_name(it["categories"][0]))}</a>'
              if show['category'] and it['categories'] else '')
    head_inner = (f'{crumbs(trail)}{kicker}<h1 class="blg-title{_heading("h2")}">{esc(it["title"])}</h1>'
                  + (f'<p class="blg-lede">{esc(it["excerpt"])}</p>' if it.get('excerpt') and layout != 'hero' else '')
                  + f'<div class="blg-post__meta">{"".join(meta)}</div>')
    cover = it.get('cover')
    cover_img = (f'<img src="{esc(cover)}" alt="{esc(it.get("coverAlt"))}"{size_attrs(cover)} fetchpriority="high" decoding="async">'
                 if cover else '')
    toc_block = toc_html(toc) if show['toc'] else ''
    article = f'<div class="blg-prose{" cms-blocks" if has_blocks(it.get("body")) else ""}">' + body + '</div>'
    extras = ''
    if show['tags'] and it['tags']:
        extras += '<div class="blg-tags">' + ''.join(f'<a class="blg-chip" href="/{b}/tag/{slugify(t)}/" rel="tag">#{esc(t)}</a>' for t in it['tags']) + '</div>'
    if show['share']:
        q = urllib.parse.quote
        full = absu(u)
        extras += ('<div class="blg-share"><span>Share</span>'
                   f'<a class="blg-chip" href="https://www.linkedin.com/sharing/share-offsite/?url={q(full, safe="")}" rel="noopener" target="_blank">LinkedIn</a>'
                   f'<a class="blg-chip" href="https://x.com/intent/post?url={q(full, safe="")}&amp;text={q(it["title"], safe="")}" rel="noopener" target="_blank">X</a>'
                   f'<a class="blg-chip" href="https://www.facebook.com/sharer/sharer.php?u={q(full, safe="")}" rel="noopener" target="_blank">Facebook</a>'
                   f'<a class="blg-chip" href="mailto:?subject={q(it["title"], safe="")}&amp;body={q(full, safe="")}">Email</a></div>')
    if show['author'] and auths and auths[0].get('bio'):
        a = auths[0]
        extras += (f'<section class="blg-author" aria-label="About the author">{avatar(a, 64)}<div><h2><a href="/{b}/author/{esc(a["slug"])}/">{esc(a["name"])}</a></h2>'
                   + (f'<p>{esc(a.get("title"))}</p>' if a.get('title') else '') + f'<p>{esc(a["bio"])}</p></div></section>')
    if show['prevNext'] and not draft and it in lst:
        i = lst.index(it)
        newer = lst[i - 1] if i > 0 else None
        older = lst[i + 1] if i + 1 < len(lst) else None
        if newer or older:
            extras += '<nav class="blg-nav" aria-label="More posts">'
            if older:
                extras += f'<a class="prev" href="{esc(url_of("posts", older, st))}" rel="prev"><small>← Previous</small>{esc(older["title"])}</a>'
            if newer:
                extras += f'<a class="next" href="{esc(url_of("posts", newer, st))}" rel="next"><small>Next →</small>{esc(newer["title"])}</a>'
            extras += '</nav>'
    rel = related_of(it, lst) if show['related'] else []
    related = (f'<section class="blg-related" aria-labelledby="rel-h"><h2 class="blg-section-title{_heading("h2")}" id="rel-h">Keep reading</h2>'
               f'{card_list("posts", rel, st, layout="grid3", eager_first=False)}</section>') if rel else ''
    banner = '<p class="blg-draft">Preview: this is not published.</p>' if draft else ''
    if layout == 'hero' and cover:
        content = (f'<header class="blg-hero">{cover_img}<div class="blg-wrap">{head_inner}</div></header>'
                   f'<div class="blg-wrap">{banner}<article class="blg-post">{toc_block}{article}{extras}</article>{related}</div>')
    elif layout == 'sidebar':
        content = (f'<div class="blg-wrap">{banner}<header class="blg-post__head blg-narrow">{head_inner}</header>'
                   + (f'<figure class="blg-cover">{cover_img}</figure>' if cover_img else '')
                   + f'<div class="blg-layout"><aside>{toc_block}</aside><article class="blg-post__body">{article}{extras}</article></div>{related}</div>')
    else:
        content = (f'<div class="blg-wrap">{banner}<article class="blg-post"><header class="blg-post__head">{head_inner}</header>'
                   + (f'<figure class="blg-cover">{cover_img}</figure>' if cover_img and layout != 'minimal' else '')
                   + f'{toc_block}{article}{extras}</article>{related}</div>')
    seo = it['seo']
    desc = seo.get('description') or it.get('excerpt') or clip(body, 158)
    ld = post_ld(it, st, absu(u), desc)
    extra = ''
    if seo.get('keywords'):
        extra += f'\n<meta name="keywords" content="{esc(seo["keywords"])}">'
    extra += f'\n<meta property="article:published_time" content="{esc(it.get("publishAt"))}">'
    page_html = page(sh, title=seo.get('title') or it['title'], description=desc, path=u, content=content,
                     og_image=seo.get('ogImage') or cover, og_type='article', noindex=bool(seo.get('noindex')) or draft,
                     extra_head=extra + block_css(it.get('body')), ld=[ld, crumbs_ld(trail)], main_class=f'post--{layout}', st=st)
    if seo.get('canonical'):
        page_html = re.sub(r'<link rel="canonical" href="[^"]*">', f'<link rel="canonical" href="{esc(seo["canonical"])}">', page_html, 1)
    return page_html


def resource_page(sh, it, st, draft=False):
    b = st['bases']['resources']
    u = url_of('resources', it, st)
    trail = [('Home', '/'), (st['titles']['resources'], f'/{b}/')]
    if it.get('categories'):
        trail.append((cats.name_of('resources', it['categories'][0]), f'/{b}/category/{it["categories"][0]}/'))
    trail.append((it['title'], u))
    typ = RESOURCE_TYPES.get(it.get('type'), 'Resource')
    body, toc = heading_ids(fill_image_sizes(theme_cards(render_body(it.get('body') or ''))))
    cta = ''
    if it.get('link'):
        cta = (f'<div class="blg-res-cta"><a class="{tk.join("blg-btn", _btn("primary"))}" href="{esc(it["link"])}"'
               + (' download' if it['link'].startswith('/') and not it['link'].endswith(('/', '.html')) else '')
               + f'>{esc(it.get("cta") or ("Download" if typ in ("E-book", "Template", "Checklist", "Report", "Guide") else "Open"))}</a></div>')
    after = cta if body and cta else ''
    gate_form = gate.gated(it)
    if gate_form:     # the file's address is never on the page: sending the form answers a signed 24-hour link (features/_gate.py)
        label = esc(it.get('cta') or ('Download' if typ in ('E-book', 'Template', 'Checklist', 'Report', 'Guide') else 'Open'))
        after = (f'<section class="blg-gate" id="get" aria-label="Get the {esc(typ.lower())}">'
                 f'<div data-cms-form="{esc(gate_form)}" data-cms-resource="{esc(it["id"])}"></div></section>')
        cta = f'<div class="blg-res-cta"><a class="{tk.join("blg-btn", _btn("primary"))}" href="#get">{label}</a></div>'
    cover = it.get('cover')
    content = ('<div class="blg-wrap"><article class="blg-post blg-narrow" style="margin:0 auto">'
               + ('<p class="blg-draft">Preview: this is not published.</p>' if draft else '')
               + f'<header class="blg-post__head">{crumbs(trail)}<span class="blg-kicker">{esc(typ)}</span><h1 class="blg-title{_heading("h2")}">{esc(it["title"])}</h1>'
               + (f'<p class="blg-lede">{esc(it["excerpt"])}</p>' if it.get('excerpt') else '') + f'{cta}</header>'
               + (f'<figure class="blg-cover"><img src="{esc(cover)}" alt="{esc(it.get("coverAlt"))}"{size_attrs(cover)} fetchpriority="high" decoding="async"></figure>' if cover else '')
               + f'<div class="blg-prose{" cms-blocks" if has_blocks(it.get("body")) else ""}">{body}</div>' + after + '</article></div>')
    desc = it['seo'].get('description') or it.get('excerpt') or clip(body, 158)
    ld = {'@context': 'https://schema.org', '@type': 'CreativeWork', 'name': it['title'], 'description': desc, 'url': absu(u),
          'genre': typ, 'datePublished': it.get('publishAt'), **({'image': absu(cover)} if cover else {})}
    return page(sh, title=it['seo'].get('title') or it['title'], description=desc, path=u, content=content, og_image=it['seo'].get('ogImage') or cover,
                noindex=bool(it['seo'].get('noindex')) or draft, ld=[ld, crumbs_ld(trail)], main_class='post--classic', st=st,
                extra_head=block_css(it.get('body')))


def term_page(sh, it, st, lst, draft=False):
    b = st['bases']['glossary']
    u = url_of('glossary', it, st)
    trail = [('Home', '/'), (st['titles']['glossary'], f'/{b}/'), (it['title'], u)]
    body, toc = heading_ids(fill_image_sizes(theme_cards(render_body(it.get('body') or ''))))
    definition = it.get('definition') or ''
    letter = first_letter(it['title'])
    near = [i for i in lst if first_letter(i['title']) == letter and i['id'] != it['id']][:8]
    more = ''
    if near:
        more = (f'<section class="blg-related"><h2 class="blg-section-title{_heading("h2")}">More terms</h2><ul class="blg-terms" role="list">'
                + ''.join(f'<li><a href="{esc(url_of("glossary", i, st))}">{esc(i["title"])}</a></li>' for i in near) + '</ul></section>')
    content = ('<div class="blg-wrap"><article class="blg-post blg-narrow" style="margin:0 auto">'
               + ('<p class="blg-draft">Preview: this is not published.</p>' if draft else '')
               + f'<header class="blg-post__head">{crumbs(trail)}<span class="blg-kicker">{esc(st["titles"]["glossary"])}</span><h1 class="blg-title{_heading("h2")}">{esc(it["title"])}</h1></header>'
               + (f'<div class="blg-def">{definition}</div>' if definition else '')
               + (toc_html(toc) if st['show']['toc'] else '') + f'<div class="blg-prose{" cms-blocks" if has_blocks(it.get("body")) else ""}">{body}</div></article>{more}</div>')
    desc = it['seo'].get('description') or clip(definition or body, 158)
    ld = {'@context': 'https://schema.org', '@type': 'DefinedTerm', 'name': it['title'], 'description': clip(definition or body, 500),
          'url': absu(u), 'inDefinedTermSet': {'@type': 'DefinedTermSet', 'name': st['titles']['glossary'], 'url': absu(f'/{b}/')}}
    return page(sh, title=it['seo'].get('title') or f'What is {it["title"]}?', description=desc, path=u, content=content,
                og_image=it['seo'].get('ogImage') or it.get('cover'), noindex=bool(it['seo'].get('noindex')) or draft,
                ld=[ld, crumbs_ld(trail)], main_class='post--classic', st=st, extra_head=block_css(it.get('body')))


def first_letter(t):
    c = (t.strip()[:1] or '#').upper()
    return c if c.isalpha() else '#'


def glossary_index(sh, lst, st):
    b = st['bases']['glossary']
    groups = {}
    for it in lst:
        groups.setdefault(first_letter(it['title']), []).append(it)
    letters = ['#'] + [chr(c) for c in range(65, 91)]
    az = ''.join(f'<a href="#letter-{"0" if L == "#" else L}">{L}</a>' if L in groups else f'<span>{L}</span>' for L in letters)
    secs = ''.join(
        f'<section class="blg-letter" id="letter-{"0" if L == "#" else L}" aria-labelledby="h-{"0" if L == "#" else L}"><h2 id="h-{"0" if L == "#" else L}">{L}</h2><ul class="blg-terms" role="list">'
        + ''.join(f'<li><a href="{esc(url_of("glossary", i, st))}">{esc(i["title"])}</a><p>{esc(clip(i.get("definition") or i.get("body"), 120))}</p></li>' for i in groups[L])
        + '</ul></section>' for L in letters if L in groups)
    path = f'/{b}/'
    trail = [('Home', '/'), (st['titles']['glossary'], path)]
    content = (f'<div class="blg-wrap">{crumbs(trail)}<header class="blg-head"><h1 class="blg-title{_heading("h1")}">{esc(st["titles"]["glossary"])}</h1>'
               + (f'<p class="blg-lede">{esc(st["intros"]["glossary"])}</p>' if st['intros']['glossary'] else '')
               + f'</header><nav class="blg-az" aria-label="Letters">{az}</nav>{secs}</div>')
    ld = {'@context': 'https://schema.org', '@type': 'DefinedTermSet', 'name': st['titles']['glossary'], 'url': absu(path),
          'hasDefinedTerm': [{'@type': 'DefinedTerm', 'name': i['title'], 'url': absu(url_of('glossary', i, st))} for i in lst[:1000]]}
    return {f'{b}/index.html': page(sh, title=st['titles']['glossary'], description=st['intros']['glossary'] or st['titles']['glossary'],
                                    path=path, content=content, ld=[ld, crumbs_ld(trail)], st=st)}


def search_page(sh, st):
    b = st['bases']['posts']
    path = f'/{b}/search/'
    trail = [('Home', '/'), (st['titles']['posts'], f'/{b}/'), ('Search', path)]
    js = ("(function(){var f=document.getElementById('blg-q'),o=document.getElementById('blg-res'),s=document.getElementById('blg-st'),d=null;"
          "function e(t){return String(t).replace(/[&<>\"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;'}[c]})}"
          "function run(){var q=f.value.trim().toLowerCase();if(!d)return;var w=q.split(/\\s+/).filter(Boolean);"
          "if(!w.length){o.innerHTML='';s.textContent='';return}"
          "var r=d.filter(function(x){var h=(x.t+' '+x.e+' '+(x.k||'')).toLowerCase();return w.every(function(y){return h.indexOf(y)>-1})})"
          ".sort(function(a,b){return (b.t.toLowerCase().indexOf(w[0])>-1)-(a.t.toLowerCase().indexOf(w[0])>-1)}).slice(0,50);"
          "s.textContent=r.length+(r.length==1?' result':' results');"
          "o.innerHTML=r.map(function(x){return'<li><small>'+e(x.y)+'</small><br><a href=\"'+e(x.u)+'\">'+e(x.t)+'</a><p>'+e(x.e)+'</p></li>'}).join('')}"
          f"fetch(location.pathname.replace(/search\\/?(index\\.html)?$/,'')+'search.json').then(function(r){{return r.json()}}).then(function(j){{d=j;run()}});"
          "var p=new URLSearchParams(location.search).get('q');if(p)f.value=p;f.addEventListener('input',run);"
          "f.form.addEventListener('submit',function(ev){ev.preventDefault();history.replaceState(null,'','?q='+encodeURIComponent(f.value));run()})})();")
    content = (f'<div class="blg-wrap blg-narrow">{crumbs(trail)}<header class="blg-head"><h1 class="blg-title{_heading("h1")}">Search</h1></header>'
               + search_form(path, 'Search', 'Search posts, resources and terms', ' autocomplete="off"') +
               f'<p id="blg-st" class="blg-lede" role="status" style="margin-top:16px"></p>'
               f'<ul id="blg-res" class="blg-results"></ul></div><script>{js}</script>')
    return {f'{b}/search/index.html': page(sh, title='Search', description=f'Search {st["titles"]["posts"]}', path=path, content=content,
                                           noindex=True, st=st)}


def search_index(st):
    out = []
    for coll, label in (('posts', 'Blog'), ('resources', 'Resource'), ('glossary', 'Glossary')):
        for it in sorted_live(coll):
            out.append({'t': it['title'], 'u': url_of(coll, it, st), 'e': it.get('excerpt') or clip(it.get('definition') or it.get('body'), 160),
                        'k': ' '.join(it['tags'] + [cat_name(c) for c in it['categories']]), 'y': label})
    return json.dumps(out, ensure_ascii=False, separators=(',', ':'))


def rss(lst, st):
    b = st['bases']['posts']
    site = ctx.settings().get('siteName', '')
    title = f'{st["titles"]["posts"]} | {site}' if site else st['titles']['posts']
    x = lambda s: htmllib.escape(str(s or ''), quote=False)
    cdata = lambda s: '<![CDATA[' + str(s or '').replace(']]>', ']]]]><![CDATA[>') + ']]>'
    rows = []
    for it in lst[:30]:
        t = parse_time(it.get('publishAt')) or now_utc()
        u = absu(url_of('posts', it, st))
        rows.append(f'<item><title>{x(it["title"])}</title><link>{x(u)}</link><guid isPermaLink="true">{x(u)}</guid>'
                    f'<pubDate>{t.strftime("%a, %d %b %Y %H:%M:%S +0000")}</pubDate>'
                    + ''.join(f'<category>{x(cat_name(c))}</category>' for c in it['categories'])
                    + (f'<dc:creator>{x(author_of(it["authors"][0])["name"])}</dc:creator>' if it['authors'] else '')
                    + f'<description>{x(it.get("excerpt") or clip(it.get("body"), 300))}</description>'
                    f'<content:encoded>{cdata(feed_body(it))}</content:encoded></item>')
    built = (parse_time(lst[0].get('updatedAt')) if lst else None) or now_utc()
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
            f'<title>{x(title)}</title><link>{x(absu(f"/{b}/"))}</link><description>{x(st["intros"]["posts"] or title)}</description>'
            f'<language>en</language><lastBuildDate>{built.strftime("%a, %d %b %Y %H:%M:%S +0000")}</lastBuildDate>'
            f'<atom:link href="{x(absu(f"/{b}/feed.xml"))}" rel="self" type="application/rss+xml"/>' + ''.join(rows) + '</channel></rss>\n')


def json_feed(lst, st):
    b = st['bases']['posts']
    return json.dumps({
        'version': 'https://jsonfeed.org/version/1.1', 'title': st['titles']['posts'], 'home_page_url': absu(f'/{b}/'),
        'feed_url': absu(f'/{b}/feed.json'), 'description': st['intros']['posts'],
        'items': [{'id': absu(url_of('posts', it, st)), 'url': absu(url_of('posts', it, st)), 'title': it['title'],
                   'content_html': feed_body(it), 'summary': it.get('excerpt') or clip(it.get('body'), 300),
                   'date_published': it.get('publishAt'), 'date_modified': it.get('updatedAt'),
                   **({'image': absu(it['cover'])} if it.get('cover') else {}),
                   'tags': it['tags'], 'authors': [{'name': author_of(a)['name']} for a in it['authors']]} for it in lst[:30]]},
        ensure_ascii=False, indent=1)


def redirect_page(to):
    t = esc(to)
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Moved</title><meta name="robots" content="noindex">'
            f'<link rel="canonical" href="{esc(absu(to))}"><meta http-equiv="refresh" content="0; url={t}"></head>'
            f'<body><p>This page moved to <a href="{t}">{t}</a>.</p></body></html>\n')


def own_page(it):
    """The theme has this item's page: none is made for it. Without it (the theme was changed), the CMS makes one from the text."""
    return bool(it.get('page')) and (tp.on_site(it) or not it.get('body'))


def theme_addresses(out, st):
    """Category and author pages the theme has are used in place of ours: ours are not made, and links go to the theme's."""
    if not tp.held():
        return out
    swap, drop = {}, []
    used = {'posts': (set(), set()), 'resources': (set(), set())}
    for coll in used:
        for it in sorted_live(coll):
            if not own_page(it):
                used[coll][0].update(it.get('categories') or [])
                used[coll][1].update((it.get('authors') or []) if coll == 'posts' else [it.get('type')])
    for coll in ('posts', 'resources'):
        b = st['bases'][coll]
        listed = (ctx.SITE / b / 'index.html').is_file()
        for c in cats.listing(coll):
            own, mine = tp.category_page(coll, c['slug']), f'{b}/category/{c["slug"]}/'
            if own:
                swap['/' + mine] = ctx.page_url(own)
            if own or listed and c['slug'] not in used[coll][0]:      # nothing leads to it: the theme's list does not know it
                drop.append(mine)
        if listed:
            drop.append(f'{b}/page/')
            if coll == 'resources':
                drop += [f'{b}/type/{k}/' for k in RESOURCE_TYPES if k not in used[coll][1]]
            else:
                drop += [f'{b}/author/{a["slug"]}/' for a in authors() if a['slug'] not in used[coll][1]]
    for a in authors():
        own, mine = tp.author_page(a['slug']), f'{st["bases"]["posts"]}/author/{a["slug"]}/'
        if own:
            swap['/' + mine] = ctx.page_url(own)
            drop.append(mine)
    out = {rel: text for rel, text in out.items() if not any(rel.startswith(d) for d in drop)}
    if swap:
        pat = re.compile('(' + '|'.join(re.escape(k) for k in sorted(swap, key=len, reverse=True)) + r')(?=["\'])')
        out = {rel: pat.sub(lambda m: swap[m.group(1)], text) if isinstance(text, str) else text for rel, text in out.items()}
    return out


def build_pages():
    st = settings()
    sh = shell()
    out = {}
    posts = sorted_live('posts')
    if posts:
        b = st['bases']['posts']
        trail = [('Home', '/'), (st['titles']['posts'], f'/{b}/')]
        # home (a design chosen in the admin), its pages and every category's pages and feeds (features/_collection_pages.py)
        out.update(cp.collection_pages(sh, 'posts', posts, st))
        tags = {}
        for p in posts:
            for t in p['tags']:
                if slugify(t):
                    tags.setdefault(slugify(t), (t, []))[1].append(p)
        for ts, (name, lst) in tags.items():
            out.update(list_pages(sh, 'posts', lst, st, f'/{b}/tag/{ts}/', f'#{name}', f'Posts tagged {name}.',
                                  trail + [(f'#{name}', f'/{b}/tag/{ts}/')]))
        auth = {}
        for p in posts:
            for a in p['authors']:
                auth.setdefault(a, []).append(p)
        for a, lst in auth.items():
            prof = author_of(a)
            intro = prof.get('bio') or f'Posts by {prof["name"]}.'
            out.update(list_pages(sh, 'posts', lst, st, f'/{b}/author/{a}/', prof['name'], intro,
                                  trail + [(prof['name'], f'/{b}/author/{a}/')]))
        for p in posts:
            if not own_page(p):
                out[p.get('page') or f'{b}/{p["slug"]}/index.html'] = post_page(sh, p, st, posts)
            for old in p.get('oldSlugs') or []:
                if old != p['slug'] and not any(q['slug'] == old for q in posts):
                    out.setdefault(f'{b}/{old}/index.html', redirect_page(url_of('posts', p, st)))
            if st['legacyRedirects'] and p.get('legacyPath'):
                lp = p['legacyPath'].strip('/')
                if lp and '..' not in lp.split('/') and f'{lp}/' != f'{b}/{p["slug"]}/':
                    out.setdefault(f'{lp}/index.html', redirect_page(url_of('posts', p, st)))
        out[f'{b}/feed.xml'] = rss(posts, st)
        out[f'{b}/feed.json'] = json_feed(posts, st)
        if st['show']['search']:
            out.update(search_page(sh, st))
    res = sorted_live('resources')
    if res:
        b = st['bases']['resources']
        out.update(cp.collection_pages(sh, 'resources', res, st))
        for r in res:
            if not own_page(r):
                out[r.get('page') or f'{b}/{r["slug"]}/index.html'] = resource_page(sh, r, st)
    terms = sorted_live('glossary')
    if terms:
        b = st['bases']['glossary']
        out.update(glossary_index(sh, terms, st))
        for t in terms:
            if not own_page(t):
                out[t.get('page') or f'{b}/{t["slug"]}/index.html'] = term_page(sh, t, st, terms)
    if posts or res or terms:
        out[f'{st["bases"]["posts"]}/search.json'] = search_index(st)
    return theme_addresses(out, st)


def cache_key():
    p = shell_page()
    try:
        sk = (str(p), p.stat().st_mtime_ns, p.stat().st_size) if p else None
    except OSError:
        sk = None
    s = ctx.settings()
    there = tuple(tp.on_site(it) for coll in COLLS for it in items(coll) if it.get('page'))
    return (_version[0], sk, s.get('liveUrl'), s.get('siteName'), _kit().get('sig'), there)


# ================================================================ hooks

def pages(ctx_):
    with lock:
        key = cache_key()
        if _cache['key'] != key:
            _cache['pages'] = build_pages()
            _cache['key'] = key
        return dict(_cache['pages'])


LATEST = re.compile(r'<(\w+)\b[^>]*\bdata-blog-latest="(posts|resources|glossary)"[^>]*>', re.I)


def element_end(text, start, tag):
    depth, pos = 0, start
    pat = re.compile(rf'<(/?){tag}\b[^>]*>', re.I)
    for m in pat.finditer(text, start):
        depth += -1 if m.group(1) else 1
        if depth == 0:
            return m.end()
        pos = m.end()
    return -1


def latest_block(coll, count, layout, st=None):
    st = st or settings()
    lst = sorted_live(coll)[:max(1, min(12, count))]
    if not lst:
        return f'<p class="blg-empty">No {COLLS[coll]["label"].lower()} yet.</p>'
    return card_list(coll, lst, st, layout=layout, eager_first=False)


def transform_html(text, rel, env, ctx_):
    """Blocks of latest posts on ordinary pages are filled in with the posts as they are when the page is built, and the
    theme's own lists of posts follow the CMS."""
    text = theme_page(tl.sync(text, rel), rel)
    if 'data-blog-latest' not in text:
        return text
    st = settings()
    out, pos = [], 0
    for m in LATEST.finditer(text):
        if m.start() < pos:
            continue
        end = element_end(text, m.start(), m.group(1))
        if end < 0:
            continue
        opening = m.group(0)
        count = int((re.search(r'data-count="(\d+)"', opening) or [0, '3'])[1])
        layout = (re.search(r'data-layout="(\w+)"', opening) or [0, 'grid3'])[1]
        out.append(text[pos:m.end()])
        out.append(f'<style data-cms-blog>{css(st)}</style><div class="blg-latest">{latest_block(m.group(2), count, layout, st)}</div>')
        out.append(f'</{m.group(1)}>')
        pos = end
    out.append(text[pos:])
    return tk.add_bridge(''.join(out), _kit()) if pos else ''.join(out)


def theme_page(text, rel):
    """A post that is a page of the theme: what search engines read about a post, and the styles of blocks added here."""
    coll, it = next(((c, i) for c in ('posts', 'resources') for i in items(c) if i.get('page') == rel and i['status'] == 'published'), (None, None))
    if not it or '</head>' not in text:
        return text
    add = ''
    if coll == 'posts' and not re.search(r'"@type"\s*:\s*"(?:BlogPosting|Article|NewsArticle|TechArticle)"', text):
        add += jsonld(post_ld(it, settings(), absu(url_of(coll, it, {}))))
    if 'class="blg-prose"' in text and 'data-cms-blog' not in text:
        add += f'<style data-cms-blog>{css(settings())}</style>'
    return text.replace('</head>', add + '</head>', 1) if add else text


def scheduler():
    n = 0
    while True:
        try:
            if n % 3 == 0:
                follow_activity()
            if n % 12 == 1:
                bring_in()
            n += 1
            tick()
        except Exception:
            sys.stderr.write(f'blog scheduler:\n{traceback.format_exc()}\n')
        time.sleep(5)


def bring_in():
    """The theme's posts and resources join the CMS, and items follow pages that were changed in the page editor."""
    if not ctx.READY.is_set():
        return {}
    follow_activity()
    with both():
        made = tp.adopt()
        for coll in COLLS:
            for it in items(coll):
                if it.get('page'):
                    tp.refresh(coll, it)
    return made


def tick():
    due = []
    if not any(it['status'] == 'scheduled' for coll in COLLS for it in items(coll)):
        return
    with both():
        for coll in COLLS:
            for it in items(coll):
                if it['status'] == 'scheduled' and (parse_time(it.get('publishAt')) or now_utc()) <= now_utc():
                    it = {**it, 'status': 'published'}
                    ctx.store.set_actor('scheduler')
                    write_item(coll, it, 'Published on schedule')
                    add_revision(coll, it, 'scheduler', 'Published on schedule')
                    ctx.store.log('published', f'blog:{it["id"]}', f'{COLLS[coll]["one"].title()} "{it["title"]}" published on schedule')
                    due.append((coll, it))
    if not due:
        return
    st = settings()
    names = ', '.join(i['title'] for _, i in due)[:150]
    entry = {'time': iso(), 'items': [i['title'] for _, i in due], 'published': False}
    if st['autoPublish']:
        env = st['autoPublishEnv'] if st['autoPublishEnv'] in ctx.env_ids() else ctx.PROD
        paths = paths_for([c for c, _ in due], env)
        try:
            if paths:
                ctx.publish('scheduler', f'Scheduled: {names}', env, only=paths)
            entry.update(published=True, env=env, paths=len(paths))
        except Exception as e:
            entry['error'] = str(e)
    _sched['log'].insert(0, entry)
    del _sched['log'][20:]
    sput('blog/schedule-log', _sched['log'])


def build(folder, env, ctx_):
    gate.build(folder, env, ctx_)          # a gated resource's own file stays off the published site


def form_sent(ctx_, form, entry, values, handler):
    return gate.form_sent(ctx_, form, entry, values, handler)


PUBLIC = dict(gate.PUBLIC)


def on_start(ctx_):
    global ctx
    ctx = ctx_
    load_all()
    try:
        with lock:
            cats.migrate()           # once: older posts and resources get a category; their addresses stay
            cp.record_design()       # once: an existing site keeps its grid; a new one starts with the featured design
    except Exception:
        sys.stderr.write(f'blog categories setup failed:\n{traceback.format_exc()}\n')
    _sched['log'] = sget('blog/schedule-log', []) or []
    threading.Thread(target=scheduler, daemon=True, name='blog-scheduler').start()


# ================================================================ revisions

REV_FIELDS = ('title', 'slug', 'excerpt', 'body', 'bodyDoc', 'definition', 'cover', 'coverAlt', 'categories', 'tags', 'authors', 'seo',
              'status', 'publishAt', 'type', 'link', 'cta', 'gate', 'featured', 'related')


def rev_prefix(coll, iid):
    return f'blog/revisions/{coll}/{re.sub(r"[^0-9a-f]", "", iid)}/'


def get_revision(coll, iid, rid):
    return sget(rev_prefix(coll, iid) + re.sub(r'[^0-9a-f-]', '', rid))


def revisions(coll, iid):
    out = []
    pre = rev_prefix(coll, iid)
    for key in sorted(ctx.store.keys(pre), reverse=True):
        r = sget(key, {}) or {}
        out.append({'id': key[len(pre):], 'time': r.get('time'), 'user': r.get('user'), 'note': r.get('note'), 'autosave': r.get('autosave', False)})
    return out


def add_revision(coll, it, user, note='', autosave=False):
    pre = rev_prefix(coll, it['id'])
    snap = {k: it.get(k) for k in REV_FIELDS if k in it}
    keys = sorted(ctx.store.keys(pre))
    rid = None
    if keys:
        prev = sget(keys[-1], {}) or {}
        if prev.get('item') == snap and not note:
            return
        age = (now_utc() - (parse_time(prev.get('time')) or now_utc())).total_seconds()
        if prev.get('autosave') and prev.get('user') == user and age < 600 and (autosave or prev.get('item') == snap):
            rid = keys[-1][len(pre):]           # one autosave per stretch of writing: update it (a save of the same words makes it a saved version)
    rid = rid or datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d%H%M%S%f') + '-' + secrets.token_hex(2)   # sorts in the order they were made
    ctx.store.put(pre + rid, {'time': iso(), 'user': user, 'note': note, 'autosave': autosave, 'item': snap},
                  note=f'Version of "{it.get("title") or "untitled"}"')
    for k in keys[:-99]:
        ctx.store.delete(k, note='Old version removed')


# ================================================================ saving

def can(login, perm):
    return ctx.can(login, perm)


def check_coll(coll):
    if coll not in COLLS:
        raise ValueError('Unknown collection')
    return coll


def unique_slug(coll, s, iid):
    s = slugify(s, 200) or 'untitled'
    taken = {i['slug'] for i in items(coll) if i['id'] != iid}
    base, n = s, 2
    while s in taken:
        s, n = f'{base}-{n}', n + 1
    return s


def default_author(login):
    for a in authors():
        if a.get('login') == login:
            return a['slug']
    u = ctx.users().get(login, {})
    name = u.get('name') or login.split('@')[0].replace('.', ' ').title()
    lst = authors()
    s = slugify(name) or 'author'
    if any(a['slug'] == s for a in lst):
        s = f'{s}-{secrets.token_hex(2)}'
    lst.append({'slug': s, 'name': name, 'title': '', 'bio': '', 'avatar': '', 'login': login, 'links': {}})
    sput('blog/authors', lst, 'Author profile added')
    return s


def save_item(coll, data, login, autosave=False, base=None, note=''):
    check_coll(coll)
    if not can(login, 'blog.write'):
        raise PermissionError('Your role does not allow writing')
    publisher = can(login, 'blog.publish')
    with both():
        iid = str(data.get('id') or '')
        old = _items.get(coll, {}).get(iid) if iid else None
        if iid and not old:
            raise ValueError('That item no longer exists')
        if old and not publisher:
            if old.get('createdBy') != login:
                raise PermissionError('You can change your own drafts only. Ask an editor.')
            if old['status'] in ('published', 'scheduled'):
                raise PermissionError('This is published. Ask an editor to change it.')
        if old and base and old.get('updatedAt') != base and old.get('updatedBy') != login:
            raise ValueError(f'{old.get("updatedBy")} changed this at {old.get("updatedAt")}. Reload to see their changes first.')
        it = dict(old) if old else blank(coll, login)
        if autosave and old and old['status'] in ('published', 'scheduled'):
            # a published item is not changed by autosave: the writing waits in a revision until Update
            draft = {**it, **{k: v for k, v in clean_fields(coll, data, it).items()}}
            add_revision(coll, draft, login, '', autosave=True)
            return {'item': old, 'autosaved': True}
        it.update(clean_fields(coll, data, it))
        status = str(data.get('status') or it['status'])
        if status not in STATUSES:
            raise ValueError('Unknown status')
        if not publisher and status in ('published', 'scheduled'):
            raise PermissionError('Your role submits for review. An editor publishes.')
        when = parse_time(it.get('publishAt'))
        if status in ('published', 'scheduled'):
            if not when:
                when = now_utc()
            status = 'scheduled' if when > now_utc() + datetime.timedelta(seconds=30) else 'published'
            it['publishAt'] = iso(when)
        if status == 'review' and old and old['status'] != 'review':
            notify_review(coll, it, login)
        it['status'] = status
        if not it['title'].strip() and not autosave and status != 'draft':
            raise ValueError('Give it a title first')
        it['slug'] = old['slug'] if old and old.get('page') else unique_slug(coll, it.get('slug') or it['title'] or 'untitled', it['id'])
        if old and old.get('page') and it.get('body') != old.get('body'):
            it['minutes'] = tp.minutes_of(it['body'])
        if old and old.get('slug') and old['slug'] != it['slug'] and old['status'] == 'published':
            it['oldSlugs'] = sorted(set((it.get('oldSlugs') or []) + [old['slug']]) - {it['slug']})
        if old and old.get('slug') and old['slug'] != it['slug'] and sys.modules.get('features.seo'):   # its Search & AI record goes along
            st_ = settings()
            sys.modules['features.seo'].record_moved(*(url_of(coll, x, st_).strip('/') + '/index.html' for x in (old, it)))
        if coll == 'posts' and not it['authors']:
            it['authors'] = [default_author(login)]
        it['updatedAt'], it['updatedBy'] = iso(), login
        if it.get('page') and not it.get('pageBody'):
            it['body'], it['bodyDoc'] = old.get('body', ''), None             # its text is edited on the page
        write_item(coll, it, 'Autosaved' if autosave else '')
        if status != (old or {}).get('status') and (status in ('published', 'scheduled') or (old or {}).get('status') in ('published', 'scheduled')):
            what = {'published': 'published', 'scheduled': f'scheduled for {it["publishAt"]}'}.get(status, f'unpublished (now {status})')
            ctx.store.log('published' if status == 'published' else 'scheduled' if status == 'scheduled' else 'unpublished',
                          f'blog:{it["id"]}', f'{COLLS[coll]["one"].title()} "{it["title"]}" {what}')
        add_revision(coll, it, login, note or ('' if autosave else {'review': 'Submitted for review', 'published': 'Published',
                                                                     'scheduled': 'Scheduled'}.get(status, '')), autosave=autosave)
        return {'item': it}


def clean_fields(coll, data, it):
    out = {}
    for k in ('title', 'excerpt', 'coverAlt', 'reviewNote', 'cta'):
        if k in data:
            out[k] = re.sub(r'\s+', ' ', str(data[k] or '')).strip()[:2000 if k != 'title' else 300]
    if 'slug' in data:
        out['slug'] = slugify(data['slug'], 200)
    for k in ('body', 'definition'):
        if k in data:
            out[k] = clean_html(data[k])
    if 'body' in data:
        out['bodyDoc'] = clean_doc(data.get('bodyDoc'), data.get('body'), out['body'])
    for k in ('cover', 'link'):
        if k in data:
            v = safe_url(str(data[k] or ''))
            out[k] = v or ''
    if 'type' in data and coll == 'resources':
        out['type'] = data['type'] if data['type'] in RESOURCE_TYPES else 'guide'
    if 'gate' in data and coll == 'resources':           # a form people fill in before the download opens
        out['gate'] = str(data['gate'] or '')[:60] if str(data['gate'] or '') in cp.forms() or not data['gate'] else it.get('gate', '')
    if 'categories' in data:
        out['categories'] = [slugify(c) for c in (data['categories'] or []) if slugify(c)][:10]
    if 'tags' in data:
        seen, tags = set(), []
        for t in data['tags'] or []:
            t = re.sub(r'\s+', ' ', str(t)).strip().lstrip('#')[:40]
            if t and t.lower() not in seen:
                seen.add(t.lower())
                tags.append(t)
        out['tags'] = tags[:20]
    if 'authors' in data:
        out['authors'] = [slugify(a) for a in data['authors'] or [] if slugify(a)][:5]
    if 'related' in data:
        out['related'] = [str(r) for r in data['related'] or []][:6]
    if 'featured' in data:
        out['featured'] = bool(data['featured'])
    if 'publishAt' in data:
        t = parse_time(data['publishAt'])
        out['publishAt'] = iso(t) if t else ''
    if 'seo' in data and isinstance(data['seo'], dict):
        s = dict(it.get('seo') or {})
        for k in ('title', 'description', 'keywords'):
            if k in data['seo']:
                s[k] = re.sub(r'\s+', ' ', str(data['seo'][k] or '')).strip()[:400]
        for k in ('canonical', 'ogImage'):
            if k in data['seo']:
                s[k] = safe_url(str(data['seo'][k] or '')) or ''
        if 'noindex' in data['seo']:
            s['noindex'] = bool(data['seo']['noindex'])
        out['seo'] = s
    return out


def clean_doc(doc, raw_body, body):
    """The editor's document (Lexical JSON) kept next to the HTML so a post reopens exactly as written. Kept only when it
    is a document, not too big, and the HTML came in clean (the editor writes the HTML from this document, so a body the
    cleaner had to change means the two may not agree; the HTML is what is published, and the post then reopens from it)."""
    if not isinstance(doc, dict) or not isinstance(doc.get('root'), dict) or not isinstance(doc['root'].get('children'), list):
        return None
    if str(raw_body or '').strip() != body:
        return None
    try:
        text = json.dumps(doc, ensure_ascii=False, separators=(',', ':'))
    except (TypeError, ValueError):
        return None
    if len(text) > 3_000_000:
        return None
    return json.loads(text)


def notify_review(coll, it, login):
    if not settings().get('notifyReview'):
        return
    try:
        if not ctx.mailer.status().get('configured'):
            return
        to = [u for u in ctx.users() if '@' in u and u != login and ctx.can(u, 'blog.publish')]
        for u in to[:20]:
            ctx.mailer.send(u, f'Review: {it["title"] or "a new post"}',
                            f'<p>{htmllib.escape(login)} submitted <strong>{htmllib.escape(it["title"])}</strong> for review.</p>'
                            f'<p>Open the admin, {htmllib.escape(COLLS[coll]["label"])}, to read and publish it.</p>')
    except Exception:
        sys.stderr.write(f'review email failed:\n{traceback.format_exc()}\n')


def summary(coll, it, st):
    out = {k: it.get(k) for k in ('id', 'title', 'slug', 'status', 'publishAt', 'createdAt', 'updatedAt', 'updatedBy', 'createdBy',
                                  'categories', 'tags', 'authors', 'featured', 'cover', 'type', 'reviewNote')}
    out['excerpt'] = it.get('excerpt') or clip(it.get('definition') or it.get('body'), 140)
    out['url'] = url_of(coll, it, st) if it.get('slug') else ''
    out['page'] = it.get('page') or ''
    out['words'] = words(it.get('body'))
    return out


# ================================================================ admin API

def need(handler, perm, login):
    if not can(login, perm):
        raise PermissionError('Your role does not allow this')


def wrap(fn):
    def run(handler, login):
        try:
            return fn(handler, login)
        except PermissionError as e:
            return handler.fail(str(e), 403)
    return run


def api_items(handler, login):
    q = handler.query()
    coll = check_coll(q.get('coll', 'posts'))
    bring_in()
    st = settings()
    lst = sorted(items(coll), key=lambda i: i.get('updatedAt') or '', reverse=True)
    handler.json({'items': [summary(coll, i, st) for i in lst]})


def api_item(handler, login):
    q = handler.query()
    coll = check_coll(q.get('coll', 'posts'))
    it = get_item(coll, q.get('id', ''))
    if it.get('page'):
        with both():
            it = tp.refresh(coll, it)
    revs = revisions(coll, it['id'])
    pending = None
    if revs and revs[0]['autosave'] and (revs[0]['time'] or '') >= (it.get('updatedAt') or ''):
        # a draft's autosave is already on the item; only writing that differs from it is waiting (the editor's own
        # document and the spaces it drops next to tags are not a change)
        same = lambda x: {k: re.sub(r'\s*(<[^>]*>)\s*', r'\1', v.strip()) if k in ('body', 'definition') and isinstance(v, str) else v
                          for k, v in (x or {}).items() if k in REV_FIELDS and k != 'bodyDoc'}
        if same((get_revision(coll, it['id'], revs[0]['id']) or {}).get('item')) != same(it):
            pending = revs[0]
    handler.json({'item': it, 'url': url_of(coll, it, settings()) if it.get('slug') else '', 'pendingAutosave': pending,
                  # older block markup as the page shows it (layouts, players), which the editor reads when it opens the post
                  'bodyHtml': render_body(it.get('body')) if is_blocks(it.get('body')) else None,
                  'canEdit': can(login, 'blog.publish') or (it.get('createdBy') == login and it['status'] in ('draft', 'review'))})


def api_gate_links(handler, login):
    """Where else the site links to a resource's own file, so gating it does not quietly break those links."""
    q = handler.query()
    handler.json(gate.linked_from(q.get('link', ''), skip_id=q.get('id', '')))


def api_save(handler, login):
    b = handler.body_json()
    coll = check_coll(b.get('coll', 'posts'))
    res = save_item(coll, b.get('item') or {}, login, autosave=bool(b.get('autosave')), base=b.get('base'))
    res['url'] = url_of(coll, res['item'], settings()) if res['item'].get('slug') else ''
    handler.json(res)


def trash_item(coll, it):
    tp.removed(coll, it)
    ctx.store.delete(KEYS[coll] + it['id'], note=f'Deleted "{it["title"]}" (undo it in the activity log)')
    _items[coll].pop(it['id'], None)
    bump()


def api_delete(handler, login):
    b = handler.body_json()
    coll = check_coll(b.get('coll', 'posts'))
    with both():
        for iid in b.get('ids') or []:
            it = _items[coll].get(iid)
            if not it:
                continue
            if not can(login, 'blog.publish') and not (it.get('createdBy') == login and it['status'] in ('draft', 'review')):
                raise PermissionError(f'You can delete your own drafts only: {it["title"]}')
            trash_item(coll, it)
    handler.json({'ok': True})


def api_bulk(handler, login):
    b = handler.body_json()
    coll = check_coll(b.get('coll', 'posts'))
    action, value = b.get('action'), b.get('value')
    done = 0
    with both():
        for iid in b.get('ids') or []:
            it = _items[coll].get(iid)
            if not it:
                continue
            data = {'id': iid}
            if action == 'publish':
                data['status'] = 'published'
            elif action in ('draft', 'review'):
                data['status'] = action
            elif action in ('feature', 'unfeature'):
                data['featured'] = action == 'feature'
            elif action == 'category' and value:
                data['categories'] = list(dict.fromkeys(it['categories'] + [slugify(value)]))
            elif action == 'uncategory' and value:
                data['categories'] = [c for c in it['categories'] if c != slugify(value)]
            elif action == 'primary' and value:          # make it the main category, keeping the others as extras
                data['categories'] = list(dict.fromkeys([slugify(value)] + it['categories']))
            else:
                raise ValueError('Unknown action')
            save_item(coll, data, login, note=f'Bulk: {action}')
            done += 1
    handler.json({'ok': True, 'done': done})


def api_revisions(handler, login):
    q = handler.query()
    coll = check_coll(q.get('coll', 'posts'))
    handler.json({'revisions': revisions(coll, q.get('id', ''))})


def api_revision(handler, login):
    q = handler.query()
    coll = check_coll(q.get('coll', 'posts'))
    r = get_revision(coll, q.get('id', ''), q.get('rev', ''))
    if not r:
        raise ValueError('No such version')
    handler.json(r)


def api_restore(handler, login):
    b = handler.body_json()
    coll = check_coll(b.get('coll', 'posts'))
    it = get_item(coll, b.get('id', ''))
    r = get_revision(coll, it['id'], b.get('rev', ''))
    if not r:
        raise ValueError('No such version')
    data = {k: v for k, v in r['item'].items() if k not in ('status', 'publishAt')}
    data['id'] = it['id']
    res = save_item(coll, data, login, note=f'Restored the version of {r.get("time")}')
    handler.json(res)


def api_meta(handler, login):
    st = settings()
    counts = {c: {s: sum(1 for i in items(c) if i['status'] == s) for s in STATUSES} for c in COLLS}
    tags = sorted({t for p in items('posts') for t in p['tags']}, key=str.lower)
    handler.json({
        'settings': st, 'categories': cats.with_counts('posts'), 'resourceCategories': cats.with_counts('resources'), 'tags': tags,
        'forms': cp.forms(), 'home': {c: cp.home_conf(c) for c in cats.COLLS}, 'designs': cp.DESIGNS, 'authors': authors(), 'counts': counts,
        'colls': COLLS, 'resourceTypes': RESOURCE_TYPES, 'layouts': {'list': LIST_LAYOUTS, 'post': POST_LAYOUTS, 'card': CARD_STYLES, 'ratio': RATIOS},
        'users': [{'login': k, 'name': v.get('name', ''), 'role': v.get('role')} for k, v in ctx.users().items()],
        'pages': [ctx.rel_of(p) for p in ctx.pages()], 'environments': ctx.envs(), 'firstEnv': ctx.first_env(),
        'schedule': _sched['log'][:10], 'importDefault': str(ctx.HOME.parent / 'blog-meta') if (ctx.HOME.parent / 'blog-meta').is_dir() else '',
        'perms': {p: can(login, p) for p in ('blog.write', 'blog.publish', 'blog.manage', 'publish', 'publish.any', 'ai.use')},
        'login': login,
    })


def api_settings(handler, login):
    b = handler.body_json()
    s = dict(sget('blog/settings', {}) or {})
    cur = settings()
    for k, v in b.items():
        if k not in DEFAULTS:
            continue
        if k == 'bases':
            clean = {}
            for c in COLLS:
                x = slugify((v or {}).get(c, cur['bases'][c]))[:40] or COLLS[c]['base']
                if (ctx.SITE / x).is_file() or x in ('admin', 'api', 'preview', 'env', 'media', 'theme-preview'):
                    raise ValueError(f'The address /{x}/ is taken')
                clean[c] = x
            if len(set(clean.values())) < len(clean):
                raise ValueError('Each collection needs its own address')
            s[k] = clean
        elif k in ('titles', 'intros'):
            s[k] = {c: str((v or {}).get(c, cur[k][c]))[:300] for c in COLLS}
        elif k == 'show':
            s[k] = {x: bool((v or {}).get(x, cur['show'][x])) for x in DEFAULTS['show']}
        elif k == 'listLayout':
            s[k] = v if v in LIST_LAYOUTS else 'grid3'
        elif k == 'postLayout':
            s[k] = v if v in POST_LAYOUTS else 'classic'
        elif k == 'cardStyle':
            s[k] = v if v in CARD_STYLES else 'bordered'
        elif k == 'imageRatio':
            s[k] = v if v in RATIOS else '16/9'
        elif k == 'accent':
            s[k] = v if re.fullmatch(r'#[0-9a-fA-F]{3,8}', str(v or '')) else ''
        elif k == 'perPage':
            s[k] = max(1, min(60, int(v or 12)))
        elif k == 'shellPage':
            p = ctx.site_path(str(v or ''), ctx.PAGE_EXT)
            if not p or not p.is_file():
                raise ValueError('Choose a page of the site')
            s[k] = ctx.rel_of(p)
        elif k == 'autoPublishEnv':
            s[k] = v if v in ctx.env_ids() else ctx.PROD
        else:
            s[k] = bool(v)
    sput('blog/settings', s, 'Blog settings')
    handler.json(settings())


def api_categories(handler, login):
    """The whole list at once (older screens): renames move the posts along and redirect the old address."""
    b = handler.body_json()
    coll = cats.check(b.get('coll', 'posts'))
    with lock:
        out = cats.replace_all(coll, b.get('categories') or [])
    cats.push_redirects(login)
    handler.json({'categories': out})


def api_category_add(handler, login):
    """From the post settings: anyone who writes can add a category by name."""
    b = handler.body_json()
    with lock:
        c = cats.quick_add(cats.check(b.get('coll', 'posts')), b.get('name'))
    handler.json({**c, 'slug': c['slug'], 'name': c['name']})


# ---------------------------------------------------------------- categories and home pages (features/_categories.py, _collection_pages.py)

def api_cats(handler, login):
    coll = cats.check(handler.query().get('coll', 'posts'))
    st = settings()
    handler.json({'categories': cats.with_counts(coll), 'moves': cats.moves()[coll], 'base': st['bases'][coll],
                  'home': cp.home_conf(coll), 'designs': cp.DESIGNS[coll], 'forms': cp.forms(),
                  'title': st['titles'][coll], 'intro': st['intros'][coll], 'perPage': st['perPage'],
                  'canManage': can(login, 'blog.manage')})


def api_cat_save(handler, login):
    b = handler.body_json()
    coll = cats.check(b.get('coll', 'posts'))
    data = b.get('category') or {}
    with lock:
        c = cats.update(coll, data['id'], data) if data.get('id') else cats.create(coll, data)
    cats.push_redirects(login)
    handler.json({'category': c, 'categories': cats.with_counts(coll)})


def api_cat_reorder(handler, login):
    b = handler.body_json()
    coll = cats.check(b.get('coll', 'posts'))
    with lock:
        cats.reorder(coll, b.get('ids') or [])
    handler.json({'categories': cats.with_counts(coll)})


def api_cat_merge(handler, login):
    b = handler.body_json()
    coll = cats.check(b.get('coll', 'posts'))
    with lock:
        r = cats.merge(coll, b.get('from') or [], str(b.get('into') or ''))
    cats.push_redirects(login)
    handler.json({**r, 'categories': cats.with_counts(coll)})


def api_cat_delete(handler, login):
    b = handler.body_json()
    coll = cats.check(b.get('coll', 'posts'))
    with lock:
        r = cats.delete(coll, str(b.get('id') or ''), str(b.get('moveTo') or ''))
    cats.push_redirects(login)
    handler.json({**r, 'categories': cats.with_counts(coll)})


def api_home_save(handler, login):
    b = handler.body_json()
    coll = cats.check(b.get('coll', 'posts'))
    with lock:
        h = cp.save_home(coll, b)
    st = settings()
    handler.json({'home': h, 'title': st['titles'][coll], 'intro': st['intros'][coll]})


def api_home_preview(handler, login):
    q = handler.query()
    coll = cats.check(q.get('coll', 'posts'))
    design = q.get('design') or cp.home_conf(coll)['design']
    if design not in [d[0] for d in cp.DESIGNS[coll]]:
        raise ValueError('Unknown design')
    st = settings()
    text = cp.preview(coll, design, st)
    text = ctx.features.transform_html(text, f'{st["bases"][coll]}/index.html', 'preview', ctx)
    handler.send(ctx.preview_html(text), 'text/html; charset=utf-8', headers=[('X-Robots-Tag', 'noindex')])


def page_ids(ctx_, rels):
    """For the URL registry: lasting ids for the home and category pages, so a renamed category's old address redirects."""
    return cats.page_ids(settings(), rels)


def api_authors(handler, login):
    b = handler.body_json()
    out, seen = [], set()
    for a in b.get('authors') or []:
        s = slugify(a.get('slug') or a.get('name'))
        if not s or s in seen:
            continue
        seen.add(s)
        links = {k: (safe_url(str((a.get('links') or {}).get(k) or '')) or '') for k in ('website', 'linkedin', 'x')}
        out.append({'slug': s, 'name': str(a.get('name') or nice_name(s, True)).strip()[:80], 'title': str(a.get('title') or '')[:120],
                    'bio': str(a.get('bio') or '')[:1200], 'avatar': safe_url(str(a.get('avatar') or '')) or '',
                    'login': str(a.get('login') or '')[:120], 'links': links})
    sput('blog/authors', out, 'Blog authors')
    handler.json({'authors': out})


def api_preview(handler, login):
    q = handler.query()
    coll = check_coll(q.get('coll', 'posts'))
    it = get_item(coll, q.get('id', ''))
    st = settings()
    handler.send(render_one(coll, it, st), 'text/html; charset=utf-8', headers=[('X-Robots-Tag', 'noindex')])


def render_one(coll, it, st, draft=True):
    sh = shell()
    it = {**it, 'slug': it.get('slug') or 'draft', 'title': it.get('title') or 'Untitled'}
    own = tp.page_text(it) if it.get('page') else ''
    if own:                                 # a page of the theme, with the item's words in it
        text = ctx.features.transform_html(tp.write(own, it, coll), it['page'], 'preview', ctx)
        return ctx.preview_html(text)
    if coll == 'posts':
        text = post_page(sh, it, st, sorted_live('posts'), draft=draft)
    elif coll == 'resources':
        text = resource_page(sh, it, st, draft=draft)
    else:
        text = term_page(sh, it, st, sorted_live('glossary'), draft=draft)
    text = ctx.features.transform_html(text, f'{st["bases"][coll]}/{it["slug"]}/index.html', 'preview', ctx)
    return ctx.preview_html(text)


SAMPLE = [
    ('How we decide what not to build', 'A short guide to saying no with evidence, not opinions.', 'strategy'),
    ('Five interview questions that find the real problem', 'Ask about the last time it happened, not what people would want.', 'discovery'),
    ('Roadmaps that survive contact with customers', 'Bets, not promises: how to plan when you are not sure yet.', 'planning'),
    ('What a good experiment looks like', 'Pick the riskiest assumption and decide what result would change your mind.', 'discovery'),
]


def api_design_preview(handler, login):
    """The blog as it would look with the settings in ?s= (not saved), for the design screen."""
    q = handler.query()
    st = settings()
    try:
        over = json.loads(q.get('s') or '{}')
    except ValueError:
        over = {}
    for k, v in over.items():
        if k in st:
            st[k] = {**st[k], **v} if isinstance(st[k], dict) and isinstance(v, dict) else v
    view = q.get('view', 'list')
    sh = shell()
    coll = {'list': 'posts', 'post': 'posts', 'resources': 'resources', 'glossary': 'glossary'}.get(view, 'posts')
    lst = sorted_live(coll) or sorted(items(coll), key=lambda i: i.get('updatedAt') or '', reverse=True)
    if coll == 'posts' and not lst:
        lst = [{**blank('posts'), 'id': f's{n}', 'slug': f'sample-{n}', 'title': t, 'excerpt': e, 'categories': [c],
                'authors': ['sample-author'], 'publishAt': iso(now_utc() - datetime.timedelta(days=n * 5)), 'tags': [c],
                'body': '<h2>Start with the problem</h2><p>' + e + ' ' * 2 + 'Lorem ipsum dolor sit amet, consectetur adipiscing elit. ' * 12
                        + '</p><h2>Then the evidence</h2><p>' + 'Sed do eiusmod tempor incididunt ut labore et dolore magna aliqua. ' * 10
                        + '</p><blockquote><p>The best roadmaps are the ones you can explain.</p></blockquote><h3>And then decide</h3><p>'
                        + 'Ut enim ad minim veniam, quis nostrud exercitation. ' * 8 + '</p>'} for n, (t, e, c) in enumerate(SAMPLE)]
    lst = [{**i, 'slug': i.get('slug') or i['id']} for i in lst]
    per = max(1, min(60, int(st.get('perPage') or 12)))
    if view == 'post':
        text = post_page(sh, lst[0], st, lst) if lst else '<p>Nothing to show.</p>'
    elif view == 'glossary':
        text = glossary_index(sh, lst[:200], st)[f'{st["bases"]["glossary"]}/index.html'] if lst else page(sh, title='Glossary', description='', path='/', content='<div class="blg-wrap"><p class="blg-empty">No glossary terms yet.</p></div>', st=st)
    else:
        b = st['bases'][coll]
        pages_ = list_pages(sh, coll, lst[:per], st, f'/{b}/', st['titles'][coll], st['intros'][coll], [('Home', '/'), (st['titles'][coll], f'/{b}/')])
        text = pages_[f'{b}/index.html']
    handler.send(ctx.preview_html(text), 'text/html; charset=utf-8', headers=[('X-Robots-Tag', 'noindex')])


def paths_for(colls, env):
    st = settings()
    bases = {st['bases'][c] for c in colls} | {st['bases']['posts']}     # the search index lives under the blog
    own = {i['page'] for c in colls for i in items(c) if i.get('page')}  # white papers and guides have folders of their own
    return [c['path'] for c in ctx.changes(env) if c['path'] in own or any(c['path'].startswith(b + '/') for b in bases)]


def api_publish(handler, login):
    """Publish an item and push just the blog (or resources, glossary) to an environment, leaving other drafts alone."""
    b = handler.body_json()
    coll = check_coll(b.get('coll', 'posts'))
    if not can(login, 'publish'):
        raise PermissionError('Your role cannot publish the site')
    env = str(b.get('env') or ctx.first_env())
    if env not in ctx.env_ids():
        raise ValueError('Unknown environment')
    if env != ctx.first_env() and not can(login, 'publish.any'):
        raise PermissionError(f'Your role publishes to {ctx.first_env()} only')
    if b.get('id'):
        it = get_item(coll, b['id'])
        if it['status'] not in ('published',):
            save_item(coll, {'id': it['id'], 'status': 'published'}, login)
    paths = paths_for([coll], env)
    if not paths:
        name = next((e['name'] for e in ctx.envs() if e['id'] == env), env)
        return handler.json({'ok': True, 'paths': 0, 'message': f'{name} already has it'})
    it = _items[coll].get(b.get('id') or '')
    entry = ctx.publish(login, f'{COLLS[coll]["label"]}: {it["title"] if it else "update"}'[:200], env, only=paths)
    handler.json({'ok': True, 'paths': len(paths), 'entry': entry})


def api_blocks(handler, login):
    st = settings()
    out = []
    for coll, label in (('posts', 'Latest posts'), ('resources', 'Latest resources')):
        for layout, lname in (('grid3', 'three cards'), ('grid2', 'two cards'), ('list', 'list with pictures'), ('minimal', 'text list'), ('overlay', 'picture cards')):
            count = 3 if layout in ('grid3', 'overlay', 'minimal') else 2 if layout == 'grid2' else 3
            out.append({'name': f'{label}: {lname}', 'category': COLLS[coll]['label'], 'description': 'Updates itself when you publish.',
                        'html': (f'<section class="blg-latest-section" data-blog-latest="{coll}" data-count="{count}" data-layout="{layout}">'
                                 f'<style>{css(st)}</style><div class="blg-latest">{latest_block(coll, count, layout, st)}</div></section>')})
    handler.json({'blocks': out, 'css': css(st)})


# ---- import from JSON exports (Webflow-style blogs.json and glossary.json)

def read_import(path):
    d = pathlib_path(path)
    if not d.is_dir():
        raise ValueError('That folder does not exist on the server')
    pick = lambda *names: next((d / n for n in names if (d / n).is_file()), None)
    posts_f = pick('new-blogs.json', 'blogs.json', 'posts.json')
    gloss_f = pick('new-glossary.json', 'glossary.json')
    posts = json.loads(posts_f.read_text(encoding='utf-8')) if posts_f else []
    gloss = json.loads(gloss_f.read_text(encoding='utf-8')) if gloss_f else []
    if not isinstance(posts, list) or not isinstance(gloss, list):
        raise ValueError('The files are not lists of items')
    return posts_f, posts, gloss_f, gloss


def pathlib_path(path):
    return pathlib.Path(str(path or '')).expanduser()


def import_slug(x):
    return slugify(n=200, text=str(x.get('path') or x.get('slug') or x.get('Slug') or x.get('title') or x.get('Name') or '').strip('/').split('/')[-1])


def parse_list(v):
    if isinstance(v, list):
        return v
    if isinstance(v, str) and v.strip().startswith('['):
        try:
            return json.loads(v)
        except ValueError:
            return []
    return [v] if v else []


def api_import_scan(handler, login):
    path = handler.query().get('path', '')
    posts_f, posts, gloss_f, gloss = read_import(path)
    have_p = {i['slug'] for i in items('posts')}
    have_g = {i['slug'] for i in items('glossary')}
    ps = [import_slug(x) for x in posts]
    gs = [import_slug(x) for x in gloss]
    cats = sorted({c for x in posts for c in parse_list(x.get('categories'))})
    auths = sorted({a for x in posts for a in parse_list(x.get('authors'))})
    handler.json({'postsFile': posts_f.name if posts_f else '', 'glossaryFile': gloss_f.name if gloss_f else '',
                  'posts': len(posts), 'postsNew': sum(1 for s in set(ps) if s and s not in have_p), 'postsExisting': sum(1 for s in set(ps) if s in have_p),
                  'glossary': len(gloss), 'glossaryNew': sum(1 for s in set(gs) if s and s not in have_g), 'glossaryExisting': sum(1 for s in set(gs) if s in have_g),
                  'categories': cats, 'authors': auths})


def api_import(handler, login):
    b = handler.body_json()
    path, status, overwrite = b.get('path', ''), ('published' if b.get('status', 'published') == 'published' else 'draft'), bool(b.get('overwrite'))
    want_posts, want_gloss = b.get('posts', True), b.get('glossary', True)
    posts_f, posts, gloss_f, gloss = read_import(path)

    def work(job):
        ctx.store.set_actor(login)
        made = {'posts': [0, 0, 0], 'glossary': [0, 0, 0]}      # added, updated, skipped
        total = (len(posts) if want_posts else 0) + (len(gloss) if want_gloss else 0)
        n = 0
        if want_posts:
            cats, auths = categories(), authors()
            for x in posts:
                for c in parse_list(x.get('categories')):
                    s = slugify(c)
                    if s and not any(k['slug'] == s for k in cats):
                        cats.append({'slug': s, 'name': nice_name(s), 'description': ''})
                for a in parse_list(x.get('authors')):
                    s = slugify(a)
                    if s and not any(k['slug'] == s for k in auths):
                        auths.append({'slug': s, 'name': nice_name(s, True), 'title': '', 'bio': '', 'avatar': '', 'login': '', 'links': {}})
            sput('blog/categories', cats, 'Categories from the import')
            sput('blog/authors', auths, 'Authors from the import')
        for coll, src, on in (('posts', posts, want_posts), ('glossary', gloss, want_gloss)):
            if not on:
                continue
            by_slug = {i['slug']: i for i in items(coll)}
            for x in src:
                n += 1
                s = import_slug(x)
                if not s:
                    made[coll][2] += 1
                    continue
                job.step(f'Importing {COLLS[coll]["label"].lower()}: {s}', n, total)
                old = by_slug.get(s)
                if old and not overwrite:
                    made[coll][2] += 1
                    continue
                it = dict(old) if old else blank(coll, login)
                if coll == 'posts':
                    t = parse_time(x.get('createdTime')) or now_utc()
                    meta_title = str(x.get('metaTitle') or '').strip()
                    it.update({'title': str(x.get('title') or s).strip(), 'slug': s, 'excerpt': str(x.get('excerpt') or '').strip()[:2000],
                               'body': clean_html(x.get('html') if isinstance(x.get('html'), str) else ''),
                               'cover': safe_url(str(x.get('cover') or '')) or '', 'featured': bool(x.get('featured')),
                               'categories': [slugify(c) for c in parse_list(x.get('categories')) if slugify(c)],
                               'authors': [slugify(a) for a in parse_list(x.get('authors')) if slugify(a)],
                               'legacyPath': '/' + str(x.get('path') or '').strip('/'),
                               'seo': {**it['seo'], 'title': meta_title if meta_title and meta_title != x.get('title') else '',
                                       'description': str(x.get('metaDescription') or '').strip(), 'keywords': str(x.get('metaKeywords') or '').strip()}})
                    it['tags'] = [k.strip() for k in str(x.get('metaKeywords') or '').split(',') if k.strip()][:6] if not it['tags'] else it['tags']
                    it['publishAt'] = iso(t)
                    if not old:
                        it['createdAt'] = iso(t)
                    it['updatedAt'] = iso(t) if not old else iso()
                else:
                    t = parse_time(x.get('Published On') or x.get('Created On')) or now_utc()
                    body = x.get('Explanation') or ''
                    it.update({'title': str(x.get('Name') or s).strip(), 'slug': s, 'definition': clean_html(x.get('Definition') or ''),
                               'body': clean_html(body if isinstance(body, str) else ''),
                               'seo': {**it['seo'], 'description': str(x.get('Meta description') or '').strip()}})
                    it['publishAt'] = iso(t)
                    if not old:
                        it['createdAt'] = iso(t)
                    it['updatedAt'] = iso(parse_time(x.get('Updated On')) or t) if not old else iso()
                it['status'] = status if not old else it['status']
                it['updatedBy'] = login
                with lock:
                    # one activity entry for the whole import (below), not one per item: the backend directly
                    default_category(coll, it)
                    ctx.store.backend.put(KEYS[coll] + it['id'], it)
                    _items.setdefault(coll, {})[it['id']] = it
                    bump()
                by_slug[s] = it
                made[coll][0 if not old else 1] += 1
        summary_ = (f'Imported {made["posts"][0]} new and {made["posts"][1]} updated posts, {made["glossary"][0]} new and '
                    f'{made["glossary"][1]} updated glossary terms from {path}')
        ctx.store.log('imported', 'blog:import', summary_)
        job.step(f'Imported {made["posts"][0] + made["posts"][1]} posts and {made["glossary"][0] + made["glossary"][1]} glossary terms', total, total)
        return made
    job = ctx.jobs.start('Importing blog content', work, login)
    handler.json({'job': job.id})


# ================================================================ link previews, embeds and snippets for the editor

class _Meta(HTMLParser):
    """The title, description, picture, icon, site name and author a page says about itself."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta, self.title, self.in_title, self.icon = {}, '', False, ''

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or '') for k, v in attrs}
        if tag == 'meta':
            key = (a.get('property') or a.get('name') or '').lower()
            if key and a.get('content') and key not in self.meta:
                self.meta[key] = a['content']
        elif tag == 'title':
            self.in_title = True
        elif tag == 'link' and not self.icon and 'icon' in a.get('rel', '').lower().split() and a.get('href'):
            self.icon = a['href']

    def handle_endtag(self, tag):
        if tag == 'title':
            self.in_title = False

    def handle_data(self, data):
        if self.in_title and len(self.title) < 500:
            self.title += data


def page_meta(text, url):
    m = _Meta()
    try:
        m.feed(text)
    except Exception:
        pass
    g = m.meta.get

    def absolute(v):
        v = urllib.parse.urljoin(url, (v or '').strip()) if v else ''
        return v if re.match(r'^https?://', v) or v.startswith('/') else ''
    clean = lambda v, n: re.sub(r'\s+', ' ', htmllib.unescape(v or '')).strip()[:n]
    host = urllib.parse.urlparse(url).hostname or ''
    return {'title': clean(g('og:title') or g('twitter:title') or m.title, 300) or url,
            'description': clean(g('og:description') or g('twitter:description') or g('description'), 500),
            'thumbnail': absolute(g('og:image') or g('twitter:image') or g('og:image:url')),
            'icon': absolute(m.icon or ('/favicon.ico' if host else '')),
            'publisher': clean(g('og:site_name') or host.removeprefix('www.'), 120),
            'author': clean(g('author') or g('article:author'), 120)}


def _public_ip(host, port):
    """The first address of host, only when every address is on the public internet (never this machine or its network)."""
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    ips = [ipaddress.ip_address(i[4][0].split('%')[0]) for i in infos]
    if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
        raise ValueError('That address is not on the public internet')
    return str(ips[0])


class _PinnedHTTP(http.client.HTTPConnection):
    def __init__(self, host, ip, port, timeout):
        super().__init__(host, port, timeout=timeout)
        self._ip = ip

    def connect(self):
        self.sock = socket.create_connection((self._ip, self.port), self.timeout)


class _PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, ip, port, timeout):
        super().__init__(host, port, timeout=timeout, context=ssl.create_default_context())
        self._ip = ip

    def connect(self):
        sock = socket.create_connection((self._ip, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def fetch_page(url, limit=512 * 1024, timeout=5, hops=3):
    """A web page's HTML for a link preview. Only http(s) on the usual ports, only public addresses (each redirect
    checked again, the connection made to the address that was checked), HTML only, at most `limit` bytes."""
    for _ in range(hops + 1):
        u = urllib.parse.urlsplit(url)
        if u.scheme not in ('http', 'https') or not u.hostname or u.username or u.password:
            raise ValueError('Give a web address that starts with https://')
        port = u.port or (443 if u.scheme == 'https' else 80)
        if port not in (80, 443):
            raise ValueError('That address cannot be previewed')
        ip = _public_ip(u.hostname, port)
        conn = (_PinnedHTTPS if u.scheme == 'https' else _PinnedHTTP)(u.hostname, ip, port, timeout)
        try:
            path = (u.path or '/') + (f'?{u.query}' if u.query else '')
            conn.request('GET', path, headers={'Host': u.netloc, 'User-Agent': 'Mozilla/5.0 (compatible; CMS link preview)',
                                               'Accept': 'text/html,application/xhtml+xml', 'Accept-Language': 'en'})
            r = conn.getresponse()
            if r.status in (301, 302, 303, 307, 308) and r.getheader('Location'):
                url = urllib.parse.urljoin(url, r.getheader('Location'))
                continue
            if r.status != 200:
                raise ValueError(f'The page answered {r.status}')
            ctype = (r.getheader('Content-Type') or '').lower()
            if 'html' not in ctype:
                raise ValueError('That address is not a web page')
            data = r.read(limit)
            m = re.search(r'charset=([\w-]+)', ctype)
            return url, data.decode(m.group(1) if m else 'utf-8', 'replace')
        finally:
            conn.close()
    raise ValueError('Too many redirects')


def own_meta(url):
    """A preview of one of this site's own pages, read from the site itself (posts, resources, terms, then pages)."""
    path = urllib.parse.urlsplit(url).path or '/'
    st = settings()
    for coll in COLLS:
        for it in items(coll):
            if it.get('slug') and url_of(coll, it, st) == path:
                return {'title': it.get('title') or path, 'description': it.get('excerpt') or clip(it.get('definition') or it.get('body'), 200),
                        'thumbnail': it.get('cover') or '', 'icon': '', 'publisher': ctx.settings().get('siteName', ''), 'author': ''}
    rel = urllib.parse.unquote(path).lstrip('/')
    for cand in (rel, rel + 'index.html', rel.rstrip('/') + '.html', rel.rstrip('/') + '/index.html'):
        f = (ctx.SITE / cand).resolve()
        if cand and str(f).startswith(str(ctx.SITE.resolve())) and f.is_file() and f.suffix in ('.html', '.htm'):
            meta = page_meta(f.read_text(encoding='utf-8', errors='replace')[:512 * 1024], path)
            meta['publisher'] = meta['publisher'] or ctx.settings().get('siteName', '')
            return meta
    raise ValueError('There is no page at that address')


def api_oembed(handler, login):
    """An embed card's player (only from the embed hosts), or a bookmark card's preview of a page."""
    q = handler.query()
    url = (q.get('url') or '').strip()[:2000]
    if not url:
        raise ValueError('Give an address')
    if q.get('type') != 'bookmark':
        player = embed_iframe(url)
        if player:
            host = (urllib.parse.urlparse(url).hostname or '').removeprefix('www.')
            video = any(h in host for h in ('youtu', 'vimeo', 'loom'))
            return handler.json({'type': 'video' if video else 'rich', 'url': url, 'html': player, 'title': host,
                                 'provider_name': host, 'metadata': {}})
    if url.startswith('/') and not url.startswith('//'):
        meta = own_meta(url)
    else:
        if not re.match(r'^https?://', url, re.I):
            url = 'https://' + url
        try:
            final, text = fetch_page(url)
        except (OSError, http.client.HTTPException, ssl.SSLError) as e:
            raise ValueError(f'That page could not be read ({e.__class__.__name__})')
        meta = page_meta(text, final)
    return handler.json({'type': 'bookmark', 'url': url, 'metadata': meta})


def api_snippets(handler, login):
    """Reusable groups of blocks for the editor's menu. None until the team saves its own (the editor offers a few then)."""
    handler.json({'snippets': sget('blog/snippets', None)})


def api_snippets_save(handler, login):
    b = handler.body_json()
    if not isinstance(b.get('snippets'), list):
        raise ValueError('Snippets must be a list')        # never wipe the saved ones on a malformed request
    out, seen = [], set()
    for sn in b['snippets'][:100]:
        if not isinstance(sn, dict):
            continue
        name = re.sub(r'\s+', ' ', str(sn.get('name') or '')).strip()[:80]
        value = str(sn.get('value') or '')
        if not name or name.lower() in seen or len(value) > 500_000:
            continue
        try:
            v = json.loads(value)
        except ValueError:
            continue
        if not isinstance(v, dict) or not isinstance(v.get('nodes'), list):
            continue
        seen.add(name.lower())
        out.append({'name': name, 'value': json.dumps(v, ensure_ascii=False, separators=(',', ':'))})
    sput('blog/snippets', out, 'Snippets changed')
    handler.json({'snippets': out})


ROUTES = {
    ('GET', 'blog/items'): ('site.view', wrap(api_items)),
    ('GET', 'blog/item'): ('site.view', wrap(api_item)),
    ('POST', 'blog/item'): ('blog.write', wrap(api_save)),
    ('POST', 'blog/delete'): ('blog.write', wrap(api_delete)),
    ('POST', 'blog/bulk'): ('blog.publish', wrap(api_bulk)),
    ('GET', 'blog/gate-links'): ('site.view', wrap(api_gate_links)),
    ('GET', 'blog/revisions'): ('site.view', wrap(api_revisions)),
    ('GET', 'blog/revision'): ('site.view', wrap(api_revision)),
    ('POST', 'blog/restore'): ('blog.write', wrap(api_restore)),
    ('GET', 'blog/meta'): ('site.view', wrap(api_meta)),
    ('POST', 'blog/settings'): ('blog.manage', wrap(api_settings)),
    ('POST', 'blog/categories'): ('blog.manage', wrap(api_categories)),
    ('POST', 'blog/category'): ('blog.write', wrap(api_category_add)),
    ('GET', 'blog/cats'): ('site.view', wrap(api_cats)),
    ('POST', 'blog/cats/save'): ('blog.manage', wrap(api_cat_save)),
    ('POST', 'blog/cats/reorder'): ('blog.manage', wrap(api_cat_reorder)),
    ('POST', 'blog/cats/merge'): ('blog.manage', wrap(api_cat_merge)),
    ('POST', 'blog/cats/delete'): ('blog.manage', wrap(api_cat_delete)),
    ('POST', 'blog/home'): ('blog.manage', wrap(api_home_save)),
    ('GET', 'blog/home-preview'): ('site.view', wrap(api_home_preview)),
    ('POST', 'blog/authors'): ('blog.manage', wrap(api_authors)),
    ('GET', 'blog/preview'): ('site.view', wrap(api_preview)),
    ('GET', 'blog/design-preview'): ('site.view', wrap(api_design_preview)),
    ('POST', 'blog/publish'): ('blog.publish', wrap(api_publish)),
    ('GET', 'blog/blocks'): ('site.view', wrap(api_blocks)),
    ('GET', 'blog/oembed'): ('blog.write', wrap(api_oembed)),
    ('GET', 'blog/snippets'): ('site.view', wrap(api_snippets)),
    ('POST', 'blog/snippets'): ('blog.write', wrap(api_snippets_save)),
    ('GET', 'blog/import/scan'): ('blog.manage', wrap(api_import_scan)),
    ('POST', 'blog/import'): ('blog.manage', wrap(api_import)),
}


def _media_pattern(rel):
    """An address of the site file rel in a post's fields (/media/a.webp, never /media/a.webp2 or /x/media/a.webp)."""
    return re.compile(r'(?<![\w/.-])/' + re.escape(rel) + r'(?![\w.-])')


def media_uses(rels, ctx_=None):
    """Where the posts, resources, glossary, categories and author profiles show each media file (Media asks before
    a delete or a rename, since these live in records, not in the site's files): {rel: ['Post: Title', ...]}."""
    names = {'posts': 'Post', 'resources': 'Resource', 'glossary': 'Glossary'}
    places = [(f'{names[c]}: {it.get("title") or "Untitled"}', json.dumps(it, ensure_ascii=False)) for c in COLLS for it in items(c)]
    places += [(f'Category: {c["name"]}', c.get('cover') or '') for coll in cats.KEYS for c in cats.listing(coll)]
    places += [(f'Author: {a.get("name") or a.get("slug")}', a.get('avatar') or '') for a in authors()]
    out = {}
    for rel in rels:
        pat = _media_pattern(rel)
        out[rel] = [label for label, text in places if pat.search(text)]
    return out


def on_media_rename(old_rel, new_rel, login, ctx_=None):
    """A media file was renamed: the posts, resources, glossary, categories and authors that show it follow."""
    pat, new = _media_pattern(old_rel), '/' + new_rel
    changed = []
    with lock:
        for coll in COLLS:
            for it in items(coll):
                text = json.dumps(it, ensure_ascii=False)
                if pat.search(text):
                    write_item(coll, json.loads(pat.sub(new, text)), 'Picture renamed')
                    changed.append(f'{COLLS[coll]["one"].capitalize()}: {it.get("title") or "Untitled"}')
        for coll in cats.KEYS:
            lst = cats.listing(coll)
            if any(pat.search(c.get('cover') or '') for c in lst):
                changed += [f'Category: {c["name"]}' for c in lst if pat.search(c.get('cover') or '')]
                cats.save(coll, [dict(c, cover=pat.sub(new, c.get('cover') or '')) for c in lst], 'Picture renamed')
        lst = authors()
        if any(pat.search(a.get('avatar') or '') for a in lst):
            changed += [f'Author: {a.get("name")}' for a in lst if pat.search(a.get('avatar') or '')]
            sput('blog/authors', [dict(a, avatar=pat.sub(new, a.get('avatar') or '')) for a in lst], 'Picture renamed')
    if changed:
        bump()
    return changed


def on_purge(ctx_):
    """Settings > Purge deleted every post: forget the in-memory copies and the built pages."""
    with lock:
        _cache['key'] = None
        _cache['pages'] = {}
        load_all()


def on_rename_user(old, new, ctx_):
    """Someone changed the email they sign in with: their posts, resources and terms, and their author profile, follow."""
    with lock:
        for coll in COLLS:
            for it in items(coll):
                if old in (it.get('createdBy'), it.get('updatedBy')):
                    it = dict(it)
                    for f in ('createdBy', 'updatedBy'):
                        if it.get(f) == old:
                            it[f] = new
                    write_item(coll, it, 'Author email changed')
                    reload_key(KEYS[coll] + it['id'])
        lst = authors()
        if any(a.get('login') == old for a in lst):
            sput('blog/authors', [{**a, 'login': new} if a.get('login') == old else a for a in lst], 'Author email changed')
