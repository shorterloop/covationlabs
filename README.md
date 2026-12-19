<p align="center">
  <a href="https://covationlabs.com">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="website/images/logo-white-magenta.svg">
      <img src="website/images/logo-color.svg" alt="Covation Labs" width="200">
    </picture>
  </a>
</p>

<h1 align="center">Covation  CMS</h1>

<p align="center">
  <b>The open-source CMS for static websites.</b><br>
  Edit pages in the browser, press Publish, and get plain HTML files any host can serve.
</p>

## License

Covation CMS is **source-available** under the [Functional Source License 1.1, ALv2 Future License](LICENSE) (FSL).

* You may use, change and self-host it for free, including for commercial websites, yours or your clients'.
* You may not offer it, or a product built from it, as a competing CMS product or hosted service.
* Each version becomes [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0) two years after its release.

Paid features, such as A/B and multivariate testing, live in [`ee/`](ee/) under the [Covation CMS Commercial License](ee/LICENSE) and need a subscription to run on a live site. The CMS works fully without them.

Third-party code keeps its own license: see [NOTICE.md](NOTICE.md). The license covers the code, not the Covation CMS name or logo.

<p align="center">
  <a href="https://covationlabs.com"><img alt="Website: covationcms.app" src="https://img.shields.io/badge/website-covationlabs.com-B4597F"></a>
  <a href="https://covationlabs.com/docs/quickstart"><img alt="Install guide" src="https://img.shields.io/badge/docs-install%20guide-242E63"></a>
  <img alt="Python 3.9 or newer" src="https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white">
  <img alt="No pip packages" src="https://img.shields.io/badge/pip%20packages-none-2E7D32">
  <img alt="No build step" src="https://img.shields.io/badge/build%20step-none-2E7D32">
  <a href="https://github.com/shorterloop/covationlabs/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/shorterloop/covationlabs?style=social"></a>
</p>

<p align="center">
  <a href="https://covationcms.app"><b>Website</b></a> ·
  <a href="https://covationcms.app/docs/quickstart">Install guide</a> ·
  <a href="https://covationcms.app/features/">Features</a> ·
  <a href="https://covationcms.app/publishing/">Publishing</a> ·
  <a href="https://covationcms.app/compare/">Compare</a> ·
  <a href="https://covationcms.app/questions/">Questions</a> ·
  <a href="https://covationcms.app/contribute/">Contribute</a>
</p>

<p align="center">
  <a href="https://covationlabs.com">
    <img src=".github/readme/covationlabs-home.webp" alt="The covationlabs.com home page: Open-source CMS for static websites, with the page editor below the headline" width="900">
  </a>
</p>

## Why Covation Labs CMS

- **Plain HTML out.** Publish writes ordinary HTML, CSS and JavaScript to `published/`. Nothing renders on request, so any static host can serve the site, and you can leave the CMS whenever you like.
- **Python standard library only.** Python 3.9 or newer and a MySQL database. No pip packages, no Node, no build step.
- **Edit on the page.** Click any text to type. Double-click a picture to replace it. Changes stay drafts until you publish.
- **Publishes where you host.** Cloudflare Pages, Firebase, Vercel, Netlify, AWS, GitHub Pages or FTP: every publish deploys by itself. It can also commit each publish to a GitHub repository.
- **Fast by default.** Critical CSS inline, pictures as WebP with `srcset`, lazy loading with skeletons, deferred scripts and minified files.
- **SEO skills that fix what they find.** 32 SE Ranking SEO skills, run by Claude: audits, keyword research, briefs, backlinks, AI search share of voice and 90-day plans. Problems on your pages are fixed automatically, with a review, or by hand. Every result exports as PDF, HTML, Markdown, CSV or ZIP.
- **The rest is built in.** Blog, forms, SEO and AI-search settings, website health checks, analytics, test environments (QA, staging), themes and page history.

## Quick start

```bash
git clone https://github.com/shorterloop/covationlabs.git cms
python3 server.py
```

The admin opens at `http://localhost:8765/admin` and walks you through setup. The steps are in [Run it](#run-it) below and in the [install guide](https://covationcms.app/docs/quickstart).

## A look inside

<p align="center">
  <img src="website/images/cms-editor.webp" alt="The page editor: the page on the left, its settings on the right, Publish at the top" width="900">
  <br><sub><b>The editor.</b> Type on the page, pick a block to change it, see it on phone, tablet and desktop.</sub>
</p>

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="website/images/cms-pages.webp" alt="The Pages list: every page with its address, status and last change">
      <br><sub><b>Pages.</b> Every page with its address and whether it is live or changed.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="website/images/cms-publish.webp" alt="Publish: the changes waiting, a note box and the Publish button, then the history">
      <br><sub><b>Publish.</b> See what changed, add a note, publish. Undo the last publish in one click.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="website/images/cms-health.webp" alt="Website health: an audit of design, mobile, SEO, content, speed and security">
      <br><sub><b>Website health.</b> Checks design, mobile, search, content and speed, and helps fix what it finds.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="website/images/cms-seo.webp" alt="Search and AI settings: description, picture for shared links and robots tag">
      <br><sub><b>Search &amp; AI.</b> How Google, Bing and AI assistants find, read and quote the site.</sub>
    </td>
  </tr>
</table>

## How it compares

| | Covation Labs CMS | WordPress | Wix, Webflow | Strapi, Sanity |
|---|---|---|---|---|
| What visitors get | Plain HTML written at publish; no code runs per visit | PHP builds each page from the database | Pages served from their own platform | Your own front end fetches the content |
| Where the site is hosted | Any host: seven built in, or a zip | A PHP host you run, or WordPress.com | Their hosting (Webflow exports code on paid plans) | Your front end's host; content on your server, Strapi Cloud or Sanity's Content Lake |
| Bring your own design | Upload any HTML site as a .zip theme | Convert it to a PHP theme | Start from their templates or rebuild it in their designer | Build a front end that renders the content |
| Price | Free; you pay only for your own server | Free; hosting, premium themes and plugins cost extra | Monthly or yearly plans | Free tiers, then paid plans |

The full comparisons: [WordPress](https://covationcms.app/compare/wordpress/) · [Wix](https://covationcms.app/compare/wix/) · [Webflow](https://covationcms.app/compare/webflow/) · [Strapi](https://covationcms.app/compare/strapi/) · [Sanity](https://covationcms.app/compare/sanity/)

## About

CovationCMS is made by [Shorter Loop](https://shorterloop.com). The admin follows the CovationCMS  brand guidelines: navy `#242E63` and magenta `#CB4F8A`, Libre Franklin, and the official logo files in `admin/brand/` (cut from the guidelines PDF, never redrawn).

The rest of this file is the full reference: setup, every screen of the admin, publishing, hosting and running it on a server.

## Run it

```bash
python3 server.py
```

The first run creates the site from the built-in **Starter** template (home, about, contact and 404 pages, 24 blocks and 4 page layouts, in `templates/starter/`) and opens `http://localhost:8765/admin`, where setup walks you through:

1. **Language.** The language the site is written in. Every page gets it as `<html lang>`.
2. **Before getting started.** What you need: a MySQL database name (it doesn't have to exist yet), a MySQL username and password, and where MySQL runs.
3. **Connect your database.** Database name, username, password, database host and table prefix (`cms_` by default). The host may carry a port or a socket: `localhost:3307`, `localhost:/tmp/mysql.sock`. **More options** has the port, the socket and encryption. **Connect** checks everything before anything is written, and says what to do when something is missing:
   - **The database doesn't exist:** the CMS creates it when the user may (`CREATE DATABASE … utf8mb4_unicode_ci`). When the user may not, **Create it for me** asks once for a MySQL administrator (usually `root`; leave the password empty if it has none), creates the database, creates the user if needed, grants it the database, and forgets the administrator password straight away. The same SQL is shown to copy instead.
   - **MySQL isn't running or isn't installed:** the steps for this computer (macOS with Homebrew or the installer, Windows, Debian/Ubuntu, Fedora/RHEL, Arch), each command with a Copy button, a one-line Docker alternative, a note for hosting companies, and **Check again**.
   - **Wrong user or password:** said next to the button, with the administrator option.
4. **Your site.** Site title, username, password (a strong one is suggested; a weak one must be confirmed), your name, your email, and **Keep the site out of search results for now**.
5. **Your site is ready.** Sign in with the username or the email.

Setup writes `cms-config.py` next to `site/`: the database connection and the key that encrypts saved keys, nothing else. Everything else goes into MySQL: people, settings, keys, the blog, forms, design, SEO, theme details, the R2 upload record, each person's spelling settings and the activity log. No JSON and no `.env` file is kept. There is no option to keep the data in files: a site that still does (made by an older version) asks its owner or an admin to connect a database the first time they sign in, then moves its data in.

Opened from another computer, setup also asks for the setup code that the server prints in its terminal, so nobody else can claim a new install.

The live site is served at `http://localhost:8765/`.

| Option | What it does |
|---|---|
| `--port 8800` or `CMS_PORT=8800` | Uses another port. The default is 8765. |
| `--host 0.0.0.0` | Listens on every network interface. The default is localhost only. |
| `--no-browser` | Doesn't open a browser. |
| `python3 server.py adduser name@example.com` | Adds an admin, or resets their password. |
| `CMS_HOME=/srv/mysite` | Keeps the site's files in another folder. The default is the folder above ``. |
| `DOCS_ORIGIN = 'https://<name>.mintlify.site'` in `cms-config.py`, or `CMS_DOCS_ORIGIN` (and `DOCS_PATH`, default `/docs`) | Serves a Mintlify docs site from the CMS's own address: `/docs`, `/_mintlify/*` and `/mintlify-assets/*` are forwarded as Mintlify's reverse-proxy guide asks. `/` redirects to `/docs` only while no home page is published; once one is, `/` shows the published site and the docs stay at `/docs`. Set the same base path in Mintlify's dashboard (`docsproxy.py`). The published site's custom domain is not affected. |
| `TRUST_PROXY = '1'` in `cms-config.py`, or `CMS_TRUST_PROXY=1` | How many proxies stand in front of the server (Railway, Render, Fly, a load balancer: 1; a Cloudflare Worker in front of one: 2). The visitor's address is then read from `X-Forwarded-For`, counted from the end, for sign-in and form limits and the activity log (`clientip.py`). Unset, only a proxy on the same machine is believed. |
| `ADMIN_PATH = '/cms'` in `cms-config.py`, or `CMS_ADMIN_PATH=/cms` | Moves the admin from `/admin` to another path. Old `/admin` links redirect. The code keeps writing `/admin`; `apppath.py` translates it at the edges. |

## Where things live

| Folder | What it holds |
|---|---|
| `site/` | Drafts. This is what the editor changes. |
| `published/` | The live site. Publish writes it; serve or upload this folder. |
| `published.previous/` | The publish before the last one. "Undo last publish" restores it. |
| `environments/<id>/` | QA, staging and any other test environment, built like the live site |
| `cms-config.py` | The connection settings: `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST` (`localhost`, `localhost:3307` or `localhost:/path/to/mysql.sock`), `TABLE_PREFIX`, `DB_TLS`, and `SECRET_KEY`, which encrypts the keys saved in the database. The CMS reads it without running it. Readable by its owner only, never served. Back it up: without `SECRET_KEY`, saved keys can't be read. `CMS_DB_…` and `CMS_SECRET_KEY` in the server's environment (Docker, systemd) win over it |
| MySQL tables `cms_options`, `cms_users`, `cms_secrets`, `cms_documents`, `cms_activity`, `cms_password_reset` | Settings (one row each), people, saved keys (encrypted), every other record (blog posts, forms, parts, design, SEO, the admin logo…), the activity log, and an empty table for resetting a forgotten password |
| `cms-data/` | Page history, trash, environment snapshots, uploaded themes and shared parts (files, not records) |
| `cms-data/config.json` | Server settings. They can only be changed on the server, never through the web. |

Back up `site/`, `cms-data/`, `cms-config.py` and the database. `published/` can always be made again by publishing.

## Database

The CMS talks to MySQL 5.7+, 8.x or MariaDB directly; there is no driver to install. It signs in with `caching_sha2_password`, `sha256_password` or `mysql_native_password`, and uses TLS when the server offers it (**More options → Encryption** can require it or check the certificate).

- **Settings → Database** shows the server, database, prefix and what it holds. It is set at installation; to point the site at another database, change `DB_…` in `cms-config.py` and restart.
- **A site made before MySQL was required** (data in `cms-data/*.json`): the first owner or admin to sign in connects a database. Every record is copied in, read back over a new connection and compared; only then are the JSON files deleted (if anything differs, nothing changes here). A database that already holds this CMS's tables (a second server, or a restore) is used as it is, and the files here are deleted.
- **Older installs:** the connection (`cms-data/db.json` or `.env`) and the encryption key (`cms-data/secret.key` or `.env`) move into `cms-config.py` at the next start. Email, R2, Claude and other keys in `.env` move into the database, encrypted; `.env` is deleted once each one reads back. Uploaded themes' `template.json` moves into the database, and each person's spelling settings move from their browser the next time they use the admin.
- **Several sites in one database:** give each its own table prefix.
- The database user needs `CREATE`, `SELECT`, `INSERT`, `UPDATE` and `DELETE` on the database.
- **The database is missing later** (dropped, or a new server): the admin shows the same connect screen, with **Create it for me** and the MySQL help, to an owner or admin.

## The admin

- **Addresses.** Every screen has its own address: `/admin/pages`, `/admin/media`, `/admin/seo/data`, `/admin/users/roles`, `/admin/leads?status=new` and so on. Reload, bookmark, share a link or use Back and Forward. Old `/admin#pages` links still open the right screen.
- **Pages are named by their address, never by file name.** The home page is `/`, `about.html` and `about/index.html` are `/about`. The editor opens at `/admin/edit/` (home) and `/admin/edit/about`; an old `/admin/edit/about.html` link still works. Lists, the change list, history, activity and the code screen show `/about`. The page API (`page?path=`) takes either form.
- **The left nav** has Overview, Pages, Media and Publish, then four folding groups: **Content** (blog, resources, glossary, FAQs, visualizations), **Look** (themes, colours and fonts, components), **Grow** (leads, forms, Search & AI, analytics) and **Manage** (settings, people, cookies, AI, code, activity). A group stays as you left it on this computer; the group of the screen you are on always opens. Your account, Spelling and grammar, the live site and Sign out are in the menu under your name at the foot.
- **Leads** (`/admin/leads`) is one inbox of everyone who sent a form, newest first: name, email, phone and company are picked out of each form, with what they wrote. Give each lead a status (New, Contacted, Qualified, Won, Lost), add notes only your team sees, email or call them, select several to change them at once, or download every lead as CSV. Spam stays in each form's messages. The nav shows how many leads are unread. People who can see form messages can use it; deleting needs the right to manage forms.
- **Phones and tablets.** Below 900 pixels the sidebar folds into a menu button in a top bar; the menu closes with Esc, a tap outside or a choice. Tables become stacked rows.
- **Look.** Calm slate indigo with a dusty rose accent taken from the Covation Labs mark; the logo keeps its own colours.
- **The admin's logo** is always Covation Labs'.

## Site logo

**Settings → Site logo** is the published site's logo, kept in the database like the site's name: PNG, JPG, WebP or SVG up to 512 KB (a wide logo on a transparent background works best). Publishing writes it to `/_logo.<ext>` and puts it in place of the theme's logo in the header, the navigation, the menu on phones and the footer: wherever the theme marks its logo with a `brand` or `logo` class (`.brand`, `.site-logo`, `.navbar-brand`, `.site-footer__brand`…), or a link labelled "home" that holds only a picture. The theme's logo element keeps its class and box, so the logo appears at the size and place the theme gives it, fitted without being stretched; the logo's links are labelled with the site name. Pictures anywhere else, like a row of customer logos, are never touched. The draft preview shows it at once; a new or removed logo is listed as a change until you publish. **Remove: use the theme's logo** goes back. SVGs with scripts, event handlers or outside links are refused.

## Favicon, page titles, light and dark

**Settings → Branding** holds the site logo (above) and three site-wide looks:

- **Favicon.** A square PNG (512 × 512 is best), ICO or SVG, up to 512 KB, kept in the database. The upload is turned into `favicon.ico` (16, 32 and 48 pixels), 32, 180 (Apple touch icon), 192 and 512 pixel PNGs and a web manifest, in plain Python, when it is uploaded. Publishing writes them under `/_` (and `/favicon.ico` and `/apple-touch-icon.png` when the theme has none) and puts their links in every page's `<head>` in place of the theme's own. An SVG covers browser tabs only; a PNG is needed for phones' home screens. SVGs with scripts or outside links, other types, pictures that are not square and files over 512 KB are refused. The card shows it in a browser tab and on a phone's home screen.
- **Page titles.** Words before or after every page's title, with a separator ("About | Acme Studio"), in `<title>`, `og:title` and `twitter:title`, at publish and in the draft preview. A title that already holds the words never gets them twice; the home page can be left alone. The card shows a Google result for any page.
- **Light and dark.** As the theme has it (the default), light only, dark only, follow the visitor's device, or let visitors switch (a button in the bottom corner, with `aria-pressed`, that remembers the choice in the browser). The theme's own dark colours are used when it has them (a `prefers-color-scheme` block, or `.dark`/`[data-theme=dark]` rules); otherwise a dark palette is made from its colour variables. A small script at the top of `<head>` picks the colours before anything is drawn, so a page never flashes the wrong ones. The card shows the home page light and dark.

Each of these is listed as a change on Publishing until it is published (`_site-settings.txt` follows the site-wide settings).

## Language and social media

- **Settings → Site → Site language** is written into every page as `<html lang>`. "Keep the theme's own" leaves the theme's.
- **Settings → Social media** holds the site's profiles on 18 networks (Facebook, X, LinkedIn, Instagram, YouTube, TikTok, GitHub, Threads, Bluesky, Mastodon, Pinterest, Reddit, Discord, WhatsApp, Telegram, Dribbble, Behance, Medium). The theme's social icons (in its header and footer) link to them when you publish; the card marks the networks your theme has icons for. **Hide the theme's icons for networks left empty** removes the others. Links with their own words, like a video in a blog post, are never changed. The profiles are also added to the home page's Organization data (`sameAs`) for search engines.

## Your account

**Your account** (the menu under your name at the foot of the nav, `/admin/account`) is where each person looks after how they sign in:

- **Name, username and email.** The name changes straight away. The username and the email need your current password. A new email moves everything kept under the old one: your role, your open sign-ins, your spelling settings, and the posts you wrote. The old email stops working at once.
- **Password.** A strength meter and a checklist (10 characters at least; 14 or more, mixed case, a number and a symbol recommended; not your name, username, email or site name). **Suggest a strong password** makes a 20-character one with the browser's secure random generator, ready to copy into a password manager. A weak password must be confirmed. The server refuses the ones attackers try first: common passwords, keyboard runs like `qwerty` or `1234`, repeats, and passwords containing your own names. Saving a new password signs out your other browsers unless you untick it.
- **Where you're signed in.** Every browser signed in to your account, with its address and when it signed in. Sign one out, or all but this one.
- **Account protection.** A score of five checks at the top: password set, changed this year, username set, no other browsers, security emails on.

Five wrong current passwords in a row pause changes for a minute. When email is set up, every change of password, username or email is followed by a notice to the account's address (and, for a new email, to both addresses). Passwords are kept only as salted PBKDF2-SHA256 hashes, 600,000 rounds for every password set from now on; older ones still work and are upgraded when changed.

## Sign-in

The sign-in page (`/admin`) names the site being signed in to, offers Google when it is set up, and warns when Caps Lock is on or when the connection is plain `http` on a public address. Five wrong passwords in a row pause sign-in for a minute.

### Forgot password

**Forgot password?** on the sign-in page never shows anything about the database. It offers:

1. **Email me a reset link** (when email is set up in Settings → Keys and connections). The link works once, for 30 minutes, and the answer is the same whether or not the account exists. Choosing the new password at `/admin/reset?token=…` signs you in and signs out every other browser.
2. **Ask an owner or admin:** **People → Set password**.
3. **I run the server myself:** `python3 server.py adduser you@example.com` sets a new password.

**For whoever looks after the database** (documented here only): add one row to the `password_reset` table, with the site's table prefix in front:

```sql
INSERT INTO cms_password_reset (login, new_password) VALUES ('you@example.com', 'your-new-password');
```

`login` is the email or the username; the password needs 10 characters or more. The CMS reads the table at every sign-in and at start, turns the password into a salted hash, signs out that person's other browsers, records it in the activity log and deletes the row. A plain password never stays in the database.

### Google sign-in

Password sign-in is on by default. To use Google sign-in:

1. In Google Cloud Console, open **APIs & Services → Credentials** and create an **OAuth client ID** of type *Web application*.
2. Add the redirect URI that **Settings → Sign-in** shows in the admin. It is `<the address you sign in at>/api/auth/google/callback`, at the root and not under `/admin`, for example `https://www.example.com/api/auth/google/callback`. Add one for each address people sign in at.
3. Put the client ID and secret in `cms-data/config.json`, or set the `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` environment variables.
4. Say who may sign in. Use `allowedDomains` for a whole company or `allowedEmails` for specific people. You can also add people by email on the **People** page.

```json
{
  "publicUrl": "https://cms.example.com",
  "passwordLogin": true,
  "google": {
    "clientId": "123-abc.apps.googleusercontent.com",
    "clientSecret": "…",
    "allowedDomains": ["example.com"],
    "allowedEmails": [],
    "newUserRole": "editor"
  },
  "publish": { "command": "" }
}
```

- Someone who isn't on the People page but matches `allowedDomains` or `allowedEmails` is added the first time they sign in, with the role in `newUserRole`.
- Once Google sign-in works, set `"passwordLogin": false` to turn off passwords.
- Restart the server after you edit `config.json`.

### Roles

| Role | Can do |
|---|---|
| **Owner** | Everything, including making and removing other owners |
| **Admin** | Everything except making or removing owners: Code, Themes, People, Settings, putting work live |
| **Designer** | Pages, design, code and themes; publishes to the first environment |
| **Editor** | Pages, blocks, media and design; publishes to the first environment and moves work along, but can't put it live |
| **Author** | Writes blog posts and uploads media; an editor publishes them |
| **Reviewer** | Reads everything, changes nothing |

The People page shows exactly what each role can do. Features add their own permissions, such as writing blog posts or managing forms.

## Publishing

**Publish…** first asks **where**: one card per environment, the next one in line preselected, with how many changes will go. Environments further along need **publish to any environment**. Pages can also be published on their own from the editor.

Every build is minified: each page, stylesheet and script (the CMS's own included) becomes one line with comments and spaces out. `<pre>`, `<textarea>` and text inside scripts' strings keep their line breaks. JavaScript loses a line break only where that can't change what it does, and every file is checked after minifying; one that fails the check is published as written. The live site is served gzipped to browsers that accept it (a page of 48 KB travels as about 10 KB). **Search & AI → Speed** can switch each step off.

A copyright year the theme leaves empty for its own script (`<span id="year"></span>`, or a class or id such as `current-year`) gets the current year when a page is built, so it shows without scripts and in the editor (`features/year.py`). A year you typed is never changed, and the saved page keeps the element empty.

A resource whose download asks for a form first is never published: its own file stays in the site folder and people get a personal link that works for 24 hours (`features/_gate.py`). So links straight to that file from other pages would stop working. The resource editor lists those pages, posts and resources under **Before the download** as soon as a form is chosen (`GET /admin/api/blog/gate-links`).

Publishing to production copies the drafts to `published/` and adds these files:

- `sitemap.xml` and `robots.txt`, when the site's address is set in Settings
- `CNAME`, when a custom domain is set (only GitHub Pages reads it)

Every publish is logged with its note. The previous publish can be restored.

### Hosting: automatic deploys

Media storage (Settings › Advanced, or Storage in the media library): before the first upload the admin asks where files go. With a bucket (Cloudflare R2, Amazon S3, Bunny or any S3-compatible storage; `bucket.py`, run by `features/media_storage.py`), pictures, video, sound and PDFs are uploaded in the background under names that carry a hash of their content, and every build points the published pages and stylesheets at the bucket's public address (CNAME). Drafts and the preview keep the server's copy.

Settings › Hosting and domain: pick the host, paste a token once, and every publish, move-on and going back deploys the environment to it by itself; each environment also has "Deploy now" (and "Retry" after a failure). Cloudflare Pages, Netlify, Vercel, Firebase Hosting, AWS S3 + CloudFront, GitHub Pages and FTP are built in (`features/_deploy_<host>.py`, run by `features/deploy.py`; plain HTTP to each host's API, no CLI or Node.js).

- Every environment gets its own project on the host, made for you: `<project>` for production, `<project>-<environment>` for the others. Its address and domain show in a table with the last deploy.
- Only files the host does not hold yet are uploaded. One deploy runs at a time per environment; others wait in line. A failed deploy leaves the live version as it was and sends one notification.
- The production domain (and each environment's own domain) is added on the host, and checked every minute until the host says it is active. The DNS records the host asks for are shown with Copy buttons. When the domain's DNS is on Cloudflare, a Cloudflare DNS token (Zone › DNS › Edit) lets the CMS add them; it never changes a record it did not make unless you confirm that record by name.
- An environment behind sign-in stays on this server unless you tick "Make it public on <host>" for it.
- Tokens are saved encrypted; the admin shows only their last four characters. Removing a connection deletes nothing on the host.
- Hand-made deploys still work: "Do it by hand" downloads the published site as a zip, and `publish.command` below still runs.

To push the site somewhere on every publish, set `publish.command` in `config.json`. `{published}` is replaced with the folder's path. The command runs without a shell and is stopped after 15 minutes. Its output shows in the admin.

```json
"publish": { "command": "aws s3 sync {published} s3://my-bucket --delete" }
```

Other examples:

```
rsync -a --delete {published}/ deploy@host:/var/www/site/
netlify deploy --prod --dir {published}
wrangler pages deploy {published} --project-name my-site
```

## Environments

Set them up in **Settings → Environments**. One click adds Development, QA, Staging, UAT or Beta; **Other…** adds any name. Use ↑ ↓ to set the order. Production, the live site, is always last.

- **Publish** puts the drafts on the first environment. Each environment's card on the Overview then has a button to move what it holds on to the next one, exactly as it is. Nothing skips a step unless your role allows **publish to any environment**.
- Signed-in people open an environment at `/admin/env/<id>/`, for example `/admin/env/qa/`. Its pages always carry `noindex`, and its `robots.txt` turns every crawler away.
- Who may do what:
  - editors publish to the first environment and move work along
  - only owners and admins put work live (`promote.production`)
- Behind the scenes:
  - each environment is built into `environments/<id>/`; production goes to `published/`
  - what each one holds, as written, is kept in `cms-data/environments/<id>/`, so changes are always compared like with like
  - the version before the current live one is kept, for **Go back**
- To copy an environment to another host after each publish, set a command for it in `config.json`:

  ```json
  "publish": {"commands": {"qa": "rsync -a --delete {folder}/ qa-host:/var/www/", "production": "…"}}
  ```

  `{folder}` is the environment's built folder, and `{env}` is its id.
- With R2 set up (see below), every environment is also uploaded to its own folder in the bucket: `<R2_SITE_PREFIX>/<id>/`. Only changed files are sent, and only files this CMS uploaded are ever deleted. The upload runs in the background, and the Overview shows its progress.

## Addresses without .html

Always on. `about.html` is published as `about/index.html` and every link, canonical, sitemap entry and `og:url` points at `/about/`. The old `/about.html` stays as a small page that sends visitors and search engines on (and this server answers it with a 301), so existing links keep working. `404.html` stays where hosts expect it. The files on disk keep their `.html` names; the admin never shows them. The draft preview (`/admin/preview/`) shows page links the same way.

## Addresses, canonicals, redirects and the sitemap

Kept in step automatically, at build and publish, by `features/urls.py`. Each page (and each blog post, resource and glossary term) has a stable ID in a URL registry: its address, canonical, earlier addresses with dates, whether search engines may list it, whether it is in the sitemap, and its status. See and manage it in **Website health › URLs** (`/admin/health/urls`).

- **Canonicals.** Every page search engines may list gets exactly one canonical to itself on the primary domain (the custom domain, else the site address), with no query string and the chosen trailing slash. `og:url` and the structured data match. Noindex pages get none. A canonical the owner set on purpose is kept, and flagged if it points at a missing or redirected page.
- **Changing an address** (Pages › Change address) shows everything that will change first. The old address answers 301 to the new one (chains are shortened), links on other pages follow, the sitemap swaps them, and IndexNow is told about both. Changing only the title keeps the address.
- **Deleting or unpublishing** takes the page out of the sitemap and answers 410 Gone on this server. Nothing is sent to the home page; give a replacement address if there is one. Pages that link to it are listed, their link text is never removed. Restoring a page undoes all of this.
- **Changing the primary domain** recomputes canonicals, the sitemap, structured data and links to the old domain; this server sends the old domain on to the new one with a 301.
- **Trailing slash:** `/about/` (default) or `/about`, with a preview first; the other form redirects.
- **Your own redirects:** add, change or remove them; loops are refused and chains shortened.
- **Other hosts** get their own redirect file at publish, for the host chosen in Settings › Domain: `_redirects` (Netlify, Cloudflare Pages), `vercel.json`, `firebase.json`. Those hosts can't answer 410 (a gone page is a 404 there). S3, GitHub Pages and other hosts get small pages that send visitors on and carry the canonical; they are not true 301s, and the URLs tab says so.
- Every change is written to the activity log, can be rolled back from the URLs tab, and is safe to run twice.

## Website health

Admin › Grow › Website health (`features/health.py`, helpers `features/_health_*.py`, screens `admin/sections/health.js` and `admin/health/`). An audit is Claude with the Claude skills (see Claude skills below), and nothing else:

- **No key, no audit.** Without a Claude key the Audit buttons are off and say "Add your Claude key in Settings › Advanced to audit the site."; the API refuses with 400. If the skills are not installed or Claude refuses them, the screens say why and offer Reinstall. No audit runs then: not by hand, not on the schedule, not after publishing. There is no audit without Claude.
- **Evidence.** The crawler and the built-in checks (`_health_checks.py`, `_health_net.py`, the URL registry's `urls.*`) only collect evidence: the published pages' text, the live site's headers, link and redirect maps, measured facts, and PageSpeed once it is connected through `features/webmaster.py`. The live site is fetched when a site address or custom domain is set.
- **Findings.** Claude reads the evidence, about five pages per request with one container kept for the whole audit (`features/_health_claude.py`), and reports the issues. Each finding has a category (UI/UX, mobile, SEO, performance, content, technical; security reported apart), a severity, the skill that raised it, the fix, the pages it covers and its evidence. Evidence is either a measured fact the crawl gave it, or a quote that is really on the page. A finding citing nothing real, or naming a skill that was not attached, is dropped and counted.
- **Scores.** Scores come from the findings: each category starts from the weight of the evidence measured in it and loses each finding's severity weight. A category with no evidence is "Not measured" and left out.
- **The report** says which skills ran and their versions, how many facts Claude read, its findings, how many were dropped, and the cost.
- **Skills.** An audit attaches every skill that judges a website, up to the API's 8 (`audit_skills()` in `features/_ai_skills.py`): `seo`, UI/UX Pro Max and mobile app UI design always; Impeccable (visual polish), the taste skill (templated or AI-made pages), Unslop (AI writing in the copy), GEO optimizer (AI-answer citability) and `seo-content-audit` (E-E-A-T) when installed. The prompt tells Claude what each one judges.
- **SE Ranking data** (off by default). With **Also run the SE Ranking technical audit** on (Website health › Notifications) and SE Ranking connected, each full audit also starts the `seo-technical-audit` SEO skill run for the site's domain. The report links to it. It uses SE Ranking credits each time.

Fixes are proposed, reviewed (diffs, sandboxed previews, a second confirmation for high-risk changes), applied to the drafts with a saved version, published, re-checked by the next audit and can be undone per fix or per batch. Reports: history, comparison, PDF, email (once per audit). Notifications: the bell, and `features.health.notify(kind, title, body, link)` for any feature. Other features add tabs with `registerHealthTab({ id, label, view, order, perm })` from `admin/sections/health.js`. Permissions: `health.view`, `health.audit`, `health.fix`, `health.manage`. Scheduled audits (off, weekly, monthly) and email settings are under Website health › Notifications.

The live-site fetcher refuses private, loopback, link-local and cloud metadata addresses and re-checks every redirect. `CMS_CRAWL_ALLOW_PRIVATE=1` lifts the private-address rule (metadata stays refused) and exists for automated tests on one machine only: never set it on a server.

## SEO skills

Admin › Grow › **SEO skills** (`features/seoskills.py`, screen `admin/sections/seoskills.js`) runs the 32 SEO skills of [SE Ranking](https://github.com/seranking/seo-skills) (MIT) with Claude:

- **Audit and fix:** technical audit, page review, schema, images, content (E-E-A-T), GEO, SXO, hreflang, sitemap, local, drift, crawl, Google data.
- **Keywords and content:** brief, clusters, long-tail niches, keyword gap, comparison pages, agency landing page.
- **Links and competitors:** backlink gap, backlink profile, paid search, subdomains.
- **AI search:** share of voice across ChatGPT, Perplexity, Gemini, AI Overviews and AI Mode.
- **Plans and reports:** 90-day plan, client proposal, monthly report, SE Ranking API recipes.
- **Social campaigns:** posts built from search data, written as drafts.

**Connecting.** The skills install in the Claude workspace with the others as soon as the Claude key is saved. Most need SE Ranking data: paste a Data API key in SEO skills › Connections.

- The key is checked, then kept encrypted. It is never sent to the browser or to Claude.
- The CMS is SE Ranking's MCP client (`features/_seranking.py`, `https://api.seranking.com/mcp`, the key in `X-Api-Key`). It offers SE Ranking's tools to Claude as its own.
- Read tools are always offered. Tools that create things in SE Ranking are offered only when the run allows it. Delete tools are never offered.
- Skills marked "Works now" run without SE Ranking.

**A run** is a background job.

| The skill expects | The CMS gives it |
|---|---|
| SE Ranking MCP | `DATA_*`/`PROJECT_*` tools, condensed answers |
| WebFetch or Firecrawl | `fetch_page`, `site_pages` |
| Google APIs | `pagespeed`, `google_search_console`, when Google insights is connected |
| Planable | Drafts in `posts.csv`. Nothing is ever posted. |
| Writing files | `save_file` |
| Problems on this site's pages | `report_findings` |

Limits per run: SE Ranking calls, pages fetched and minutes, set in Connections. Each run records its Claude cost and the SE Ranking credits used.

**A Fix button on every run.** A finished run offers its next step, in the run and in the runs list:

- **Fix N problems** starts the automatic fix of every open finding on a page (`?fix=all`). Each finding also has its own **Fix this**.
- **Turn into fixes and drafts** (`features/_seo_act.py`, route `seoskills/act`) is for runs whose report is not about pages, such as keyword research, a content brief, a backlink gap or a plan. Claude reads the report and its files with the site's page list and files three kinds of work:
  - changes to existing pages, as findings to fix like any other;
  - new pages worth writing. **Write N drafts** (`seoskills/write`, permission `blog.write`) has Claude write each one as an unpublished blog post with its keyword and SEO fields. Up to 6 at a time. A post with a script, frame, handler or style is refused.
  - work outside the site (outreach, listings, profiles), as a checklist kept with the run.
- **Repeat this run** every week or month, with the same inputs (`features/_seo_track.py`, `seoskills/schedules`). A background loop starts the due runs. One that cannot start (two running, the rate limit) is tried again in 30 minutes. A repeat runs as the person who set it, and stops with a note when that person loses `seoskills.run`. **Repeating runs** in the runs list shows each one with **Stop repeating** (`seoskills/schedule`, `{stop: id}`). Tracking checks have their own schedule and cannot be repeated this way.
- **Since the previous run.** Every finished run is compared with the previous finished run of the same skill and target: new problems, problems gone, still there.

**Tracking** (SEO skills › Tracking, `admin/seoskills/tracking.js`) covers what Semrush and Ahrefs are paid for, with the owner's own SE Ranking key:

- **What it tracks:** organic traffic, ranking keywords, top 3 and top 10, authority, backlinks and referring domains, and Search Console clicks when Google is connected. It also tracks the position, page, volume and difficulty of the top 100 keywords plus up to 100 tracked keywords, and the same headline numbers for up to 3 competitors.
- **How it checks:** every week, every month or on demand, as a `seo-monitor` run. Claude, with the `seo-api` skill, fetches the numbers with SE Ranking's Data API and reports them with `report_metrics`. One check runs at a time. Each check keeps a headline row in `seoskills/track/history` and its full snapshot (keywords, competitors, links) in `seoskills/track/snap/<run>`; 104 are kept.
- **What the screen shows:** trends, change since the last check of the same site and market, and keywords up, down, new and lost (lost only for tracked keywords). Keywords download as CSV.
- **Needs a look:** alerts for a keyword leaving page one, visits from search or Search Console clicks down 20%, lost referring domains, lower authority, and a competitor up 20%. Each has its button and sends a notification.
- **Sites linking to you:** new and lost referring domains since the last check. A lost one with authority 10 or more becomes a task in the check's report.
- **Next steps from the screen:** **Improve the page** runs a page review for that keyword. **Plan a new page** writes a content brief for a keyword with no page. **See keywords they win** and **See links they have** run the keyword and backlink gaps against a competitor.
- **When rankings drop:** a check files on-page fixes for pages that lost positions, and the screen shows **Fix N pages that dropped**.
- **Search Console opportunities** (`gsc-opportunities`, no Claude, no credits): reads the last 28 days from Search Console and files findings for searches at positions 4 to 20, top-5 pages with a low click rate, two pages competing for one search, and pages whose clicks fell 30%. **Fix N problems** fixes them. A tracking check runs it too when Google is connected.

**Rankings, keywords, AI search and client reports** (SEO skills › Rankings, Keywords, AI search and Reports):

- **Rank tracker** (`features/_seo_ranks.py`, `seo-rank-tracker`, `admin/seoskills/rankings.js`): daily or weekly Google positions for the tracked keywords on desktop and mobile, in a country and optionally a city or region, with the SERP features on each page and which show the site. It uses SE Ranking's Project API on the owner's account: the first check finds or creates a project and adds the engines and keywords, so it starts only after the owner ticks the consent box. Reads use no API credits; each check is a Claude run. Settings in `seoskills/ranks`, one row per check in `seoskills/ranks/history` (400 kept), snapshots in `seoskills/ranks/snap/<run>` (60 kept). Alerts: left page one, lost a SERP feature, won one.
- **Keyword explorer** (`features/_seo_explore.py`, `keyword-explorer`, `admin/seoskills/explore.js`): related, similar, question and long-tail ideas for a seed (up to 800) with volume, difficulty, CPC and intent, and the seed's top 10. Ideas can be tracked, planned as a brief, or filed as blog drafts on the run (`seoskills/explore/drafts`).
- **AI search visibility** (`features/_seo_aivis.py`, `ai-visibility`, `admin/seoskills/ai.js`): share of voice per AI engine and against competitors, weekly or monthly, with the prompts and the gaps where a competitor is cited and the site is not. Gaps become blog drafts (`seoskills/ai/drafts`). Storage: `seoskills/ai`, `seoskills/ai/history` (104 kept), `seoskills/ai/snap/<run>`.
- **Client reports** (`features/_seo_client.py`, `admin/seoskills/reports.js`; no Claude, no credits): a self-contained, branded HTML report of the last 7 or 30 days built from the stored checks and runs, as HTML or PDF (`seoskills/reports/view`), emailed with `mailer.py`, or shared by a token link at `/_seo/report?t=<token>`, served without sign-in with `noindex`, `no-store` and a strict CSP. Settings in `seoskills/client`, the list in `seoskills/reports`, each report in `seoskills/report/<id>` (24 kept). An optional monthly schedule makes and emails one.
- **Permissions:** viewing and running need `seoskills.run`; the settings, adding tracked keywords, emailing reports and report links need `seoskills.manage`.
- The rank tracker, AI search and monthly report schedules run from the tracking loop (`_seo_track.EXTRA_TICKS`).

**Results.** Each run keeps:

- its report, shown in the admin;
- every file the skill's output format names;
- the findings on this site's pages;
- a log.

Exports:

- the report as Markdown, HTML or PDF;
- the findings as CSV;
- everything as a ZIP.

**Fixing.** Findings can be fixed two ways:

- **Automatically** (`health.fix`). Claude proposes exact edits to the draft pages, and they become a Website health fix plan: diffs, sandboxed previews, a second confirmation for titles, canonicals, robots and the h1. They are applied with a saved version, published and undone there. An edit that adds a script, frame, event handler, style block or invalid JSON-LD is refused.
- **By hand.** Steps and code to paste, a link to the page in the editor, and Mark fixed or Ignore.

Permissions: `seoskills.run` (editors and designers too) and `seoskills.manage` (connect, limits).

## Claude skills

The CMS bundles 39 Agent Skills in `ai-skills/`. Each is a trimmed copy with its own `LICENSE`, and `manifest.json` holds a hash per skill.

- **UI/UX Pro Max** (`ui-ux-pro-max`, MIT, Next Level Builder). It keeps its data and search script.
- **Mobile app UI design** (`mobile-app-ui-design`, MIT).
- **SEO** (`seo`, MIT, AgriciDaniel/claude-seo). Its eight sub-skills sit inside it, each with its own `LICENSE`: `sub/seo-technical`, `seo-page`, `seo-content`, `seo-geo`, `seo-schema`, `seo-images`, `seo-sitemap` and `seo-hreflang`. Its `SKILL.md` tells Claude when to read each one.
- **Impeccable** (`impeccable`, Apache-2.0, pbakaus/impeccable): design critique and polish. Its browser launcher is left out.
- **Taste skill** (`design-taste-frontend`, MIT, Leonxlnx/taste-skill): rules against templated, AI-made pages. Its 37 MB of assets and its Chrome checks are left out.
- **Unslop** (`unslop`, MIT, theclaymethod/unslop): removes AI writing patterns from prose and keeps the facts. It keeps its Python scanners.
- **GEO optimizer** (`geo-optimizer`, MIT, nowork-studio/NotFair): visibility in AI answers.
- **The 32 SE Ranking SEO skills** (MIT, seranking/seo-skills): see SEO skills below.

**Installing.** When a Claude key is saved or verified, the CMS installs the skills in that key's Claude workspace in the background. It also does this at start when the bundle changed (`features/_ai_skills.py`, routes in `features/aiskills.py`):

- A missing skill is created, named `<skill> (Covation Labs CMS)`.
- A changed skill gets a new version. An unchanged one is not uploaded again.
- The API allows repeated names, so a same-named skill someone else made is left alone and the CMS makes its own. If a workspace refuses the repeat, the other skill is used as it is, never changed.
- The CMS never deletes a skill. Skills it made earlier and no longer bundles (the separate `seo-*` skills of the first release) stay in the workspace, unused.

The skill ids and the API's version ids are kept in the store; the key never is. Settings › Advanced › **Claude skills** shows each skill's state (installed with the date of its version, installing, failed and why) and has a Reinstall button. It also lists the recent AI requests: task, mode, skills, tokens, code runs and cost.

**Using them.** Every Claude request goes through `features/ai.call(…, task=…)`. A router (`route()` in `features/_ai_skills.py`) picks the skills for the request:

- Each task always gets its own skills.
- It adds at most two extras, and only when the request is about them. For example, "make the hero bolder" adds Impeccable and the taste skill; "so ChatGPT cites it" adds GEO optimizer.
- Words in page data pasted into a request never count.
- An extra that is not installed is skipped, never a reason to refuse.

Installing every skill costs nothing per request; each attached skill does.

| Task | Always | Added when the request is about them |
|---|---|---|
| Designs, new sections, variations | UI/UX Pro Max, mobile app UI design | Impeccable, taste skill |
| Audits | `seo`, UI/UX Pro Max, mobile app UI design, and every installed site-judging skill: Impeccable, taste skill, Unslop, GEO optimizer, `seo-content-audit` (8 at most) | |
| Search text | `seo` | GEO optimizer, `seo-schema`, `seo-images` |
| Schema | `seo`, `seo-schema` | |
| Blog writing | `seo`, Unslop | GEO optimizer |
| Quick rewrites in the editor | `seo` | Unslop, GEO optimizer |
| Audit fixes | `seo` | GEO optimizer, `seo-schema`, `seo-images` |
| An SEO skill run | the skill run, plus the skills it composes | |

**Token rules.** Every request's system prompt carries the same rules (`TOKEN_RULES`):

- Claude's working text is terse ("caveman").
- Tool and command output is filtered before it is printed ("rtk").
- Deliverables are exempt: page text, posts and reports for people are written in full sentences.

SE Ranking answers are condensed by the CMS before Claude sees them: empty fields dropped, lists and long strings cut, with `rtk_more` for further rows.

Only the connection test runs without skills. Rewrites now start a container, so they take a few seconds longer. The switch "Use the skills in the editor, search and blog features" (on by default) can turn the skills off for generation. Audits and AI fixes always need them.

**No fallback.** If a needed skill is not installed, the request is refused with the reason (409). If Claude refuses the skills, it says so (502). Nothing quietly runs without them.

**Cost.** Skills run in Anthropic's code-execution container. It is billed by container time: at least 5 minutes each time a container starts, with 1,550 free hours a month per organisation, then $0.05 an hour. Tokens are billed as usual, and reading a skill adds input tokens. One container is reused within an audit or a request.

Requests use the code execution tool `code_execution_20260521`, with no beta header. `CMS_AI_SKILLS_DIR` points at another bundle (tests only).

## Search engines and crawlers

These settings are in **Settings → Search engines and crawlers**.

- **Let search engines list the live site.** When this is off:
  - every live page gets a `noindex` tag
  - `robots.txt` disallows everything
  - no sitemap is written
  - this server sends `X-Robots-Tag: noindex`
- **Block AI training crawlers.** GPTBot, CCBot, Google-Extended and other training crawlers are added to `robots.txt`, and this server answers them with 403.
  - Answer engines that fetch a page to cite it are still allowed: ChatGPT search, Perplexity and Claude search.

Changes to these settings reach the live site at the next publish. Until then, Publishing lists `robots.txt` as a change.

## Search & AI › Site-wide

Defaults for pages that have none of their own (a page's own tags always win): a description, a picture for shared links (`og:image`, `twitter:image`) and a robots tag. Also: who runs the site (Organization or LocalBusiness data on the home page, with address and phone; the logo is the site logo unless another is given; `sameAs` lists the profiles in Settings › Social media), the site's search address for the WebSite `SearchAction` (a search form on the site is found and offered), Google Search Console and Bing Webmaster Tools verification codes, "About this site" (the first lines of `llms.txt`), guidance on FAQ and how-to content, and, for admins only, code added at the end of every live page's `<head>` and `<body>`. Verification and code are added to the live site only, never to test environments or the preview.

## Keys and integrations

Enter keys in **Settings**: one card each for Email, Cloudflare R2, Claude (AI) and other keys, and **Sign-in** for Google. A saved key is encrypted in the database, takes effect at once and is never shown again: the field says `Saved ••••1234. Type to replace.` **Remove** deletes it (a key set in the server's environment is then used, if there is one). **Send test email** and **Test connection** check them.

Keys can also come from the server's environment (for Docker or systemd); a key saved in Settings wins over them.

| Key | For |
|---|---|
| `EMAIL_PROVIDER` (`zepto` or `sendgrid`), `ZEPTO_API_KEY`, `ZEPTO_EMAIL`, `ZEPTO_NAME`, `SENDGRID_API_KEY`, `EMAIL_FROM`, `EMAIL_FROM_NAME` | Invitations, form notifications |
| `R2_ENDPOINT`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET`, `R2_PUBLIC_BASE_URL`, `R2_SITE_PREFIX` | Uploading environments to Cloudflare R2 |
| `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` | Claude for the AI actions in the editor and blog, and for website audits (with the Claude skills) |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Google sign-in (Settings → Sign-in) |
| `TURNSTILE_SECRET` | Cloudflare Turnstile on forms |
| `PAGESPEED_API_KEY` | Optional; PageSpeed works without it at a lower quota |

## AI apps (MCP server)

**Manage → AI apps** (`/admin/mcp`) lets Claude, ChatGPT, Cursor and any other MCP app read the site and work on its drafts as the person who connected it. Off by default; until it is on, every address below answers 404. It needs no AI key.

- **Addresses**, on the CMS's own address only, never on the custom domain: `/_mcp` (the server), `/_mcp/authorize`, `/token`, `/register` and `/revoke` (sign-in), and `/.well-known/oauth-protected-resource` and `oauth-authorization-server`. Apps on the web need the CMS on public https; set the public address in Settings when a proxy changes the host name.
- **Protocol.** Streamable HTTP with plain JSON answers and no sessions: versions 2026-07-28, 2025-11-25, 2025-06-18 and 2025-03-26.
- **Sign-in.** The CMS is its own OAuth 2.1 server: PKCE (S256), client ID metadata documents, and dynamic registration that stores nothing (the `client_id` is the signed registration). Access keys last an hour, refresh keys rotate and last 60 days from the last use. Only SHA-256 hashes are kept, in `mcp/connections/`. For programs without a browser, the screen makes access tokens for 30, 90 or 365 days.
- **Access.** Read, edit drafts, edit code and publish, chosen per connection and never more than the person's role allows. People, settings, keys and form messages have no tools. Without code access a page edit that adds a script, an `on…` attribute or the like is refused. Without publish access, a change to a live post waits as an unsaved version in the editor.
- **Tools** call the admin's own API as the person, so history, permissions and Activity (which names the app) work as they do in the browser. To add one, write a function with `@tool(…)` in `features/_mcp_tools.py`.
- Code: `features/mcp.py` (addresses, protocol, screen API), `features/_mcp_auth.py` (connections and keys), `features/_mcp_tools.py` (tools), `admin/sections/mcp.js`. Tests: `python3 -m unittest discover tests`.

## Activity and undo

**Activity** (under Site) lists who changed what and when: pages, settings, people, keys, blog posts, forms, parts, publishes. Filter by kind or person. **Details** shows each changed field before and after, with passwords and keys hidden. **Undo** puts that thing back as it was before the change; the undo is logged too, so it can be undone. Saving a key logs that it changed, never its value. Undo refuses anything that would leave the site without an owner, change your own access, or remove one of the site's own records.

## Analytics

**Analytics** (`/admin/analytics`, in Grow) counts the published site's visitors itself, without cookies, and shows them in the admin. Google Analytics, Clarity and the other outside tools are in its **Tracking tools** tab (`/admin/analytics/tools`); they work as before.

**How it is collected.** Publishing adds one small script, `/_s.js` (1,942 bytes as sent, about 1.2 KB gzipped, deferred, draws nothing, so it never moves the page), to every page of the environments chosen in **Analytics → Settings** (production by default). It sends with `navigator.sendBeacon` (or `fetch` with `keepalive`) to `/_e` on this server: a page view; when the page is hidden or left, the time it was visible, how far it was scrolled and the page's Core Web Vitals measured in the visitor's browser (LCP, INP, CLS, FCP, TTFB, with `PerformanceObserver`, no library); outbound link clicks; file downloads; form submissions; clicks on anything with `data-cms-event="name"` (custom events); and pages that answered "not found" (the 404 page). Pages changed without a reload (`history.pushState`) count as new page views. When the site is hosted elsewhere (Cloudflare, Vercel, Firebase…), the script is published with the site and sends to this CMS's address: **Settings → Address that receives visits** (empty: the forms address, else the CMS's public address when the site is hosted elsewhere, else the same site). `/_e` is a public endpoint like the forms endpoint, never the admin; it takes visits only from the site's own addresses (the CMS's address, the live address, the custom domain and environment domains, the forms' allowed sites and any added here).

**Privacy.** No cookies and nothing stored in the visitor's browser. A visitor is a hash of the site's salt of the day, the IP address and the browser's user agent; the salt changes at midnight and yesterday's is deleted, so nobody can be followed from one day to the next, and the IP address and user agent are never stored (only the browser, system and device type read from it). The country comes from the host's header (`CF-IPCountry`, `X-Vercel-IP-Country`, `CloudFront-Viewer-Country`) or else from the browser's time zone (a table kept in `features/_stats_geo.py`; nothing is downloaded). Settings can honour Global Privacy Control and Do Not Track, and can count only visitors who accept analytics in the cookie banner (the banner then shows the Analytics choice).

**What is not counted.** Requests from other sites, bigger than 4 KB, or more than 120 a minute from one visitor; known bots, crawlers, uptime checkers, headless and automated browsers (`navigator.webdriver`); impossible values; and, when the site is served by this server, people signed in to the admin.

**Words.** A *visitor* is one person on one day: a range adds up each day's visitors (the hash changes daily). A *visit* is one visitor's page views with less than 30 minutes between them; the page it starts on is its *entry page*, the last its *exit page*. A *bounce* is a visit of one page view. *Visit duration* adds up the time each page of the visit was on screen. *Leads* are form submissions saved in Leads (not spam). A *goal* is a page visited or a custom event; its conversions are the visitors who reached it.

**The screen.** Today, 7, 30 or 90 days, 12 months or any dates, compared with the period before; one environment or all. Headline figures, a chart (drawn by the screen itself, with a table of the same numbers and keyboard focus on each point), visitors right now (last 5 minutes) and their pages, then top, entry and exit pages; channels and sources (AI assistants such as ChatGPT, Perplexity, Gemini, Copilot and Claude are their own channel); campaigns (`utm_source`, `utm_medium`, `utm_campaign`); countries; devices, browsers, systems, screen sizes, languages; outbound links; downloads; pages not found (with a link to URL redirects); custom events and goals; Web Vitals (75th percentile over the last 28 days of the range, Google's good / needs improvement / poor bands, slowest pages first; INP is each visit's slowest interaction); and Search Console's clicks and queries when Google is connected in Website health. Click any row to filter everything by it. Every table downloads as CSV. A weekly or monthly summary can be emailed (Email must be set up), and the Overview shows this week's visitors.

**Where it is kept.** In MySQL, in tables of their own: `<prefix>stats_events` (each page view and event, kept **Settings → Keep details for** days, 90 by default), `<prefix>stats_daily` (one row per day, environment, dimension and value) and `<prefix>stats_vitals` (Web Vitals as histograms per day and page), both kept **Keep totals for** months (25 by default). Once a day the finished days are added up into the daily tables, and what is older than the settings is deleted. Figures for any range come from the daily tables plus today's details, so a year reads a few hundred thousand small rows at most; a filtered view (one page, source, country…) reads the details, so it covers the days details are kept for (the screen says so). **Delete all analytics data** empties all three. Automated tests run without MySQL (`CMS_ALLOW_FILES=1`); the same figures then come from records in `cms-data/`.

**Where leads came from.** When someone sends a form, the forms endpoint asks Analytics for the visit it is following for the same daily code (address and browser) and the same page: nothing is kept on their device and the form sends only its page's address (`_p`). The lead then keeps its channel, source, campaign (`utm_campaign` / `utm_source` / `utm_medium`), landing page, form page and the number of pages viewed before sending (`from` on the lead record, no IP address). It shows under **Where they came from** in the lead and as six columns of the Leads CSV. A lead whose visit was not counted (counting off, analytics not accepted in consent mode, Global Privacy Control or Do Not Track when honoured, signed in to the admin, or the visit began before counting) says "Not known". Analytics shows **Leads by source**: leads by channel, source, campaign and landing page beside the visitors (visits for landing pages) from there, the leads with no counted visit apart, each as CSV. A visit is followed in memory and rebuilt from the stored page views after a restart; it ends at midnight, like the visitor code.

**A site hosted elsewhere needs an address.** When the site is hosted on another host (Settings › Hosting and domain, or a connected host in `features/deploy.py`) and none of this setting, the forms' address or the CMS's public address is filled in, the pages would send visits to the host, which does not keep them. Analytics then says so in one sentence on its screen and in Settings, with the field to fill, and publishing leaves the script out until it is filled in. When the admin is open at an https address visitors can reach (not localhost, a private address or the site's own domain), that address is offered as a one-click choice; it is never set without the click. The connected host's own project addresses (such as `my-site.pages.dev`) may send visits.

**Permissions.** `analytics.view` (see the figures, download CSV) is given to every role that can see the site; settings, goals, emails and deleting need **Change site settings**; tracking tools keep `analytics.manage`. Code: `features/stats.py` (collection, API, schedule), `features/_stats_db.py` (storage and queries), `features/_stats_parse.py` (sources, browsers, bots), `assets/stats.js` (the script), `admin/sections/stats.js` and `admin/css/stats.css` (the screen).

## Features

Every file in `features/` adds to the CMS without changing the core: admin pages, editor tools, published pages, build steps. `features/__init__.py` lists what a feature can do. Its admin parts are in `admin/sections/`, `admin/editor-plugins/` and `admin/css/`, with one file per feature. A feature that fails to load is reported in **Settings → Integrations**. The rest of the CMS keeps working.

## Custom domain

**The custom domain is for the published static website only, never for the admin.** The admin, its API, the draft previews, test environments and sign-in (Google's too) stay at the address the CMS runs at, such as `cms.example.com/admin` or your Railway address. On the custom domain, on its `www.` or bare form, and on a test environment's domain, every `/admin…` address answers "not found". There is no setting to change this; an old "admin on the custom domain" setting is ignored.

**Settings → Domain** walks through it:

1. **Where will your live site be hosted?** This CMS server (the default: it serves the published site itself), Cloudflare Pages, Firebase Hosting, Vercel, Netlify, AWS S3 + CloudFront, GitHub Pages, or Other.
2. **Your domain**, with or without `www`, and the address your host gives the site (for example `your-project.pages.dev`, `your-name.github.io`, `d1234.cloudfront.net`), where the host has one.
3. **The DNS records to add**, each with a Copy button: a CNAME for `www.example.com`, and for `example.com` the host's documented values (GitHub Pages' four A records, Vercel's `76.76.21.21`, Netlify's `apex-loadbalancer.netlify.com`…). Values that can differ per site are marked "Check in your … dashboard"; Firebase's are always the ones its console shows. Then the steps to add the domain at the host.
4. **How to get the site there:** download the published site as a zip (`/admin/api/export`), or the host's command (`wrangler pages deploy`, `firebase deploy`, `vercel deploy`, `netlify deploy`, `aws s3 sync`, `gh-pages`), ready to copy. The same command can run after every publish as `publish.command` in `config.json` (see Publishing).
5. **Check DNS** looks the domain up, compares it with the host's address, then opens `https://<domain>/` like a visitor and says plainly whether the website answers there (and that the admin does not).

Publishing writes a `CNAME` file with the domain; only GitHub Pages reads it (it does nothing elsewhere). For GitHub Pages it also writes `.nojekyll`, so the `/_` folder is served. The settings keys are `hostingProvider`, `customDomain` and `cnameTarget`.

### Addresses on the CMS's own address

On the address the CMS runs at, this server answers both the published website and the admin, and tells them apart by path:

| Address | What it serves |
|---|---|
| `/`, `/about`, `/contact`, `/blog/…`, every other path | The published website, exactly as published |
| `/admin`, `/admin/`, `/admin/<anything>` | The admin app. Opening or refreshing `/admin/settings/domain` or `/admin/blog` opens that screen |
| `/admin/api/…` | The admin's API |
| `/admin/preview/…` | Drafts, for signed-in people only |
| `/admin/env/<id>/` | An environment, for signed-in people only |
| `/api/auth/google`, `/api/auth/google/callback` | Google sign-in. These stay at the root because Google has the address on record |

The old paths `/api/…`, `/preview/…`, `/env/…` and `/theme-preview/…` still send people on to `/admin/…` here. On the custom domain they are ordinary website paths.

### The admin is kept out of search engines

Every admin answer carries:

- `X-Robots-Tag: noindex, nofollow, noarchive`, on pages, the API, previews, scripts and errors alike
- `<meta name="robots" content="noindex, nofollow, noarchive">` in the admin's pages
- `Cache-Control: no-store`, so no proxy or CDN keeps a copy
- `X-Frame-Options: SAMEORIGIN` and `Referrer-Policy: same-origin`

The admin has none of the site's SEO: no canonical, no Open Graph, no structured data. `/admin` is never in `sitemap.xml`, and `robots.txt` does not name it.

### When this CMS server hosts the site

Point the domain at the machine that runs the CMS, behind a proxy for HTTPS, and add the domain to the proxy's config. The proxy must pass the visitor's `Host` header (Caddy does; in nginx add `proxy_set_header Host $host;`), because that is how the CMS knows a request is for the website only.

```
# Caddyfile: the custom domain shows the published site; the admin lives at cms.example.com
www.example.com, example.com {
    reverse_proxy 127.0.0.1:8765
}
cms.example.com {
    reverse_proxy 127.0.0.1:8765
}
```

## Hosts: Firebase, AWS, GitHub Pages, FTP

Four of the hosts Hosting deploys to (`features/_deploy_firebase.py`, `_deploy_aws.py`, `_deploy_github.py`, `_deploy_ftp.py`; the contract is in `_deploy_http.py`). Pure Python: no SDK, no CLI. Each environment gets its own site, bucket, repository or folder: `<name>` for production, `<name>-<env>` for the others. Nothing is made public for an environment until it is deployed.

- **Firebase Hosting**: paste a service-account JSON key whose account has the role *Firebase Hosting Admin*. The access token comes from a JWT signed here (RS256, `features/_rs256.py`). Each environment is a Hosting site in the project; a deploy sends only the files Firebase lacks (SHA-256 of the gzipped file), with clean addresses and trailing slashes as the CMS writes them. Custom domains go through the Hosting customDomains API, which gives the DNS records to add.
- **AWS S3 + CloudFront**: an access key ID and secret for an IAM user with the policy shown under the field (S3 on the site's buckets only, CloudFront, ACM), and a region. Per environment: a private bucket (public access blocked) and, on its first deploy, a CloudFront distribution reading it through Origin Access Control, a CloudFront Function for clean addresses (`/about` → `/about/`, `.html` addresses redirected) and `404.html` as the not-found page. Deploys upload what changed (MD5 against the ETag), delete what went, set Content-Type and Cache-Control (a year for fingerprinted `/_` files, revalidate for pages) and invalidate the changed addresses. A custom domain gets an ACM certificate in us-east-1 (DNS validation); once issued, the domain and certificate are put on the distribution. Requests are signed with Signature Version 4, checked against AWS's published examples.
- **GitHub Pages**: a fine-grained personal access token (Contents: Read and write; Pages: Read and write; Administration: Read and write only if the CMS should create the repositories) and the owner. Each environment is a repository, pushed as one commit through the Git Data API (only blobs GitHub lacks are sent); the CNAME file always matches the environment's domain and `.nojekyll` is always there. Pages is switched on from `main`; the custom domain is set through the Pages API and HTTPS is enforced once GitHub's certificate is ready. An environment without a domain is not put on GitHub Pages: there the site would live under `https://<owner>.github.io/<repository>/`, where addresses starting with `/` do not resolve. Hosting shows that next to the environment instead, until it has a domain.
- **Other (FTP or FTPS)**: FTPS (explicit TLS, certificate checked) by default; plain FTP only when Encryption says `plain-ftp-unencrypted`. Uploads are incremental through a manifest of hashes kept in the CMS's store per environment and server folder, never on the server. Without one it is rebuilt once: from a `.cms-deploy.json` an earlier version left in the folder (which is then deleted), else by listing the folder (MLSD) and comparing files of the same size, else everything is uploaded once. Only files the CMS put there are ever deleted. Files go up under a temporary name and are renamed. An optional deploy hook gets a POST with JSON after each deploy, signed with HMAC-SHA256 when a hook secret is set. FTP cannot set up a domain: the records to point it at the host's address are shown and checked in DNS.

## Push the live site to GitHub

Admin › GitHub (`features/github_push.py`, permission `githubpush.manage`): a copy of each environment's published site in a GitHub repository, whatever hosts the site. Connect with a fine-grained personal access token (Contents: Read and write; Administration: Read and write only to create the repository here), or use the GitHub Pages connection from Hosting. Pick or create a repository (private by default). Each environment pushes to its own branch (`main` for production, `env/<id>` for the others; changeable), after every publish of it (switchable per environment) and with Push now. The commit message is the publish note and who published. Pushes are listed with links to their commits; a failing push sends one notification (Website health) until a push works again. An environment that needs sign-in is not pushed to a public repository unless that is allowed for it. The token is saved encrypted; only its last four characters are shown.

## Running it on a server

Python's built-in web server is fine for a small team, but it doesn't handle HTTPS. Put a proxy such as Caddy or nginx in front of it.

```
# Caddyfile
cms.example.com {
    reverse_proxy 127.0.0.1:8765
}
```

- Set `publicUrl` in `config.json` to the HTTPS address. Google's redirect URI is built from it, and sign-in cookies are marked Secure.
- If the proxy sends `X-Forwarded-Proto: https`, or you set `CMS_SECURE=1`, cookies are marked Secure too.
- Keep the CMS on `127.0.0.1` behind the proxy. Serve `published/` from a CDN or static host, or from the proxy directly.

## Credit line in the page source

Every page the CMS publishes carries a short credit in its `<head>`, which visitors don't see on the page:

```html
<!--! Built with Covation Labs CMS: https://covationlabs.com -->
<meta name="generator" content="Covation Labs CMS">
```

The generator tag is the usual way a site names the software that made it, and the comment links back to the project for anyone reading the source. The comment starts with `<!--!`, so the minifier keeps it. A page that has its own generator tag keeps it, nothing is added twice, and the editor's preview is left alone (`features/credit.py`).

## Themes

An admin can upload a whole website as a .zip on the **Themes** page. The folder structure inside the zip doesn't matter. The CMS:

- finds the site's home page and its pages, styles, scripts, fonts and pictures
- makes elements repeated on every page into shared parts: header, footer, nav and the like
- turns each section of a page into a block in **+ Add**
- turns each page into a layout for new pages

You can keep several themes, preview one before using it, and switch between them.

Using a theme replaces the draft pages. The live site doesn't change until you publish. The template guide for theme authors is [TEMPLATE_GUIDE.md](TEMPLATE_GUIDE.md).

## Docs on your own computer

One command runs this project's website, the admin, the site the admin publishes and the Mintlify docs:

```bash
python3 server.py
```

with these lines in `cms-config.py`, and the Mintlify CLI installed once (`npm i -g mint`):

```python
ADMIN_PATH = '/cms'
DOCS_ORIGIN = 'http://localhost:3000'
FRONT_SITE = 'website'
```

| Address | What it shows |
|---|---|
| `http://localhost:8765/` | The covationlabs.com website, straight from `website/` |
| `http://localhost:8765/cms` | The admin |
| `http://localhost:8765/preview/` | The site the admin publishes, as it is after the last Publish. No sign-in needed |
| `http://localhost:8765/preview/` | The drafts, after signing in |
| `http://localhost:8765/docs` | The docs, ready about 20 seconds after the server starts |

`FRONT_SITE` is a folder of plain files served at `/` on the address the CMS runs at; a relative path starts at the folder `server.py` is in. The published site then moves to `/preview/`, with its links rewritten to stay there. Without `FRONT_SITE`, `/` is the published site, as before. The site's own domain always gets the published site at `/`.

When `DOCS_ORIGIN` is a local address and nothing answers there, the server runs `devdocs.py` on that port and stops it when it stops. Its output goes to `cms-data/devdocs.log`. `devdocs.py` copies `docs/` into `.docs-local/docs/` with every page and link under `/docs`, because `mint dev` serves from the root. You can also run it by hand: `python3 devdocs.py --port 3000`.

## The covationlabs.com website

`website/` is the site at covationlabs.com, kept as a theme this CMS publishes. It is plain HTML, CSS and JavaScript, using root paths:

| Address | What it holds |
|---|---|
| `/` | The home page: the editor, a working three-step demo (edit, recolour, publish), features, hosts, Shorter Loop, contributing and questions |
| `/features/` | The editor, themes, design, media, search and team, each with a real screenshot |
| `/publishing/` | The seven hosts, test environments and what each build writes |
| `/compare/` | Comparisons with WordPress, Wix, Webflow, Strapi and Sanity, each at `/compare/<name>/`, with when the other tool is the better pick |
| `/questions/` | 34 questions in six topics |
| `/contribute/` | Running from source, the code map and how to send a change |

The shared footer shows one of six Shorter Loop ads, picked at random on each visit. Its links carry `utm_source=covationlabs&utm_medium=house-ad`, so shorterloop.com can count the visits they send.

To publish it: zip the folder's contents, upload the zip on **Themes**, press **Use**, then **Publish**. With `ADMIN_PATH=/cms` and `DOCS_ORIGIN` set, the CMS's own address then serves the website at `/`, the admin at `/cms` and the docs at `/docs`.

```bash
cd website && zip -r ../covationlabs-website.zip . -x '.*' && cd ..
```

The comparison pages were written in December 2026 from each product's public documentation. When one is out of date, correct it in `website/compare/` and send a pull request.

## Purge

**Settings → Purge templates** (an owner; an admin when the site has no owner) deletes for good every uploaded template and what came with it:

- the templates, and the template's pages, styles, scripts and pictures in `site/`. The drafts are left with one empty page;
- the shared parts taken from the template, page history and trash, the theme kit and performance results.

What the CMS itself provides is **kept**: the blog, resources and glossary; forms and their messages; FAQs; visualizations; saved blocks and the section library; design settings and uploaded fonts; cookie, analytics and SEO settings; people, settings, keys and the database. Two choices go further:

- **Also delete the Media library**: every uploaded picture and file, with their originals and conversions. Blog posts and forms that show them lose their pictures.
- **Also take down the published site**: the live site's files and every test environment. Copies already uploaded to Cloudflare R2 or another host are not touched.

You confirm by typing the site's name. The purge is written to Activity, and it can't be undone.

## Safety

- Sessions use HttpOnly cookies. Every change needs a custom header, so other sites can't post to the CMS.
- Sign-in locks for a minute after five wrong passwords.
- Passwords are stored as PBKDF2 hashes.
- Uploaded zips are checked for paths that escape their folder, and for size and file count.
- SVG files are served with a sandbox policy.
- In the editor, scripts and `on…` attributes in pages don't run. They are kept as written and run on the live site.
- Every save keeps the earlier version: the last 100 per file, in History. Deleted pages and files go to `cms-data/trash/`.

## Contributing

Bug reports, fixes, features and docs are welcome on [GitHub](https://github.com/shorterloop/covationlabs).

1. Fork the repository and create a branch.
2. Keep the server on the Python standard library and the admin on plain JavaScript: no packages and no build step.
3. Run it (`python3 server.py`) and try the change in the admin, and on the published site when it touches publishing.
4. Open a pull request that says what changed and why. For docs changes, run `mint broken-links` in `docs/` first.

Report a security problem privately through **Security → Report a vulnerability** on the repository, not in a public issue. The developer guide is at `docs/developers/contributing.mdx`.

## Not covered

- Drag and drop moves a block among its siblings. To move a block into a different section, use Cut and Paste.
- Theme import uses rules of thumb. A site with an unusual structure may need its shared parts marked by hand (see the template guide).
- No scheduled publishing, comments or approvals.

---

<p align="center">
  <a href="https://covationlabs.com"><img src="website/images/mark-color.svg" alt="" width="36"></a><br>
  <sub>Made by <a href="https://covationlabs.com">Covation Labs</a>, a <a href="https://shorterloop.com">Shorter Loop</a> company.<br>
  If it helps you, <a href="https://github.com/shorterloop/CovationCMS">star the repository</a> so others find it.</sub>
</p>
