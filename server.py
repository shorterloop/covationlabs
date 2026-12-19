#!/usr/bin/env python3
"""Covation Labs CMS (a Shorter Loop company): edit a static website at /admin, publish it as plain files.

    python3 cms/server.py                      start (first run: the site starts from the built-in Starter template)
    python3 cms/server.py adduser NAME|EMAIL   add an admin with a password (or reset one)
    python3 cms/server.py --host 0.0.0.0 --port 8765 --no-browser      on a server

Folders, next to cms/:
    site/        the draft site you edit
    published/   the live site, written by Publish (served at /)
    environments/<id>/   QA, staging, beta...: built like the live site, shown to signed-in people at /env/<id>/
    cms-config.py  how to reach MySQL, and the encryption key (like wp-config.php; never served)
    cms-data/    users, settings, history, components, shared parts, trash, config.json

Only Python's standard library. See cms/README.md.
"""
import base64, datetime, posixpath, getpass, hashlib, hmac, html, io, json, mimetypes, os, pathlib, re, secrets, shlex, shutil, socket, subprocess, sys, threading, time, urllib.parse, urllib.request, webbrowser, zipfile
from html.parser import HTMLParser
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cmsconfig, dbsetup, envfile  # noqa: E402,E401
_HOME = pathlib.Path(os.environ.get('CMS_HOME') or pathlib.Path(__file__).resolve().parent.parent).resolve()
cmsconfig.apply(cmsconfig.location(_HOME))           # like wp-config.php: how to reach MySQL, and the encryption key
if (_HOME / '.env').is_file():                        # older versions kept these in .env: used until moved (below)
    for _k, _v in envfile.parse((_HOME / '.env').read_text(encoding='utf-8', errors='replace')).items():
        os.environ.setdefault(_k, _v)
import apppath, clientip, docsproxy, features, jobs, mailer, r2, social, store, themes  # noqa: E402,E401
mimetypes.add_type('application/wasm', '.wasm')   # the grammar checker in the admin is WebAssembly
mimetypes.add_type('text/markdown', '.md')         # the Markdown copies of pages for AI agents (features/seo.py)
mimetypes.add_type('text/xsl', '.xsl')             # the sitemap's stylesheet

CMS = pathlib.Path(__file__).resolve().parent
HOME = pathlib.Path(os.environ.get('CMS_HOME') or CMS.parent).resolve()
SITE = HOME / 'site'
PUBLISHED = HOME / 'published'
PREVIOUS = HOME / 'published.previous'
ENVS = HOME / 'environments'           # built pre-production environments (noindex), one folder each
ENV_SRC = HOME / 'cms-data' / 'environments'   # what each environment holds, as written: promoting builds from it
PROD = 'production'
DATA = HOME / 'cms-data'
ADMIN = CMS / 'admin'
# FRONT_SITE in cms-config.py: a folder of plain files (the project's own website) served at / on the address the CMS
# runs at. The published site then moves to /preview/ there; the site's own domain still gets the published site.
def front_site():
    f = pathlib.Path(os.environ['CMS_FRONT_SITE']).expanduser() if os.environ.get('CMS_FRONT_SITE') else None
    if f and not f.is_absolute():
        f = CMS / f                     # relative to the folder server.py is in: 'website' is the one in this repository
    return f.resolve() if f and f.is_dir() else None


FRONT = front_site()
PUBLISHED_AT = '/preview/'              # where the published site is, when FRONT has /
TEMPLATES = CMS / 'templates'          # themes that ship with the CMS
THEMES = HOME / 'cms-data' / 'themes'  # themes uploaded in the admin
CONFIG_FILE = cmsconfig.location(HOME)     # like wp-config.php: how to reach MySQL and the encryption key; never served
                                           # (on the host's volume when there is one: it outlives a new deploy)
LEGACY_ENV = HOME / '.env'                 # older versions: the connection, the key and service keys. Moved out at start
DB_KEYS = ('host', 'port', 'name', 'user', 'password', 'prefix', 'socket', 'tls')
LEGACY_DB_FILE = DATA / 'db.json'          # older versions: the connection


def save_config(values):
    """Set CMS_DB_* / CMS_SECRET_KEY / other settings in cms-config.py (owner-only), keeping the rest, then read the
    file back: a value that did not reach the file fails here, not at the next deploy."""
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    cmsconfig.write(CONFIG_FILE, values)
    have = cmsconfig.inside(cmsconfig.read(CONFIG_FILE))
    for k, v in values.items():
        if k in ('CMS_DB_HOST', 'CMS_DB_PORT', 'CMS_DB_SOCKET'):
            continue
        if v is not None and str(v) and have.get(k) != str(v):
            raise ValueError(f'{k} could not be saved in {CONFIG_FILE}. Check that the CMS can write there.')


def move_legacy_files():
    """Older versions kept the connection in cms-data/db.json or .env, and the encryption key in cms-data/secret.key
    or .env. They move into cms-config.py; service keys in .env move into the database (move_env_keys)."""
    if LEGACY_DB_FILE.exists():
        try:
            d = json.loads(LEGACY_DB_FILE.read_text(encoding='utf-8'))
        except ValueError:
            d = None
        if d and d.get('name') and not os.environ.get('CMS_DB_NAME'):
            save_config({'CMS_DB_' + k.upper(): str(d.get(k) or '') for k in DB_KEYS})
        LEGACY_DB_FILE.unlink()
    key_file = DATA / 'secret.key'
    if key_file.exists():
        if not os.environ.get('CMS_SECRET_KEY'):
            save_config({'CMS_SECRET_KEY': key_file.read_text().strip()})
        key_file.unlink()
    if LEGACY_ENV.is_file():
        vals = envfile.parse(LEGACY_ENV.read_text(encoding='utf-8', errors='replace'))
        have = cmsconfig.inside(cmsconfig.read(CONFIG_FILE))
        keep = {k: v for k, v in vals.items() if (k.startswith('CMS_DB_') or k == 'CMS_SECRET_KEY') and v and k not in have}
        if keep:
            save_config(keep)


def platform_db():
    """The connection a host hands the service, used when cms-config.py and CMS_DB_* do not name one: a URL in CMS_DB_URL,
    MYSQL_URL or DATABASE_URL (mysql://user:password@host:port/name), or Railway's MYSQLHOST, MYSQLPORT, MYSQLUSER,
    MYSQLPASSWORD and MYSQLDATABASE. The host keeps these across deploys, so setup is never asked for again."""
    for k in ('CMS_DB_URL', 'MYSQL_URL', 'DATABASE_URL'):
        u = (os.environ.get(k) or '').strip()
        if u.startswith(('mysql://', 'mysql2://')):
            p = urllib.parse.urlsplit(u)
            q = urllib.parse.parse_qs(p.query)
            return {'host': p.hostname or '', 'port': str(p.port or ''), 'user': urllib.parse.unquote(p.username or ''),
                    'password': urllib.parse.unquote(p.password or ''), 'name': urllib.parse.unquote(p.path.lstrip('/')),
                    'tls': (q.get('ssl-mode') or q.get('sslmode') or [''])[0].lower()}
    if os.environ.get('MYSQLHOST') and os.environ.get('MYSQLDATABASE'):
        return {'host': os.environ['MYSQLHOST'], 'port': os.environ.get('MYSQLPORT', ''), 'user': os.environ.get('MYSQLUSER', ''),
                'password': os.environ.get('MYSQLPASSWORD', ''), 'name': os.environ['MYSQLDATABASE']}
    return {}


def db_settings():
    """MySQL connection settings (cms-config.py, or CMS_DB_* in the environment, or the host's own MYSQL_URL); None until
    the database is set up. CMS_DB_* win over the host's values one by one, so CMS_DB_NAME can pick another database."""
    d = {k: os.environ.get('CMS_DB_' + k.upper(), '') for k in DB_KEYS}
    host = platform_db()
    if host and not d['user']:                  # no connection of its own: the host's; CMS_DB_NAME and CMS_DB_PREFIX may pick
        d = {**{k: host.get(k, '') for k in DB_KEYS}, 'name': d['name'] or host.get('name', ''), 'prefix': d['prefix'] or 'cms_'}
        if d['tls'] not in ('', 'off', 'preferred', 'required', 'verify'):
            d['tls'] = ''
    if d['name'] and not d['port'] and not d['socket']:
        d['port'] = '3306'
    return d if d['name'] else None


SETUP_DB = {}    # the configured connection (no password), when its database is missing: setup asks for it again


def open_store():
    """Open the database cms-config.py names. When it does not exist (dropped, or never made), the CMS starts without one and
    never creates it on its own: /admin asks for the database (filled in from cms-config.py), and Connect there creates it
    and its tables. Any other failure stops the start, with what to check."""
    cfg = db_settings()
    if not cfg:
        return store.init(DATA, None)
    try:
        return store.init(DATA, cfg)
    except dbsetup.mysql.Error as e:
        if getattr(e, 'code', 0) != 1049:
            sys.exit(f'Cannot open the database {cfg["name"]}: {dbsetup.failure(cfg, e)["message"]}\n'
                     f'Check the settings in {CONFIG_FILE}.')
    print(f'There is no database called {cfg["name"]}. Open /admin to enter the database to use.')
    host = cfg['host'] or 'localhost'
    if cfg['socket']:
        host += ':' + cfg['socket']
    elif cfg['port'] and cfg['port'] != '3306':
        host += ':' + cfg['port']
    SETUP_DB.update(name=cfg['name'], user=cfg['user'], host=host, prefix=cfg['prefix'] or 'cms_')
    return store.init(DATA, None)


# The settings of cms-config.py other than the connection are kept in the database too ('cms-config'), so a host whose
# disk is emptied on every deploy keeps them. The encryption key is stored sealed with a key made from the database
# password, which is not in the database: a copy of the database alone cannot open the saved keys.
DB_CONFIG = ('CMS_SECRET_KEY', 'CMS_FRONT_SITE', 'CMS_ADMIN_PATH', 'CMS_TRUST_PROXY', 'CMS_DOCS_ORIGIN', 'CMS_DOCS_PATH', 'CMS_FILES_IN_DB')


def _config_seal():
    cfg = db_settings() or {}
    return hmac.new(('cms-config:' + (cfg.get('password') or '')).encode(), (cfg.get('user') or '').encode(), hashlib.sha256).digest()


def config_to_db():
    """Save the settings this process runs with into the database, when they differ from what it holds."""
    if not store.backend or store.backend.name != 'mysql':
        return
    saved = store.backend.get('cms-config') or {}
    out = dict(saved)
    for k in DB_CONFIG:
        cur = os.environ.get(k, '')
        if not cur:
            continue
        if k == 'CMS_SECRET_KEY':
            try:
                same = saved.get(k) and store.decrypt(saved[k], _config_seal()) == cur
            except (ValueError, TypeError):
                same = False
            if not same:
                out[k] = store.encrypt(cur, _config_seal())
        elif saved.get(k) != cur:
            out[k] = cur
    if out != saved:
        store.backend.put('cms-config', out)


def config_from_db():
    """Take the settings saved in the database that this process was not given (cms-config.py and the environment win)."""
    global FRONT
    if not store.backend or store.backend.name != 'mysql':
        return
    saved = store.backend.get('cms-config') or {}
    admin_path = os.environ.get('CMS_ADMIN_PATH', '')
    for k in DB_CONFIG:
        v = saved.get(k)
        if not v or os.environ.get(k):
            continue
        if k == 'CMS_SECRET_KEY':
            try:
                v = store.decrypt(v, _config_seal())
            except (ValueError, TypeError):
                print('The encryption key saved in the database could not be opened: the database password changed. '
                      'Set CMS_SECRET_KEY, or enter the saved keys again.', flush=True)
                continue
        os.environ[k] = str(v)
    if os.environ.get('CMS_ADMIN_PATH', '') != admin_path:
        import importlib
        importlib.reload(apppath)
    FRONT = front_site()
    config_to_db()                                  # an earlier install, or values from cms-config.py: into the database


def save_secret_key(key):
    save_config({'CMS_SECRET_KEY': key})
    config_to_db()


RAILWAY_VARS = ('RAILWAY_PROJECT_ID', 'RAILWAY_SERVICE_ID', 'RAILWAY_ENVIRONMENT_ID', 'RAILWAY_ENVIRONMENT',
                'RAILWAY_ENVIRONMENT_NAME', 'RAILWAY_DEPLOYMENT_ID', 'RAILWAY_REPLICA_ID')


def wiping_host():
    """The host's name when it empties the server's disk on every deploy."""
    if any(os.environ.get(k) for k in RAILWAY_VARS):
        return 'Railway'
    return 'Render' if os.environ.get('RENDER') else ''


def config_kept():
    """Where the connection lives, and so whether the next deploy finds it: variables (the host's own), volume (the
    file on the host's volume), file (CMS_CONFIG_FILE), disk (the file on a disk that stays), lost (the file on a disk
    the host empties on every deploy)."""
    if platform_db() or os.environ.get('CMS_DB_NAME') and not cmsconfig.read(CONFIG_FILE).get('DB_NAME'):
        return 'variables'
    if os.environ.get('CMS_CONFIG_FILE'):
        return 'file'
    if any(os.environ.get(k) for k in cmsconfig.VOLUME_VARS):
        return 'volume'
    return 'lost' if wiping_host() else 'disk'


def keep_warning():
    """On a host that empties the disk on every deploy, with no volume and no connection of its own: what is entered in
    setup would be lost at the next deploy. Says how to keep it."""
    on = wiping_host()
    if config_kept() != 'lost':
        return ''
    how = ('add a Volume to this service (Settings › Volumes, mounted at /data) and redeploy' if on == 'Railway'
           else 'add a Disk to this service and set CMS_VOLUME to its mount path')
    return (f'{on} empties this server\'s disk on every deploy, so the database details entered here would be lost. '
            f'First {how}: the CMS then keeps them there and reads them back after every restart.')


def files_to_db(replace=False):
    """The site's files in MySQL too, restored when the disk is empty (filestore.py). replace: the database's files win."""
    if store.backend and store.backend.name == 'mysql':
        import filestore
        filestore.start(store.backend, HOME, [SITE, PUBLISHED, PREVIOUS, ENVS, DATA], skip=[DATA / 'cache'], replace=replace)


def adopt_saved_key(backend):
    """Setup took a database that already holds a site: its saved keys (Claude, mail...) were encrypted with the key it
    keeps, sealed, in its cms-config record. That key is used, unless the key this process has is the one that opens them."""
    sealed = (backend.get('cms-config') or {}).get('CMS_SECRET_KEY')
    if not sealed:
        return
    try:
        key = store.decrypt(sealed, _config_seal())
    except (ValueError, TypeError):
        print('The encryption key saved in the database could not be opened: the database password changed. '
              'Enter the saved keys again.', flush=True)
        return
    cur = os.environ.get('CMS_SECRET_KEY', '').strip()
    if cur == key:
        return
    rows = [r['value'] for r in backend.secrets().values() if r.get('value')]

    def opens(k):
        try:
            store.decrypt(rows[0], bytes.fromhex(k))
            return True
        except (ValueError, TypeError):
            return False
    if cur and rows and opens(cur) and not opens(key):
        return
    save_config({'CMS_SECRET_KEY': key})


move_legacy_files()
store.SAVE_KEY = save_secret_key
open_store()
config_from_db()
READY = threading.Event()               # set once the files are back and the site is ready; until then: the starting page
if __name__ != '__main__':              # imported (tests, tools): ready at once. Run as the server: main() opens the port
    files_to_db()                       # first, then brings the files back while answering "starting"
    READY.set()
envfile.LOOKUP = store.secret

TEXT_EXT = {'.html', '.htm', '.css', '.js', '.json', '.svg', '.txt', '.xml', '.md', '.webmanifest'}
PAGE_EXT = {'.html', '.htm'}
MEDIA_EXT = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.avif', '.svg', '.ico',
             '.mp4', '.webm', '.mov', '.mp3', '.wav', '.pdf'}
MAX_UPLOAD = 300 * 1024 * 1024
SESSION_HOURS = 12
KEEP_VERSIONS = 100
ROLES = ('owner', 'admin', 'designer', 'editor', 'author', 'reviewer')
ROLE_INFO = {
    'owner': ('Owner', 'Everything, including people and settings. Only an owner can make another owner.'),
    'admin': ('Admin', 'Everything: people, settings, themes, code, and putting changes live.'),
    'designer': ('Designer', 'Design, pages, blocks, themes and code. Publishes to the first environment.'),
    'editor': ('Editor', 'Pages, blog, media, forms and SEO. Publishes and moves changes between test environments.'),
    'author': ('Author', 'Writes blog posts and uploads pictures. An editor reviews and publishes them.'),
    'reviewer': ('Reviewer', 'Looks at drafts, previews and environments, and reads form entries. Changes nothing.'),
}
CORE_PERMS = {
    'site.view': 'Open the admin, previews and test environments',
    'pages.edit': 'Edit pages and shared parts', 'pages.manage': 'Create, rename and delete pages',
    'media.manage': 'Upload, edit and delete media', 'blocks.manage': 'Save and delete blocks',
    'parts.manage': 'Stop sharing a shared part', 'design.view': 'See the design settings and the block library', 'design.edit': 'Change colours, fonts and other design settings',
    'code.edit': 'Edit raw files (HTML, CSS, JavaScript)', 'themes.manage': 'Upload, preview and switch themes',
    'publish': 'Publish drafts to the first environment', 'publish.any': 'Publish drafts straight to any environment',
    'promote': 'Move changes from one test environment to the next', 'promote.production': 'Put changes live, and go back',
    'users.manage': 'Invite people and change roles', 'settings.manage': 'Change site settings, domains and environments',
    'ai.use': 'Use the AI assistant',
}
_EVERYTHING = '*'
CORE_ROLE_PERMS = {
    'owner': {_EVERYTHING}, 'admin': {_EVERYTHING},
    'designer': {'site.view', 'pages.edit', 'pages.manage', 'media.manage', 'blocks.manage', 'parts.manage', 'design.view', 'design.edit',
                 'code.edit', 'themes.manage', 'publish', 'ai.use'},
    'editor': {'site.view', 'pages.edit', 'pages.manage', 'media.manage', 'blocks.manage', 'design.view', 'design.edit', 'publish', 'promote', 'ai.use'},
    'author': {'site.view', 'media.manage', 'ai.use'},
    'reviewer': {'site.view', 'design.view'},             # reads everything; authors only write posts
}
GENERATED = ('CNAME', 'sitemap.xml', 'robots.txt')   # written by Publish, not edited in site/
ENV_MARK = '<meta name="robots" content="noindex, nofollow" data-cms-env>'
# Crawlers that collect pages to train AI models. Answer engines that fetch a page to cite it in an answer
# (OAI-SearchBot, ChatGPT-User, PerplexityBot, Claude-SearchBot, Claude-User) are not on this list: blocking
# them would keep the site out of AI answers.
AI_BOTS = ('GPTBot', 'ClaudeBot', 'Claude-Web', 'anthropic-ai', 'CCBot', 'Google-Extended', 'Applebot-Extended',
           'Bytespider', 'meta-externalagent', 'FacebookBot', 'cohere-ai', 'cohere-training-data-crawler', 'Diffbot',
           'Omgilibot', 'ImagesiftBot', 'Timpibot', 'AI2Bot', 'PanguBot')

lock = threading.RLock()
sessions = {}         # token -> {'user', 'expires'}
failed_logins = {}    # ip -> (count, locked_until)


# ================================================================ helpers

def now():
    return datetime.datetime.now()


def stamp(t=None):
    return (t or now()).isoformat(timespec='seconds')


def mtime(p):
    return stamp(datetime.datetime.fromtimestamp(p.stat().st_mtime))


def slug(text):
    return re.sub(r'[^a-z0-9]+', '-', str(text).lower()).strip('-')[:60] or 'item'


NOT_STORED = ('themes/', 'trash/', 'environments/', 'history/', 'db.json')   # files on disk, never in the store


def store_key(p):
    """The store key for a JSON file under cms-data/ (users.json -> 'users'), or None for any other file."""
    try:
        rel = pathlib.Path(p).resolve().relative_to(DATA.resolve()).as_posix()
    except ValueError:
        return None
    if not rel.endswith('.json') or rel.startswith(NOT_STORED) or '/.' in '/' + rel:
        return None
    return rel[:-5]


def load_json(p, default):
    key = store_key(p) if store.backend else None
    if key:
        return store.get(key, default)
    try:
        return json.loads(p.read_text(encoding='utf-8'))
    except (FileNotFoundError, ValueError):
        return default


def save_json(p, data):
    key = store_key(p) if store.backend else None
    if key:
        return store.put(key, data)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + '.tmp')
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
    tmp.replace(p)


def read(p):
    return p.read_text(encoding='utf-8', errors='replace')


def digest(p):
    return hashlib.sha1(p.read_bytes()).hexdigest()


def hidden(rel):
    return any(x.startswith('.') for x in pathlib.PurePosixPath(rel).parts)


def rel_of(p, base=None):
    return p.relative_to(base or SITE).as_posix()


def site_path(rel, exts=None, base=None):
    """A file inside the draft site that the admin may touch, or None."""
    base = base or SITE
    rel = urllib.parse.unquote(str(rel or '')).replace('\\', '/').lstrip('/')
    if exts and '.html' in exts:
        rel = page_rel(rel, base)
    if not rel or '\x00' in rel or hidden(rel):
        return None
    p = (base / rel).resolve()
    if base not in p.parents:
        return None
    if exts and p.suffix.lower() not in exts:
        return None
    return p


def page_rel(rel, base=None):
    """A page's file from the address people see: '' or '/' is index.html, 'about' is about.html
    (or about/index.html when that is the file), 'docs/' is docs/index.html. A path with an extension is kept."""
    base = base or SITE
    rel = str(rel or '').strip().lstrip('/')
    last = rel.rstrip('/').rsplit('/', 1)[-1]
    if '.' in last:
        return rel
    if not rel or rel.endswith('/'):
        return rel + 'index.html'
    if not (base / (rel + '.html')).is_file() and (base / rel / 'index.html').is_file():
        return rel + '/index.html'
    return rel + '.html'


def walk(base, exts=None):
    out = []
    if not base.exists():
        return out
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(n for n in dirnames if not n.startswith('.'))
        for f in sorted(filenames):
            p = pathlib.Path(dirpath) / f
            if not f.startswith('.') and (exts is None or p.suffix.lower() in exts):
                out.append(p)
    return out


def config():
    """Operator settings, edited on the server only (never through the web): cms-data/config.json."""
    c = load_json(DATA / 'config.json', {})
    g = c.setdefault('google', {})
    g['clientId'] = envfile.get('GOOGLE_CLIENT_ID') or g.get('clientId', '')
    g['clientSecret'] = envfile.get('GOOGLE_CLIENT_SECRET') or g.get('clientSecret', '')
    g.setdefault('allowedDomains', [])
    g.setdefault('allowedEmails', [])
    g.setdefault('newUserRole', 'editor')
    c.setdefault('passwordLogin', True)
    c.setdefault('publicUrl', '')
    c.setdefault('publish', {}).setdefault('command', '')
    c['publish'].setdefault('stagingCommand', '')
    return c


# Keys and connection details people can save in Settings → Integrations. Saved ones live in the database (encrypted)
# and win over the server's environment. (group, name, label, secret, hint, choices)
KEYS = [
    ('email', 'EMAIL_PROVIDER', 'Provider', False, '', ['zepto', 'sendgrid']),
    ('email', 'ZEPTO_API_KEY', 'ZeptoMail send mail token', True, 'ZeptoMail › Mail Agents › SMTP/API › Send Mail token', None),
    ('email', 'ZEPTO_HOST', 'ZeptoMail region', False, '', ['api.zeptomail.in', 'api.zeptomail.com', 'api.zeptomail.eu', 'api.zeptomail.com.au', 'api.zeptomail.jp', 'api.zeptomail.ca', 'api.zeptomail.sa', 'api.zeptomail.com.cn']),
    ('email', 'SENDGRID_API_KEY', 'SendGrid API key', True, 'SendGrid › Settings › API Keys (Mail Send permission)', None),
    ('email', 'EMAIL_FROM', 'From address', False, 'An address on a domain verified with the provider', None),
    ('email', 'EMAIL_FROM_NAME', 'From name', False, '', None),
    ('r2', 'R2_ENDPOINT', 'S3 API endpoint', False, 'https://<account id>.r2.cloudflarestorage.com', None),
    ('r2', 'R2_BUCKET', 'Bucket', False, '', None),
    ('r2', 'R2_ACCESS_KEY_ID', 'Access key ID', True, 'Cloudflare › R2 › Manage API tokens (Object Read & Write on the bucket)', None),
    ('r2', 'R2_SECRET_ACCESS_KEY', 'Secret access key', True, '', None),
    ('r2', 'R2_PUBLIC_BASE_URL', 'Public address of the bucket', False, 'https://media.example.com (optional)', None),
    ('r2', 'R2_SITE_PREFIX', 'Folder for the site', False, 'Each environment goes in <folder>/<environment>/', None),
    ('storage', 'MEDIA_PROVIDER', 'Where media is stored', False, '', ['r2', 's3', 's3compat', 'bunny']),
    ('storage', 'MEDIA_ENDPOINT', 'S3 API endpoint, or the Bunny storage region', False, '', None),
    ('storage', 'MEDIA_REGION', 'Region', False, '', None),
    ('storage', 'MEDIA_BUCKET', 'Bucket, or the Bunny storage zone', False, '', None),
    ('storage', 'MEDIA_ACCESS_KEY_ID', 'Access key ID', True, '', None),
    ('storage', 'MEDIA_SECRET', 'Secret access key, or the Bunny storage zone password', True, '', None),
    ('storage', 'MEDIA_PUBLIC_URL', 'Public address of the files', False, 'https://media.example.com', None),
    ('storage', 'MEDIA_FOLDER', 'Folder in the bucket', False, '', None),
    ('ai', 'ANTHROPIC_API_KEY', 'Claude API key', True, 'console.anthropic.com › API keys', None),
    ('ai', 'ANTHROPIC_MODEL', 'Model', False, '', ['claude-sonnet-5-5', 'claude-opus-5-5', 'claude-haiku-5-5', 'claude-fable-5-2']),
    ('google', 'GOOGLE_CLIENT_ID', 'OAuth client ID', False, '…apps.googleusercontent.com', None),
    ('google', 'GOOGLE_CLIENT_SECRET', 'OAuth client secret', True, '', None),
    ('other', 'TURNSTILE_SECRET', 'Cloudflare Turnstile secret (form spam check)', True, '', None),
    ('other', 'PAGESPEED_API_KEY', 'PageSpeed Insights API key', True, 'Optional: more PageSpeed checks per day', None),
    ('other', 'BING_WEBMASTER_API_KEY', 'Bing Webmaster Tools API key', True, 'Bing Webmaster Tools › Settings › API access', None),
]
KEY_NAMES = {k[1] for k in KEYS}


def move_env_keys():
    """Service keys from an older version's .env go into the database, encrypted; any other line into cms-config.py.
    The .env file is deleted once every key reads back from the database. Until the site has a database, it stays."""
    if not LEGACY_ENV.is_file() or store.backend.name != 'mysql':
        return
    vals = envfile.parse(LEGACY_ENV.read_text(encoding='utf-8', errors='replace'))
    saved = store.secret_status()
    keys = {k: v.strip() for k, v in vals.items() if k in KEY_NAMES and v.strip()}
    for k, v in keys.items():
        if k not in saved:                          # a key saved in Settings already wins
            store.set_secret(k, v)
    if any(store.secret(k) is None for k in keys):
        return                                      # something did not save: keep .env, try again next start
    other = {k: v for k, v in vals.items() if k not in KEY_NAMES and not k.startswith('CMS_DB_') and k != 'CMS_SECRET_KEY'}
    have = cmsconfig.inside(cmsconfig.read(CONFIG_FILE))
    if any(k not in have for k in other):
        save_config({k: v for k, v in other.items() if k not in have})
    LEGACY_ENV.unlink()
    store.log('moved keys', 'database', f'Moved {len(keys)} keys from .env into the database' if keys else 'Removed the old .env file')


move_env_keys()
SETUP_CODE = secrets.token_hex(3).upper()      # printed in the terminal; the web setup asks for it from other machines


def key_status():
    saved = store.secret_status()
    out = []
    for group, name, label, secret, hint, choices in KEYS:
        s = saved.get(name)
        env_value = os.environ.get(name, '').strip()
        source = 'saved' if s else 'environment' if env_value else ''
        row = {'group': group, 'name': name, 'label': label, 'secret': secret, 'hint': hint, 'choices': choices, 'source': source}
        if source and secret:
            row['last4'] = (s or {}).get('last4') if s else (env_value[-4:] if len(env_value) > 8 else '')
        elif source:
            row['value'] = envfile.get(name)
        if s:
            row['updated'], row['by'] = s.get('updated'), s.get('by')
            row['unreadable'] = store.secret_unreadable(name)   # saved under an encryption key this server no longer has
        out.append(row)
    return out


def default_config():
    return {
        'publicUrl': '',
        'passwordLogin': True,
        'google': {'clientId': '', 'clientSecret': '', 'allowedDomains': [], 'allowedEmails': [], 'newUserRole': 'editor'},
        'publish': {'command': '', 'stagingCommand': ''},
    }


def settings():
    s = {'siteName': 'My website', 'siteUrl': '', 'template': '', 'customDomain': '', 'cnameTarget': '',
         'adminOffCustomDomain': False, 'siteLogo': '', 'environments': [], 'liveIndexing': True, 'blockAiBots': False, 'r2Upload': True, 'cleanUrls': True, 'language': '', 'social': {}, 'socialHideMissing': False,
         **features.settings_defaults(), **load_json(DATA / 'settings.json', {})}
    legacy_logo = s.pop('adminLogo', '')                           # the logo was briefly the admin's own
    if legacy_logo and not s.get('siteLogo'):
        s['siteLogo'] = legacy_logo
    if s.pop('staging', False) and not s['environments']:          # staging from an earlier version
        s['environments'] = [{'id': 'staging', 'name': 'Staging'}]
    s['adminOffCustomDomain'] = True       # the custom domain only ever serves the static site; an old False is ignored
    s['liveUrl'] = (f"https://{s['customDomain']}" if s['customDomain'] else '') or s['siteUrl'].rstrip('/')   # the primary domain
    # where "View the live site" goes: the domain, else the host's own address (<project>.pages.dev), else this server
    s['viewUrl'] = s['liveUrl'] or (f"https://{s['cnameTarget']}" if s.get('cnameTarget') else '') or (PUBLISHED_AT if FRONT else '/')
    return s


DOMAIN = re.compile(r'^(?=.{1,253}$)(?!-)[a-z0-9-]{1,63}(?<!-)(\.(?!-)[a-z0-9-]{1,63}(?<!-))+$')


def clean_domain(text):
    d = re.sub(r'^https?://', '', str(text or '').strip().lower()).split('/')[0].split(':')[0].rstrip('.')
    if d and not DOMAIN.match(d):
        raise ValueError(f'{d} is not a domain name. Write it like www.example.com')
    return d


# ================================================================ version history and trash

def history_dir(rel):
    return DATA / 'history' / rel.replace('/', '__')


def keep_version(p, user, note=''):
    if not p.exists():
        return
    d = history_dir(rel_of(p))
    d.mkdir(parents=True, exist_ok=True)
    name = f'{now().strftime("%Y%m%d-%H%M%S-%f")}__{slug(user)}__{slug(note) if note else "edit"}{p.suffix}'
    shutil.copy2(p, d / name)
    for old in sorted(d.iterdir())[:-KEEP_VERSIONS]:
        old.unlink()
    return name


def write_text(p, text, user, note=''):
    with lock:
        existed = p.exists()
        if existed and read(p) == text:
            return
        version = keep_version(p, user, note)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding='utf-8')
    rel = rel_of(p)
    store.log('edited' if existed else 'created', 'file:' + rel, f'{"Edited" if existed else "Created"} {rel}' + (f' ({note})' if note else ''),
              revertible=bool(version), version=version, coalesce=True)


def revert_file(entry, user):
    """Undo a change to a page or file: put back the copy kept just before it."""
    rel = entry['target'][5:]
    p, version = site_path(rel), entry.get('version')
    src = history_dir(rel) / version if version else None
    if not p or not src or not src.is_file():
        raise ValueError('The earlier version of this file is no longer kept')
    write_text(p, read(src), user, f'went back to before change #{entry["id"]}')


store.REVERTERS['file:'] = revert_file


def versions(rel):
    d = history_dir(rel)
    out = []
    try:                                         # the file name keeps a slug of the person; show their sign-in name again
        people = {slug(login): login for login in users()}
    except Exception:
        people = {}
    for f in sorted(d.iterdir(), reverse=True) if d.exists() else []:
        bits = f.stem.split('__')
        try:
            t = datetime.datetime.strptime(bits[0], '%Y%m%d-%H%M%S-%f')
        except ValueError:
            continue
        who = bits[1] if len(bits) > 1 else ''
        out.append({'id': f.name, 'time': stamp(t), 'user': people.get(who, who),
                    'note': bits[2].replace('-', ' ') if len(bits) > 2 else '', 'size': f.stat().st_size})
    return out


def to_trash(p, kind):
    d = DATA / 'trash' / kind
    d.mkdir(parents=True, exist_ok=True)
    shutil.move(str(p), d / f'{now().strftime("%Y%m%d-%H%M%S")}__{rel_of(p).replace("/", "__")}')


# ================================================================ shared parts

VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}


class PartFinder(HTMLParser):
    """Finds the exact text of every element marked data-part="name"."""

    def __init__(self, text):
        super().__init__(convert_charrefs=False)
        self.text = text
        self.starts = [0] + [m.end() for m in re.finditer('\n', text)]
        self.open, self.found = [], {}
        self.feed(text)
        self.close()

    def at(self):
        line, col = self.getpos()
        return self.starts[line - 1] + col

    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            return
        for o in self.open:
            if o['tag'] == tag:
                o['depth'] += 1
        name = dict(attrs).get('data-part')
        if name and name not in self.found and all(o['name'] != name for o in self.open):
            self.open.append({'name': name, 'tag': tag, 'depth': 1, 'start': self.at()})

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        pos = self.at()
        for o in list(self.open):
            if o['tag'] == tag:
                o['depth'] -= 1
                if o['depth'] == 0:
                    self.found[o['name']] = (o['start'], self.text.find('>', pos) + 1)
                    self.open.remove(o)


def find_parts(text):
    try:
        return PartFinder(text).found
    except Exception:
        return {}


def part_file(name):
    return DATA / 'parts' / f'{slug(name)}.html'


def pages():
    return walk(SITE, PAGE_EXT)


def fill_parts(text):
    """Put the current version of each shared part into a page (used for new pages)."""
    for name in sorted(find_parts(text), key=lambda n: -find_parts(text)[n][0]):
        f = part_file(name)
        if f.exists():
            s, e = find_parts(text)[name]
            text = text[:s] + read(f) + text[e:]
    return text


_PLAIN_ENTITY = re.compile(r'&(?!(?:lt|gt|amp|quot|apos|#0*60|#0*62|#0*38|#0*34|#0*39|#x0*3c|#x0*3e|#x0*26|#x0*22|#x0*27);)(#?\w+);', re.I)


def same_markup(a, b):
    """The same part once entities that only spell a character are read (&copy; and ©), so the editor writing a
    character where the file had its entity is not a change to copy to every page. &lt; &gt; &amp; &quot; still count."""
    plain = lambda t: _PLAIN_ENTITY.sub(lambda m: html.unescape(m.group(0)), t)
    return a == b or plain(a) == plain(b)


def sync_parts(rel, text, user):
    """Store the shared parts of a saved page and copy them into every other page that uses them."""
    updated = set()
    for name, (s, e) in find_parts(text).items():
        outer = text[s:e]
        f = part_file(name)
        if f.exists() and same_markup(read(f), outer):
            continue
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(outer, encoding='utf-8')
        for p in pages():
            if rel_of(p) == rel:
                continue
            t = read(p)
            found = find_parts(t).get(name)
            if found and not same_markup(t[found[0]:found[1]], outer):
                write_text(p, t[:found[0]] + outer + t[found[1]:], user, f'shared {name} updated')
                updated.add(rel_of(p))
    return sorted(updated)


# ================================================================ pages, media, template

def page_info(p):
    t = read(p)
    m = re.search(r'<title[^>]*>(.*?)</title>', t, re.S | re.I)
    return {'path': rel_of(p), 'title': re.sub(r'\s+', ' ', m.group(1)).strip() if m else '',
            'size': p.stat().st_size, 'modified': mtime(p), 'parts': sorted(find_parts(t)),
            'noindex': bool(re.search(r'<meta[^>]+name=["\']robots["\'][^>]*noindex', t, re.I)),
            'url': page_url(rel_of(p))}


URL_FORM = None      # features/urls.py sets it: the trailing-slash setting ('/about/' by default, or '/about')


def page_url(rel):
    """The address of a page: /about/ for about.html (clean addresses, the default), / for index.html."""
    if rel == 'index.html' or rel.endswith('/index.html'):
        u = '/' + rel[:-len('index.html')]
    elif clean_urls() and rel.endswith(('.html', '.htm')) and posixpath.basename(rel) != '404.html':
        u = '/' + rel.rsplit('.', 1)[0] + '/'
    else:
        return '/' + rel
    return URL_FORM(u, rel) if URL_FORM else u


def clean_urls():
    """Pages are always published at addresses without .html (about.html is served at /about/)."""
    return True


LINK_ATTR = re.compile(r'(\s(?:href|action|content|src)\s*=\s*)(["\'])(.*?)\2', re.I | re.S)
CONTENT_LINK = re.compile(r'^(?:[a-z][a-z0-9+.-]*://|/|\.{1,2}/|[\w.-]+(?:/[\w.-]+)*\.(?:html?|png|jpe?g|gif|webp|avif|svg|ico|pdf|mp4|webm)(?:[?#]\S*)?$)', re.I)
CSS_URL = re.compile(r'url\((["\']?)(?![a-z][a-z0-9+.-]*:|//|/|#|data:)([^"\')]+)\1\)', re.I)
STUB = ('<!doctype html><html><head><meta charset="utf-8"><title>Moved</title><meta name="robots" content="noindex">'
        '<link rel="canonical" href="{url}"><meta http-equiv="refresh" content="0; url={url}"></head>'
        '<body><a href="{url}">{url}</a></body></html>\n')


def clean_build(folder):
    """Pages without .html: about.html moves to about/index.html, served at /about/. Links to pages follow,
    relative addresses in moved pages still point at the same files, and about.html stays as a redirect."""
    if not clean_urls():
        return
    pages_ = {rel_of(p, folder) for p in walk(folder, PAGE_EXT)}
    moved = {}
    for rel in pages_:
        name = posixpath.basename(rel)
        stem = rel.rsplit('.', 1)[0]
        if name.split('.')[0] == 'index' or name == '404.html' or stem + '/index.html' in pages_ or (folder / stem).is_file():
            continue
        moved[rel] = stem + '/index.html'
    if not moved:
        return
    live = settings()['liveUrl']

    def link(url, base_rel):
        raw = url
        u = url.strip()
        if not u or u[0] in '#?' or re.match(r'^(mailto|tel|javascript|data):', u, re.I):
            return raw
        pre = ''
        if live and (u == live or u.startswith(live + '/')):
            pre, u = live, u[len(live):] or '/'
        elif re.match(r'^[a-z][a-z0-9+.-]*:|^//', u, re.I):
            return raw
        m = re.match(r'^([^?#]*)(.*)$', u, re.S)
        path, tail = m.group(1), m.group(2)
        if path.startswith('/'):
            resolved = posixpath.normpath(path.lstrip('/')) if path.strip('/') else 'index.html'
        else:
            resolved = posixpath.normpath(posixpath.join(posixpath.dirname(base_rel), path))
        if resolved.startswith('..'):
            return raw
        if resolved in moved or (resolved in pages_ and posixpath.basename(resolved) == 'index.html' and posixpath.basename(path) == 'index.html'):
            return pre + page_url(resolved) + tail
        if base_rel in moved and not path.startswith('/') and not pre:
            return '/' + resolved + tail             # the page moved one folder down: keep pointing at the same file
        return raw

    for p in walk(folder, PAGE_EXT):
        rel = rel_of(p, folder)
        text = read(p)
        # content="…" is a link only when it reads as one (og:url, og:image): never a description, a title or "website"
        new = LINK_ATTR.sub(lambda m: m.group(0) if m.group(1).strip().lower().startswith('content') and not CONTENT_LINK.match(m.group(3).strip())
                            else m.group(1) + m.group(2) + link(m.group(3), rel) + m.group(2), text)
        if rel in moved:
            new = themes.absolutize(new, rel, folder)
            base = posixpath.dirname(rel)
            new = CSS_URL.sub(lambda m: f'url({m.group(1)}/{posixpath.normpath(posixpath.join(base, m.group(2)))}{m.group(1)})', new)
        if new != text:
            p.write_text(new, encoding='utf-8')
    for rel, dest in moved.items():
        (folder / dest).parent.mkdir(parents=True, exist_ok=True)
        (folder / rel).rename(folder / dest)
        (folder / rel).write_text(STUB.format(url=page_url(rel)), encoding='utf-8')


def media_kind(ext):
    ext = ext.lower()
    if ext in {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.avif', '.svg', '.ico'}:
        return 'image'
    if ext in {'.mp4', '.webm', '.mov'}:
        return 'video'
    if ext in {'.mp3', '.wav'}:
        return 'audio'
    return 'file'


def template_dir(name=None):
    name = name or settings().get('template')
    if not name:
        return None
    for base in (THEMES, TEMPLATES):
        d = base / slug(name)
        if d.is_dir() and theme_meta(d) is not None:
            return d
    return None


def theme_meta(d):
    """A theme's details (name, layouts, block styles…). Uploaded themes keep them in the database, record
    theme-meta/<id>; the built-in templates carry template.json as part of the CMS's own code."""
    d = pathlib.Path(d)
    f = d / 'template.json'
    if d.parent.resolve() != THEMES.resolve():
        return load_json(f, None) if f.is_file() else None
    m = store.get('theme-meta/' + d.name, None)
    if f.is_file():                     # just unpacked, or uploaded by an older version: into the database
        try:
            m = json.loads(f.read_text(encoding='utf-8'))
        except ValueError:
            m = m or {}
        store.put('theme-meta/' + d.name, m)
        f.unlink()
    return m


def save_theme_meta(d, meta):
    d = pathlib.Path(d)
    if d.parent.resolve() == THEMES.resolve():
        store.put('theme-meta/' + d.name, meta)
    else:
        (d / 'template.json').write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding='utf-8')


themes.load_meta, themes.save_meta = theme_meta, save_theme_meta


def move_theme_meta():
    """Themes uploaded by older versions carry template.json: their details go into the database."""
    for d in sorted(THEMES.iterdir()) if THEMES.exists() else []:
        if d.is_dir() and not d.name.startswith('.') and (d / 'template.json').is_file():
            theme_meta(d)


move_theme_meta()


def all_themes():
    out = []
    hidden = set(settings().get('hiddenThemes') or [])
    for base, source in ((TEMPLATES, 'built in'), (THEMES, 'uploaded')):
        for d in sorted(base.iterdir()) if base.exists() else []:
            meta = None if d.name.startswith('.') or not d.is_dir() else theme_meta(d)
            if meta is None:
                continue
            out.append({'id': d.name, 'name': meta.get('name', d.name), 'description': meta.get('description', ''),
                        'version': meta.get('version', ''), 'author': meta.get('author', ''), 'source': source,
                        'pages': len(walk(d / 'site', PAGE_EXT)), 'layouts': len(meta.get('layouts', [])),
                        'blocks': len(list((d / 'blocks').glob('*.html'))) if (d / 'blocks').exists() else 0,
                        'report': meta.get('imported'), 'active': d.name == settings().get('template'),
                        'installed': mtime(d), 'hidden': source == 'built in' and d.name in hidden})
    return out


def seed_parts(reset=False):
    """Remember the shared parts the site's pages already have, so new pages can use them."""
    d = DATA / 'parts'
    if reset:
        shutil.rmtree(d, ignore_errors=True)
    for p in pages():
        t = read(p)
        for name, (s, e) in find_parts(t).items():
            f = part_file(name)
            if not f.exists():
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(t[s:e], encoding='utf-8')


def use_theme(theme_id, user):
    """Start the draft site again from a theme. The old drafts go to the trash."""
    d = template_dir(theme_id)
    if not d or not (d / 'site').is_dir():
        raise ValueError('No such theme')
    with lock:
        if SITE.exists() and any(SITE.iterdir()):
            dest = DATA / 'trash' / 'sites' / f'{now().strftime("%Y%m%d-%H%M%S")}__{settings().get("template") or "site"}'
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(SITE), dest)
        shutil.copytree(d / 'site', SITE)
        s = load_json(DATA / 'settings.json', {})
        s['template'] = d.name
        save_json(DATA / 'settings.json', s)
        seed_parts(reset=True)


# ---- purge: start clean

PURGE_RECORDS = ('design/themekit', 'perf/', 'seo/pagespeed', 'theme-meta/')   # records about the old template only
BLANK_PAGE = """<!doctype html>
<html lang="{lang}"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{name}</title>
<meta name="description" content="">
<link rel="stylesheet" href="/styles.css">
</head>
<body>
<header data-part="header"><div class="wrap"><a class="brand" href="/">{name}</a></div></header>
<main id="main">
<section class="wrap">
  <h1>{name}</h1>
  <p>This is your first page. Open it in the admin to start building your site, or upload a theme.</p>
</section>
</main>
<footer data-part="footer"><div class="wrap"><p>&copy; {name}</p></div></footer>
</body>
</html>
"""

BLANK_CSS = """*, *::before, *::after { box-sizing: border-box; }
body { margin: 0; font: 17px/1.6 system-ui, -apple-system, "Segoe UI", sans-serif; color: #1d2433; background: #fff; }
.wrap { max-width: 960px; margin: 0 auto; padding: 0 24px; }
header, footer { padding: 20px 0; }
header { border-bottom: 1px solid #e6e8ee; }
footer { border-top: 1px solid #e6e8ee; color: #667085; font-size: 14px; }
.brand { font-weight: 700; color: inherit; text-decoration: none; }
main .wrap { padding-top: 64px; padding-bottom: 64px; }
h1 { font-size: 40px; line-height: 1.15; margin: 0 0 16px; }
a { color: #3b5bdb; }
"""


def write_blank_site():
    """The starter site when there is no theme: one page with a header and footer (shared parts) and a small
    stylesheet. Files already there are kept."""
    SITE.mkdir(parents=True, exist_ok=True)
    s = settings()
    if not (SITE / 'index.html').exists():
        (SITE / 'index.html').write_text(BLANK_PAGE.format(name=html.escape(s.get('siteName') or 'My website'),
                                                           lang=html.escape(s.get('language') or 'en')), encoding='utf-8')
    if not (SITE / 'styles.css').exists():
        (SITE / 'styles.css').write_text(BLANK_CSS, encoding='utf-8')


def can_purge(login):
    """Only an owner, or an admin on an older site that has no owner."""
    us, role = users(), role_of(login)
    return role == 'owner' or (role == 'admin' and not any((u or {}).get('role') == 'owner' for u in us.values()))


def feature_files(media=True):
    """Files in site/ that the CMS's own features own, which a purge keeps: uploaded fonts (Design) and,
    with media, everything in the Media library folder."""
    keep = set()
    def walk_strings(v):
        if isinstance(v, dict):
            for x in v.values():
                yield from walk_strings(x)
        elif isinstance(v, list):
            for x in v:
                yield from walk_strings(x)
        elif isinstance(v, str):
            yield v
    for v in walk_strings(store.get('design/fonts', []) or []):
        rel = v.lstrip('/').split('?')[0]
        if rel.startswith('fonts/') and (SITE / rel).is_file():
            keep.add(rel)
    if media and (SITE / 'media').is_dir():
        keep |= {rel_of(f) for f in (SITE / 'media').rglob('*') if f.is_file()}
    return keep


def purge_summary():
    files = lambda d: sum(1 for f in d.rglob('*') if f.is_file()) if d.exists() else 0
    kept = feature_files(media=False)
    return {'themes': sorted(d.name for d in THEMES.iterdir() if d.is_dir()) if THEMES.exists() else [],
            'pages': len(pages()), 'files': files(SITE) - files(SITE / 'media') - len(kept), 'media': files(SITE / 'media'),
            'fonts': len(kept), 'parts': files(DATA / 'parts'), 'history': files(DATA / 'history') + files(DATA / 'trash'),
            'published': files(PUBLISHED), 'environments': [e['name'] for e in envs() if e['id'] != PROD]}


def purge(login, media=False, live=False):
    """Delete for good every uploaded template and what came with it: the drafts' pages, styles, scripts and pictures,
    shared parts, page history and trash. What the CMS's own features hold stays: blog, resources and glossary,
    forms and their messages, FAQs, saved blocks, design settings and uploaded fonts, cookie, analytics and SEO
    settings, and (unless media) the Media library. With live, the published site and every test environment go too.
    People, settings, keys and the database stay."""
    removed = {'themes': 0, 'records': 0, 'files': 0}

    def wipe(folder, keep_folder=True):
        if not folder.exists():
            return
        removed['files'] += sum(1 for f in folder.rglob('*') if f.is_file())
        shutil.rmtree(folder, ignore_errors=True)
        if keep_folder:
            folder.mkdir(parents=True, exist_ok=True)

    with lock:
        if THEMES.exists():
            removed['themes'] = sum(1 for d in THEMES.iterdir() if d.is_dir())
        wipe(THEMES)
        s = load_json(DATA / 'settings.json', {})
        s['template'] = ''
        save_json(DATA / 'settings.json', s)
        keep = feature_files(media=not media)
        held = DATA / f'.purge-{secrets.token_hex(4)}'
        for rel in keep:                                   # set aside what the features own, wipe, put it back
            (held / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(SITE / rel), held / rel)
        wipe(SITE)
        if held.exists():
            shutil.copytree(held, SITE, dirs_exist_ok=True)
            shutil.rmtree(held, ignore_errors=True)
        write_blank_site()
        for name in ('history', 'trash', 'parts', 'perf') + (('media-history', 'media-originals') if media else ()):
            wipe(DATA / name, keep_folder=False)
        for key in store.keys(''):
            if key.startswith(PURGE_RECORDS) or (media and key.startswith(('media/meta/', 'media/conversions'))):
                store.backend.delete(key)                  # one activity entry for the whole purge, not one per record
                removed['records'] += 1
        if live:
            for folder in (PUBLISHED, PREVIOUS, ENVS, ENV_SRC):
                wipe(folder, keep_folder=folder is PUBLISHED)
            store.backend.delete('publish-log')
        features.purged(sys.modules[__name__])
    store.log('purged', 'site', f'Purged {removed["themes"]} templates and their files' + (', the Media library' if media else '')
              + (' and the published site' if live else ''), themes=removed['themes'], records=removed['records'], files=removed['files'])
    return removed


BLOCK_HEAD = re.compile(r'^\s*<!--(.*?)-->', re.S)


def read_template(d):
    meta = theme_meta(d) or {}
    blocks = []
    for f in sorted((d / 'blocks').glob('*.html')) if (d / 'blocks').exists() else []:
        text = read(f)
        info = {'id': f.stem, 'name': f.stem.replace('-', ' ').capitalize(), 'category': 'Blocks', 'description': ''}
        m = BLOCK_HEAD.match(text)
        if m:
            for line in m.group(1).strip().splitlines():
                k, _, v = line.partition(':')
                if k.strip().lower() in ('name', 'category', 'description') and v.strip():
                    info[k.strip().lower()] = v.strip()
            text = text[m.end():].lstrip('\n')
        blocks.append({**info, 'html': text})
    layouts = []
    for item in meta.get('layouts', []):
        f = d / 'layouts' / item.get('file', '')
        if f.is_file():
            layouts.append({**item, 'html': read(f)})
    return {'id': d.name, 'name': meta.get('name', d.name), 'description': meta.get('description', ''),
            'version': meta.get('version', ''), 'author': meta.get('author', ''),
            'blockStyles': meta.get('blockStyles', []), 'layouts': layouts, 'blocks': blocks}


STARTER_NAME = 'Your company'      # the name in the Starter template's pages, until setup gives the real one


def name_starter_site(name, lang=None):
    """Put the site's name (and language) into pages that still carry the Starter template's placeholder."""
    if settings().get('template') != 'starter':
        return
    changed = False
    with lock:
        for p in pages():
            t = read(p)
            new = t.replace(STARTER_NAME, html.escape(name, quote=False))
            if lang and LANG.match(lang):
                new = new.replace('<html lang="en">', f'<html lang="{lang}">', 1)
            if new != t:
                p.write_text(new, encoding='utf-8')
                changed = True
        if changed:
            seed_parts(reset=True)


def init_site(template=None):
    """Create site/ (first run): from the named theme, else the first built-in one (templates/starter), else one
    blank starter page. Other themes can be uploaded and used later in the admin (Themes)."""
    names = [t['id'] for t in all_themes()]
    if SITE.exists() and any(SITE.iterdir()):
        sys.exit('site/ already has files. Move them away first.')
    name = template or (names[0] if names else None)
    if not name:
        write_blank_site()
        s = load_json(DATA / 'settings.json', {})
        s.pop('template', None)
        save_json(DATA / 'settings.json', s)
        seed_parts(reset=True)
        print('Set up site/ with a blank starter page.')
        return
    d = template_dir(name)
    if not d or not (d / 'site').is_dir():
        sys.exit(f'No theme called {name!r}. Themes: {", ".join(names) or "none"}')
    shutil.copytree(d / 'site', SITE, dirs_exist_ok=True)
    s = load_json(DATA / 'settings.json', {})
    s['template'] = d.name
    save_json(DATA / 'settings.json', s)
    seed_parts(reset=True)
    print(f'Set up site/ from the {d.name} theme.')


# ================================================================ publish

# ---- environments: drafts -> QA -> staging -> ... -> production

def envs():
    """Every environment in order, production last."""
    s = settings()
    out = [{'id': e['id'], 'name': e.get('name') or e['id'].title(), 'domain': e.get('domain', ''), 'auth': e.get('auth', True)}
           for e in s['environments'] if e.get('id') and e['id'] != PROD]
    return out + [{'id': PROD, 'name': 'Production', 'domain': s['customDomain'], 'auth': False}]


def env_ids():
    return [e['id'] for e in envs()]


def first_env():
    return env_ids()[0]


def next_env(env):
    ids = env_ids()
    return ids[ids.index(env) + 1] if env in ids and env != PROD else None


def env_dir(env):
    return PUBLISHED if env == PROD else ENVS / env


def env_src(env):
    """What env holds as written, before any build step: publishing and promoting compare and copy these."""
    p = ENV_SRC / env
    if env == PROD and not p.exists() and PUBLISHED.exists():
        with lock:                              # from an earlier version: the live files are the best record there is
            if not p.exists():
                tmp = fresh_copy(PUBLISHED, p)
                for f in walk(tmp, PAGE_EXT):
                    f.write_text(unmark(read(f)), encoding='utf-8')
                for g in GENERATED:
                    (tmp / g).unlink(missing_ok=True)
                tmp.rename(p)
    return p


PROD_PREVIOUS_SRC = ENV_SRC / 'production.previous'
MADE = '.cms-made'                          # in a snapshot: the pages features made there, not files of site/


def files_allowed():
    """Keeping the data in JSON files is only for automated tests (CMS_ALLOW_FILES=1); people always use MySQL."""
    return os.environ.get('CMS_ALLOW_FILES') == '1'


def db_from_form(cfg):
    """Connection settings as the setup form gives them. The host may carry the port or socket:
    localhost:3307, or localhost:/tmp/mysql.sock."""
    cfg = {k: str(cfg.get(k) or '').strip() for k in DB_KEYS}
    host = re.sub(r'^[a-z][a-z0-9+.-]*://', '', cfg['host'], flags=re.I).rstrip('/')   # a pasted https://host:port
    if ':' in host and not host.startswith('['):
        host, _, rest = host.partition(':')
        if rest.startswith('/'):
            cfg['socket'] = rest
        elif rest.isdigit():
            cfg['port'] = rest
    cfg['host'] = 'localhost' if host == '' and cfg['socket'] else host
    cfg['prefix'] = cfg['prefix'] if cfg['prefix'] else 'cms_'
    if not re.fullmatch(r'[A-Za-z0-9_]{1,20}', cfg['prefix']):
        raise ValueError('The table prefix uses letters, numbers and underscores only')
    cfg['tls'] = cfg['tls'] or 'preferred'
    return cfg


def connect_database(cfg, mode):
    """Switch the CMS to MySQL. mode 'copy' moves the data here into it, 'use' takes what the database already holds.
    Copied records are read back over a new connection before the JSON files are deleted: no JSON stays behind."""
    import mysqlstore
    cfg = db_from_form(cfg)
    if not cfg['name'] or not cfg['user']:
        raise ValueError('Enter the database name and user')
    info = mysqlstore.check(cfg)
    if mode == 'copy' and info['users']:
        raise ValueError(f'That database already holds a CMS with {info["users"]} user{"s" if info["users"] != 1 else ""}. '
                         'Choose "Use what is in the database", or another table prefix.')
    if mode == 'use' and not info['users']:
        raise ValueError('That database has no CMS in it yet. Choose "Move this site\'s data into it".')
    with lock:
        old = store.backend
        new = mysqlstore.MySQLBackend(cfg, DATA)
        moved, files = [], old.name == 'files'
        if mode == 'copy' and files:
            for k in old.keys(''):
                v = old.get(k)
                if v is not None:
                    new.put(k, v)
                    moved.append(k)
            for name, row in old.secrets().items():
                new.put_secret(name, row)
            log = old.activity(limit=1000000)
            for e in reversed(log):
                new.add_activity({k: v for k, v in e.items() if k != 'id'})
            check = mysqlstore.MySQLBackend(cfg, DATA)     # its own connection and cache: what MySQL really holds
            def norm(v):                                    # empty values read back as missing ones: the same
                if isinstance(v, dict):
                    v = {k: norm(x) for k, x in v.items()}
                    return {k: x for k, x in v.items() if x not in ('', None, {}, [])}
                return [norm(x) for x in v] if isinstance(v, list) else v
            same = lambda a, b: json.dumps(norm(a) or None, sort_keys=True) == json.dumps(norm(b) or None, sort_keys=True)
            bad = [k for k in moved if not same(check.get(k), old.get(k))]
            if bad or set(check.secrets()) != set(old.secrets()) or len(check.activity(limit=1000000)) < len(log):
                raise RuntimeError('Not everything read back from MySQL' + (f' ({", ".join(bad[:3])})' if bad else '') +
                                   '. Nothing was changed here; empty the tables with this prefix, or use another prefix, and try again.')
        save_config({'CMS_DB_' + k.upper(): cfg.get(k, '') for k in DB_KEYS})
        if mode == 'use':
            adopt_saved_key(new)                # the key that opens the keys this database already holds
        store._key()                            # the encryption key goes into cms-config.py
        store.backend = new
        if files:                               # the records are in MySQL now (or, with 'use', MySQL's are the site's)
            for k in old.keys('') + ['secrets']:
                (DATA / (k + '.json')).unlink(missing_ok=True)
            (DATA / 'activity.jsonl').unlink(missing_ok=True)
            for d in sorted((x for x in DATA.rglob('*') if x.is_dir()), key=lambda x: -len(x.parts)):
                if not any(d.iterdir()) and d.name not in ('themes', 'parts', 'environments', 'history', 'trash'):
                    d.rmdir()
        move_env_keys()
        move_theme_meta()
        config_from_db()                        # the database's own settings (front site, admin path), then ours into it
    # the files come back in the background, outside the lock: a big site takes minutes, and every signed-in request
    # takes the lock, so holding it here left the admin blank until all of them were written
    threading.Thread(target=files_to_db, kwargs={'replace': mode == 'use'}, name='files-restore', daemon=True).start()
    store.log('connected', 'database', f'Moved {len(moved)} records into MySQL {cfg["name"]}' if moved else f'Connected to MySQL {cfg["name"]}')
    return {**info, 'moved': len(moved)}


def feature_pages():
    """Pages features make from their own data (blog posts, lists, feeds): {path: text}. A file in site/ with the same path wins."""
    out = {}
    for rel, text in features.pages(sys.modules[__name__]).items():
        rel = str(rel).lstrip('/')
        if rel.endswith('/') or not rel:
            rel += 'index.html'
        if '..' in rel.split('/') or (SITE / rel).exists():
            continue
        out[rel] = text
    return out


def snapshot_drafts(dest):
    """The drafts as they would be published: site/ plus the pages features make. Returns a temp folder for replace_dir."""
    tmp = fresh_copy(SITE, dest)
    try:                                        # read the theme as the drafts are now, not as they were a moment ago
        from features import _themekit
        _themekit.forget()
    except Exception:
        pass
    made = feature_pages()
    for rel, text in made.items():
        f = tmp / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        write_any(f, text)
    write_made(tmp, made)
    return tmp


def write_any(f, content):
    """A file a feature made: text, or bytes (a picture such as the site's logo)."""
    if isinstance(content, bytes):
        f.write_bytes(content)
    else:
        f.write_text(content, encoding='utf-8')


def same_content(f, content):
    return f.read_bytes() == content if isinstance(content, bytes) else read(f) == content


def write_made(folder, made):
    (folder / MADE).write_text(''.join(rel + '\n' for rel in sorted(made)), encoding='utf-8')


def made_in(snapshot):
    """The pages features made in a snapshot: a plain list, one path a line, kept in the snapshot itself."""
    try:
        return {line for line in (snapshot / MADE).read_text(encoding='utf-8').splitlines() if line.strip()}
    except FileNotFoundError:
        pass
    old = snapshot / '.cms-made.json'               # snapshots from older versions
    try:
        made = set(json.loads(old.read_text(encoding='utf-8')))
    except (FileNotFoundError, ValueError):
        return set()
    write_made(snapshot, made)
    old.unlink()
    return made


def noindex(env):
    """Search engines are asked to stay away: always on test environments, on production when listing is switched off."""
    return env != PROD or not settings()['liveIndexing']


def robots_txt(src, env):
    s = settings()
    if noindex(env):
        return 'User-agent: *\nDisallow: /\n'
    own = src / 'robots.txt'
    text = read(own) if own.is_file() else 'User-agent: *\nAllow: /\n'
    if s['blockAiBots']:
        text = (text.rstrip('\n') + '\n\n# AI training crawlers may not read this site\n'
                + ''.join(f'User-agent: {b}\n' for b in AI_BOTS) + 'Disallow: /\n')
    if s['liveUrl'] and 'sitemap:' not in text.lower():
        text = text.rstrip('\n') + f'\n\nSitemap: {s["liveUrl"]}/sitemap.xml\n'
    return text


def live_address():
    """The live site's own address (Settings › Domain), for Open: not this server's home page."""
    s = settings()
    if s.get('liveUrl'):
        return s['liveUrl'].rstrip('/') + '/'
    return f'https://{s["customDomain"]}/' if s.get('customDomain') else ''


def generated_files(src, env=PROD, sitemap=True):
    """Files Publish adds that are not in the source: robots.txt always, CNAME and sitemap.xml on the live site."""
    s = settings()
    url = s['liveUrl']
    out = {}
    if env == PROD and s.get('customDomain'):
        out['CNAME'] = s['customDomain'] + '\n'       # GitHub Pages, Surge and others read the domain from this file
    if sitemap and env == PROD and url and not noindex(env):
        rows, unlisted = [], features.unlisted(sys.modules[__name__])
        for p in walk(src, PAGE_EXT):
            t = read(p)
            if rel_of(p, src) in unlisted or re.search(r'<meta[^>]+name=["\']robots["\'][^>]*noindex', t, re.I) or p.name == '404.html' \
                    or shadowed_by_app(rel_of(p, src)):
                continue
            rows.append(f'  <url><loc>{url}{page_url(rel_of(p, src))}</loc>'
                        f'<lastmod>{datetime.date.fromtimestamp(p.stat().st_mtime).isoformat()}</lastmod></url>')
        out['sitemap.xml'] = ('<?xml version="1.0" encoding="UTF-8"?>\n'
                              '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + '\n'.join(rows) + '\n</urlset>\n')
    out['robots.txt'] = robots_txt(src, env)
    out.update(features.generated(src, env, sys.modules[__name__]))
    return out


def unmark(text):
    return text.replace('\n' + ENV_MARK, '').replace(ENV_MARK, '')


def mark(text):
    """Ask search engines not to list a page: a robots meta tag right after <head>."""
    m = re.search(r'<head[^>]*>', text, re.I)
    return text[:m.end()] + '\n' + ENV_MARK + text[m.end():] if m else ENV_MARK + '\n' + text


def same_file(a, b):
    if a.suffix.lower() in PAGE_EXT:
        return read(a) == unmark(read(b))
    return a.stat().st_size == b.stat().st_size and digest(a) == digest(b)


def diff(src, target, env=None):
    """What going from target to src changes, file by file. Both are raw copies: the drafts (site/) or an environment's
    snapshot, so what a build adds (analytics, minifying, noindex) never shows as a change. With src the drafts, pages
    features make count too. With env, the files a build for env writes (robots.txt, CNAME...) are compared with what
    is built there now (sitemap.xml follows the pages, so it is not listed)."""
    a = {rel_of(p, src): p for p in walk(src)}
    virtual = feature_pages() if src == SITE else {}
    b = {rel_of(p, target): p for p in walk(target)} if target.exists() else {}
    made_b = made_in(target) if target.exists() else set()
    out = []
    for rel in set(a) | set(b) | set(virtual):
        if rel in GENERATED:
            continue
        if rel in virtual and rel not in a:
            if rel not in b:
                out.append({'path': rel, 'change': 'new', 'made': True})
            elif not same_content(b[rel], virtual[rel]):
                out.append({'path': rel, 'change': 'changed', 'made': True})
            continue
        if rel not in b:
            out.append({'path': rel, 'change': 'new', **({'made': True} if src != SITE and rel in made_in(src) else {})})
        elif rel not in a:
            out.append({'path': rel, 'change': 'removed', **({'made': True} if rel in made_b else {})})
        elif not same_file(a[rel], b[rel]):
            out.append({'path': rel, 'change': 'changed'})
    if env:
        built = env_dir(env)
        made = generated_files(src, env, sitemap=False)
        for rel, text in made.items():
            f = built / rel
            if not f.is_file():
                out.append({'path': rel, 'change': 'new', 'generated': True})
            elif read(f) != text:
                out.append({'path': rel, 'change': 'changed', 'generated': True})
        for rel in GENERATED:
            if rel != 'sitemap.xml' and rel not in made and (built / rel).is_file():
                out.append({'path': rel, 'change': 'removed', 'generated': True})
    return sorted(out, key=lambda c: (c['path'].split('.')[-1] not in ('html', 'htm'), c['path']))


def changes(target=None):
    """What publishing the drafts to target (the first environment by default) would change."""
    target = target or first_env()
    return diff(SITE, env_src(target), target)


def waiting(env):
    """What promoting env to the next environment would change."""
    nxt = next_env(env)
    if not nxt or not env_src(env).exists():
        return []
    return diff(env_src(env), env_src(nxt), nxt)


def baseline():
    """What a draft goes back to when its change is discarded: the first environment."""
    first = first_env()
    return env_src(first)


def publish_log():
    return load_json(DATA / 'publish-log.json', [])


def run_deploy(env=PROD):
    p = config()['publish']
    cmd = (p.get('commands') or {}).get(env) or (p.get('command') if env == PROD else p.get('stagingCommand') if env == 'staging' else '')
    cmd = (cmd or '').strip()
    if not cmd:
        return None
    folder = str(env_dir(env))
    args = [a.replace('{published}', folder).replace('{folder}', folder).replace('{env}', env) for a in shlex.split(cmd)]
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=900, cwd=str(HOME))
        return {'ok': r.returncode == 0, 'output': (r.stdout + r.stderr)[-8000:]}
    except Exception as e:
        return {'ok': False, 'output': str(e)}


def deliver(env, entry, user):
    """After a build: the deploy command and the R2 upload, as a background job. The log entry gets the results."""
    upload = r2.configured() and settings()['r2Upload']
    if not upload and not run_deploy_command_set(env):
        features.after_publish(env, entry, sys.modules[__name__])
        if env == PROD and not entry.get('hosting'):    # served from here: live now, so tell search engines (in the background)
            j = jobs.start('Telling search engines', lambda job: features.after_live(env, entry, sys.modules[__name__]), user)
            entry['searchJob'] = j.id
            save_entry(entry)
        return None

    def work(job):
        if run_deploy_command_set(env):
            job.step('Running the publishing command')
            entry['deploy'] = run_deploy(env)
            save_entry(entry)
        if upload:
            job.step(f'Uploading to R2: {r2.folder(env)}')
            res = r2.sync(env_dir(env), env, (lambda: load_json(DATA / 'r2' / f'{env}.json', {}),
                                              lambda done: save_json(DATA / 'r2' / f'{env}.json', done)),
                          lambda i, n, rel: job.step(f'Uploading to R2: {rel}', i, n))
            entry['r2'] = res
            save_entry(entry)
            if res and res['errors']:
                raise RuntimeError(f'{len(res["errors"])} files did not upload: ' + '; '.join(res['errors'][:3]))
            job.step(f'R2: {res["uploaded"]} uploaded, {res["deleted"]} removed, {res["unchanged"]} unchanged')
        features.after_publish(env, entry, sys.modules[__name__])
        if env == PROD and not entry.get('hosting'):    # no host deploy follows: what was uploaded is live
            if entry.get('deploy') and not entry['deploy'].get('ok'):
                no_search(entry, 'The publishing command failed, so nothing new may be live')
            else:
                job.step('Telling search engines')
                features.after_live(env, entry, sys.modules[__name__])
        return {'env': env}
    job = jobs.start(f'Delivering {env}', work, user)
    entry['job'] = job.id
    save_entry(entry)                         # the publish checklist follows the job from the log entry
    return job.id


def no_search(entry, why):
    """Search engines are not told about this publish: each row of the checklist says why."""
    entry['announced'] = True
    entry['search'] = {k: {'state': 'skipped', 'note': why, 'time': now()} for k in ('indexnow', 'bing', 'google')}
    save_entry(entry)


def run_deploy_command_set(env):
    p = config()['publish']
    return bool((p.get('commands') or {}).get(env) or (p.get('command') if env == PROD else p.get('stagingCommand') if env == 'staging' else ''))


def fresh_copy(src, dest):
    tmp = dest.with_name(dest.name + '.new')
    shutil.rmtree(tmp, ignore_errors=True)
    if src.exists():
        shutil.copytree(src, tmp, ignore=shutil.ignore_patterns('.*'))
    else:
        tmp.mkdir(parents=True)
    return tmp


LANG = re.compile(r'^[a-zA-Z]{2,3}(-[a-zA-Z0-9]{2,8})*$')


def transform_page(text, rel, env):
    """A page as it is served: every feature's changes, then the site language and the social profiles from Settings."""
    text = features.transform_html(text, rel, env, sys.modules[__name__])
    s = settings()
    lang = s.get('language') or ''
    if lang and LANG.match(lang):
        def set_lang(m):
            attrs = re.sub(r'\slang\s*=\s*("[^"]*"|\'[^\']*\'|\S+)', '', m.group(1), flags=re.I)
            return f'<html lang="{lang}"{attrs}>'
        text = re.sub(r'<html\b([^>]*)>', set_lang, text, count=1, flags=re.I)
    return social.apply(text, s.get('social') or {}, bool(s.get('socialHideMissing')))


# What a publish, promote or rollback is doing now, for the progress in the publish dialog (GET /api/publish/progress).
PUB = {'running': False, 'stage': '', 'done': 0, 'total': 0, 'env': '', 'started': 0, 'entry': '', 'steps': [], 'error': ''}

# The build's checklist, in order. A stage message (pub_step) moves the checklist to the step its words start with.
BUILD_STEPS = (('copy', 'Copy the drafts'), ('pages', 'Build the pages'), ('media', 'Upload pictures and videos to the bucket'),
               ('speed', 'Make the pages fast (minify, images, browser caching)'), ('redirects', 'Write the redirects'),
               ('markdown', 'Write the Markdown copies for AI agents'), ('files', 'Write sitemap.xml, robots.txt and llms.txt'),
               ('history', 'Save the publish history'))
STAGE_STEP = (('Copying', 'copy'), ('Waiting', 'copy'), ('Building the pages', 'pages'), ('Building the blog', 'pages'),
              ('Finishing the pages', 'pages'), ('Uploading media', 'media'), ('Checking the media', 'media'),
              ('Making the pages fast', 'speed'), ('Minifying', 'speed'), ('Versioning', 'speed'), ('Writing the redirects', 'redirects'),
              ('Writing the Markdown', 'markdown'), ('Writing the sitemap', 'files'), ('Saving the history', 'history'))


def build_plan(env):
    """The build steps this publish will go through: a step that does not apply (no bucket, Markdown off) is left out."""
    skip = set()
    try:
        from features import media_storage
        if not media_storage.active(sys.modules[__name__]):
            skip.add('media')
    except Exception:
        skip.add('media')
    try:
        from features import seo
        if not seo.conf()['llms'].get('markdown', True):
            skip.add('markdown')
    except Exception:
        skip.add('markdown')
    return [{'id': k, 'label': label, 'state': 'pending', 'done': 0, 'total': 0} for k, label in BUILD_STEPS if k not in skip]


def pub_step(stage, done=0, total=0):
    PUB.update(stage=str(stage)[:160], done=done, total=total)
    key = next((k for pre, k in STAGE_STEP if str(stage).startswith(pre)), None)
    steps = PUB.get('steps') or []
    i = next((n for n, x in enumerate(steps) if x['id'] == key), None)
    if i is None:
        return
    for x in steps[:i]:                       # everything before this step is finished
        if x['state'] in ('pending', 'running'):
            x['state'] = 'done'
    x = steps[i]
    x.update(state='running', note=str(stage)[:160], done=done, total=total)


def pub_begin(env, stage):
    PUB.update(running=True, env=env, started=time.time(), entry='', stage=stage, done=0, total=0, steps=build_plan(env), error='')
    pub_step(stage)


def pub_end(entry=None, error=''):
    for x in PUB.get('steps') or []:
        if x['state'] == 'running' or (entry and x['state'] == 'pending'):
            x['state'] = 'done' if entry else 'failed'
            if not entry:
                x['note'] = error[:200]
    PUB.update(running=False, stage='Done' if entry else '', done=0, total=0, entry=(entry or {}).get('id', ''), error=error[:300])


def _job_step(j, x, words=()):
    """A checklist step from a background job: running (with its message and count), done or failed."""
    if not j:
        return x
    if j.state == 'running' and (not words or any(w in j.message for w in words)):
        x.update(state='running', note=j.message, done=j.done, total=j.total)
    elif j.state == 'failed':
        x.update(state='failed', note=j.error[:200])
    return x


def publish_checklist(eid=''):
    """Everything one publish does, as a checklist with a percentage: the publish running now, or the log entry eid (by
    default the last one this server published). {'active', 'title', 'percent', 'steps': [{id, label, state, note,
    done, total, group}], ...}. state: pending, running, done, skipped or failed."""
    log = publish_log()[:40]
    if PUB['running'] and (not eid or eid == PUB['entry']):
        e, env, build_steps = None, PUB['env'], [dict(x) for x in PUB['steps']]
    else:
        eid = eid or PUB['entry']
        e = next((x for x in log if x.get('id') == eid), None) if eid else None
        if not e:
            return {'active': False, 'steps': [], 'error': PUB.get('error') or ''}
        env = e.get('env') or PROD
        build_steps = [dict(x) for x in (PUB['steps'] if PUB['entry'] == eid and PUB['steps'] else e.get('steps') or [{'id': 'build', 'label': 'Build the site'}])]
        for x in build_steps:
            x['state'] = 'done' if x.get('state') in (None, 'pending', 'running') else x['state']
    steps = [{**x, 'group': 'Build'} for x in build_steps]
    s = settings()
    dj = jobs.get(e['job']) if e and e.get('job') else None
    if r2.configured() and s['r2Upload']:
        x = {'id': 'r2', 'label': f'Upload the site to R2 ({r2.folder(env)})', 'state': 'pending', 'group': 'Upload'}
        if e and e.get('r2'):
            res = e['r2']
            x.update(state='failed' if res.get('errors') else 'done',
                     note=f'{res.get("uploaded", 0)} uploaded, {res.get("deleted", 0)} removed, {res.get("unchanged", 0)} unchanged')
        elif dj:
            _job_step(dj, x, ('R2',))
        elif e and e.get('job'):
            x['state'] = 'done'                       # the job is gone from memory (an hour on, or a restart)
        steps.append(x)
    if run_deploy_command_set(env):
        x = {'id': 'command', 'label': 'Run the publishing command', 'state': 'pending', 'group': 'Upload'}
        if e and e.get('deploy'):
            x.update(state='done' if e['deploy'].get('ok') else 'failed', note='' if e['deploy'].get('ok') else (e['deploy'].get('output') or '')[-200:])
        elif dj:
            _job_step(dj, x, ('publishing command',))
        elif e and e.get('job'):
            x['state'] = 'done'
        steps.append(x)
    ghp, gh_ = sys.modules.get('features.github_push'), (e or {}).get('github') or {}
    plan = (gh_.get('repo'), gh_.get('branch')) if gh_ else \
        (ghp.planned(env) if ghp and (not e or (dj and dj.state == 'running')) else None)   # still to start: after the upload
    if gh_ or plan:
        x = {'id': 'github', 'label': f'Push to GitHub ({plan[0]}, {plan[1]})' if plan and plan[0] else 'Push to GitHub',
             'state': 'pending', 'group': 'Upload'}
        gj = jobs.get(gh_['job']) if gh_.get('job') else None
        if gh_.get('state'):
            x.update(state=gh_['state'], note=gh_.get('note', ''))
        elif gj:
            _job_step(gj, x)
        steps.append(x)
    dep = sys.modules.get('features.deploy')
    host = (e or {}).get('hosting') or {}
    will = False
    if dep and not host:
        try:
            ee = dep.env_of(env)
            will = bool(dep.active() and dep.conf()['auto'] and ee and dep.eligible(ee))
        except Exception:
            will = False
    if host or will:
        try:
            name = dep._mods[host.get('provider') or dep.active()].PROVIDER.get('name', 'the host')
        except Exception:
            name = 'the host'
        x = {'id': 'deploy', 'label': f'Deploy to {name}', 'state': 'pending', 'group': 'Go live'}
        hj = jobs.get(host['job']) if host.get('job') else None
        if hj:
            if hj.state == 'done':
                x.update(state='done', note=hj.message)
            else:
                _job_step(hj, x)
        elif host:
            x['state'] = 'failed' if host.get('state') == 'failed' else 'done'   # the job is gone from memory
        steps.append(x)
    if env == PROD:
        found = (e or {}).get('search') or {}
        deploy_failed = any(x['id'] in ('deploy', 'command', 'r2') and x['state'] == 'failed' for x in steps)
        for k, label in (('indexnow', 'Tell IndexNow (Bing, Yandex, Naver, Seznam) what changed'),
                         ('bing', 'Submit the sitemap to Bing Webmaster Tools'),
                         ('google', 'Submit the sitemap to Google Search Console')):
            r = found.get(k)
            x = {'id': k, 'label': label, 'state': 'pending', 'group': 'Search engines', 'note': 'Once the site is live'}
            if r:
                x.update(state=r.get('state', 'done'), note=r.get('note', ''))
            elif deploy_failed:
                x.update(state='skipped', note='The deploy failed, so nothing new is live')
            elif (e or {}).get('announced'):
                x.update(state='skipped', note='')
            steps.append(x)
    try:
        stale = bool(e) and time.time() - datetime.datetime.fromisoformat(str(e.get('time'))).timestamp() > 3600
    except (TypeError, ValueError):
        stale = False
    for x in steps:                                   # an hour on, what never happened is not going to (a restart, say)
        if stale and x['state'] in ('pending', 'running'):
            x.update(state='skipped', note='Did not run')
    todo = [x for x in steps if x['state'] != 'skipped']
    part = sum(1 if x['state'] in ('done', 'failed') else (x['done'] / x['total'] if x['state'] == 'running' and x.get('total') else
                                                          0.3 if x['state'] == 'running' else 0) for x in todo)
    pct = 100 if not todo else int(100 * part / len(todo))
    open_ = any(x['state'] in ('pending', 'running') for x in steps)
    failed = any(x['state'] == 'failed' for x in steps)
    name = next((x['name'] for x in envs() if x['id'] == env), env)
    # Seconds since its last step ended, counted here: the browser's clock or time zone may differ from the server's.
    ids = [(e or {}).get('job'), host.get('job'), gh_.get('job'), (e or {}).get('searchJob')]
    ends = [j.finished for j in (jobs.get(i) for i in ids if i) if j and j.finished]
    try:
        ends.append(datetime.datetime.fromisoformat(str((e or {}).get('time'))).timestamp())
    except (TypeError, ValueError):
        pass
    age = 0 if open_ or not ends else max(0, round(time.time() - max(ends)))
    back = bool((e or {}).get('rollback')) or (e is None and any(x.get('label') == 'Put back the version before' for x in build_steps))
    run = str(PUB['started']) if e is None or PUB['entry'] == e.get('id') else e.get('id', '')     # the same from the first step to the last
    return {'active': True, 'age': age, 'run': run, 'running': open_, 'entry': (e or {}).get('id', ''), 'env': env, 'envName': name,
            'title': (f'Going back on {name}' if open_ and back else f'{name} went back to the version before' if back and not failed else
                      f'Publishing to {name}' if open_ else f'Publishing to {name} did not finish' if failed else f'Published to {name}'),
            'percent': min(pct, 99) if open_ else 100, 'failed': failed, 'steps': steps, 'files': (e or {}).get('files'),
            'seconds': round(time.time() - PUB['started'], 1) if PUB['running'] else (e or {}).get('seconds'), 'time': (e or {}).get('time', '')}


def build(src, dest, env):
    """The site as it is served, in a temp folder: src with every feature's changes (analytics, consent, minifying...),
    noindex pages where asked, robots.txt, CNAME, sitemap.xml and other generated files."""
    pub_step('Copying the site')
    tmp = fresh_copy(src, dest)
    me = sys.modules[__name__]
    pages_ = walk(tmp, PAGE_EXT)
    for i, p in enumerate(pages_):
        if i % 10 == 0:
            pub_step('Building the pages', i, len(pages_))
        text = transform_page(unmark(read(p)), rel_of(p, tmp), env)
        p.write_text(mark(text) if noindex(env) else text, encoding='utf-8')
    clean_build(tmp)
    features.build(tmp, env, me)                # minifies every page, stylesheet and script (the CMS's own too)
    pub_step('Writing the sitemap and other generated files')
    for rel, text in generated_files(src, env).items():
        (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp / rel).write_text(text, encoding='utf-8')
    return tmp


def replace_dir(tmp, dest, keep=None):
    if keep:
        shutil.rmtree(keep, ignore_errors=True)
        if dest.exists():
            dest.rename(keep)
    else:
        shutil.rmtree(dest, ignore_errors=True)
    tmp.rename(dest)


def log_release(entry):
    with lock:
        log = publish_log()
        log.insert(0, entry)
        save_json(DATA / 'publish-log.json', log[:200])
    return entry


def save_entry(entry):
    """Update a log entry after its background work finished."""
    with lock:
        log = publish_log()
        for i, e in enumerate(log):
            if e.get('id') == entry.get('id'):
                merged = {**e, **entry}               # two jobs may each hold their own copy: keep what both wrote
                merged['search'] = {**(e.get('search') or {}), **(entry.get('search') or {})}
                merged['announced'] = bool(e.get('announced') or entry.get('announced'))
                if e.get('github') or entry.get('github'):
                    merged['github'] = {**(e.get('github') or {}), **(entry.get('github') or {})}
                for k in ('r2', 'deploy', 'hosting', 'job', 'mediaStorage', 'searchJob'):
                    if e.get(k) and not entry.get(k):
                        merged[k] = e[k]
                log[i] = merged
                save_json(DATA / 'publish-log.json', log)
                return


def release(user, note, env, changed, **extra):
    what = 'Went back to the version before' if extra.get('rollback') else \
        f'Moved {extra["promoted"]} to {env}' if extra.get('promoted') else f'Published {len(changed)} change{"s" if len(changed) != 1 else ""} to {env}'
    store.log('published', 'env:' + env, what + (f': {note}' if note and note != what else ''), files=len(changed))
    pub_step('Saving the history')
    steps = [{**x, 'state': 'done' if x['state'] in ('pending', 'running') else x['state']} for x in PUB.get('steps') or []] if PUB['running'] else []
    entry = {'id': secrets.token_hex(6), 'time': stamp(), 'user': user, 'note': note, 'env': env, 'files': len(changed),
             'pages': [c['path'] for c in changed if c['path'].endswith(('.html', '.htm'))][:50], **extra,
             **({'steps': [{k: x.get(k) for k in ('id', 'label', 'state')} for x in steps]} if steps else {}),
             'seconds': round(time.time() - PUB['started'], 1) if PUB['running'] else None}
    log_release(entry)
    deliver(env, entry, user)
    return entry


def publish(user, note='', target=None, only=None):
    """Publish the drafts to target: the first environment unless someone may publish straight to another.
    With only (a list of paths), just those go: the rest of target stays as it is (a scheduled blog post, one page)."""
    target = target or first_env()
    if target not in env_ids():
        raise ValueError(f'There is no environment called {target}')
    lock.acquire()
    entry, err = None, ''
    try:
        pub_begin(target, 'Copying the drafts')
        entry = _publish(user, note, target, only)
    except Exception as e:
        err = str(e) or e.__class__.__name__
        raise
    finally:
        pub_end(entry, err)
        lock.release()
    return entry


def _publish(user, note, target, only):
    """publish() without the lock and the progress around it."""
    if not only:
        changed = changes(target)
        put_on(target, snapshot_drafts(env_src(target)))
        return release(user, note, target, changed)
    only = {str(r).lstrip('/') for r in only}
    only = {r + 'index.html' if r.endswith('/') or not r else r for r in only}
    changed = [c for c in changes(target) if c['path'] in only]
    current = env_src(target)
    tmp = fresh_copy(current, current)
    made_now, made = feature_pages(), made_in(current)
    for rel in only:
        if '..' in rel.split('/') or rel in GENERATED:
            continue
        dst, draft = tmp / rel, SITE / rel
        if draft.is_file():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(draft, dst)
            made.discard(rel)
        elif rel in made_now:
            dst.parent.mkdir(parents=True, exist_ok=True)
            write_any(dst, made_now[rel])
            made.add(rel)
        elif dst.is_file():
            dst.unlink()
            made.discard(rel)
    write_made(tmp, made)
    put_on(target, tmp)
    return release(user, note, target, changed, only=sorted(only))


def put_on(env, snapshot):
    """Make snapshot (a temp folder) what env holds, and build it. Production keeps the version before, for going back."""
    prod = env == PROD
    replace_dir(snapshot, env_src(env), keep=PROD_PREVIOUS_SRC if prod else None)
    replace_dir(build(env_src(env), env_dir(env), env), env_dir(env), keep=PREVIOUS if prod else None)


def promote(user, source, note=''):
    """Move what is on source to the next environment, exactly as it is."""
    target = next_env(source)
    if not target:
        raise ValueError('Production is the last environment')
    entry, err = None, ''
    with lock:
        if not env_src(source).exists():
            raise ValueError(f'Nothing is on {source} yet. Publish to it first.')
        pub_begin(target, f'Copying {source}')
        try:
            changed = waiting(source)
            tmp = fresh_copy(env_src(source), env_src(target))
            write_made(tmp, made_in(env_src(source)))   # fresh_copy leaves hidden files out
            put_on(target, tmp)
            entry = release(user, note, target, changed, promoted=source)
        except Exception as e:
            err = str(e) or e.__class__.__name__
            raise
        finally:
            pub_end(entry, err)
    return entry


def rollback(user):
    entry, err = None, ''
    with lock:
        if not PREVIOUS.exists():
            raise ValueError('There is no earlier version to go back to')
        pub_begin(PROD, 'Copying the version before')
        PUB['steps'] = [{'id': 'copy', 'label': 'Put back the version before', 'state': 'running'},
                        {'id': 'history', 'label': 'Save the publish history', 'state': 'pending'}]
        try:
            _swap_back()
            entry = release(user, 'Went back to the version before', PROD, [], rollback=True)
        except Exception as e:
            err = str(e) or e.__class__.__name__
            raise
        finally:
            pub_end(entry, err)


def _swap_back():
    """Swap production (the built site and its sources) with the version before it."""
    with lock:
        tmp = HOME / 'published.swap'
        shutil.rmtree(tmp, ignore_errors=True)
        PUBLISHED.rename(tmp)
        PREVIOUS.rename(PUBLISHED)
        tmp.rename(PREVIOUS)
        cur = env_src(PROD)
        if PROD_PREVIOUS_SRC.exists():
            swap = ENV_SRC / 'production.swap'
            shutil.rmtree(swap, ignore_errors=True)
            if cur.exists():
                cur.rename(swap)
            PROD_PREVIOUS_SRC.rename(cur)
            if swap.exists():
                swap.rename(PROD_PREVIOUS_SRC)


# ================================================================ users

def users():
    return load_json(DATA / 'users.json', {})


def save_users(u):
    save_json(DATA / 'users.json', u)


def _users_undo_check(new, login):
    """Undo on People must leave an owner, and must not remove or demote the person doing it."""
    new, now = (new if isinstance(new, dict) else {}), users()
    has_owner = lambda us: any((u or {}).get('role') == 'owner' for u in us.values())
    if has_owner(now) and not has_owner(new):
        return 'Undoing this would leave the site without an owner'
    mine = (now.get(login) or {}).get('role')
    if mine and (new.get(login) or {}).get('role') != mine:
        return 'Undoing this would remove or change your own access. Ask another owner to do it.'


store.UNDO_CHECKS['users'] = _users_undo_check


PASSWORD_ROUNDS = 600_000      # PBKDF2-SHA256, as OWASP recommends. Hashes made before keep their own count ('rounds', else 240 000).


def hash_password(password, salt=None, rounds=PASSWORD_ROUNDS):
    salt = salt or secrets.token_hex(16)
    return salt, hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), rounds).hex()


COMMON_PASSWORDS = {'password', 'passw0rd', 'qwerty', 'qwertyuiop', 'letmein', 'welcome', 'admin', 'administrator', 'iloveyou', 'monkey',
                    'dragon', 'football', 'baseball', 'sunshine', 'princess', 'trustno1', 'abc123', 'changeme', 'secret', 'master', 'login'}


_RUNS = ('01234567890', '09876543210', 'abcdefghijklmnopqrstuvwxyz', 'zyxwvutsrqponmlkjihgfedcba', 'qwertyuiop', 'asdfghjkl', 'zxcvbnm', '1qaz2wsx3edc')


def _without_patterns(low):
    """What is left of a password once keyboard and alphabet runs (3+ long) and repeats are taken out."""
    for run in _RUNS:
        for n in range(len(run), 2, -1):
            for i in range(len(run) - n + 1):
                low = low.replace(run[i:i + n], '')
    low = re.sub(r'(.+?)\1+', r'\1', low)
    return re.sub(r'[^a-z0-9]', '', low)          # symbols alone don't make a pattern strong


def password_problem(password, words=()):
    """Why a new password is refused, or ''. The admin's meter suggests more; the server refuses only what is easy to guess."""
    if len(password) < 10:
        return 'Use a password of at least 10 characters'
    if len(password) > 200:
        return 'Use a password of at most 200 characters'
    low = password.lower()
    if len(set(low)) < 4:
        return 'Use more different characters: this password repeats the same few'
    if re.sub(r'[^a-z]', '', low) in COMMON_PASSWORDS or len(_without_patterns(low)) < 4:
        return 'That password is one of the first that attackers try'
    for w in words:
        w = (w or '').lower()
        if len(w) >= 3 and w in low:
            return 'Leave your name, username, email and the site name out of your password'
    return ''


def set_user(login, role=None, password=None, name=None, username=None):
    login = login.strip().lower()
    with lock:
        all_users = users()
        u = all_users.get(login, {'created': stamp(), 'role': role or 'editor'})
        if role:
            u['role'] = role
        if name:
            u['name'] = name
        if username:
            taken = next((k for k, x in all_users.items() if k != login and (x or {}).get('username') == username.lower()), None)
            if taken:
                raise ValueError('That username is taken')
            u['username'] = username.lower()
        if password:
            u['salt'], u['hash'] = hash_password(password)
            u['rounds'] = PASSWORD_ROUNDS
        all_users[login] = u
        save_users(all_users)
        return u


def login_of(name):
    """The account a sign-in name means: an email address, or a username."""
    name = name.strip().lower()
    us = users()
    if name in us:
        return name
    return next((k for k, u in us.items() if (u or {}).get('username') == name), name)


def check_password(login, password):
    u = users().get(login.strip().lower())
    if not u or not u.get('hash'):
        hash_password(password)  # take the same time either way
        return False
    return hmac.compare_digest(hash_password(password, u['salt'], u.get('rounds', 240_000))[1], u['hash'])


RESET_MINUTES = 30


def _quiet_send(to, subject, body, text):
    try:
        mailer.send(to, subject, body, text=text)
    except Exception as e:
        sys.stderr.write(f'reset email to {to} failed: {e}\n')


def apply_db_resets():
    """Rows someone added to <prefix>password_reset (login, new_password) become that person's password, hashed;
    the row is deleted either way. This is how an owner who forgot their password and has no email set up gets back in."""
    if store.backend.name != 'mysql':
        return 0
    b = store.backend
    try:
        db = b.db()
        rows = db.query(f'SELECT login, new_password FROM {b.p}password_reset')
    except Exception as e:
        sys.stderr.write(f'password_reset table could not be read: {e}\n')
        return 0
    done = 0
    for r in rows:
        raw, new = str(r['login'] or ''), str(r['new_password'] or '')
        try:
            db.execute(f'DELETE FROM {b.p}password_reset WHERE login = %s', (raw,))
        except Exception:
            continue
        login = login_of(raw)
        if login not in users():
            store.log('password reset', raw, 'Ignored a password reset row in the database: no such account')
            continue
        if len(new) < 10:
            store.log('password reset', login, 'Ignored a password reset row in the database: the password was shorter than 10 characters')
            continue
        set_user(login, password=new)
        with lock:
            us = users(); us[login]['passwordChanged'] = stamp(); save_users(us)
            for tk, s in list(sessions.items()):
                if s['user'] == login:
                    sessions.pop(tk)
        store.log('password reset', login, 'Password reset from the database')
        done += 1
    return done


def rename_user(old, new):
    """Change the email someone signs in with: their record, their open sessions, their spelling settings and what
    features keep under their email (blog authorship) all move to the new address."""
    old, new = old.strip().lower(), new.strip().lower()
    with lock:
        us = users()
        if new in us or any((x or {}).get('username') == new for x in us.values()):
            raise ValueError('Another account already uses that email')
        if old not in us:
            raise ValueError('No such account')
        us = {(new if k == old else k): v for k, v in us.items()}
        us[new]['emailChanged'] = stamp()
        save_users(us)
        for s in sessions.values():
            if s['user'] == old:
                s['user'] = new
    g = store.get(Handler.grammar_key(old), None)
    if g is not None:
        store.put(Handler.grammar_key(new), g, note='Spelling settings moved to the new email')
        store.delete(Handler.grammar_key(old))
    features.renamed_user(old, new, sys.modules[__name__])


def valid_login(login):
    return bool(re.fullmatch(r'[A-Za-z0-9._%+@-]{2,120}', login or ''))


def role_of(login):
    return users().get(login, {}).get('role')


def all_perms():
    return {**CORE_PERMS, **features.perms()}


def perms_of(login):
    role = role_of(login)
    if role not in ROLES:
        return set()
    names = set(CORE_ROLE_PERMS.get(role, set())) | features.role_perms().get(role, set())
    return set(all_perms()) if _EVERYTHING in names else names


def can(login, perm):
    return bool(login) and (perm is None or perm in perms_of(login))


def google_allows(email):
    """A Google account may sign in when it is a user here, or its email or domain is allowed."""
    g = config()['google']
    email = email.lower()
    if email in users():
        return users()[email].get('role')
    domain = email.rsplit('@', 1)[-1]
    if email in [e.lower() for e in g['allowedEmails']] or domain in [d.lower().lstrip('@') for d in g['allowedDomains']]:
        return g.get('newUserRole') if g.get('newUserRole') in ROLES and g.get('newUserRole') != 'owner' else 'editor'
    return None


# ================================================================ HTTP

APP = apppath.APP          # the admin app, its API and its previews: /admin, or ADMIN_PATH in cms-config.py (apppath.py)
docsproxy.check_clash(APP, apppath.RESERVED | {apppath.BUILTIN, '/_forms', '/_cms', '/_team'})
LEGACY_APP_PATHS = ('/api/', '/preview', '/theme-preview/', '/staging', '/env/')   # older root addresses: platform host only
OAUTH_PATHS = ('/api/auth/google', '/api/auth/google/callback')   # registered with Google: answered at the root on every host
APP_HEADERS = (('X-Robots-Tag', 'noindex, nofollow, noarchive'), ('X-Frame-Options', 'SAMEORIGIN'),
               ('Referrer-Policy', 'same-origin'), ('X-Covation-App', 'admin'))


def shadowed_by_app(rel):
    """A site page whose address the admin app takes (/admin, /admin/…, or the chosen ADMIN_PATH): never in the sitemap."""
    return apppath.is_app('/' + re.sub(r'\.html?$', '', rel.lstrip('/'), flags=re.I))


def preview_html(text, prefix=APP + '/preview/'):
    """Draft pages shown at /admin/preview/: point site-root links at the drafts too, and links to pages
    use the address people see (about.html -> about, index.html -> ./), as they will when published."""
    text = PAGE_HREF.sub(lambda m: m.group(1) + (m.group(3) or './' if m.group(4).lower() == 'index' else m.group(3) + m.group(4)) + (m.group(5) or ''), text)
    return re.sub(r'(\s(?:src|href|poster|action|data-src)=["\'])/(?!/|preview/|theme-preview/|env/|admin/|' + re.escape(APP[1:]) + '/|api/|_forms/|_team/)',
                  lambda m: m.group(1) + prefix, text)


# href="about.html#team" on a link: group 3 is the folder part, 4 the name, 5 the #/? rest
PAGE_HREF = re.compile(r'''(<a\b[^>]*?\shref=(["']))(?![a-z][a-z0-9+.-]*:|//)((?:[^"'#?]*/)?)([^"'#?/]+)\.html?((?:[#?][^"']*)?)(?=\2)''', re.I)


GZIP_EXT = {'.html', '.htm', '.css', '.js', '.mjs', '.svg', '.json', '.xml', '.txt', '.webmanifest', '.map', '.ico'}
_gz_cache, _gz_lock = {}, threading.Lock()


def gzipped(p, st):
    """The file compressed, or None when that doesn't make it smaller. Remembered by path, size and time (up to 64 MB)."""
    import gzip
    key = (str(p), st.st_size, st.st_mtime_ns)
    with _gz_lock:
        if key in _gz_cache:
            return _gz_cache[key]
    gz = p.with_name(p.name + '.gz')
    if gz.is_file() and gz.stat().st_mtime >= st.st_mtime:
        body = gz.read_bytes()
    else:
        data = p.read_bytes()
        body = gzip.compress(data, compresslevel=6, mtime=0) if len(data) > 512 else None
        if body is not None and len(body) >= len(data) * 0.95:
            body = None
    with _gz_lock:
        if sum(len(v or b'') for v in _gz_cache.values()) > 64 * 1024 * 1024:
            _gz_cache.clear()
        _gz_cache[key] = body
    return body


class Server(ThreadingHTTPServer):
    # The admin loads some 30 modules at once and browsers open several connections each: the default queue of 5
    # waiting connections made the system reset the rest ("connection reset", a screen that failed to load).
    request_queue_size = 256
    daemon_threads = True


class Handler(SimpleHTTPRequestHandler):
    server_version = 'CovationLabs'
    extra = ()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLISHED), **kwargs)

    def starting(self):
        """While the CMS starts (its files coming back from the database after a deploy): 503 with a page that reloads
        itself, so the port answers at once and the host never shows a bad gateway."""
        if READY.is_set():
            return False
        import filestore
        total, done = filestore.state.get('restore_total') or 0, filestore.state.get('restore_done') or 0
        what = (f'Bringing the site\'s files back from the database: {done:,} of {total:,}.' if total else 'Starting up.')
        path = urllib.parse.urlparse(self.path).path
        if '/api/' in path:
            body = json.dumps({'error': 'The CMS is starting. ' + what, 'starting': True}).encode()
            ctype = 'application/json'
        else:
            body = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, '
                    'initial-scale=1"><meta http-equiv="refresh" content="3"><meta name="robots" content="noindex"><title>Starting'
                    '</title></head><body style="font:16px/1.5 system-ui,sans-serif;max-width:560px;margin:20vh auto;padding:0 20px;'
                    f'color:#242E63"><h1 style="font-size:22px">The site is starting</h1><p>{html.escape(what)}</p><p style="color:#666">'
                    'This page reloads by itself.</p></body></html>').encode()
            ctype = 'text/html; charset=utf-8'
        self.send_response(503)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Retry-After', '3')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)
        return True

    def log_message(self, fmt, *args):
        if self.command == 'POST' or (len(args) > 1 and str(args[1])[:1] == '5'):
            sys.stderr.write('%s %s\n' % (self.command, fmt % args))

    def guess_type(self, path):
        if str(path).lower().endswith('.md'):     # the live site's Markdown copies of pages (features/seo.py)
            return 'text/markdown; charset=utf-8'
        return super().guess_type(path)

    def end_headers(self):
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'strict-origin-when-cross-origin')
        for k, v in self.extra:
            self.send_header(k, v)
        super().end_headers()

    def list_directory(self, path):
        self.send_error(404)

    # ---- small helpers
    def send(self, body, ctype='application/json', status=200, headers=()):
        if isinstance(body, str):
            body = body.encode('utf-8')
        if ctype.startswith('text/markdown'):       # a page's Markdown copy for agents: never listed in place of the page
            ctype = 'text/markdown; charset=utf-8'
            headers = list(headers) + [('X-Robots-Tag', 'noindex')]
        self.send_response(status)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        headers = self.with_app_headers(headers)
        if not any(k.lower() == 'cache-control' for k, _ in headers):
            self.send_header('Cache-Control', 'no-store')
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def with_app_headers(self, headers):
        """Every response of the admin app (pages, API, previews, errors) tells search engines to stay away."""
        if not getattr(self, 'is_app', False):
            return headers
        have = {k.lower() for k, _ in headers}
        return list(headers) + [(k, v) for k, v in APP_HEADERS if k.lower() not in have]

    def json(self, data, status=200, headers=()):
        zone = datetime.datetime.now().astimezone().isoformat()[-6:]      # stamp() has no zone: the admin adds this one
        self.send(json.dumps(apppath.data(data), ensure_ascii=False), 'application/json; charset=utf-8', status, [*headers, ('X-CMS-Zone', zone)])

    def fail(self, message, status=400):
        self.json({'error': message}, status)

    def redirect(self, to, headers=(), status=302):
        self.send_response(status)
        self.send_header('Location', apppath.url(to))
        self.send_header('Content-Length', '0')
        headers = self.with_app_headers(headers)
        if getattr(self, 'is_app', False):
            headers = list(headers) + [('Cache-Control', 'no-store')]
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()

    def body_bytes(self, limit=25 * 1024 * 1024):
        n = int(self.headers.get('Content-Length') or 0)
        if n > limit:
            raise ValueError('Too large')
        return self.rfile.read(n)

    def body_json(self):
        try:
            return json.loads(self.body_bytes() or b'{}')
        except ValueError:
            return {}

    def query(self):
        return {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).items()}

    def cookie(self, name):
        for part in (self.headers.get('Cookie') or '').split(';'):
            k, _, v = part.strip().partition('=')
            if k == name:
                return v
        return None

    def secure(self):
        return (self.headers.get('X-Forwarded-Proto') == 'https' or os.environ.get('CMS_SECURE') == '1'
                or config()['publicUrl'].startswith('https://'))

    def base_url(self):
        u = config()['publicUrl'].rstrip('/')
        if u:
            return u
        proto = self.headers.get('X-Forwarded-Proto') or 'http'
        return f'{proto}://{self.headers.get("Host", "localhost")}'

    def client_ip(self):
        """The visitor's address, behind as many proxies as TRUST_PROXY says (clientip.py)."""
        return clientip.visitor(self)

    def session_cookie(self, token, max_age):
        c = f'cms_session={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={max_age}'
        return c + '; Secure' if self.secure() else c

    def user(self):
        # Without the site lock: a publish holds it for as long as it builds, and every page of the admin would wait.
        # The dict lookup and pop are atomic, and users.json is replaced whole (save_json), so a read never sees half.
        token = self.cookie('cms_session') or ''
        s = sessions.get(token)
        if s and s['expires'] > time.time() and s['user'] in users():
            return s['user']
        sessions.pop(token, None)
        return None

    def start_session(self, login):
        token = secrets.token_urlsafe(32)
        with lock:
            sessions[token] = {'user': login, 'expires': time.time() + SESSION_HOURS * 3600, 'started': stamp(),
                               'agent': (self.headers.get('User-Agent') or '')[:300], 'ip': self.client_ip()}
            all_users = users()
            if login in all_users:
                all_users[login]['previousLogin'] = all_users[login].get('lastLogin', '')
                all_users[login]['lastLogin'] = stamp()
                save_users(all_users)
        return self.session_cookie(token, SESSION_HOURS * 3600)

    def serve_file(self, p, ctype=None):
        headers = []
        ctype = ctype or mimetypes.guess_type(p.name)[0] or 'application/octet-stream'
        if ADMIN / 'vendor' in p.parents:
            # Libraries the admin ships (the block editor, the grammar checker): versioned folders, so cache them for good,
            # and send the gzipped copy next to the file when the browser takes it (4 MB becomes about 1 MB).
            headers.append(('Cache-Control', 'public, max-age=31536000, immutable'))
            gz = p.with_name(p.name + '.gz')
            if gz.is_file() and 'gzip' in (self.headers.get('Accept-Encoding') or ''):
                return self.send(gz.read_bytes(), ctype, headers=headers + [('Content-Encoding', 'gzip'), ('Vary', 'Accept-Encoding')])
        elif apppath.MOVED and ADMIN in p.parents and p.suffix.lower() in ('.js', '.mjs', '.html', '.css', '.json'):
            return self.send(apppath.text(p.read_text(encoding='utf-8')), ctype, headers=headers)
        self.send(p.read_bytes(), ctype, headers=headers)

    # ---- GET
    def request_host(self):
        return (self.headers.get('Host') or '').split(':')[0].lower().rstrip('.')

    def customer_host(self):
        """The request came in on the site's own domain (or a test environment's), not the address the CMS runs at.
        There only /admin belongs to the app; every other path is the published site."""
        s = settings()
        host = self.request_host()
        names = set()
        if s.get('customDomain'):
            d = s['customDomain'].lower()
            names |= {d, 'www.' + d, d[4:] if d.startswith('www.') else d}
        names |= {str(e.get('domain') or '').lower() for e in s.get('environments') or [] if e.get('domain')}
        return bool(host) and host in names

    def admin_off_here(self):
        """The custom domain (and a test environment's domain) is for the published static site only: the admin, its API,
        the previews and sign-in are never answered there. They stay at the address the CMS runs at."""
        return self.customer_host()

    def app_route(self, path):
        """Where a request for path goes in the admin app, or None for the published site:
        /admin… on every host; the older root addresses (/api/, /preview…) on the platform host only."""
        if path in OAUTH_PATHS:
            return path
        if path == APP or path.startswith(APP + '/'):
            return path[len(APP):] or '/'
        if apppath.MOVED and (path == apppath.BUILTIN or path.startswith(apppath.BUILTIN + '/')) and not self.customer_host():
            rest = path[len(apppath.BUILTIN):] or '/'           # /admin… after ADMIN_PATH moved the app: an older link
            return rest if rest.startswith('/api/') else 'moved:' + rest
        if any(path == x.rstrip('/') or path.startswith(x.rstrip('/') + '/') for x in LEGACY_APP_PATHS) and not self.customer_host():
            return 'legacy:' + path
        return None

    def docs(self, path):
        """The Mintlify docs at /docs (DOCS_ORIGIN), on the CMS's own host only. True when answered."""
        if not docsproxy.ORIGIN or self.customer_host():
            return False
        if docsproxy.handles(path):
            docsproxy.forward(self)
            return True
        to = docsproxy.home_redirect(path)
        if to and (FRONT or (PUBLISHED / 'index.html').exists()):
            to = None                                   # a published home page is the site's front door; /docs stays
        if to and self.command in ('GET', 'HEAD'):
            q = urllib.parse.urlparse(self.path).query
            self.redirect(to + ('?' + q if q else ''))
            return True
        return False

    def do_GET(self):
        if self.starting():
            return
        path = urllib.parse.urlparse(self.path).path
        if self.docs(path):
            return
        if self.front_or_published(path):
            return
        route = self.app_route(path)
        if route is None:
            if ('GET', path) in features.PUBLIC:
                return features.PUBLIC[('GET', path)](self)
            return self.public(path)
        self.is_app = True
        if self.admin_off_here():
            return self.send('Not found', 'text/plain; charset=utf-8', 404)
        if route in OAUTH_PATHS:
            return self.api('GET', route[len('/api/'):])
        if route.startswith('moved:'):                   # /admin… while the app lives at ADMIN_PATH: go there
            query = ('?' + self.path.split('?', 1)[1]) if '?' in self.path else ''
            return self.redirect(APP + route[len('moved:'):] + query)
        if route.startswith('legacy:'):                  # an older bookmark or link: the same thing, under /admin
            old = route[len('legacy:'):]
            if old.startswith('/api/'):
                return self.api('GET', old[len('/api/'):])
            query = ('?' + self.path.split('?', 1)[1]) if '?' in self.path else ''
            return self.redirect(APP + old + query)
        return self.app_get(route)

    def app_get(self, sub):
        """A GET under /admin: the app's page, its files, its API and the previews."""
        if sub == '/':
            return self.serve_file(ADMIN / 'index.html', 'text/html; charset=utf-8')
        if sub.startswith('/api/'):
            return self.api('GET', sub[len('/api/'):])
        if sub == '/preview' or sub.startswith('/preview/'):
            return self.preview(sub[len('/preview'):], prefix=APP + '/preview/')
        if sub == '/staging' or sub.startswith('/staging/'):
            return self.redirect(APP + '/env/staging/' + sub[len('/staging/'):])
        if sub.startswith('/env/'):
            env, _, rest = sub[len('/env/'):].partition('/')
            if env not in env_ids() or env == PROD:
                return self.send('Not found', 'text/plain; charset=utf-8', 404)
            if not _ and not rest:
                return self.redirect(f'{APP}/env/{env}/')
            if not env_dir(env).exists() and self.user():
                return self.send(f'<!doctype html><meta charset="utf-8"><meta name="robots" content="noindex, nofollow, noarchive">'
                                 f'<title>{env} is empty</title><p style="font:16px system-ui;margin:3em">'
                                 f'Nothing is on {env} yet. <a href="{APP}/publish">Publish to it</a> first.</p>',
                                 'text/html; charset=utf-8', 404)
            return self.preview('/' + rest, base=env_dir(env), prefix=f'{APP}/env/{env}/', env=env)
        if sub.startswith('/theme-preview/'):
            theme_id, _, rest = sub[len('/theme-preview/'):].partition('/')
            d = template_dir(theme_id)
            return self.preview('/' + rest, base=d / 'site' if d else None, prefix=f'{APP}/theme-preview/{theme_id}/')
        if sub == '/brand-logo':                                 # the site's logo (Settings › Site logo), for its preview there
            if not can(self.user(), 'site.view'):
                return self.send('Not found', 'text/plain; charset=utf-8', 404)
            return self.brand_logo()
        if sub in ('/invite', '/invite/'):                       # the page an invitation link opens (features/team.py)
            return self.serve_file(ADMIN / 'invite.html', 'text/html; charset=utf-8')
        if sub.startswith('/edit/') or sub == '/edit':           # /admin/edit/about.html: the page editor for that page
            return self.serve_file(ADMIN / 'editor.html', 'text/html; charset=utf-8')
        p = (ADMIN / urllib.parse.unquote(sub).lstrip('/')).resolve()
        if ADMIN in p.parents and p.is_file():
            return self.serve_file(p)
        if '.' not in sub.rstrip('/').rsplit('/', 1)[-1]:   # /admin/settings, /admin/blog/…: the app opens that screen
            return self.serve_file(ADMIN / 'index.html', 'text/html; charset=utf-8')
        return self.send('Not found', 'text/plain; charset=utf-8', 404)

    def do_HEAD(self):
        if self.starting():
            return
        path = urllib.parse.urlparse(self.path).path
        if self.docs(path):
            return
        if FRONT and not self.customer_host() and (path == PUBLISHED_AT.rstrip('/') or path.startswith(PUBLISHED_AT)
                                                   or self.app_route(path) is None):
            return self.do_GET()                         # send() leaves the body out of a HEAD answer
        if self.app_route(path) is not None:
            return self.do_GET()                         # send() leaves the body out of a HEAD answer
        return self.public(path, head=True)

    def resolve(self, base, path):
        """A request path to a file in base, with pretty addresses (/pricing -> pricing.html, /blog/ -> blog/index.html)."""
        rel = urllib.parse.unquote(path).lstrip('/')
        if hidden(rel):
            return None
        p = (base / rel).resolve()
        if p != base and base not in p.parents:
            return None
        if p.is_dir() and (p / 'index.html').is_file():
            p = p / 'index.html'
        elif not p.exists() and (base / (rel + '.html')).is_file():
            p = base / (rel + '.html')
        elif not p.exists() and rel.endswith('/') and (base / (rel.rstrip('/') + '.html')).is_file():
            p = base / (rel.rstrip('/') + '.html')        # /about/ in the drafts is about.html
        return p if p.is_file() else None

    def is_ai_bot(self):
        agent = (self.headers.get('User-Agent') or '').lower()
        return any(b.lower() in agent for b in AI_BOTS)

    def front_or_published(self, path):
        """With FRONT_SITE, on the address the CMS runs at: / is that folder and /preview/ the published site.
        True when answered. The site's own domain is unchanged: it gets the published site at /."""
        if not FRONT or self.customer_host():
            return False
        if path == PUBLISHED_AT.rstrip('/') or path.startswith(PUBLISHED_AT):
            self.is_app = True                          # noindex: the published site's real address is its own domain
            if path == PUBLISHED_AT.rstrip('/'):
                q = urllib.parse.urlparse(self.path).query
                self.redirect(PUBLISHED_AT + ('?' + q if q else ''))
                return True
            if not (PUBLISHED / 'index.html').is_file():
                body = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
                        '<title>Not published yet</title></head><body style="font:16px/1.55 system-ui,sans-serif;max-width:34rem;margin:15vh auto;padding:0 1.25rem;color:#222">'
                        '<h1 style="font-size:1.35rem;margin:0 0 .5rem">Nothing is published yet</h1>'
                        f'<p style="margin:0 0 1rem;color:#555">Make the site in the admin and press Publish: it shows here.</p>'
                        f'<p><a href="{html.escape(APP)}">Open the admin</a></p></body></html>')
                self.send(body, 'text/html; charset=utf-8', 404)
                return True
            self.preview(path[len(PUBLISHED_AT) - 1:], base=PUBLISHED, prefix=PUBLISHED_AT, env=PROD, public=True)
            return True
        if self.app_route(path) is not None or ('GET', path) in features.PUBLIC:
            return False
        p = self.resolve(FRONT, path)
        if not p:
            if path.endswith('/') is False and (FRONT / urllib.parse.unquote(path).lstrip('/')).is_dir():
                self.redirect(path + '/')
                return True
            nf = FRONT / '404.html'
            self.send(nf.read_bytes() if nf.is_file() else b'Not found', 'text/html; charset=utf-8', 404)
            return True
        ctype = 'text/html; charset=utf-8' if p.suffix.lower() in PAGE_EXT else \
            (mimetypes.guess_type(p.name)[0] or 'application/octet-stream')
        self.send(p.read_bytes(), ctype, headers=[('Cache-Control', 'no-cache')])
        return True

    def public(self, path, head=False):
        s = settings()
        if s['blockAiBots'] and self.is_ai_bot() and urllib.parse.unquote(path) != '/robots.txt':
            return self.send('Not available to AI crawlers', 'text/plain; charset=utf-8', 403)
        if not PUBLISHED.exists():
            return self.send('<!doctype html><meta charset="utf-8"><title>Not published yet</title>'
                             '<meta name="robots" content="noindex">'
                             '<p style="font:16px system-ui;margin:3em">This site is not published yet.</p>', 'text/html; charset=utf-8', 404)
        for fn in features._each('public_answer'):      # 301s, 410 Gone, the trailing slash, an earlier domain (features/urls.py)
            got = fn(self, path, head)
            if got is True:
                return
            path = got or path
        rel = urllib.parse.unquote(path).lstrip('/')
        if clean_urls() and rel.endswith(('.html', '.htm')) and (PUBLISHED / rel.rsplit('.', 1)[0] / 'index.html').is_file():
            return self.redirect('/' + rel.rsplit('.', 1)[0] + '/' + (('?' + self.path.split('?', 1)[1]) if '?' in self.path else ''), status=301)
        p = self.resolve(PUBLISHED, path)
        if not p:
            nf = PUBLISHED / '404.html'
            return self.send(nf.read_bytes() if nf.is_file() else b'Not found', 'text/html; charset=utf-8', 404)
        if p.is_dir() is False and path.endswith('/') is False and (PUBLISHED / urllib.parse.unquote(path).lstrip('/')).is_dir():
            return self.redirect(path + '/')
        self.path = '/' + rel_of(p, PUBLISHED)
        self.extra = [('Cache-Control', 'no-cache')]
        if not s['liveIndexing']:
            self.extra.append(('X-Robots-Tag', 'noindex, nofollow'))
        elif p.suffix.lower() == '.md':                  # a page's Markdown copy for agents: never listed in place of the page
            self.extra.append(('X-Robots-Tag', 'noindex'))
        if p.suffix.lower() == '.svg':
            self.extra.append(('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; sandbox"))
        if not head and p.suffix.lower() in GZIP_EXT and 'gzip' in (self.headers.get('Accept-Encoding') or '').lower():
            return self.send_gzipped(p)
        return super().do_HEAD() if head else super().do_GET()

    def send_gzipped(self, p):
        """A text file of the site, compressed (a .gz made by Publish, else compressed once and remembered)."""
        st = p.stat()
        modified = self.date_time_string(int(st.st_mtime))
        since = self.headers.get('If-Modified-Since')
        if since:
            try:
                import email.utils
                if int(st.st_mtime) <= email.utils.parsedate_to_datetime(since).timestamp():
                    self.send_response(304)
                    self.send_header('Last-Modified', modified)
                    self.send_header('Vary', 'Accept-Encoding')
                    self.end_headers()
                    return
            except (TypeError, ValueError, IndexError, OverflowError):
                pass
        ctype = mimetypes.guess_type(p.name)[0] or 'application/octet-stream'
        if ctype.startswith('text/') or ctype in ('application/javascript', 'application/json', 'image/svg+xml', 'application/xml'):
            ctype += '; charset=utf-8'
        body = gzipped(p, st)
        if body is None:
            return self.send(p.read_bytes(), ctype, headers=[('Last-Modified', modified), ('Vary', 'Accept-Encoding')])
        self.send(body, ctype, headers=[('Content-Encoding', 'gzip'), ('Vary', 'Accept-Encoding'), ('Last-Modified', modified)])

    def preview(self, path, base=SITE, prefix=APP + '/preview/', env='preview', public=False):
        """Draft site, a theme or a test environment, for signed-in people only (public: the published site at /preview/)."""
        if not public and not can(self.user(), 'site.view'):            # sign in, then come back to this page (admin/signin.js)
            here = urllib.parse.urlparse(self.path)
            back = here.path + ('?' + here.query if here.query else '')
            return self.redirect(APP + '/?next=' + urllib.parse.quote(back, safe='/'))
        p = self.resolve(base, path or '/') if base else None
        headers = []                            # the app's noindex headers come from send()
        if not p and base == SITE:              # a page a feature makes (a blog post): drafts show it as it would publish
            rel = urllib.parse.unquote(path or '/').lstrip('/')
            made = feature_pages()
            for cand in (rel, rel.rstrip('/') + '/index.html' if rel else 'index.html', rel + '.html'):
                if cand in made:
                    text = made[cand]
                    ctype = 'text/html; charset=utf-8' if cand.endswith(tuple(PAGE_EXT)) else \
                        (mimetypes.guess_type(cand)[0] or 'application/octet-stream') if isinstance(text, bytes) else \
                        (mimetypes.guess_type(cand)[0] or 'text/plain') + '; charset=utf-8'
                    if cand.endswith('.svg'):
                        headers.append(('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; sandbox"))
                    if ctype.startswith('text/html'):          # page transforms are for pages, never for scripts or styles
                        text = transform_page(text, cand, 'preview')
                    if rel and not rel.endswith('/') and cand.endswith('/index.html'):
                        return self.redirect(f'{prefix}{rel}/')
                    return self.send(preview_html(text, prefix) if ctype.startswith('text/html') else text, ctype, headers=headers)
        if not p:
            shown = '/' + re.sub(r'(^|/)index[.]html?$|[.]html?$', '', urllib.parse.unquote(path or '/').lstrip('/')).strip('/')
            if not re.search(r'\.[A-Za-z0-9]{1,5}$', shown) or re.search(r'\.html?$', path or '', re.I):   # a page, not a file
                where_ = 'this theme' if '/theme-preview/' in prefix else 'the drafts' if base == SITE else 'this environment'
                body = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
                        '<meta name="robots" content="noindex"><title>No page here</title></head>'
                        '<body style="font:16px/1.55 system-ui,sans-serif;max-width:34rem;margin:15vh auto;padding:0 1.25rem;color:#222">'
                        f'<h1 style="font-size:1.35rem;margin:0 0 .5rem">There is no page at {html.escape(shown)} in {where_}</h1>'
                        '<p style="margin:0 0 1rem;color:#555">A link points here, but no page has this address. Visitors to the live site would see '
                        '“page not found” too. Make the page in Pages › New page, or change the link.</p>'
                        f'<p><a href="{html.escape(prefix)}">Back to the home page</a></p></body></html>')
                return self.send(body, 'text/html; charset=utf-8', 404)
            return self.send('Not found', 'text/plain', 404)
        if p.suffix.lower() in PAGE_EXT:
            text = read(p)
            if env == 'preview':
                text = transform_page(text, rel_of(p, base), 'preview')
            return self.send(preview_html(text, prefix), 'text/html; charset=utf-8', headers=headers)
        if p.suffix.lower() == '.svg':
            headers.append(('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; sandbox"))
        if p.suffix.lower() == '.css':          # site-root url(/...) inside stylesheets point at the drafts too
            css = re.sub(r'url\((["\']?)/(?!/)', lambda m: f'url({m.group(1)}{prefix}', read(p))
            return self.send(css, 'text/css; charset=utf-8', headers=headers)
        return self.send(p.read_bytes(), mimetypes.guess_type(p.name)[0] or 'application/octet-stream', headers=headers)

    # ---- POST
    def other_method(self):
        """PUT, PATCH, DELETE and OPTIONS: only the docs take them."""
        if not self.docs(urllib.parse.urlparse(self.path).path):
            self.send_error(501)

    do_PUT = do_PATCH = do_DELETE = do_OPTIONS = other_method

    def do_POST(self):
        if self.starting():
            return
        path = urllib.parse.urlparse(self.path).path
        if self.docs(path):
            return
        if ('POST', path) in features.PUBLIC:
            return features.PUBLIC[('POST', path)](self)
        route = self.app_route(path)
        if route is None or not (route.startswith('/api/') or route.startswith('legacy:/api/')):
            return self.send_error(405)
        self.is_app = True
        if self.admin_off_here():
            return self.send('Not found', 'text/plain; charset=utf-8', 404)
        if self.headers.get('X-CMS') != '1':          # a form on another site cannot add this header
            return self.fail('Missing header', 403)
        return self.api('POST', route.split('/api/', 1)[1])

    def do_DELETE(self):
        path = urllib.parse.urlparse(self.path).path
        if ('DELETE', path) in features.PUBLIC and not self.starting():
            return features.PUBLIC[('DELETE', path)](self)
        self.send_error(405)

    # ---- API
    OPEN = {('GET', 'auth/options'), ('POST', 'login'), ('GET', 'auth/google'), ('GET', 'auth/google/callback'),
            ('GET', 'setup/status'), ('POST', 'setup/test'), ('POST', 'setup/create'), ('POST', 'setup/database'), ('POST', 'setup/admin'),
            ('GET', 'auth/reset-help'), ('POST', 'password/forgot'), ('POST', 'password/reset')}

    # ---- first-time setup: the database, then the first account. Only while nobody has an account.
    def setup_allowed(self, b=None):
        if users():
            raise ValueError('This CMS is already set up. Sign in.')
        if not clientip.same_computer(self) and str((b or {}).get('code', '')).strip().upper() != SETUP_CODE:
            raise ValueError('Enter the setup code shown in the terminal where the CMS runs')

    def get_setup_status(self):
        self.json({'needed': not users(), 'database': store.backend.name, 'filesAllowed': files_allowed(),
                   'codeNeeded': not clientip.same_computer(self), 'siteName': settings()['siteName'],
                   'db': SETUP_DB, 'keepWarning': keep_warning(), 'keptOn': config_kept(),
                   'configFile': str(CONFIG_FILE) if not users() and config_kept() in ('volume', 'file') else ''})

    def post_setup_test(self):
        """Try the connection; a database that does not exist yet is created with the same account when it may."""
        b = self.body_json()
        self.setup_allowed(b)
        self.json(dbsetup.check(db_from_form(b)))

    def post_setup_create(self):
        """Create the database and the CMS's user once with an administrator account (never saved)."""
        b = self.body_json()
        self.setup_allowed(b)
        self.json(dbsetup.create_with_admin(db_from_form(b), str(b.get('adminUser') or '').strip(), str(b.get('adminPassword') or '')))

    def post_setup_database(self):
        b = self.body_json()
        self.setup_allowed(b)
        info = dbsetup.check(db_from_form(b))
        if not info['ok']:
            raise ValueError(info['message'])
        self.json({'ok': True, **connect_database(b, 'use' if info['users'] else 'copy')})

    def post_setup_admin(self):
        """Setup's second screen: site title, username, password, email, search engine visibility."""
        b = self.body_json()
        self.setup_allowed(b)
        if store.backend.name != 'mysql' and not files_allowed():
            raise ValueError('Connect the database first')
        login = str(b.get('email', '')).strip().lower()
        if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', login) or not valid_login(login):
            raise ValueError('Enter a valid email address')
        username = str(b.get('username') or '').strip().lower()
        if username and not re.fullmatch(r'[a-z0-9._-]{3,60}', username):
            raise ValueError('A username uses 3 to 60 letters, numbers, dots, dashes or underscores')
        password = str(b.get('password') or '')
        if len(password) < 10:
            raise ValueError('Use a password of at least 10 characters')
        site = str(b.get('siteName') or '').strip()
        if not site:
            raise ValueError('Enter the site title')
        lang = str(b.get('language') or '').strip()
        s = load_json(DATA / 'settings.json', {})
        s['siteName'] = site[:100]
        if lang and LANG.match(lang):
            s['language'] = lang
        s['liveIndexing'] = not b.get('discourage')
        save_json(DATA / 'settings.json', s)
        name_starter_site(s['siteName'], s.get('language'))
        store.set_actor(login)
        set_user(login, role='owner', password=password, name=str(b.get('name') or '').strip() or None, username=username or None)
        store.log('set up', 'site', f'Set up the CMS; {login} is the owner')
        self.json({'ok': True}, headers=[('Set-Cookie', self.start_session(login))])
    # What each built-in route needs. GETs not listed need site.view; POSTs not listed need settings.manage.
    PERMS = {
        ('GET', 'files'): 'code.edit', ('GET', 'file'): 'code.edit', ('POST', 'file'): 'code.edit', ('POST', 'files/delete'): 'code.edit',
        ('GET', 'users'): 'users.manage', ('POST', 'users'): 'users.manage', ('POST', 'users/delete'): 'users.manage',
        ('GET', 'dns'): 'settings.manage', ('POST', 'settings'): 'settings.manage', ('POST', 'integrations/test'): 'settings.manage',
        ('POST', 'integrations/keys'): 'settings.manage', ('GET', 'signin'): 'settings.manage', ('POST', 'signin'): 'settings.manage',
        ('GET', 'database'): 'settings.manage', ('POST', 'database/test'): 'settings.manage', ('POST', 'database/create'): 'settings.manage', ('POST', 'branding/logo'): 'settings.manage', ('POST', 'branding/logo/delete'): 'settings.manage', ('POST', 'database/connect'): 'settings.manage', ('GET', 'purge'): 'settings.manage', ('POST', 'purge'): 'settings.manage',
        ('GET', 'activity'): 'site.view', ('GET', 'activity/entry'): 'site.view', ('POST', 'activity/revert'): 'site.view',
        ('POST', 'parts/delete'): 'parts.manage',
        ('POST', 'themes/upload'): 'themes.manage', ('POST', 'themes/upload/part'): 'themes.manage', ('POST', 'themes/upload/done'): 'themes.manage',
        ('POST', 'themes/use'): 'themes.manage', ('POST', 'themes/delete'): 'themes.manage',
        ('POST', 'publish'): 'publish', ('POST', 'publish/promote'): 'promote', ('POST', 'publish/rollback'): 'promote.production',
        ('POST', 'discard'): 'pages.edit', ('POST', 'page'): 'pages.edit',
        ('POST', 'pages/new'): 'pages.manage', ('POST', 'pages/rename'): 'pages.manage', ('POST', 'pages/delete'): 'pages.manage',
        ('POST', 'media/upload'): 'media.manage', ('POST', 'media/delete'): 'media.manage',
        ('POST', 'components'): 'blocks.manage', ('POST', 'components/delete'): 'blocks.manage',
        ('POST', 'password'): 'site.view', ('POST', 'logout'): 'site.view',
        ('GET', 'account'): 'site.view', ('POST', 'account/profile'): 'site.view', ('POST', 'account/sessions/end'): 'site.view',
        ('GET', 'account/grammar'): 'site.view', ('POST', 'account/grammar'): 'site.view',
    }

    def api(self, method, route):
        try:
            route = route.rstrip('/')
            if (method, route) in self.OPEN:
                return getattr(self, f'{method.lower()}_{route.replace("/", "_").replace("-", "_")}')()
            login = self.user()
            if not login:
                return self.fail('Please sign in', 401)
            store.set_actor(login)                  # the activity log names who made each change
            if (method, route) in features.ROUTES:
                perm, fn = features.ROUTES[(method, route)]
                if not can(login, perm or 'site.view'):
                    return self.fail('Your role does not allow this', 403)
                return fn(self, login)
            perm = self.PERMS.get((method, route), 'site.view' if method == 'GET' else 'settings.manage')
            if not can(login, perm):
                return self.fail('Your role does not allow this', 403)
            fn = getattr(self, f'{method.lower()}_{route.replace("/", "_").replace("-", "_")}', None)
            return fn(login) if fn else self.fail('Not found', 404)
        except ValueError as e:
            return self.fail(str(e))
        except Exception as e:
            import traceback
            traceback.print_exc()
            return self.fail(f'Server error: {e}', 500)

    # ---- sign in
    def get_auth_options(self):
        c = config()
        self.json({'google': bool(c['google']['clientId'] and c['google']['clientSecret']),
                   'password': bool(c['passwordLogin']), 'siteName': settings()['siteName']})

    # ---- forgot your password: an emailed link, a row in the database, or the terminal
    def get_auth_reset_help(self):
        """What the sign-in page offers someone who forgot their password. Says nothing about which accounts exist."""
        self.json({'email': mailer.status()['configured'] and config()['passwordLogin'],      # never anything about the database
                   'command': 'python3 cms/server.py adduser you@example.com'})

    def post_password_forgot(self):
        ip = self.client_ip()
        now = time.time()
        count, since = failed_logins.get('forgot:' + ip, (0, now))
        if now - since > 900:                   # five requests per address every 15 minutes
            count, since = 0, now
        if count >= 5:
            return self.fail(f'Too many requests. Try again in {int((since + 900 - now) // 60) + 1} minutes.', 429)
        failed_logins['forgot:' + ip] = (count + 1, since)
        if not mailer.status()['configured']:
            return self.fail('Email is not set up on this site. Use one of the other ways below.', 400)
        login = login_of(str(self.body_json().get('username', '')))
        u = users().get(login)
        if u and '@' in login:
            token = secrets.token_urlsafe(32)
            store.put('resets/' + hashlib.sha256(token.encode()).hexdigest(), {'login': login, 'expires': time.time() + RESET_MINUTES * 60})
            link = f'{self.base_url()}{APP}/reset?token={token}'
            site = settings()['siteName'] or 'your site'
            body = (f'<p>Someone (we hope you) asked to reset the password for {html.escape(login)} on {html.escape(site)}.</p>'
                    f'<p><a href="{html.escape(link)}">Choose a new password</a></p><p style="color:#5E6272">The link works once, for {RESET_MINUTES} minutes. '
                    f'If you did not ask, ignore this email: your password stays the same.</p>')
            threading.Thread(target=lambda: _quiet_send(login, f'{site}: reset your password', body,
                                                         f'Choose a new password: {link}\nThe link works once, for {RESET_MINUTES} minutes.'), daemon=True).start()
        self.json({'ok': True})          # the same answer whether or not the account exists

    def post_password_reset(self):
        b = self.body_json()
        key = 'resets/' + hashlib.sha256(str(b.get('token', '')).encode()).hexdigest()
        r = store.get(key, None)
        if not r or r.get('expires', 0) < time.time() or r.get('login') not in users():
            if r:
                store.delete(key)
            return self.fail('This link has expired or was already used. Ask for a new one.', 410)
        login = r['login']
        u = users()[login]
        new = str(b.get('password', ''))
        problem = password_problem(new, [login.split('@')[0], u.get('username'), *str(u.get('name') or '').split(), settings()['siteName']])
        if problem:
            raise ValueError(problem)
        store.delete(key)
        set_user(login, password=new)
        with lock:
            us = users(); us[login]['passwordChanged'] = stamp(); save_users(us)
            for tk, s in list(sessions.items()):
                if s['user'] == login:
                    sessions.pop(tk)
        store.log('password reset', login, 'Password reset with an emailed link')
        self.json({'ok': True}, headers=[('Set-Cookie', self.start_session(login))])

    def post_login(self):
        apply_db_resets()                       # a reset row added in the database takes effect at the next sign-in
        if not config()['passwordLogin']:
            return self.fail('Sign in with Google', 403)
        ip = self.client_ip()                   # behind a proxy, each visitor's own: one person cannot lock everyone out
        count, until = failed_logins.get(ip, (0, 0))
        if until > time.time():
            return self.fail(f'Too many tries. Wait {int(until - time.time()) + 1} seconds.', 429)
        if until:
            count = 0                           # the pause is over: five more tries before the next one
        b = self.body_json()
        login, password = login_of(str(b.get('username', ''))), str(b.get('password', ''))
        if not check_password(login, password):
            count += 1
            failed_logins[ip] = (count, time.time() + 60 if count >= 5 else 0)
            return self.fail('That username or email and password don\'t match.', 401)
        failed_logins.pop(ip, None)
        self.json({'user': login}, headers=[('Set-Cookie', self.start_session(login))])

    def get_auth_google(self):
        g = config()['google']
        if not g['clientId']:
            return self.redirect('/admin?error=' + urllib.parse.quote('Google sign-in is not set up'))
        state = secrets.token_urlsafe(24)
        params = {'client_id': g['clientId'], 'redirect_uri': self.base_url() + '/api/auth/google/callback',
                  'response_type': 'code', 'scope': 'openid email profile', 'state': state, 'prompt': 'select_account'}
        if len(g['allowedDomains']) == 1 and not g['allowedEmails']:
            params['hd'] = g['allowedDomains'][0].lstrip('@')
        cookie = f'cms_state={state}; Path=/api/auth/google; HttpOnly; SameSite=Lax; Max-Age=600'
        self.redirect('https://accounts.google.com/o/oauth2/v2/auth?' + urllib.parse.urlencode(params),
                      [('Set-Cookie', cookie + ('; Secure' if self.secure() else ''))])

    def get_auth_google_callback(self):
        q = self.query()
        if q.get('state', '').startswith('wm.'):     # connecting Search Console (features/webmaster.py) shares this redirect address
            wm = next((m for m in features.modules if hasattr(m, 'google_oauth_callback')), None)
            if wm:
                return wm.google_oauth_callback(self)
        fail = lambda msg: self.redirect('/admin?error=' + urllib.parse.quote(msg))
        if q.get('error'):
            return fail('Google sign-in was cancelled')
        state = self.cookie('cms_state')
        if not state or not hmac.compare_digest(state, q.get('state', '')):
            return fail('Sign-in expired. Try again.')
        g = config()['google']
        data = urllib.parse.urlencode({'code': q.get('code', ''), 'client_id': g['clientId'], 'client_secret': g['clientSecret'],
                                       'redirect_uri': self.base_url() + '/api/auth/google/callback',
                                       'grant_type': 'authorization_code'}).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request('https://oauth2.googleapis.com/token', data=data), timeout=15) as r:
                token = json.loads(r.read())
        except Exception:
            return fail('Google did not accept the sign-in. Check the client ID, secret and redirect address.')
        # The ID token came straight from Google over HTTPS with our secret, so its claims can be read directly.
        payload = token.get('id_token', '').split('.')[1] if token.get('id_token', '').count('.') == 2 else ''
        claims = json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4)) or b'{}') if payload else {}
        if (claims.get('aud') != g['clientId'] or claims.get('iss') not in ('accounts.google.com', 'https://accounts.google.com')
                or claims.get('exp', 0) < time.time() or not claims.get('email_verified')):
            return fail('That Google account could not be checked')
        email = claims['email'].lower()
        role = google_allows(email)
        if not role:
            return fail(f'{email} does not have access. Ask an admin to add you.')
        if email not in users():
            set_user(email, role=role, name=claims.get('name'))
        elif claims.get('name') and not users()[email].get('name'):
            set_user(email, name=claims.get('name'))
        clear = 'cms_state=; Path=/api/auth/google; Max-Age=0'
        self.redirect('/admin', [('Set-Cookie', self.start_session(email)), ('Set-Cookie', clear)])

    def post_logout(self, login):
        with lock:
            sessions.pop(self.cookie('cms_session') or '', None)
        self.json({'ok': True}, headers=[('Set-Cookie', self.session_cookie('', 0))])

    def get_me(self, login):
        u = users().get(login, {})
        self.json({'user': login, 'name': u.get('name', ''), 'role': u.get('role', 'editor'),
                   'roleName': ROLE_INFO.get(u.get('role'), ('',))[0], 'perms': sorted(perms_of(login)),
                   'hasPassword': bool(u.get('hash')), 'settings': settings(), 'environments': envs(), 'database': store.backend.name, 'filesAllowed': files_allowed(),
                   'username': u.get('username', ''),
                   'passwordLogin': config()['passwordLogin'], 'features': [m.__name__.split('.')[-1] for m in features.modules]})

    # ---- overview and publish
    def get_status(self, login):
        if self.query().get('target') == 'all':     # the publish dialog: how many changes each environment would get
            return self.json({'changesByEnv': {e: len(changes(e)) for e in env_ids()}})
        log = publish_log()
        s, c = settings(), config()
        last = lambda env: next((e for e in log if (e.get('env') in ('live', None) and env == PROD) or e.get('env') == env), None)
        out_envs = []
        for e in envs():
            row = {**e, 'published': env_dir(e['id']).exists(), 'last': last(e['id']), 'next': next_env(e['id']),
                   'url': (live_address() or '/') if e['id'] == PROD else f'{APP}/env/{e["id"]}/', 'r2Folder': r2.folder(e['id']) if r2.configured() else ''}
            if e['id'] != PROD:
                row['waiting'] = waiting(e['id'])
            out_envs.append(row)
        self.json({'changes': changes(), 'first': first_env(), 'environments': out_envs, 'lastPublish': last(PROD),
                   'published': PUBLISHED.exists(), 'canRollback': PREVIOUS.exists(),
                   'deployCommand': bool(c['publish']['command']), 'pages': len(pages()), 'media': len(walk(SITE, MEDIA_EXT)),
                   'liveIndexing': s['liveIndexing'], 'blockAiBots': s['blockAiBots'], 'r2': {**r2.status(), 'upload': s['r2Upload']},
                   'jobs': jobs.running()})

    def post_publish(self, login):
        b = self.body_json()
        target = str(b.get('env') or '') or first_env()
        if target != first_env() and not can(login, 'publish.any'):
            raise ValueError(f'Your role publishes to {first_env()} only')
        only = [str(x) for x in b.get('paths') or []][:500] or None
        self.json(publish(login, str(b.get('note', ''))[:200], target, only=only))

    def post_publish_promote(self, login):
        b = self.body_json()
        source = str(b.get('from') or '')
        if source not in env_ids() or source == PROD:
            raise ValueError('Choose the environment to move on')
        if next_env(source) == PROD and not can(login, 'promote.production'):
            return self.fail('Only an admin can put changes live', 403)
        self.json(promote(login, source, str(b.get('note', ''))[:200]))

    def post_publish_rollback(self, login):
        rollback(login)
        self.json({'ok': True})

    def get_publish_progress(self, login):
        """The checklist of a publish: its build steps, then the upload, the deploy to the host and the search engines."""
        self.json(publish_checklist(self.query().get('entry', '')))

    def get_jobs(self, login):
        j = jobs.get(self.query().get('id', ''))
        self.json(j.public() if j else {'state': 'gone'})

    def get_integrations(self, login):
        admin = can(login, 'settings.manage')
        r2s = r2.status()
        self.json({'email': mailer.status(), 'r2': r2s if admin else {'configured': r2s['configured']},
                   'ai': {'configured': bool(envfile.get('ANTHROPIC_API_KEY')), 'model': envfile.get('ANTHROPIC_MODEL') or ''},
                   'keys': key_status() if admin else [], 'featureErrors': features.errors if admin else []})

    def post_integrations_keys(self, login):
        """Save keys typed in Settings. A secret left empty stays as it is; 'clear' lists the ones to remove."""
        b = self.body_json()
        secret = {k[1] for k in KEYS if k[3]}
        changed = []
        for name, value in (b.get('values') or {}).items():
            if name not in KEY_NAMES:
                continue
            value = str(value or '').strip()
            if name in secret and not value:
                continue
            if not value:
                if name in store.secret_status():
                    store.set_secret(name, None)
                    changed.append(name)
                continue
            if value != (store.secret(name) or ''):
                store.set_secret(name, value)
                changed.append(name)
        for name in b.get('clear') or []:
            if name in KEY_NAMES and name in store.secret_status():
                store.set_secret(name, None)
                changed.append(name)
        if 'ANTHROPIC_API_KEY' in changed:          # install the Claude skills in the new key's workspace, in the background
            try:
                from features import _ai_skills
                _ai_skills.key_changed()
            except Exception as e:
                sys.stderr.write(f'Claude skills sync did not start: {e.__class__.__name__}\n')
        self.json({'ok': True, 'changed': changed, 'keys': key_status(), 'email': mailer.status(), 'r2': r2.status()})

    def get_signin(self, login):
        c = config()
        g = c['google']
        self.json({'passwordLogin': c['passwordLogin'], 'publicUrl': c['publicUrl'], 'allowedDomains': g['allowedDomains'],
                   'allowedEmails': g['allowedEmails'], 'newUserRole': g['newUserRole'], 'google': bool(g['clientId'] and g['clientSecret']),
                   'redirect': (c['publicUrl'].rstrip('/') or self.base_url()) + '/api/auth/google/callback', 'roles': ROLES})

    def post_signin(self, login):
        b = self.body_json()
        c = load_json(DATA / 'config.json', default_config())
        g = c.setdefault('google', {})
        clean = lambda xs: sorted({str(x).strip().lower() for x in (xs if isinstance(xs, list) else str(xs).replace(',', ' ').split()) if str(x).strip()})
        if 'allowedDomains' in b:
            g['allowedDomains'] = [d.lstrip('@') for d in clean(b['allowedDomains'])]
        if 'allowedEmails' in b:
            g['allowedEmails'] = clean(b['allowedEmails'])
        if 'newUserRole' in b:
            if b['newUserRole'] not in ROLES or b['newUserRole'] == 'owner':
                raise ValueError('Choose a role other than owner')
            g['newUserRole'] = b['newUserRole']
        if 'publicUrl' in b:
            url = str(b['publicUrl'] or '').strip().rstrip('/')
            if url and not re.match(r'^https?://[^/\s]+$', url):
                raise ValueError('The CMS address looks like https://cms.example.com')
            c['publicUrl'] = url
        if 'passwordLogin' in b:
            on = bool(b['passwordLogin'])
            if not on and not (config()['google']['clientId'] and config()['google']['clientSecret']):
                raise ValueError('Set up Google sign-in first, or nobody could sign in')
            if not on and '@' not in login:
                raise ValueError('Your account signs in with a password. Sign in with Google first, then turn passwords off.')
            c['passwordLogin'] = on
        save_json(DATA / 'config.json', c)
        self.get_signin(login)

    def get_database(self, login):
        import mysqlstore
        cfg = db_settings()
        # Only whether storage works and how much it holds: never where it is, its name, tables or user (shown nowhere in the admin).
        out = {'backend': store.backend.name}
        if cfg:
            try:
                out['secure'] = bool((mysqlstore.check(cfg) or {}).get('secure'))
                b = store.backend
                out['counts'] = {t: b.q(f'SELECT COUNT(*) AS n FROM {b.p}{t}')[0]['n'] for t in ('options', 'users', 'secrets', 'documents', 'activity')}
            except Exception as e:
                print(f'Storage check failed: {e}', flush=True)
                out['error'] = True
        self.json(out)

    def post_database_test(self, login):
        import mysqlstore
        b = self.body_json()
        if not b.get('password') and db_settings():
            b['password'] = db_settings().get('password', '')
        self.json(dbsetup.check(db_from_form(b)))

    # ---- the site's logo (Settings › Site logo), kept in the database like the site's name; features/sitelogo.py publishes it
    LOGO_TYPES = {'image/png': 'png', 'image/jpeg': 'jpg', 'image/webp': 'webp', 'image/svg+xml': 'svg'}
    LOGO_MAX = 512 * 1024

    def brand_logo(self):
        rec = store.get('branding/logo', None)
        if not rec or not rec.get('data'):
            return self.send('Not found', 'text/plain; charset=utf-8', 404)
        body = base64.b64decode(rec['data'])
        self.send(body, rec['type'], 200, headers=[('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; img-src data:; sandbox"),
                                                   ('Content-Disposition', 'inline; filename="logo"')])

    def post_branding_logo(self, login):
        ctype = (self.headers.get('Content-Type') or '').split(';')[0].strip().lower()
        if ctype not in self.LOGO_TYPES:
            raise ValueError('Upload a PNG, JPG, WebP or SVG picture')
        if int(self.headers.get('Content-Length') or 0) > self.LOGO_MAX:
            raise ValueError(f'The logo must be {self.LOGO_MAX // 1024} KB or smaller. Export it smaller, or use an SVG.')
        data = self.body_bytes(limit=self.LOGO_MAX)
        if not data:
            raise ValueError('The file is empty')
        sniff = {'png': data[:8] == b'\x89PNG\r\n\x1a\n', 'jpg': data[:3] == b'\xff\xd8\xff', 'webp': data[:4] == b'RIFF' and data[8:12] == b'WEBP',
                 'svg': b'<svg' in data[:2048].lower()}
        if not sniff[self.LOGO_TYPES[ctype]]:
            raise ValueError('This file is not the picture type it claims to be')
        if ctype == 'image/svg+xml':
            low = data.lower()
            if re.search(rb'<script|<foreignobject|javascript:|\son[a-z]+\s*=|<iframe|<embed|<object|xlink:href\s*=\s*["\']\s*(?:https?:|//)', low):
                raise ValueError('This SVG holds scripts or outside links. Export it again as a plain picture, or upload a PNG.')
        version = hashlib.sha256(data).hexdigest()[:12]
        store.put('branding/logo', {'type': ctype, 'data': base64.b64encode(data).decode(), 'size': len(data), 'updated': stamp(), 'by': login})
        s = load_json(DATA / 'settings.json', {})
        s.pop('adminLogo', None)
        s['siteLogo'] = version
        save_json(DATA / 'settings.json', s)
        store.log('branding', 'site logo', 'Uploaded a new site logo')
        self.json({'ok': True, 'siteLogo': version})

    def post_branding_logo_delete(self, login):
        store.delete('branding/logo')
        s = load_json(DATA / 'settings.json', {})
        s.pop('adminLogo', None)
        s['siteLogo'] = ''
        save_json(DATA / 'settings.json', s)
        store.log('branding', 'site logo', "Removed the site logo: the theme's own shows again")
        self.json({'ok': True})

    def post_database_create(self, login):
        if role_of(login) not in ('owner', 'admin'):
            return self.fail('Only an owner or admin can set up the database', 403)
        b = self.body_json()
        self.json(dbsetup.create_with_admin(db_from_form(b), str(b.get('adminUser') or '').strip(), str(b.get('adminPassword') or '')))

    def post_database_connect(self, login):
        if role_of(login) not in ('owner', 'admin'):
            return self.fail('Only an owner or admin can change the database', 403)
        b = self.body_json()
        if store.backend.name == 'mysql':
            raise ValueError('The CMS already uses MySQL')
        self.json({'ok': True, **connect_database(b, str(b.get('mode') or 'copy'))})

    def purge_word(self):
        return (settings().get('siteName') or '').strip() or 'purge'

    def get_purge(self, login):
        """What Purge would delete, for the confirmation."""
        self.json({'allowed': can_purge(login), 'word': self.purge_word(), **purge_summary()})

    def post_purge(self, login):
        if not can_purge(login):
            return self.fail('Only an owner can purge the site', 403)
        b = self.body_json()
        if str(b.get('confirm') or '').strip().lower() != self.purge_word().lower():
            return self.fail(f'Type {self.purge_word()} to confirm')
        self.json({'ok': True, **purge(login, media=b.get('media') is True, live=b.get('live') is True)})

    def get_activity(self, login):
        q = self.query()
        rows = store.activity(min(int(q.get('limit') or 50), 200), q.get('before') or None, q.get('target') or None, q.get('user') or None)
        detail = q.get('detail') == '1'
        for r in rows:
            r['revertible'] = not store.undo_problem(r) and can(login, self.undo_need(r.get('target') or ''))
            r['details'] = self.may_see_change(login, r)
            if not detail or not r['details']:
                r.pop('before', None)
                r.pop('after', None)
        self.json(rows)

    @staticmethod
    def undo_need(target):
        """The permission it takes to undo a change to this target from Activity."""
        need = {'doc:users': 'users.manage', 'doc:settings': 'settings.manage', 'doc:config': 'settings.manage'}.get(target)
        return need or ('pages.edit' if target.startswith('file:') else 'settings.manage')

    @staticmethod
    def may_see_change(login, e):
        """The before and after of a change to people, settings or keys are for those who may manage them."""
        t = e.get('target') or ''
        need = 'users.manage' if t == 'doc:users' else 'settings.manage' if t in ('doc:settings', 'doc:config') or t.startswith('secret:') else None
        return not need or can(login, need)

    def get_activity_entry(self, login):
        e = store.backend.activity_entry(int(self.query().get('id') or 0))
        if not e:
            return self.fail('No such change', 404)
        if not self.may_see_change(login, e):
            return self.fail('Your role does not allow seeing the details of this change', 403)
        e['revertible'] = not store.undo_problem(e)
        self.json(e)

    def post_activity_revert(self, login):
        e = store.backend.activity_entry(int(self.body_json().get('id') or 0))
        if not e:
            raise ValueError('No such change')
        if not can(login, self.undo_need(e['target'])):
            return self.fail('Your role does not allow undoing this change', 403)
        store.revert(e['id'], login)
        self.json({'ok': True})

    def post_integrations_test(self, login):
        b = self.body_json()
        if b.get('what') == 'r2':
            return self.json(r2.check())
        if b.get('what') == 'email':
            to = str(b.get('to') or (login if '@' in login else ''))
            if '@' not in to:
                raise ValueError('Enter an email address to send the test to')
            try:
                mailer.send(to, f'Test email from {settings()["siteName"]}', '<p>Email from the site CMS works.</p>', 'Email from the site CMS works.')
                return self.json({'ok': True, 'message': f'Sent a test email to {to} with {mailer.provider()}.'})
            except RuntimeError as e:
                return self.json({'ok': False, 'message': str(e)})
        raise ValueError('Test r2 or email')

    def get_publish_log(self, login):
        self.json(publish_log())

    def post_discard(self, login):
        """Throw away draft changes to one file: put back the published version."""
        rel = str(self.body_json().get('path', ''))
        base = baseline()
        live = site_path(rel, base=base)
        draft = site_path(rel)
        if not draft:
            raise ValueError('No such file')
        if (rel in GENERATED or rel in generated_files(SITE, first_env())) and not draft.exists():
            raise ValueError(f'{rel} is written by Publish from the settings. Publish to update it.')
        if not draft.exists() and (rel in feature_pages() or rel in made_in(base)):
            raise ValueError('This page is made from content (a blog post, a list...). Change it where it is written.')
        with lock:
            if live and live.exists():
                if draft.suffix.lower() in TEXT_EXT and draft.exists():
                    keep_version(draft, login, 'discarded')
                draft.parent.mkdir(parents=True, exist_ok=True)
                if draft.suffix.lower() in PAGE_EXT:
                    draft.write_text(unmark(read(live)), encoding='utf-8')
                    shutil.copystat(live, draft)
                else:
                    shutil.copy2(live, draft)
            elif draft.exists():
                to_trash(draft, 'discarded')
        self.json({'ok': True})

    def get_export(self, login):
        src = PUBLISHED if self.query().get('what') != 'drafts' and PUBLISHED.exists() else SITE
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
            for p in walk(src):
                z.write(p, rel_of(p, src))
        name = f'{slug(settings()["siteName"])}-{"published" if src == PUBLISHED else "drafts"}-{now():%Y-%m-%d}.zip'
        self.send(buf.getvalue(), 'application/zip', headers=[('Content-Disposition', f'attachment; filename="{name}"')])

    # ---- pages
    def get_pages(self, login):
        status = {c['path']: c['change'] for c in changes()}
        self.json([{**page_info(p), 'status': status.get(rel_of(p), 'published')} for p in pages()])

    def get_page(self, login):
        p = site_path(self.query().get('path'), PAGE_EXT)
        if not p or not p.is_file():
            return self.fail('No such page', 404)
        self.send(read(p), 'text/plain; charset=utf-8')

    def post_page(self, login):
        q = self.query()
        p = site_path(q.get('path'), PAGE_EXT)
        if not p or not p.is_file():
            return self.fail('No such page', 404)
        text = self.body_bytes().decode('utf-8')
        if '<html' not in text.lower():
            raise ValueError('That is not an HTML page')
        if q.get('note') == 'restored':
            text = fill_parts(text)     # an old version brings back the page, not old shared parts for every other page
        if p.read_text(encoding='utf-8', errors='replace') != text:
            write_text(p, text, login, q.get('note', ''))
        self.json({'ok': True, 'updatedPages': sync_parts(rel_of(p), text, login), 'modified': mtime(p),
                   **({'text': text} if q.get('note') == 'restored' else {})})

    def post_pages_new(self, login):
        b = self.body_json()
        rel = re.sub(r'[^a-z0-9/_.-]+', '-', str(b.get('path', '')).strip().lower()).strip('/-')
        if not rel:
            raise ValueError('Give the page an address')
        if not rel.endswith('.html'):
            rel += '.html'
        p = site_path(rel, PAGE_EXT)
        if not p:
            raise ValueError('Choose another address')
        if p.exists():
            raise ValueError('A page with that address already exists')
        text = str(b.get('html', ''))
        if '<html' not in text.lower():
            raise ValueError('That is not an HTML page')
        write_text(p, fill_parts(text), login, 'created')
        self.json({'ok': True, 'path': rel_of(p)})

    def post_pages_rename(self, login):
        b = self.body_json()
        src = site_path(b.get('from'), PAGE_EXT)
        to = re.sub(r'[^a-z0-9/_.-]+', '-', str(b.get('to', '')).strip().lower()).strip('/-')
        if to.endswith(('.html', '.htm')) or not src:
            dest = site_path(to, PAGE_EXT)
        else:                                   # a folder page (about/index.html) stays a folder page
            dest = site_path(to + ('/index.html' if src.name == 'index.html' and rel_of(src) != 'index.html' else '.html'), PAGE_EXT)
        if not src or not src.is_file() or not dest:
            raise ValueError('Choose another address')
        if dest == src:
            raise ValueError('That is already its address')
        if dest.exists():
            raise ValueError('A page with that address already exists')
        old_url, new_url = page_url(rel_of(src)), page_url(rel_of(dest))
        with lock:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), dest)
            h = history_dir(rel_of(src))
            if h.exists():
                shutil.move(str(h), history_dir(rel_of(dest)))
        fixed = []
        if b.get('updateLinks'):
            pat = re.compile(r'(href=["\'])(' + re.escape(old_url) + r'|' + re.escape('/' + rel_of(src)) + r')(["\'#?])')
            for p in pages():
                t = read(p)
                new = pat.sub(lambda m: m.group(1) + new_url + m.group(3), t)
                if new != t:
                    write_text(p, new, login, f'link to {rel_of(dest)}')
                    fixed.append(rel_of(p))
        self.json({'ok': True, 'path': rel_of(dest), 'linksUpdated': fixed})

    def post_pages_delete(self, login):
        p = site_path(self.body_json().get('path'), PAGE_EXT)
        if not p or not p.is_file():
            raise ValueError('No such page')
        with lock:
            keep_version(p, login, 'deleted')
            to_trash(p, 'pages')
        self.json({'ok': True})

    def get_history(self, login):
        p = site_path(self.query().get('path'), TEXT_EXT)
        return self.json(versions(rel_of(p))) if p else self.fail('No such file', 404)

    def get_history_file(self, login):
        q = self.query()
        p = site_path(q.get('path'), TEXT_EXT)
        vid = q.get('id', '')
        f = history_dir(rel_of(p)) / vid if p and re.fullmatch(r'[\w.@-]+', vid) else None
        return self.send(read(f), 'text/plain; charset=utf-8') if f and f.is_file() else self.fail('No such version', 404)

    # ---- template: layouts and blocks
    def get_template(self, login):
        d = template_dir(self.query().get('id'))
        self.json(read_template(d) if d else {'id': '', 'name': 'No template', 'layouts': [], 'blocks': [], 'blockStyles': []})

    # ---- themes
    def get_themes(self, login):
        self.json(all_themes())

    def post_themes_upload(self, login):
        name = urllib.parse.unquote(self.query().get('name', '')).strip()
        name = re.sub(r'\.zip$', '', name, flags=re.I) or 'Theme'
        data = self.body_bytes(limit=themes.MAX_BYTES)
        if self.query().get('async') != '1':
            theme_id, report = themes.install(data, name, THEMES)
            theme_meta(THEMES / theme_id)
            return self.json({'ok': True, 'id': theme_id, 'report': report})

        def work(job):                          # the upload screen follows the job: unpacking, pages, parts, blocks
            theme_id, report = themes.install(data, name, THEMES, lambda msg, done=0, total=0: job.step(msg, done, total))
            theme_meta(THEMES / theme_id)
            job.step(f'Done: {len(report["pages"])} pages, {len(report["parts"])} shared parts, {report["blocks"]} blocks')
            return {'id': theme_id, 'report': report}
        self.json({'ok': True, 'job': jobs.start(f'Importing {name}', work, login).id})

    # A big zip comes in parts: a proxy in front of the CMS (Cloudflare: 100 MB) refuses one large request. Each part is
    # appended to a file of its own under cms-data/cache/uploads, and 'done' imports from that file, never all in memory.
    UPLOAD_PART_MAX = 64 * 1024 * 1024

    def _upload_file(self, login, upload_id):
        if not re.fullmatch(r'[a-f0-9]{32}', upload_id or ''):
            raise ValueError('Start the upload again')
        d = DATA / 'cache' / 'uploads'
        return d / f'{upload_id}.zip', d / f'{upload_id}.json'

    def post_themes_upload_part(self, login):
        q = self.query()
        index = int(q.get('i') or 0)
        n = int(self.headers.get('Content-Length') or 0)
        if n <= 0 or n > self.UPLOAD_PART_MAX:
            raise ValueError('Each part of the upload must be under 64 MB')
        try:
            self._upload_part(login, q, index, n)
        except ValueError:
            left = n                                      # read the refused part, so the browser gets the message
            while left > 0:
                got = self.rfile.read(min(left, 1 << 20))
                if not got:
                    break
                left -= len(got)
            raise

    def _upload_part(self, login, q, index, n):
        if index == 0:
            upload_id = secrets.token_hex(16)
            d = DATA / 'cache' / 'uploads'
            d.mkdir(parents=True, exist_ok=True)
            for old in d.glob('*'):                     # parts left by an upload that never finished
                try:
                    if time.time() - old.stat().st_mtime > 6 * 3600:
                        old.unlink()
                except OSError:
                    pass
            path, meta = self._upload_file(login, upload_id)
            meta.write_text(json.dumps({'by': login, 'next': 0}), encoding='utf-8')
            path.write_bytes(b'')
        else:
            upload_id = q.get('upload', '')
            path, meta = self._upload_file(login, upload_id)
        try:
            m = json.loads(meta.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            raise ValueError('The upload expired. Start it again.')
        if m.get('by') != login or m.get('next') != index:
            raise ValueError('The parts arrived out of order. Start the upload again.')
        if path.stat().st_size + n > themes.MAX_BYTES:
            raise ValueError('The zip is larger than 800 MB')
        left = n
        with open(path, 'ab') as f:
            while left:
                chunk = self.rfile.read(min(left, 1 << 20))
                if not chunk:
                    raise ConnectionError('The connection dropped')
                f.write(chunk)
                left -= len(chunk)
        m['next'] = index + 1
        meta.write_text(json.dumps(m), encoding='utf-8')
        self.json({'ok': True, 'upload': upload_id, 'received': path.stat().st_size})

    def post_themes_upload_done(self, login):
        b = self.body_json()
        path, meta = self._upload_file(login, str(b.get('upload') or ''))
        try:
            m = json.loads(meta.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            raise ValueError('The upload expired. Start it again.')
        if m.get('by') != login or not path.is_file():
            raise ValueError('The upload expired. Start it again.')
        if b.get('size') is not None and int(b['size']) != path.stat().st_size:
            path.unlink(missing_ok=True)
            meta.unlink(missing_ok=True)
            raise ValueError('Part of the file did not arrive. Try again.')
        meta.unlink(missing_ok=True)
        name = re.sub(r'\.zip$', '', str(b.get('name') or '').strip(), flags=re.I) or 'Theme'

        def work(job):
            try:
                theme_id, report = themes.install(path, name, THEMES, lambda msg, done=0, total=0: job.step(msg, done, total))
            finally:
                path.unlink(missing_ok=True)
            theme_meta(THEMES / theme_id)
            job.step(f'Done: {len(report["pages"])} pages, {len(report["parts"])} shared parts, {report["blocks"]} blocks')
            return {'id': theme_id, 'report': report}
        self.json({'ok': True, 'job': jobs.start(f'Importing {name}', work, login).id})

    def post_themes_use(self, login):
        use_theme(str(self.body_json().get('id', '')), login)
        self.json({'ok': True})

    def post_themes_delete(self, login):
        """An uploaded theme the site does not use is deleted (its files, and its copy in the database). A built-in
        theme is part of the CMS's code: it is hidden from the list instead, and can be shown again."""
        b = self.body_json()
        theme_id = slug(b.get('id', ''))
        if theme_id == settings().get('template'):
            raise ValueError('The site uses this theme. Switch to another theme first.')
        s = load_json(DATA / 'settings.json', {})
        if (TEMPLATES / theme_id).is_dir() and b.get('source') != 'uploaded':
            hidden = [x for x in s.get('hiddenThemes') or [] if x != theme_id]
            if not b.get('show'):
                hidden.append(theme_id)
            s['hiddenThemes'] = hidden
            save_json(DATA / 'settings.json', s)
            return self.json({'ok': True, 'hidden': not b.get('show')})
        d = THEMES / theme_id
        if not d.is_dir() or theme_meta(d) is None:
            raise ValueError('That theme is not there any more')
        shutil.rmtree(d)
        store.delete('theme-meta/' + theme_id)
        store.log('deleted', 'theme:' + theme_id, f'Deleted the theme {theme_id}')
        self.json({'ok': True, 'deleted': True})

    # ---- media
    def get_media(self, login):
        out = [{'path': rel_of(p), 'url': '/' + rel_of(p), 'name': p.name, 'size': p.stat().st_size,
                'kind': media_kind(p.suffix), 'modified': mtime(p)} for p in walk(SITE, MEDIA_EXT)]
        self.json(sorted(out, key=lambda m: m['modified'], reverse=True))

    def post_media_upload(self, login):
        q = self.query()
        name = pathlib.PurePosixPath(urllib.parse.unquote(q.get('name', ''))).name
        stem, ext = os.path.splitext(name)
        ext = ext.lower()
        if ext not in MEDIA_EXT:
            raise ValueError(f'{ext or "This file type"} cannot be uploaded. Allowed: {", ".join(sorted(MEDIA_EXT))}')
        n = int(self.headers.get('Content-Length') or 0)
        if n > MAX_UPLOAD:
            raise ValueError('The file is larger than 300 MB')
        folder = site_path(q.get('folder') or 'media')
        if not folder:
            raise ValueError('Choose another folder')
        stem = re.sub(r'[^a-z0-9]+', '-', stem.lower()).strip('-') or 'file'
        with lock:
            folder.mkdir(parents=True, exist_ok=True)
            dest, i = folder / f'{stem}{ext}', 1
            while dest.exists():
                dest, i = folder / f'{stem}-{i}{ext}', i + 1
            dest.touch()
        left = n
        with open(dest, 'wb') as f:
            while left:
                chunk = self.rfile.read(min(left, 1 << 20))
                if not chunk:
                    break
                f.write(chunk)
                left -= len(chunk)
        self.json({'ok': True, 'path': rel_of(dest), 'url': '/' + rel_of(dest), 'name': dest.name, 'kind': media_kind(ext)})

    def get_media_usage(self, login):
        p = site_path(self.query().get('path'), MEDIA_EXT)
        if not p:
            return self.fail('No such file', 404)
        self.json([rel_of(f) for f in walk(SITE, TEXT_EXT) if p.name in read(f)])

    def post_media_delete(self, login):
        p = site_path(self.body_json().get('path'), MEDIA_EXT)
        if not p or not p.is_file():
            raise ValueError('No such file')
        with lock:
            to_trash(p, 'media')
        self.json({'ok': True})

    # ---- shared parts and saved components
    def get_parts(self, login):
        found = [(rel_of(p), find_parts(read(p))) for p in pages()]
        out = []
        for f in sorted((DATA / 'parts').glob('*.html')) if (DATA / 'parts').exists() else []:
            html = read(f)
            m = re.search(r'data-part="([^"]+)"', html)
            name = m.group(1) if m else f.stem
            out.append({'name': name, 'html': html, 'pages': [r for r, parts in found if name in parts]})
        self.json(out)

    def post_parts_delete(self, login):
        name = str(self.body_json().get('name', ''))
        f = part_file(name)
        if f.exists():
            f.unlink()
        attr = re.compile(r'\s+data-part="' + re.escape(name) + '"')
        for p in pages():
            t = read(p)
            if attr.search(t):
                write_text(p, attr.sub('', t, count=1), login, f'unshared {name}')
        self.json({'ok': True})

    def get_components(self, login):
        items = [store.get(k, {}) for k in store.keys('components/')]
        self.json([i for i in items if i.get('html')])

    def post_components(self, login):
        b = self.body_json()
        name, html = str(b.get('name', '')).strip(), str(b.get('html', ''))
        if not name or not html:
            raise ValueError('A component needs a name and some HTML')
        save_json(DATA / 'components' / f'{slug(name)}.json',
                  {'name': name, 'category': str(b.get('category') or 'Saved'), 'html': html, 'user': login, 'saved': stamp()})
        self.json({'ok': True})

    def post_components_delete(self, login):
        store.delete(f'components/{slug(self.body_json().get("name", ""))}')
        self.json({'ok': True})

    # ---- code: any text file (admins)
    def get_files(self, login):
        self.json([{'path': rel_of(p), 'size': p.stat().st_size, 'modified': mtime(p)} for p in walk(SITE, TEXT_EXT)])

    def get_file(self, login):
        p = site_path(self.query().get('path'), TEXT_EXT)
        return self.send(read(p), 'text/plain; charset=utf-8') if p and p.is_file() else self.fail('No such file', 404)

    def post_file(self, login):
        p = site_path(self.query().get('path'), TEXT_EXT)
        if not p:
            raise ValueError('That file cannot be edited here')
        text = self.body_bytes().decode('utf-8')
        write_text(p, text, login, 'code edit')
        updated = sync_parts(rel_of(p), text, login) if p.suffix.lower() in PAGE_EXT else []
        self.json({'ok': True, 'updatedPages': updated})

    def post_files_delete(self, login):
        if role_of(login) not in ('owner', 'admin'):
            return self.fail('Only the owner and admins can delete files', 403)
        p = site_path(self.body_json().get('path'), TEXT_EXT)
        if not p or not p.is_file():
            raise ValueError('No such file')
        with lock:
            keep_version(p, login, 'deleted')
            to_trash(p, 'files')
        self.json({'ok': True})

    # ---- users and settings (admins)
    def get_users(self, login):
        c = config()['google']
        self.json({'users': [{'login': k, 'name': u.get('name', ''), 'role': u.get('role', 'editor'),
                              'password': bool(u.get('hash')), 'created': u.get('created', ''),
                              'lastLogin': u.get('lastLogin', ''), 'you': k == login} for k, u in sorted(users().items())],
                   'allowedDomains': c['allowedDomains'], 'allowedEmails': c['allowedEmails'],
                   'newUserRole': c['newUserRole'], 'google': bool(c['clientId']),
                   'roles': [{'id': r, 'name': ROLE_INFO[r][0], 'description': ROLE_INFO[r][1]} for r in ROLES]})

    def post_users(self, login):
        b = self.body_json()
        who = str(b.get('login', '')).strip().lower()
        role = b.get('role', 'editor')
        if not valid_login(who):
            raise ValueError('Enter an email address or a user name')
        if role not in ROLES:
            raise ValueError('Choose a role')
        password = str(b.get('password') or '')
        if password and len(password) < 10:
            raise ValueError('Use a password of at least 10 characters')
        if who == login and role != role_of(login):
            raise ValueError('You cannot change your own role')
        if 'owner' in (role, role_of(who)) and role_of(login) != 'owner':
            raise ValueError('Only an owner can make or change an owner')
        set_user(who, role=role, password=password or None, name=str(b.get('name') or '') or None)
        self.json({'ok': True})

    def post_users_delete(self, login):
        who = str(self.body_json().get('login', '')).lower()
        if who == login:
            raise ValueError('You cannot remove yourself')
        if role_of(who) == 'owner' and role_of(login) != 'owner':
            raise ValueError('Only an owner can remove an owner')
        with lock:
            u = users()
            u.pop(who, None)
            save_users(u)
            for t, s in list(sessions.items()):
                if s['user'] == who:
                    sessions.pop(t)
        self.json({'ok': True})

    # ---- a person's spelling and grammar settings (dictionary, checks turned off, ignored problems)
    GRAMMAR_LIMITS = {'words': 5000, 'rulesOff': 500, 'ignored': 1000}

    @staticmethod
    def grammar_key(login):
        return 'grammar/' + hashlib.sha256(login.encode()).hexdigest()[:24]

    def get_account_grammar(self, login):
        self.json({'settings': store.get(self.grammar_key(login), None)})

    def post_account_grammar(self, login):
        b = self.body_json().get('settings') or {}
        out = {'on': bool(b.get('on', True)), 'lang': str(b.get('lang') or 'en-US')[:8]}
        if not re.match(r'^en-[A-Z]{2}$', out['lang']):
            raise ValueError('Pick an English dialect')
        for k, n in self.GRAMMAR_LIMITS.items():
            v = b.get(k) or []
            if not isinstance(v, list):
                raise ValueError(f'{k} must be a list')
            out[k] = [str(x)[:300] for x in v][-n:]
        store.put(self.grammar_key(login), out)
        self.json({'ok': True})

    # ---- your account: name, username, email, password and where you are signed in
    def confirm_current(self, login, current):
        """Changing how someone signs in needs their current password, when they have one. Five wrong tries wait a minute."""
        if not users().get(login, {}).get('hash'):
            return
        key = 'account:' + login
        count, until = failed_logins.get(key, (0, 0))
        if until > time.time():
            raise ValueError(f'Too many wrong passwords. Wait {int(until - time.time()) + 1} seconds.')
        if until:
            count = 0
        if not check_password(login, str(current or '')):
            count += 1
            failed_logins[key] = (count, time.time() + 60 if count >= 5 else 0)
            raise ValueError('Your current password is wrong')
        failed_logins.pop(key, None)

    def my_sessions(self, login):
        here = self.cookie('cms_session') or ''
        with lock:
            live = [(t, s) for t, s in sessions.items() if s['user'] == login and s['expires'] > time.time()]
        return [{'id': hashlib.sha256(t.encode()).hexdigest()[:16], 'current': hmac.compare_digest(t, here), 'started': s.get('started', ''),
                 'agent': s.get('agent', ''), 'ip': s.get('ip', '')} for t, s in live]

    def end_sessions(self, login, keep_current=True, only=None):
        here = self.cookie('cms_session') or ''
        n = 0
        with lock:
            for t, s in list(sessions.items()):
                if s['user'] != login or (keep_current and hmac.compare_digest(t, here)):
                    continue
                if only and hashlib.sha256(t.encode()).hexdigest()[:16] != only:
                    continue
                sessions.pop(t)
                n += 1
        return n

    def notify(self, to, subject, lines):
        """A short security notice by email, when email is set up. Never holds a password or a link that signs in."""
        if not mailer.status()['configured']:
            return False
        site = settings()['siteName'] or 'your site'
        when_ = datetime.datetime.now(datetime.timezone.utc).strftime('%d %b %Y, %H:%M UTC')
        body = ''.join(f'<p>{html.escape(x)}</p>' for x in lines) + (
            f'<p style="color:#59616E">{html.escape(when_)} · from {html.escape(self.client_ip())}. '
            f'If this was not you, sign in and change your password, or ask an owner of {html.escape(site)} to.</p>')

        def go():
            try:
                mailer.send(to, f'{site}: {subject}', body, text='\n\n'.join(lines))
            except Exception as e:
                sys.stderr.write(f'security notice to {to} failed: {e}\n')
        threading.Thread(target=go, daemon=True).start()
        return True

    def get_account(self, login):
        u = users().get(login, {})
        g = config()['google']
        self.json({'email': login, 'username': u.get('username', ''), 'name': u.get('name', ''), 'role': u.get('role', 'editor'),
                   'roleName': ROLE_INFO.get(u.get('role'), ('',))[0], 'hasPassword': bool(u.get('hash')),
                   'passwordLogin': config()['passwordLogin'], 'google': bool(g['clientId'] and g['clientSecret']),
                   'created': u.get('created', ''), 'passwordChanged': u.get('passwordChanged', ''), 'emailChanged': u.get('emailChanged', ''),
                   'previousLogin': u.get('previousLogin', ''), 'notices': mailer.status()['configured'],
                   'hashing': 'PBKDF2-SHA256, %s rounds' % format(u.get('rounds', 240_000) if u.get('hash') else PASSWORD_ROUNDS, ','),
                   'siteName': settings()['siteName'], 'sessions': self.my_sessions(login)})

    def post_account_profile(self, login):
        b = self.body_json()
        u = users().get(login, {})
        name = re.sub(r'\s+', ' ', str(b.get('name', u.get('name', '')) or '')).strip()
        username = str(b.get('username', u.get('username', '')) or '').strip().lower()
        email = str(b.get('email', login) or '').strip().lower()
        if len(name) > 80:
            raise ValueError('Use a name of at most 80 characters')
        if username and not re.fullmatch(r'[a-z0-9._-]{3,60}', username):
            raise ValueError('Choose a username of 3 to 60 letters, numbers, dots, dashes or underscores')
        if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email) or not valid_login(email):
            raise ValueError('Enter a valid email address')
        username_changed, email_changed = username != u.get('username', ''), email != login
        if (username_changed or email_changed):
            if email_changed and not u.get('hash'):
                raise ValueError('Set a password first: it confirms that the change is yours')
            self.confirm_current(login, b.get('current'))
        if username_changed and not username and u.get('hash'):
            raise ValueError('Keep a username: you sign in with it or your email')
        if username_changed and username and any(k != login and (x or {}).get('username') == username for k, x in users().items()):
            raise ValueError('That username is taken')
        if name != u.get('name', '') or username_changed:
            set_user(login, name=name or None, username=username or None)
            if not name and u.get('name'):
                with lock:
                    us = users(); us[login].pop('name', None); save_users(us)
        if email_changed:
            rename_user(login, email)
            self.notify(login, 'your sign-in email was changed', [f'The email for your account was changed from {login} to {email}.',
                                                                  'You now sign in with the new address.'])
            self.notify(email, 'this is now your sign-in email', [f'This address now signs in to {settings()["siteName"] or "the site"}.'])
        elif username_changed:
            self.notify(login, 'your username was changed', [f'Your username is now {username}.'])
        self.json({'ok': True, 'email': email, 'username': username, 'name': name})

    def post_account_sessions_end(self, login):
        b = self.body_json()
        n = self.end_sessions(login, keep_current=True, only=None if b.get('others') else str(b.get('id') or '-'))
        self.json({'ok': True, 'ended': n})

    def post_password(self, login):
        b = self.body_json()
        u = users().get(login, {})
        if u.get('hash'):
            self.confirm_current(login, b.get('current'))
        new = str(b.get('password', ''))
        problem = password_problem(new, [login.split('@')[0], login.split('@')[-1].split('.')[0], u.get('username'), *str(u.get('name') or '').split(),
                                         settings()['siteName']])
        if problem:
            raise ValueError(problem)
        if u.get('hash') and check_password(login, new):
            raise ValueError('Choose a password different from your current one')
        set_user(login, password=new)
        with lock:
            us = users(); us[login]['passwordChanged'] = stamp(); save_users(us)
        ended = self.end_sessions(login, keep_current=True) if b.get('signOutOthers', True) else 0
        self.notify(login, 'your password was changed', ['The password for your account was changed.'] +
                    ([f'{ended} other sign-in{"s were" if ended != 1 else " was"} signed out.'] if ended else []))
        self.json({'ok': True, 'signedOut': ended})

    def get_settings(self, login):
        c = config()
        d = template_dir()
        self.json({**settings(), 'templateName': read_template(d)['name'] if d else '',
                   'google': {'configured': bool(c['google']['clientId'] and c['google']['clientSecret']),
                              'redirect': self.base_url() + '/api/auth/google/callback'},
                   'passwordLogin': c['passwordLogin'], 'deployCommand': c['publish']['command'],
                   'stagingCommand': c['publish'].get('stagingCommand', ''), 'commands': c['publish'].get('commands') or {},
                   'aiBots': AI_BOTS, 'roles': [{'id': r, 'name': ROLE_INFO[r][0], 'description': ROLE_INFO[r][1]} for r in ROLES],
                   'perms': all_perms(), 'r2': r2.status(), 'email': mailer.status(),
                   'socialNetworks': [{'id': n[0], 'label': n[1], 'hint': n[2]} for n in social.NETWORKS],
                   'socialInTheme': social.in_site(SITE) if SITE.exists() else []})

    def post_settings(self, login):
        b = self.body_json()
        s = load_json(DATA / 'settings.json', {})
        for k in ('siteName', 'siteUrl'):
            if k in b:
                s[k] = str(b[k]).strip()
        if s.get('siteUrl') and not re.match(r'https?://', s['siteUrl']):
            raise ValueError('The site address starts with https://')
        if 'customDomain' in b:
            s['customDomain'] = clean_domain(b['customDomain'])
        if 'cnameTarget' in b:
            s['cnameTarget'] = clean_domain(b['cnameTarget'])
        if 'language' in b:
            lang = str(b['language'] or '').strip()
            if lang and not LANG.match(lang):
                raise ValueError('Pick a language from the list')
            s['language'] = lang
        if 'social' in b:
            s['social'] = social.clean(b['social'])
        for k in ('liveIndexing', 'blockAiBots', 'r2Upload', 'cleanUrls', 'socialHideMissing'):
            if k in b:
                s[k] = bool(b[k])
        if 'environments' in b:
            seen, clean = set(), []
            for e in b['environments'] or []:
                eid = slug(str(e.get('id') or e.get('name') or ''))[:24]
                if not eid or eid in seen or eid == PROD:
                    raise ValueError('Each environment needs its own short name, and production is always last')
                seen.add(eid)
                clean.append({'id': eid, 'name': str(e.get('name') or eid.title())[:40],
                              'domain': clean_domain(e.get('domain', '')) if e.get('domain') else '', 'auth': bool(e.get('auth', True))})
            gone = {str(e.get('id') or '') for e in s.get('environments') or []} - {e['id'] for e in clean} - {'', PROD}
            s['environments'] = clean
            s.pop('staging', None)
        else:
            gone = set()
        save_json(DATA / 'settings.json', s)
        for eid in sorted(gone):                 # a removed environment's built site and sources go to the trash, not left behind
            stamp_ = now().strftime('%Y%m%d-%H%M%S')
            for folder, what in ((ENVS / eid, 'site'), (ENV_SRC / eid, 'sources')):
                if folder.is_dir():
                    d = DATA / 'trash' / 'environments'
                    d.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(folder), d / f'{stamp_}__{eid}__{what}')
        self.json(settings())

    def get_dns(self, login):
        """Does the custom domain point where it should?"""
        s = settings()
        domain = s['customDomain']
        target = s['cnameTarget'] or (urllib.parse.urlparse(self.base_url()).hostname or '')
        if not domain:
            return self.json({'ok': False, 'message': 'Add a custom domain first.'})

        def lookup(name):
            try:
                canonical, aliases, ips = socket.gethostbyname_ex(name)
                return {'name': canonical, 'aliases': aliases, 'ips': sorted(set(ips))}
            except OSError:
                return None
        d, t = lookup(domain), lookup(target) if target and target not in ('localhost', '127.0.0.1') else None
        if not d:
            msg = f'{domain} does not resolve yet. Add the CNAME record at your DNS provider; it can take up to an hour to show.'
            return self.json({'ok': False, 'message': msg, 'domain': domain, 'target': target})
        ok = bool(t) and (bool(set(d['ips']) & set(t['ips'])) or d['name'] == t['name'])
        msg = (f'{domain} points to {target}.' if ok else
               f'{domain} resolves to {", ".join(d["ips"])}' + (f', but {target} is {", ".join(t["ips"])}.' if t else '.'))
        routing = check_routing(domain, True)          # the domain is for the static site only
        self.json({'ok': ok, 'message': msg + ' ' + routing['message'], 'domain': domain, 'target': target, 'found': d,
                   'expected': t, 'routing': routing})


def check_routing(domain, admin_off=False, timeout=6):
    """Ask the domain itself: does /admin/ reach this admin (with its noindex header) while / is the website?"""
    def ask(url):
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        req = urllib.request.Request(url, method='GET', headers={'User-Agent': 'CovationLabs-DNS-check'})
        try:
            r = urllib.request.build_opener(NoRedirect).open(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            r = e
        except (OSError, ValueError) as e:
            return {'error': str(getattr(e, 'reason', e))[:120]}
        return {'status': r.status if hasattr(r, 'status') else r.code, 'app': r.headers.get('X-Covation-App') == 'admin',
                'robots': r.headers.get('X-Robots-Tag') or ''}
    for scheme in ('https', 'http'):
        admin, site = ask(f'{scheme}://{domain}{APP}/'), ask(f'{scheme}://{domain}/')
        if 'error' not in admin or 'error' not in site:
            break
    out = {'scheme': scheme, 'admin': admin, 'site': site}
    if 'error' in admin and 'error' in site:
        out['ok'], out['message'] = False, f'The site could not be reached at {domain} yet ({admin["error"]}).'
    elif admin_off:
        out['ok'] = not admin.get('app') and 'error' not in site and site.get('status', 0) < 400
        out['message'] = (('The website answers at ' + f'{scheme}://{domain}/.' if 'error' not in site and site.get('status', 0) < 400 else
                           f'{scheme}://{domain}/ does not show the website yet' + (f' ({site["error"]}).' if 'error' in site else f' (it answered {site.get("status")}).'))
                          + (' The admin is not on this domain, as it should be.' if not admin.get('app') else
                             f' {APP} still opens the admin on this domain: a proxy in front may be caching it.'))
    elif admin.get('app') and not site.get('app'):
        out['ok'] = 'noindex' in admin.get('robots', '')
        out['message'] = f'{scheme}://{domain}{APP} opens this admin, and the rest of the domain is your website.'
    elif not admin.get('app'):
        out['ok'] = False
        out['message'] = (f'{scheme}://{domain}{APP} does not reach this admin: the domain points at a host that only has the '
                          f'published files. Point the domain at this server, or have that host pass {APP}/* through to it.')
    else:
        out['ok'], out['message'] = False, f'{scheme}://{domain}/ answers as the admin, not the website. Check your proxy settings.'
    return out


# ================================================================ command line

def ask_new_admin(login=None):
    login = (login or input('Admin user name or email: ')).strip().lower()
    while not valid_login(login):
        login = input('Letters, numbers, dots, dashes or an email please: ').strip().lower()
    while True:
        pw = getpass.getpass(f'Password for {login} (10+ characters): ')
        if len(pw) < 10:
            print('Too short.')
        elif pw != getpass.getpass('Same password again: '):
            print('They do not match.')
        else:
            break
    set_user(login, role='admin', password=pw)
    print(f'Saved {login} as an admin.')


def port_of(args):
    return int(args[args.index('--port') + 1]) if '--port' in args else int(os.environ.get('CMS_PORT', 8765))


def boot(args):
    """What the server does before it serves: the files back from the database, a site to edit, the features."""
    files_to_db()
    DATA.mkdir(parents=True, exist_ok=True)
    if load_json(DATA / 'config.json', None) is None:      # in the database with MySQL: never on disk, so not .exists()
        save_json(DATA / 'config.json', default_config())
    if args[:1] in (['adduser'], ['init']):
        return
    if not SITE.exists() or not any(SITE.iterdir()):
        init_site(args[args.index('--template') + 1] if '--template' in args else None)
    seed_parts()
    features.load(sys.modules[__name__])
    if apply_db_resets():
        print('Applied a password reset from the database. Sign in with the new password.')
    if not users():
        print(f'Not set up yet. Open http://localhost:{port_of(args)}{APP} to choose the database and create the first account.\n'
              f'From another computer, the setup asks for this code: {SETUP_CODE}')


def main(args):
    try:
        sys.stdout.reconfigure(line_buffering=True)        # a host's log (Railway, Docker) shows each line, the setup code too
    except (AttributeError, ValueError):
        pass
    import filestore
    filestore.on_stop()                                  # SIGTERM: the files' last copy into the database, then stop
    if args[:1] == ['adduser']:
        boot(args)
        return ask_new_admin(args[1] if len(args) > 1 else None)
    if args[:1] == ['init']:
        boot(args)
        return init_site(args[1] if len(args) > 1 else None)
    host = args[args.index('--host') + 1] if '--host' in args else '127.0.0.1'
    port = port_of(args)
    try:
        server = Server((host, port), Handler)            # the port first: the host sees the server up at once
    except OSError:
        sys.exit(f'Port {port} is in use. Is the CMS already running? Open http://localhost:{port}{APP}')

    def ready():
        try:
            boot(args)
        except Exception:
            import traceback
            traceback.print_exc()
            print('Starting hit the error above; the CMS serves anyway.', flush=True)
        finally:
            READY.set()
        at = f'http://localhost:{port}'
        print((f'Website:   {at}/   ({FRONT})\nPublished: {at}{PUBLISHED_AT}   (what Publish makes)' if FRONT else
               f'Live site: {at}/') + f'\nAdmin:     {at}{APP}' +
              (f'\nDocs:      {at}{docsproxy.BASE}' if docsproxy.ORIGIN else '') +
              f'\nDrafts:    {at}{APP}/preview/   (signed in)\n(Ctrl+C to stop)')
    threading.Thread(target=ready, name='boot', daemon=True).start()
    docsproxy.start_local(CMS, DATA)                        # the local docs (DOCS_ORIGIN on localhost): mint dev, stopped with the server
    if '--no-browser' not in args:
        webbrowser.open(f'http://localhost:{port}{APP}')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        filestore.last_copy()
        print('\nStopped.')


if __name__ == '__main__':
    main(sys.argv[1:])
