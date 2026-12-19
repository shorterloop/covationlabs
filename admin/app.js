// Covation Labs admin: sign-in and every admin screen.
import { api, go, where, upload, esc, h, size, ago, when, slugify, toast, fail, modal, confirmBox, formBox, popMenu, copyText, codeArea, pageSlug, pageAddress, editUrl } from './common.js';
import { mediaView } from './media.js';
import { thumb, stylesOf, groupBy, frameDoc } from './blocks.js';
import { historyBox } from './history.js';
import { SECTIONS as FEATURE_SECTIONS } from './sections/index.js';
import { integrationsCards, signinCard, databaseCard, activityPage, setupWizard, databaseGate, purgeCard, LANGUAGES } from './core-screens.js';
import { publishDialog, publishWidget, watchPublish } from './publish.js';
import { accountPage } from './account.js';
import { signInScreen, resetScreen } from './signin.js';

const root = document.getElementById('root');
let me = null;

const ICON = {
  activity: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
  overview: '<path d="M3 12 12 4l9 8M5 10v10h14V10"/>',
  pages: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/>',
  media: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="m21 16-5-5-9 9"/>',
  blocks: '<rect x="3" y="3" width="8" height="8" rx="1.5"/><rect x="13" y="3" width="8" height="8" rx="1.5"/><rect x="3" y="13" width="8" height="8" rx="1.5"/><rect x="13" y="13" width="8" height="8" rx="1.5"/>',
  themes: '<path d="M12 3a9 9 0 1 0 0 18c1 0 1.5-.8 1.5-1.5 0-1.2-1-1.5-1-2.5s.7-1.5 1.7-1.5H17a4 4 0 0 0 4-4c0-4.7-4-8.5-9-8.5z"/><circle cx="7.5" cy="11" r="1"/><circle cx="10" cy="7" r="1"/><circle cx="15" cy="7.5" r="1"/>',
  code: '<path d="m8 8-4 4 4 4M16 8l4 4-4 4M13.5 5l-3 14"/>',
  publish: '<path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3"/>',
  users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20v-1a5 5 0 0 1 5-5h3a5 5 0 0 1 5 5v1"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M21.5 20v-1a5 5 0 0 0-3.5-4.8"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1A1.7 1.7 0 0 0 9 19.4a1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1A1.7 1.7 0 0 0 4.6 15a1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1A1.7 1.7 0 0 0 4.6 9a1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1A1.7 1.7 0 0 0 9 4.6a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  account: '<circle cx="12" cy="8" r="4"/><path d="M4 21v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1"/>',
};
const icon = name => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICON[name]}</svg>`;

const editorUrl = editUrl;                  // /admin/edit/about, never a file name
const previewUrl = path => '/admin/preview/' + pageSlug(path).split('/').filter(Boolean).map(encodeURIComponent).join('/');
// A changed file as people know it: a page by its address, any other file by its name
const fileLabel = path => /\.html?$/i.test(path) ? pageAddress(path) : '/' + String(path || '').replace(/^\/+/, '');   // addresses, as visitors type them
// The Code list: a page is named by its address and marked as a page, so the home page is not a bare "/".
const codeLabel = path => !/\.html?$/i.test(path) ? fileLabel(path) : pageAddress(path) === '/' ? '/ (home page)' : `${pageAddress(path)} (page)`;
const STATUS = { new: ['New', 'badge-brand'], changed: ['Changed', 'badge-warn'], removed: ['Removed', 'badge-danger'], published: ['Live', 'badge-ok'] };
const badge = status => `<span class="badge ${STATUS[status][1]}">${STATUS[status][0]}</span>`;
const can = perm => !!(me && me.perms && me.perms.includes(perm));
const isAdmin = () => can('settings.manage');

// ================================================================ sign in

// Addresses are real paths: /admin/settings, /admin/blog/edit/abc. An old #settings bookmark is moved to its path.
function fromHash() {
  const m = location.hash.match(/^#([a-z0-9-]+)(?:[/?](.*))?$/i);
  if (!m || /^error=/.test(location.hash.slice(1))) return false;
  const rest = m[2] || '';
  history.replaceState(null, '', '/admin/' + m[1] + (rest.includes('=') ? '?' + rest : rest ? '/' + rest : ''));
  return true;
}
fromHash();

// An AI app sent this person here to be allowed (features/mcp.py), and they have to sign in first, perhaps with Google:
// its request is kept for this tab, and the screen opens once they are in.
const ASKED = 'cms-mcp-request';
const isRequest = url => url.startsWith('/admin/mcp?') && new URLSearchParams(url.split('?')[1]).has('connect');
function keepRequest() {
  const here = location.pathname + location.search;
  if (isRequest(here)) try { sessionStorage.setItem(ASKED, JSON.stringify({ here, at: Date.now() })); } catch { /* private mode */ }
}
function openRequest() {
  try {
    const { here, at } = JSON.parse(sessionStorage.getItem(ASKED)) || {};
    sessionStorage.removeItem(ASKED);
    if (here && isRequest(here) && Date.now() - at < 15 * 60000) history.replaceState(null, '', here);
  } catch { /* nothing kept */ }
}

async function start() {
  const error = where().params.get('error') || decodeURIComponent((location.hash.match(/error=([^&]*)/) || [])[1] || '');
  if (where().section === 'reset' && where().params.get('token')) return resetScreen(root, where().params.get('token'), start);
  const setup = await api('setup/status').catch(() => null);
  if (setup && setup.needed) return setupWizard(root, setup, () => { history.replaceState(null, '', '/admin'); start(); });
  keepRequest();
  try {
    me = await api('me');
  } catch (err) {
    if (err.status === 401) return signIn(error);
    root.innerHTML = `<div class="signin"><img class="signin__logo" src="/admin/brand/logo-color.svg" alt="Covation Labs" width="162" height="52"><div class="signin__card"><h1>The admin is not reachable</h1><p class="hint">${esc(err.message)}</p><a class="btn btn-primary" href="/admin">Try again</a></div></div>`;
    return;
  }
  if (error) history.replaceState(null, '', location.pathname);
  openRequest();
  if (me.database === 'files' && !me.filesAllowed) return databaseGate(root, me, () => { history.replaceState(null, '', '/admin'); start(); });
  shell();
  siteMark(me.settings);
  publishWidget();
}

function signIn(error = '') {
  return signInScreen(root, { error, onSignedIn: () => { if (where().section === 'reset') history.replaceState(null, '', '/admin'); start(); } });
}

// ================================================================ app frame

// The admin's screens. Features add theirs in sections/*.js ({ id, label, icon, group, order, perm, view }).
// A feature screen with the id of a built-in one replaces it.
const GROUPS = ['', 'Content', 'Look', 'Grow', 'Manage', 'You'];
// Where each screen sits in the left nav (features declare their own groups; this keeps the nav short and in one order).
// Screens in 'You' are in the account menu at the foot, not in the list.
const PLACE = {
  overview: ['', 10], pages: ['', 20], media: ['', 30], publish: ['', 40, 'Publish'],
  blog: ['Content', 10], resources: ['Content', 20], glossary: ['Content', 30], faqs: ['Content', 40], visuals: ['Content', 45],
  themes: ['Look', 10], design: ['Look', 20, 'Colours and fonts'], blocks: ['Look', 30, 'Components'],
  health: ['Grow', 5], leads: ['Grow', 10], forms: ['Grow', 20], seo: ['Grow', 30], analytics: ['Grow', 40],
  settings: ['Manage', 10], users: ['Manage', 20], consent: ['Manage', 30], ai: ['Manage', 40], mcp: ['Manage', 45], code: ['Manage', 50], activity: ['Manage', 60],
  account: ['You', 10], grammar: ['You', 20],
};
const GROUP_ICON = {
  Content: '<path d="M4 5h16M4 10h16M4 15h10M4 20h7"/>',
  Look: '<path d="M12 3a9 9 0 1 0 0 18c1 0 1.5-.8 1.5-1.5 0-1.2-1-1.5-1-2.5s.7-1.5 1.7-1.5H17a4 4 0 0 0 4-4c0-4.7-4-8.5-9-8.5z"/>',
  Grow: '<path d="M3 17l6-6 4 4 8-8"/><path d="M14 7h7v7"/>',
  Manage: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1"/>',
};
const NAV_KEY = 'cms-nav-groups';      // the groups someone opened or closed, remembered on this computer
const navState = () => { try { return JSON.parse(localStorage.getItem(NAV_KEY)) || {}; } catch { return {}; } };
let SECTIONS = [];
let HIDDEN = new Map();          // screens this person's role cannot open: id -> label
function buildSections() {
  const core = [
    { id: 'overview', label: 'Overview', view: overview, group: '', order: 10, perm: 'site.view' },
    { id: 'pages', label: 'Pages', view: pagesView, group: '', order: 20, perm: 'site.view' },
    { id: 'media', label: 'Media', view: mediaPage, group: '', order: 30, perm: 'site.view' },
    { id: 'blocks', label: 'Blocks and parts', view: blocksPage, group: '', order: 40, perm: 'design.view' },
    { id: 'themes', label: 'Themes', view: themesPage, group: 'Site', order: 10, perm: 'themes.manage' },
    { id: 'code', label: 'Code', view: codePage, group: 'Site', order: 60, perm: 'code.edit' },
    { id: 'publish', label: 'Publishing', view: publishPage, group: 'Site', order: 70, perm: 'site.view' },
    { id: 'activity', label: 'Activity', view: main => activityPage(main, featureCtx()), group: 'Site', order: 80, perm: 'site.view' },
    { id: 'users', label: 'People', view: usersPage, group: 'Admin', order: 10, perm: 'users.manage' },
    { id: 'settings', label: 'Settings', view: settingsPage, group: 'Admin', order: 20, perm: 'settings.manage' },
    { id: 'account', label: 'Your account', view: main => accountPage(main, me), group: 'You', order: 10, perm: 'site.view' },
  ];
  const byId = new Map(core.map(x => [x.id, x]));
  for (const f of FEATURE_SECTIONS) byId.set(f.id, { group: 'Content', order: 50, perm: 'site.view', ...(byId.get(f.id) || {}), ...f });
  for (const [id, [group, order, label]] of Object.entries(PLACE)) {
    const x = byId.get(id);
    if (x) byId.set(id, { ...x, group, order, ...(label ? { label } : {}) });
  }
  HIDDEN = new Map([...byId.values()].filter(x => !can(x.perm || 'site.view')).map(x => [x.id, x.label]));
  SECTIONS = [...byId.values()].filter(x => can(x.perm || 'site.view'))
    .sort((a, b) => GROUPS.indexOf(a.group || '') - GROUPS.indexOf(b.group || '') || (a.order || 50) - (b.order || 50));
}
const sectionIcon = x => x.icon ? `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${x.icon}</svg>` : icon(ICON[x.id] ? x.id : 'blocks');
// leaveGuard(fn): a screen with unsaved work asks before the admin moves to another screen (fn returns true when it may).
const featureCtx = () => ({ me, can, header, editorUrl, refreshChangeCount, badge, route, leaveGuard: fn => { leaveGuard = fn; } });

// The admin always carries the Covation Labs logo. (The logo uploaded in Settings is the published site's.)
function brandLogo(cls = '') {
  return `<img class="${cls}" src="/admin/brand/logo-color.svg" alt="Covation Labs" width="106" height="34">`;
}

// The site's own mark beside its name in the rail: its favicon, else its logo, else its first letter.
function siteMark(s) {
  const el = root.querySelector('[data-site-mark]');
  if (!el) return;
  const letter = esc((s.siteName || 'S')[0].toUpperCase());
  const tries = [];
  if (s.favicon) for (const f of ['apple-touch-icon.png', 'icon-192.png', 'favicon.svg', 'icon-32.png']) tries.push(`/preview/_cms/${f}?v=${encodeURIComponent(s.favicon)}`);
  if (s.siteLogo) tries.push(`/admin/brand-logo?v=${encodeURIComponent(s.siteLogo)}`);
  const next = i => {
    if (i >= tries.length) { el.classList.remove('side__logo--pic'); el.innerHTML = letter; return; }
    const img = new Image();
    img.alt = '';
    img.onload = () => { el.classList.add('side__logo--pic'); el.replaceChildren(img); };
    img.onerror = () => next(i + 1);
    img.src = tries[i];
  };
  next(0);
}
addEventListener('cms:branding', async () => { try { const m = await api('me'); Object.assign(me.settings, m.settings || {}); siteMark(me.settings); } catch (e) { /* ignore */ } });

function shell() {
  buildSections();
  const s = me.settings;
  const logo = brandLogo();
  root.innerHTML = `<div class="app">
    <header class="topbar">
      <button class="topbar__menu" type="button" aria-label="Open menu" aria-expanded="false" aria-controls="side"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg></button>
      <a class="topbar__brand" href="/admin">${logo}</a>
      <span class="topbar__title" data-title></span>
      <button class="hl-bell" type="button" data-bell hidden aria-label="Notifications"></button>
    </header>
    <div class="side-backdrop" data-close-nav></div>
    <nav class="side" id="side" aria-label="Admin">
      <button class="side__close" type="button" aria-label="Close menu" data-close-nav><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg></button>
      <a class="side__brand" href="/admin" aria-label="Overview">${logo}</a>
      <button class="hl-bell" type="button" data-bell hidden aria-label="Notifications"></button>
      <div class="side__siteline" title="${esc(s.siteName)}"><span class="side__logo" data-site-mark>${esc((s.siteName || 'S')[0].toUpperCase())}</span><span class="grow">${esc(s.siteName)}<span class="side__site">Website</span></span><a class="side__live" href="${esc(s.viewUrl || '/')}" target="_blank" rel="noopener" title="View the live site" aria-label="View the live site"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 4h6v6M20 4l-9 9"/><path d="M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5"/></svg></a></div>
      ${navList()}
      <div class="side__foot">
        <button class="side__user" type="button" data-account aria-haspopup="menu"><span class="avatar">${esc((me.name || me.user)[0].toUpperCase())}</span><span class="side__who"><span>${esc(me.name || me.user)}</span><span class="side__site">${esc(me.roleName || me.role)}</span></span><svg class="side__more" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="m7 15 5-5 5 5"/></svg></button>
        <div class="side__credit">Covation Labs · a Shorter Loop company</div>
      </div>
    </nav>
    <main class="main" id="main"></main></div>`;
  // Phones: the menu button opens the sidebar as a drawer; picking a screen, Esc or the backdrop closes it.
  const app = root.querySelector('.app'), menuBtn = root.querySelector('.topbar__menu');
  const setNav = open => {
    app.classList.toggle('nav-open', open);
    document.body.classList.toggle('nav-locked', open);
    menuBtn.setAttribute('aria-expanded', String(open));
    menuBtn.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
    if (open) (root.querySelector('.side .nav.on') || root.querySelector('.side .nav')).focus();
  };
  menuBtn.onclick = () => setNav(!app.classList.contains('nav-open'));
  root.querySelectorAll('[data-close-nav]').forEach(b => b.onclick = () => { setNav(false); menuBtn.focus(); });
  root.querySelector('.side').addEventListener('click', e => { if (e.target.closest('a.nav, .side__brand')) setNav(false); });
  addEventListener('keydown', e => { if (e.key === 'Escape' && app.classList.contains('nav-open')) { setNav(false); menuBtn.focus(); } });
  matchMedia('(min-width: 901px)').addEventListener('change', m => { if (m.matches) setNav(false); });
  const signOut = async () => { await api('logout', { method: 'POST' }).catch(() => {}); location.href = '/admin'; };
  root.querySelector('[data-account]').onclick = e => popMenu(e.currentTarget, [
    ...SECTIONS.filter(x => x.group === 'You').map(x => ({ label: x.label, onClick: () => { setNav(false); go('/admin/' + x.id); } })),
    { label: 'View the live site', onClick: () => open('/', '_blank') },
    '-',
    { label: 'Sign out', onClick: signOut },
  ]);
  // Groups fold. Someone's choice is remembered; the group of the screen on show is always open.
  root.querySelector('.side').addEventListener('click', e => {
    const b = e.target.closest('[data-group]');
    if (!b) return;
    const open = b.getAttribute('aria-expanded') !== 'true';
    setGroup(b, open);
    localStorage.setItem(NAV_KEY, JSON.stringify({ ...navState(), [b.dataset.group]: open }));
  });
  addEventListener('popstate', route);
  addEventListener('cms:navigate', route);
  addEventListener('hashchange', () => { if (fromHash()) route(); });
  // Links to admin screens move without a reload; files, the API, previews and new tabs behave as links do.
  document.addEventListener('click', e => {
    const a = e.target.closest && e.target.closest('a[href]');
    if (!a || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    if ((a.target && a.target !== '_self') || a.hasAttribute('download')) return;
    const url = new URL(a.getAttribute('href'), location.href);
    if (url.origin !== location.origin || !/^\/admin(\/|$)/.test(url.pathname)) return;
    if (/^\/admin\/(api|preview|env|theme-preview|edit|vendor|brand|css)(\/|$)/.test(url.pathname) || /\.[a-z0-9]+$/i.test(url.pathname)) return;
    e.preventDefault();
    go(url.pathname + url.search);
  });
  route();
  refreshChangeCount();
  import('./health/bell.js').then(m => m.mountBell(root)).catch(() => {});
  // Unread leads on the nav (the Leads screen sends cms:leads with the new number as people read them)
  const leadsBadge = root.querySelector('[data-leads]');
  const showLeads = n => { if (leadsBadge) { leadsBadge.textContent = n; leadsBadge.hidden = !n; } };
  if (leadsBadge) api('leads').then(d => showLeads(d.unread)).catch(() => {});
  addEventListener('cms:leads', e => showLeads(e.detail));
}

// The nav: the first few screens, then folding groups. Closed by default, so the nav stays short.
function navList() {
  const state = navState(), item = x => `<a class="nav" href="/admin/${x.id === 'overview' ? '' : x.id}" data-id="${x.id}">${sectionIcon(x)}<span>${esc(x.label)}</span>${x.id === 'overview' ? '<span class="badge badge-warn" data-changes hidden></span>' : x.id === 'leads' ? '<span class="badge badge-brand" data-leads hidden title="Unread leads"></span>' : ''}</a>`;
  return GROUPS.filter(g => g !== 'You').map(g => {
    const list = SECTIONS.filter(x => (x.group || '') === g);
    if (!list.length) return '';
    if (!g) return list.map(item).join('');
    const id = 'nav-' + g.toLowerCase(), open = state[g] === true;
    return `<button class="side__group" type="button" data-group="${esc(g)}" aria-expanded="${open}" aria-controls="${id}">
        <svg class="side__group-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${GROUP_ICON[g] || ''}</svg>
        <span>${esc(g)}</span><svg class="side__chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="m9 6 6 6-6 6"/></svg></button>
      <div class="side__items" id="${id}"${open ? '' : ' hidden'}>${list.map(item).join('')}</div>`;
  }).join('');
}
function setGroup(btn, open) {
  btn.setAttribute('aria-expanded', String(open));
  document.getElementById(btn.getAttribute('aria-controls')).hidden = !open;
}

let leaveGuard = null;   // a screen with unsaved work sets this to a function returning true when it is safe to leave
let shownPath = '';
function route() {
  if (leaveGuard && !leaveGuard()) { history.pushState(null, '', shownPath); return; }
  leaveGuard = null;
  shownPath = location.pathname + location.search;
  const id = where().section;
  const section = SECTIONS.find(x => x.id === id) || SECTIONS[0];
  if (id && section.id !== id && HIDDEN.has(id)) toast(`Your role cannot open ${HIDDEN.get(id)}, so you are on ${section.label} instead.`);
  root.querySelectorAll('.nav').forEach(n => n.classList.toggle('on', n.dataset.id === section.id));
  const groupBtn = root.querySelector(`.side [data-group="${CSS.escape(section.group || '')}"]`);
  if (groupBtn) setGroup(groupBtn, true);
  root.querySelectorAll('.side [data-group]').forEach(b => b.classList.toggle('has-on', b === groupBtn));
  const main = root.querySelector('#main');
  main.innerHTML = '';
  document.title = `${section.label} · ${me.settings.siteName}`;
  const tt = root.querySelector('[data-title]');
  if (tt) tt.textContent = section.label;
  Promise.resolve(section.view(main, featureCtx())).catch(fail);
  showOpenTabs(main);
}

// A row of tabs wider than the screen scrolls sideways (phones): start it at the open tab, so "Advanced" is not
// hidden off the right edge. Screens draw their tabs a moment later, so it watches for them briefly.
function showOpenTabs(main) {
  const fix = () => main.querySelectorAll('.tabs').forEach(t => {
    const on = t.querySelector('.on');
    if (!on || t.dataset.shownOpen || t.scrollWidth <= t.clientWidth + 1) return;
    t.dataset.shownOpen = '1';
    t.scrollLeft += on.getBoundingClientRect().left - t.getBoundingClientRect().left - (t.clientWidth - on.offsetWidth) / 2;
  });
  const watch = new MutationObserver(fix);
  watch.observe(main, { childList: true, subtree: true });
  setTimeout(() => watch.disconnect(), 4000);
  fix();
}

async function refreshChangeCount() {
  try {
    const s = await api('status');
    const b = root.querySelector('[data-changes]');
    if (b) { b.hidden = !s.changes.length; b.textContent = s.changes.length; b.title = `${s.changes.length} changes not published`; }
  } catch (e) { /* ignore */ }
}

function header(main, title, lede, actions = '') {
  main.append(h(`<div class="head"><div><h1>${title}</h1>${lede ? `<p>${lede}</p>` : ''}</div><div class="head__actions">${actions}</div></div>`));
}

// ================================================================ overview and publishing

async function overview(main) {
  header(main, 'Overview', 'Edit drafts, then publish them through your environments to the live site.', can('pages.manage') ? '<button class="btn btn-primary" data-new>New page</button>' : '');
  const nb = main.querySelector('[data-new]');
  if (nb) nb.onclick = newPage;
  const body = h('<div><div class="empty">Loading…</div></div>');
  main.append(body);
  const s = await api('status').catch(fail);
  if (!s) return;
  const last = s.lastPublish;
  const firstName = envName(s, s.first);
  body.innerHTML = `
    <div class="stats">
      <a class="card stat" href="/admin/pages" style="text-decoration:none;color:inherit"><div class="stat__num">${s.pages}</div><div class="stat__label">Pages</div></a>
      <a class="card stat" href="/admin/media" style="text-decoration:none;color:inherit"><div class="stat__num">${s.media}</div><div class="stat__label">Media files</div></a>
      <div class="card stat"><div class="stat__num">${s.changes.length}</div><div class="stat__label">Changes not on ${esc(firstName)} yet</div></div>
      <div class="card stat"><div class="stat__num" style="font-size:16px;padding-top:8px">${last ? ago(last.time) : 'Never'}</div><div class="stat__label">Live site last changed${last ? ' by ' + esc(last.user) : ''}</div></div>
    </div>`;
  const reload = () => { main.innerHTML = ''; overview(main); };
  body.append(pipelineCard(s), publishCard(s, reload));
  import('./health/card.js').then(m => m.overviewCard(body, featureCtx())).catch(() => {});
  if (can('analytics.view')) import('./sections/stats.js').then(m => m.overviewCard(body, featureCtx())).catch(() => {});
}

const envName = (s, id) => ((s.environments || []).find(e => e.id === id) || { name: id }).name;
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

// Drafts -> QA -> Staging -> Production, with what each holds and what waits to move on.
function pipelineCard(s, reload) {
  const card = h(`<section class="card"><div class="card__head"><h2>Environments</h2>
    ${can('settings.manage') ? '<a class="btn btn-sm row-end" href="/admin/settings/advanced">Change environments</a>' : ''}</div><div class="pipeline"></div></section>`);
  const row = card.querySelector('.pipeline');
  const steps = [{ id: 'drafts', name: 'Drafts', published: true, url: '/admin/preview/', count: s.changes.length, note: s.changes.length ? `${plural(s.changes.length, 'change')} to publish` : 'Nothing new' }];
  for (const e of s.environments) {
    const waitingN = e.waiting ? e.waiting.length : 0;
    steps.push({ ...e, count: waitingN, note: !e.published ? 'Empty' : e.id === 'production' ? (e.last ? `Changed ${ago(e.last.time)}` : 'Live') : waitingN ? `${plural(waitingN, 'change')} not on ${envName(s, e.next)}` : `Same as ${envName(s, e.next)}` });
  }
  steps.forEach((st, i) => {
    const el = h(`<div class="pipe ${st.id === 'production' ? 'pipe--live' : ''}" data-env="${esc(st.id)}">
      <div class="pipe__name">${esc(st.name)}${st.domain ? `<span class="hint"> · ${esc(st.domain)}</span>` : ''}</div>
      <div class="hint">${esc(st.note)}</div>
      <div class="pipe__actions">${st.published ? `<a class="btn btn-xs" href="${esc(st.url)}" target="_blank" rel="noopener">Open</a>` : ''}
        ${st.r2Folder ? `<span class="badge" title="Uploaded to R2">R2: ${esc(st.r2Folder)}</span>` : ''}
        ${st.last && st.last.job ? `<span class="hint" data-job="${esc(st.last.job)}"></span>` : ''}</div></div>`);
    row.append(el);
    if (i < steps.length - 1) row.append(h('<div class="pipe__arrow" aria-hidden="true">→</div>'));
  });
  row.querySelectorAll('[data-job]').forEach(watchJob);
  if (can('publish')) import('./sections/hosting.js').then(m => m.deployStrip(card)).catch(() => {});   // the static host, when one is connected
  return card;
}

// Shows a background job (R2 upload, deploy) until it ends.
async function watchJob(el) {
  for (let i = 0; i < 600 && el.isConnected; i++) {
    const j = await api('jobs?id=' + encodeURIComponent(el.dataset.job)).catch(() => null);
    if (!j || j.state === 'gone') { el.textContent = ''; return; }
    el.textContent = j.state === 'running' ? `${j.message}${j.total ? ` (${j.done}/${j.total})` : ''}` : j.state === 'failed' ? `Upload failed: ${j.error}` : j.message;
    el.style.color = j.state === 'failed' ? 'var(--danger)' : '';
    if (j.state !== 'running') return;
    await new Promise(r => setTimeout(r, 1000));
  }
}

function changeRows(list, changes, reload, { discard = true } = {}) {
  for (const c of changes.slice(0, 100)) {
    const page = /\.html?$/.test(c.path);
    const actions = c.generated ? '<span class="hint">Written by Publish from the settings</span>'
      : c.made ? `<span class="hint">Made by the CMS (blog, forms, cookies…)</span>${c.change !== 'removed' ? `<a class="btn btn-xs" href="${esc(/\.html?$/i.test(c.path) ? previewUrl(c.path) : '/admin/preview/' + c.path)}" target="_blank">Preview</a>` : ''}`
      : `${page && c.change !== 'removed' ? `<a class="btn btn-xs" href="${editorUrl(c.path)}">Edit</a><a class="btn btn-xs" href="${esc(previewUrl(c.path))}" target="_blank">Preview</a>` : ''}
         ${discard && can('pages.edit') ? `<button class="btn btn-xs btn-ghost" data-discard title="Throw away this change">${c.change === 'new' ? 'Delete' : 'Discard change'}</button>` : ''}`;
    const row = h(`<div class="list-row">${badge(c.change)}<code class="grow">${esc(fileLabel(c.path))}</code>${actions}</div>`);
    const d = row.querySelector('[data-discard]');
    if (d) d.onclick = async () => {
      const where = (me.environments[0] || { name: 'the live site' }).name;
      const ok = await confirmBox(c.change === 'new' ? 'Delete this new file?' : 'Throw away this change?',
        c.change === 'removed' ? `<code>${esc(fileLabel(c.path))}</code> comes back from ${esc(where)}.`
          : c.change === 'new' ? `<code>${esc(fileLabel(c.path))}</code> is not on ${esc(where)}. It goes to the trash.`
            : `<code>${esc(fileLabel(c.path))}</code> goes back to the version on ${esc(where)}. Your draft is kept in its history.`, { ok: 'Yes', danger: true });
      if (!ok) return;
      try { await api('discard', { method: 'POST', json: { path: c.path } }); toast('Done'); reload(); refreshChangeCount(); } catch (err) { fail(err); }
    };
    list.append(row);
  }
  if (changes.length > 100) list.append(h(`<div class="list-row hint">And ${changes.length - 100} more files.</div>`));
}

function publishCard(s, reload) {
  const n = s.changes.length, first = s.environments.find(e => e.id === s.first);
  const others = s.environments.filter(e => e.id !== s.first);
  const card = h(`<section class="card">
    <div class="card__head"><h2>Publish drafts to ${esc(first.name)}</h2>${first.published ? `<a class="row-end btn btn-sm" href="${esc(first.url)}" target="_blank">Open ${esc(first.name)}</a>` : `<span class="badge badge-warn row-end">${esc(first.name)} is empty</span>`}</div>
    <div class="list"></div>
    <div class="card__foot"><input class="input grow" placeholder="What changed? (optional, shown in the publishing history)" maxlength="200">
      ${can('publish') ? `<button class="btn btn-primary" data-publish>Publish…</button>` : '<span class="hint">Your role cannot publish.</span>'}</div></section>`);
  const list = card.querySelector('.list');
  if (!n) list.innerHTML = `<div class="empty"><strong>${esc(first.name)} is up to date</strong>${first.published ? `${esc(first.name)} matches your drafts.` : 'Publish once to fill it.'}</div>`;
  changeRows(list, s.changes, reload);
  const btn = card.querySelector('[data-publish]');
  if (btn) btn.onclick = async () => {
    const done = await publishDialog(me, { note: card.querySelector('input').value });
    if (done) { reload(); refreshChangeCount(); }
  };
  return card;
}

// One card per environment that holds changes the next one does not have.
function promoteCards(s, reload) {
  const out = [];
  for (const e of s.environments.filter(x => x.id !== 'production')) {
    const n = e.waiting.length, to = envName(s, e.next), live = e.next === 'production';
    const allowed = live ? can('promote.production') : can('promote');
    const card = h(`<section class="card">
      <div class="card__head"><h2>${esc(e.name)} → ${esc(to)}</h2>${e.published ? `<a class="row-end btn btn-sm" href="${esc(e.url)}" target="_blank">Open ${esc(e.name)}</a>` : `<span class="badge badge-warn row-end">${esc(e.name)} is empty</span>`}</div>
      <div class="list"></div>
      <div class="card__foot">${allowed
        ? `<input class="input grow" placeholder="Note for the history (optional)" maxlength="200"><button class="btn ${live ? 'btn-primary' : ''}" data-promote ${n ? '' : 'disabled'}>${live ? 'Put live' : `Move to ${esc(to)}`}${n ? ': ' + plural(n, 'change') : ''}</button>`
        : `<span class="hint">${live ? 'An admin checks it and puts it live.' : 'An editor moves it on.'}</span>`}</div></section>`);
    const list = card.querySelector('.list');
    if (!n) list.innerHTML = `<div class="empty"><strong>${e.published ? `${esc(to)} has everything on ${esc(e.name)}` : `Nothing on ${esc(e.name)} yet`}</strong></div>`;
    changeRows(list, e.waiting, reload, { discard: false });
    const b = card.querySelector('[data-promote]');
    if (b) b.onclick = async () => {
      if (!await confirmBox(live ? `Put ${e.name} live?` : `Move ${e.name} to ${to}?`, `${esc(to)} becomes exactly what is on ${esc(e.name)}: ${plural(n, 'change')}.${live ? ' The live version before is kept, so you can go back.' : ''}`, { ok: live ? 'Put live' : 'Move' })) return;
      b.disabled = true; b.textContent = live ? 'Putting live…' : 'Moving…';
      watchPublish();
      try { await api('publish/promote', { method: 'POST', json: { from: e.id, note: card.querySelector('input').value } }); toast(live ? `${e.name} is live.` : `${to} now matches ${e.name}.`, 'ok'); reload(); }
      catch (err) { fail(err); b.disabled = false; }
    };
    out.push(card);
  }
  return out;
}

async function publishPage(main) {
  header(main, 'Publishing', 'Drafts go to the first environment. Each environment is checked, then moved on to the next, ending with Production, the live site. The live version before is kept, so you can go back.',
    '<a class="btn" href="/admin/api/export">Download live site (.zip)</a><a class="btn" href="/admin/api/export?what=drafts">Download drafts (.zip)</a>');
  const [s, log] = await Promise.all([api('status'), api('publish/log')]).catch(fail) || [];
  if (!s) return;
  const reload = () => { main.innerHTML = ''; publishPage(main); };
  main.append(pipelineCard(s), publishCard(s, reload), ...promoteCards(s, reload));
  const card = h(`<section class="card"><div class="card__head"><h2>History</h2>
    ${s.canRollback && can('promote.production') ? '<button class="btn btn-sm row-end" data-rollback>Go back to the live version before</button>' : ''}</div><div class="list"></div></section>`);
  const list = card.querySelector('.list');
  if (!log.length) list.innerHTML = '<div class="empty">Nothing published yet.</div>';
  for (const e of log) {
    const env = envName(s, e.env === 'live' || !e.env ? 'production' : e.env);
    const what = e.rollback ? 'Went back to the live version before' : e.promoted ? `Moved ${envName(s, e.promoted)} to ${env}: ${plural(e.files, 'change')}` : `Published to ${env}: ${plural(e.files, 'change')}`;
    const row = h(`<div class="list-row" style="align-items:flex-start"><div class="grow">
      <strong>${esc(what)}</strong><span class="hint"> · ${esc(e.user)} · ${when(e.time)}</span>${e.note ? `<div>${esc(e.note)}</div>` : ''}
      ${e.pages && e.pages.length ? `<div class="hint">${e.pages.slice(0, 20).map(p => esc(fileLabel(p))).join(', ')}${e.pages.length > 20 ? ` and ${e.pages.length - 20} more` : ''}</div>` : ''}
      ${e.job ? `<div class="hint" data-job="${esc(e.job)}"></div>` : ''}
      ${e.r2 ? `<div class="hint">R2 ${esc(e.r2.folder || '')}: ${e.r2.uploaded} uploaded, ${e.r2.deleted} removed, ${e.r2.unchanged} unchanged${e.r2.errors && e.r2.errors.length ? `, <span style="color:var(--danger)">${e.r2.errors.length} failed</span>` : ''}</div>` : ''}
      ${e.deploy ? `<details style="margin-top:6px"><summary>${e.deploy.ok ? '<span class="badge badge-ok">Deployed</span>' : '<span class="badge badge-danger">Deploy failed</span>'}</summary><div class="pre" style="margin-top:6px">${esc(e.deploy.output || '(no output)')}</div></details>` : ''}
    </div></div>`);
    list.append(row);
  }
  main.append(card);
  card.querySelectorAll('[data-job]').forEach(watchJob);
  const rb = card.querySelector('[data-rollback]');
  if (rb) rb.onclick = async () => {
    if (!await confirmBox('Go back to the live version before?', 'The live site goes back to how it was before the last change to it. Drafts and test environments do not change.', { ok: 'Go back' })) return;
    watchPublish();
    try { await api('publish/rollback', { method: 'POST' }); toast('The live site went back one version', 'ok'); reload(); }
    catch (err) { fail(err); }
  };
}

// ================================================================ pages

async function pagesView(main) {
  header(main, 'Pages', 'Every page of the site. Changes stay drafts until you publish.', can('pages.manage') ? '<button class="btn btn-primary" data-new>New page</button>' : '');
  if (main.querySelector('[data-new]')) main.querySelector('[data-new]').onclick = newPage;
  const card = h(`<section class="card"><div class="card__head"><input class="input" type="search" placeholder="Find a page" style="max-width:280px"><span class="hint row-end count-text"></span></div>
    <table class="table"><thead><tr><th>Page</th><th>Address</th><th>Status</th><th>Changed</th><th></th></tr></thead><tbody></tbody></table></section>`);
  main.append(card);
  const tbody = card.querySelector('tbody');
  let list = [];
  const draw = () => {
    const q = card.querySelector('input').value.toLowerCase();
    const shown = list.filter(p => !q || (p.title + ' ' + p.path).toLowerCase().includes(q));
    card.querySelector('.count-text').textContent = `${shown.length} of ${list.length} pages`;
    tbody.innerHTML = shown.length ? '' : '<tr><td colspan="5" class="empty">No pages match.</td></tr>';
    for (const p of shown) {
      const tr = h(`<tr><td><a class="title" href="${editorUrl(p.path)}">${esc(p.title || pageAddress(p.path))}</a>
          ${p.noindex ? ' <span class="badge" title="Search engines are asked not to list it">Hidden from Google</span>' : ''}
          ${p.parts.length ? `<div class="hint">Shared: ${p.parts.map(esc).join(', ')}</div>` : ''}</td>
        <td><code>${esc(pageAddress(p.path))}</code></td><td>${badge(p.status)}</td><td class="hint">${ago(p.modified)}</td>
        <td class="actions"><a class="btn btn-sm btn-primary" href="${editorUrl(p.path)}">${can('pages.edit') ? 'Edit' : 'View'}</a> <button class="btn btn-sm" data-more aria-label="More actions for ${esc(p.title || pageAddress(p.path))}">•••</button></td></tr>`);
      tr.querySelector('[data-more]').onclick = e => popMenu(e.currentTarget, [
        { label: 'Preview draft', onClick: () => open(previewUrl(p.path), '_blank') },
        { label: 'View live page', disabled: p.status === 'new', onClick: () => open(p.url, '_blank') },
        ...(can('pages.manage') || can('pages.edit') ? ['-'] : []),
        ...(can('pages.manage') ? [{ label: 'Duplicate', onClick: () => duplicatePage(p) }, { label: 'Change address', onClick: () => renamePage(p) }] : []),
        ...(can('pages.edit') ? [{ label: 'History', onClick: () => historyBox(p.path, () => reload()) }] : []),
        ...(can('pages.manage') ? ['-', { label: 'Delete', onClick: () => deletePage(p) }] : []),
      ]);
      tbody.append(tr);
    }
  };
  const reload = async () => { list = await api('pages').catch(fail) || []; draw(); };
  card.querySelector('input').addEventListener('input', draw);
  reload();
}

async function newPage() {
  const [tpl, pages] = await Promise.all([api('template'), api('pages')]).catch(fail) || [];
  if (!tpl) return;
  const body = h(`<form>
    <div class="field"><label for="np-title">Page title</label><input id="np-title" type="text" required placeholder="About us"></div>
    <div class="field"><label for="np-path">Address</label><div class="row"><span class="mono hint">/</span><input id="np-path" type="text" class="grow" placeholder="about-us" required></div>
      <span class="hint">Use folders with a slash, like <code>blog/first-post</code>. The live page opens at <code>/about-us</code>.</span></div>
    <div class="label" style="margin-bottom:8px">Start from</div>
    <div class="thumbs starts"></div>
    <div class="field" style="margin-top:14px"><label class="check" style="font-weight:500"><input type="radio" name="from" value="copy"> A copy of an existing page</label>
      <select class="input" name="copyOf" disabled>${pages.map(p => `<option value="${esc(p.path)}">${esc(p.title || pageAddress(p.path))} (${esc(pageAddress(p.path))})</option>`).join('')}</select></div>
  </form>`);
  const title = body.querySelector('#np-title'), path = body.querySelector('#np-path');
  let pathEdited = false;
  title.addEventListener('input', () => { if (!pathEdited) path.value = slugify(title.value); });
  path.addEventListener('input', () => { pathEdited = true; });
  const starts = body.querySelector('.starts');
  const head = stylesOf(pages.length ? await api('page?path=' + encodeURIComponent(pages[0].path)).catch(() => '') : '');
  let chosen = tpl.layouts[0] ? 'layout:0' : 'copy';
  tpl.layouts.forEach((l, i) => {
    const t = thumb({ name: l.name, description: l.description, html: l.html.replace(/^[\s\S]*?<body[^>]*>|<\/body>[\s\S]*$/gi, '').replaceAll('{{title}}', 'Page title').replaceAll('{{description}}', '') }, head);
    t.dataset.value = 'layout:' + i;
    t.onclick = () => select('layout:' + i);
    starts.append(t);
  });
  const copyRadio = body.querySelector('input[value=copy]');
  copyRadio.onchange = () => select('copy');
  function select(v) {
    chosen = v;
    starts.querySelectorAll('.thumb').forEach(t => { t.style.outline = t.dataset.value === v ? '2px solid var(--brand)' : ''; });
    copyRadio.checked = v === 'copy';
    body.querySelector('[name=copyOf]').disabled = v !== 'copy';
  }
  select(chosen);
  const m = modal({
    title: 'New page', body, size: 'wide', actions: [{ label: 'Cancel' }, {
      label: 'Create and edit', kind: 'primary', onClick: async () => {
        if (!title.value.trim() || !path.value.trim()) { toast('Give the page a title and an address', 'error'); return false; }
        const esc_ = s => s.replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
        let html;
        if (chosen === 'copy') {
          html = await api('page?path=' + encodeURIComponent(body.querySelector('[name=copyOf]').value));
          html = html.replace(/<title([^>]*)>[\s\S]*?<\/title>/i, `<title$1>${esc_(title.value)}</title>`);
        } else {
          html = tpl.layouts[+chosen.split(':')[1]].html.replaceAll('{{title}}', esc_(title.value)).replaceAll('{{description}}', '');
        }
        const res = await api('pages/new', { method: 'POST', json: { path: path.value, html } });
        location.href = editorUrl(res.path);
      },
    }],
  });
  body.onsubmit = e => { e.preventDefault(); m.el.querySelector('.btn-primary').click(); };
}

async function duplicatePage(p) {
  const v = await formBox('Duplicate page', [
    { name: 'title', label: 'Title of the copy', value: (p.title || '') + ' (copy)' },
    { name: 'path', label: 'Address', value: pageSlug(p.path) + '-copy', hint: 'Folders with a slash, like blog/first-post' },
  ], { ok: 'Duplicate', onSave: async v => {
    let html = await api('page?path=' + encodeURIComponent(p.path));
    html = html.replace(/<title([^>]*)>[\s\S]*?<\/title>/i, (m, a) => `<title${a}>${esc(v.title)}</title>`);
    return api('pages/new', { method: 'POST', json: { path: v.path, html } });
  } });
  if (v) location.href = editorUrl(v.path);
}

async function renamePage(p) {
  // The URL registry's dialog (admin/health/urls.js): lists the links, redirects, canonical and sitemap it updates.
  try { return (await import('./health/urls.js')).changeAddress({ file: p.path, title: p.title, address: pageAddress(p.path) }, () => { route(); refreshChangeCount(); }); } catch (err) { console.warn('URLs dialog did not load', err); }
  const v = await formBox('Change address', [
    { name: 'to', label: 'New address', value: pageSlug(p.path), hint: 'Folders with a slash, like blog/first-post' },
    { name: 'updateLinks', label: 'Update links to this page on every other page', type: 'checkbox', value: true },
  ], { ok: 'Change address', intro: 'Links from other websites to the old address will stop working once you publish.',
    onSave: v => api('pages/rename', { method: 'POST', json: { from: p.path, to: v.to, updateLinks: v.updateLinks } }) });
  if (!v) return;
  toast(`Moved to ${pageAddress(v.path)}${v.linksUpdated.length ? ` · links updated on ${v.linksUpdated.length} pages` : ''}`, 'ok');
  route();
}

async function deletePage(p) {
  try { return (await import('./health/urls.js')).deletePage({ file: p.path, title: p.title, address: pageAddress(p.path) }, () => { route(); refreshChangeCount(); }); } catch (err) { console.warn('URLs dialog did not load', err); }
  if (!await confirmBox('Delete this page?', `<strong>${esc(p.title || pageAddress(p.path))}</strong> goes to the trash. It leaves the live site the next time you publish.`, { ok: 'Delete', danger: true })) return;
  try { await api('pages/delete', { method: 'POST', json: { path: p.path } }); toast('Deleted'); route(); refreshChangeCount(); } catch (err) { fail(err); }
}

// ================================================================ media

function mediaPage(main) {
  header(main, 'Media', 'Pictures, videos and documents used on the site. New uploads go live when you publish.');
  const card = h('<section class="card"><div class="card__body"></div></section>');
  main.append(card);
  mediaView(card.querySelector('.card__body'));
}

// ================================================================ blocks, components, shared parts

async function blocksPage(main) {
  header(main, 'Blocks and parts', 'What people can add to pages, and the parts every page shares.');
  const tabs = h(`<div class="tabs" role="tablist"><button class="tab" data-t="library">Our components</button><button class="tab" data-t="theme">Theme blocks</button><button class="tab" data-t="saved">Saved blocks</button><button class="tab" data-t="parts">Shared parts</button></div>`);
  const body = h('<div></div>');
  main.append(tabs, body);
  const pages = await api('pages').catch(() => []);
  const head = stylesOf(pages.length ? await api('page?path=' + encodeURIComponent(pages[0].path)).catch(() => '') : '');
  const show = async t => {
    tabs.querySelectorAll('.tab').forEach(b => b.classList.toggle('on', b.dataset.t === (t === 'mega-menu' || t === 'hero' ? 'library' : t)));
    body.innerHTML = '<div class="empty">Loading…</div>';
    if (t === 'library' || t === 'mega-menu' || t === 'hero') {
      const lib = await import('./design/library-tab.js');
      return t === 'library' ? lib.libraryTab(body, { can }) : t === 'hero' ? lib.heroPage(body, { can }) : lib.megaMenuPage(body, { can });
    }
    if (t === 'theme') {
      const tpl = await api('template');
      body.innerHTML = `<p class="hint" style="margin-bottom:16px">From the <strong>${esc(tpl.name)}</strong> theme. Add them to a page from the editor's Add panel.</p>`;
      if (!tpl.blocks.length) body.append(h('<div class="card empty">This theme has no blocks.</div>'));
      for (const [cat, items] of groupBy(tpl.blocks, 'category')) {
        body.append(h(`<div class="cat">${esc(cat)}</div>`));
        const grid = h('<div class="thumbs"></div>');
        items.forEach(b => { const t = thumb(b, head); t.onclick = () => blockPreview(b, head); grid.append(t); });
        body.append(grid);
      }
    } else if (t === 'saved') {
      const list = await api('components');
      body.innerHTML = '<p class="hint" style="margin-bottom:16px">Blocks your team saved from pages with "Save as block". They can be added to any page.</p>';
      if (!list.length) body.append(h('<div class="card empty"><strong>No saved blocks yet</strong>In the editor, select a section and choose More › Save as block.</div>'));
      for (const [cat, items] of groupBy(list, 'category')) {
        body.append(h(`<div class="cat">${esc(cat)}</div>`));
        const grid = h('<div class="thumbs"></div>');
        items.forEach(c => {
          const t = thumb({ name: c.name, description: `Saved by ${c.user} ${ago(c.saved)}`, html: c.html }, head);
          t.onclick = () => blockPreview(c, head, can('blocks.manage') ? async () => {
            if (!await confirmBox('Delete this saved block?', 'Pages that already use it keep their copy.', { ok: 'Delete', danger: true })) return false;
            await api('components/delete', { method: 'POST', json: { name: c.name } }); show('saved');
          } : null);
          grid.append(t);
        });
        body.append(grid);
      }
    } else {
      const parts = await api('parts');
      body.innerHTML = `<p class="hint" style="margin-bottom:16px">A shared part (like the header) is the same on every page that has it. Edit it on any page and every page changes when you save. Mark a section as shared in the editor with More › Share on every page.</p>`;
      const card = h('<section class="card"><table class="table"><thead><tr><th>Part</th><th>Used on</th><th></th></tr></thead><tbody></tbody></table></section>');
      const tbody = card.querySelector('tbody');
      if (!parts.length) tbody.innerHTML = '<tr><td colspan="3" class="empty">No shared parts yet.</td></tr>';
      for (const p of parts) {
        const tr = h(`<tr><td class="title">${esc(p.name)}</td><td>${p.pages.length} page${p.pages.length === 1 ? '' : 's'}<div class="hint">${p.pages.slice(0, 6).map(x => esc(fileLabel(x))).join(', ')}${p.pages.length > 6 ? '…' : ''}</div></td>
          <td class="actions">${p.pages.length ? `<a class="btn btn-sm" href="${editorUrl(p.pages[0])}">Edit</a>` : ''} <button class="btn btn-sm" data-view>Preview</button> ${can('parts.manage') ? '<button class="btn btn-sm btn-danger" data-stop>Stop sharing</button>' : ''}</td></tr>`);
        tr.querySelector('[data-view]').onclick = () => blockPreview({ name: p.name, html: p.html }, head);
        const stop = tr.querySelector('[data-stop]');
        if (stop) stop.onclick = async () => {
          if (!await confirmBox(`Stop sharing ${p.name}?`, 'Every page keeps its own copy, and changing one no longer changes the others.', { ok: 'Stop sharing', danger: true })) return;
          try { await api('parts/delete', { method: 'POST', json: { name: p.name } }); toast('Not shared any more'); show('parts'); } catch (err) { fail(err); }
        };
        tbody.append(tr);
      }
      body.append(card);
    }
  };
  tabs.onclick = e => { const b = e.target.closest('.tab'); if (b) go('/admin/blocks/' + b.dataset.t); };
  const at = where().rest[0];
  show(['library', 'mega-menu', 'hero', 'theme', 'saved', 'parts'].includes(at) ? at : 'library');
}

function blockPreview(b, head, onDelete) {
  const body = h(`<div style="display:flex;flex-direction:column;gap:10px;height:100%">
    <iframe style="flex:1;min-height:420px;border:1px solid var(--border);border-radius:6px" sandbox="allow-same-origin"></iframe>
    <details><summary>HTML</summary><textarea class="code-area" readonly style="min-height:200px;margin-top:8px"></textarea></details></div>`);
  body.querySelector('iframe').srcdoc = frameDoc(b.html, head).replace('overflow:hidden;pointer-events:none', '');
  body.querySelector('textarea').value = b.html;
  const actions = [{ label: 'Copy HTML', onClick: () => { copyText(b.html).then(() => toast('Copied')); return false; } }];
  if (onDelete) actions.unshift({ label: 'Delete', kind: 'danger', onClick: onDelete });
  actions.push({ label: 'Close', kind: 'primary' });
  modal({ title: b.name, body, size: 'full', actions });
}

// ================================================================ themes

async function themesPage(main) {
  header(main, 'Themes', 'A theme is the design of the site: its pages, styles, blocks and layouts. Upload a whole website as a .zip to make it a theme.',
    '<label class="btn btn-primary"><input type="file" accept=".zip" hidden> Upload a theme (.zip)</label>');
  const input = main.querySelector('input[type=file]');
  const drop = h(`<div class="dropzone" style="margin-bottom:16px"><strong>Drop a .zip of your website here</strong><br>
    Any folder structure works: HTML pages, CSS, JavaScript, fonts and pictures, in as many folders as you like.
    The header, footer and other repeated parts become shared parts, every section becomes a block, and every page becomes a layout.</div>`);
  const progress = h('<div class="uploads"></div>');
  const grid = h('<div class="grid"></div>');
  main.append(drop, progress, grid);
  const send = async file => {
    if (!/\.zip$/i.test(file.name)) { toast('Upload a .zip file', 'error'); return; }
    if (!(await import('./media/storage.js').then(m => m.themeStorageCheck(file)))) return;
    const row = h(`<div class="upload-row"><span style="min-width:200px">${esc(file.name)}</span><div class="bar"><span></span></div><span class="hint">Uploading…</span></div>`);
    progress.append(row);
    const bar = row.querySelector('.bar span'), note = row.querySelector('.hint');
    try {
      // in parts of 32 MB: a proxy in front of the CMS (Cloudflare: 100 MB) refuses one big request
      const PART = 32 * 1024 * 1024, parts = Math.max(1, Math.ceil(file.size / PART));
      const shown = p => {
        bar.style.width = p * 50 + '%';            // sending is the first half, importing the second
        note.textContent = p >= 1 ? 'Uploaded. Importing…' : `Uploading ${Math.round(p * 100)}%`;
      };
      let id = '';
      for (let i = 0; i < parts; i++) {
        const blob = file.slice(i * PART, Math.min(file.size, (i + 1) * PART));
        const r = await upload(`themes/upload/part?i=${i}${id ? '&upload=' + id : ''}`, blob, p => shown((i * PART + p * blob.size) / file.size));
        id = r.upload;
      }
      shown(1);
      const res = await api('themes/upload/done', { method: 'POST', json: { upload: id, name: file.name, size: file.size } });
      for (;;) {
        await new Promise(r => setTimeout(r, 400));
        const j = await api('jobs?id=' + encodeURIComponent(res.job));
        if (j.state === 'gone') throw new Error('The import stopped. Try again.');
        if (j.state === 'failed') throw new Error(j.error || 'The import failed');
        bar.style.width = 50 + (j.total ? 50 * j.done / j.total : 0) + '%';
        note.textContent = addressesIn(j.message) + (j.total ? ` (${j.done} of ${j.total})` : '');
        if (j.state === 'done') { row.remove(); reportBox(j.result.report, j.result.id); load(); return; }
      }
    } catch (err) { note.textContent = err.message; note.style.color = 'var(--danger)'; }
  };
  input.onchange = () => { [...input.files].forEach(send); input.value = ''; };
  drop.ondragover = e => { e.preventDefault(); drop.classList.add('over'); };
  drop.ondragleave = () => drop.classList.remove('over');
  drop.ondrop = e => { e.preventDefault(); drop.classList.remove('over'); [...e.dataTransfer.files].forEach(send); };

  async function load() {
    const all = await api('themes').catch(fail) || [];
    const list = all.filter(t => !t.hidden), hiddenOnes = all.filter(t => t.hidden);
    grid.innerHTML = '';
    for (const t of list) {
      const card = h(`<section class="card"><div class="card__head"><h2>${esc(t.name)}</h2>${t.active ? '<span class="badge badge-ok row-end">In use</span>' : `<span class="badge row-end">${esc(t.source === 'uploaded' ? 'Uploaded' : t.source === 'built in' ? 'Built in' : t.source)}</span>`}</div>
        <div class="card__body"><p class="hint">${esc(t.description || '')}</p>
          <p style="margin-top:10px">${t.pages} page${t.pages === 1 ? '' : 's'} · ${t.blocks} blocks · ${t.layouts} layouts</p>
          ${t.report && t.report.parts ? `<p class="hint">Shared parts: ${t.report.parts.map(p => esc(p.name)).join(', ') || 'none found'}</p>` : ''}
          ${t.report && t.report.warnings && t.report.warnings.length ? `<p class="hint" style="color:var(--warn)">${t.report.warnings.length} note${t.report.warnings.length > 1 ? 's' : ''} from the import</p>` : ''}</div>
        <div class="card__foot"><a class="btn btn-sm" href="/admin/theme-preview/${esc(t.id)}/" target="_blank">Preview</a>
          ${t.report ? '<button class="btn btn-sm" data-report>Import report</button>' : ''}
          ${t.active ? '' : '<button class="btn btn-sm btn-primary" data-use>Use this theme</button>'}
          ${t.active ? '' : t.source === 'uploaded' ? '<button class="btn btn-sm btn-danger row-end" data-del>Delete</button>'
            : t.source === 'built in' ? '<button class="btn btn-sm btn-danger row-end" data-hide>Delete</button>' : ''}</div></section>`);
      const rep = card.querySelector('[data-report]');
      if (rep) rep.onclick = () => reportBox(t.report, t.id);
      const use = card.querySelector('[data-use]');
      if (use) use.onclick = async () => {
        if (!await confirmBox(`Use ${t.name}?`, `The draft site starts again from this theme: its pages, styles, blocks and layouts.
          <br><br>Your current drafts are kept in the trash. The live site does not change until you publish.`, { ok: 'Use this theme', danger: true })) return;
        try { await api('themes/use', { method: 'POST', json: { id: t.id } }); toast(`The site now uses ${t.name}. Publish to put it live.`, 'ok'); load(); refreshChangeCount(); }
        catch (err) { fail(err); return; }
        const pics = await api('media/convertible').catch(() => null);      // the theme's JPEG and PNG pictures become WebP
        if (pics && pics.files && pics.files.length) import('./media/optimise.js').then(m => m.optimiseBox({ autoStart: true, onChange: refreshChangeCount }));
        import('./media/storage.js').then(m => m.uploadMediaNow()).catch(() => {});   // and go to the bucket now, when there is one
      };
      const del = card.querySelector('[data-del]');
      if (del) del.onclick = async () => {
        if (!await confirmBox(`Delete ${t.name}?`, `Its ${t.pages} page${t.pages === 1 ? '' : 's'}, styles, pictures and blocks are deleted for good, which frees their space. Your site does not use it, so nothing on the site changes. To have it back, upload its .zip again.`, { ok: 'Delete the theme', danger: true })) return;
        try { await api('themes/delete', { method: 'POST', json: { id: t.id, source: 'uploaded' } }); toast(`Deleted ${t.name}`, 'ok'); load(); } catch (err) { fail(err); }
      };
      const hide = card.querySelector('[data-hide]');
      if (hide) hide.onclick = async () => {
        if (!await confirmBox(`Delete ${t.name}?`, `It goes from your themes. Your site does not use it, so nothing on the site changes. ${t.name} comes with the CMS, so you can bring it back under the list of themes.`, { ok: 'Delete the theme', danger: true })) return;
        try { await api('themes/delete', { method: 'POST', json: { id: t.id } }); toast(`Deleted ${t.name}`, 'ok'); load(); } catch (err) { fail(err); }
      };
      grid.append(card);
    }
    if (hiddenOnes.length) {
      const more = h(`<p class="hint" style="grid-column:1/-1">Deleted built-in theme${hiddenOnes.length === 1 ? '' : 's'}: ${hiddenOnes.map(t => esc(t.name)).join(', ')}. <button class="btn btn-sm" data-show>Bring ${hiddenOnes.length === 1 ? 'it' : 'them'} back</button></p>`);
      more.querySelector('[data-show]').onclick = async () => {
        try { for (const t of hiddenOnes) await api('themes/delete', { method: 'POST', json: { id: t.id, show: true } }); load(); } catch (err) { fail(err); }
      };
      grid.append(more);
    }
  }
  load();
}

// Import notes name pages by address too ("the version from /"), never by file.
const addressesIn = text => String(text || '').replace(/(^|[\s("'])([\w./-]*?[\w-]+)\.html?(?!\w|\.\w)/gi, (m, pre, f) => pre + pageAddress(f + '.html'));

function reportBox(r, id) {
  modal({
    title: 'Theme imported', size: 'wide', body: `
      <p>Found <strong>${r.pages.length}</strong> page${r.pages.length === 1 ? '' : 's'}, <strong>${r.parts.length}</strong> shared part${r.parts.length === 1 ? '' : 's'},
        <strong>${r.blocks}</strong> blocks and <strong>${r.layouts}</strong> layouts.</p>
      ${r.parts.length ? `<h3 style="margin:16px 0 6px;font-size:14px">Shared parts</h3><ul>${r.parts.map(p => `<li><strong>${esc(p.name)}</strong> on ${p.pages} page${p.pages === 1 ? '' : 's'}</li>`).join('')}</ul>` : ''}
      ${r.warnings.length ? `<h3 style="margin:16px 0 6px;font-size:14px">Notes</h3><ul>${r.warnings.map(w => `<li>${esc(addressesIn(w))}</li>`).join('')}</ul>` : ''}
      <h3 style="margin:16px 0 6px;font-size:14px">Pages</h3><div class="pre">${r.pages.map(p => esc(fileLabel(p))).join('\n')}</div>`,
    actions: [{ label: 'Preview', onClick: () => { open(`/admin/theme-preview/${id}/`, '_blank'); return false; } }, { label: 'Done', kind: 'primary' }],
  });
}

// ================================================================ code

async function codePage(main) {
  header(main, 'Code', 'Every HTML, CSS and JavaScript file of the draft site. Changes go live when you publish.');
  const box = h(`<div class="code"><section class="card code__files"><div class="card__head"><input class="input" type="search" placeholder="Find a file"></div><div class="files" style="padding:8px"></div></section>
    <section class="card code__editor" style="padding:14px"><div class="row" style="margin-bottom:10px"><code class="path grow">Choose a file</code>
      <span class="hint state"></span><button class="btn btn-sm" data-history disabled>History</button><button class="btn btn-sm btn-danger" data-delete disabled>Delete</button><button class="btn btn-sm btn-primary" data-save disabled>Save</button></div>
      <textarea class="code__area" disabled></textarea></section></div>`);
  main.append(box);
  const area = box.querySelector('textarea'), files = box.querySelector('.files');
  let list = [], path = null, saved = '';
  const dirty = () => path && area.value !== saved;
  leaveGuard = () => !dirty() || confirm('You have unsaved changes. Leave without saving?');
  addEventListener('beforeunload', e => { if (dirty()) { e.preventDefault(); e.returnValue = ''; } });
  const setState = () => { box.querySelector('.state').textContent = dirty() ? 'Not saved' : ''; box.querySelector('[data-save]').disabled = !dirty(); };
  area.addEventListener('input', setState);
  const save = async () => {
    if (!dirty()) return;
    try {
      const res = await api('file?path=' + encodeURIComponent(path), { method: 'POST', body: area.value });
      saved = area.value; setState();
      toast(res.updatedPages && res.updatedPages.length ? `Saved. Shared parts updated on ${res.updatedPages.length} other pages.` : 'Saved', 'ok');
      refreshChangeCount();
    } catch (err) { fail(err); }
  };
  codeArea(area, save);
  box.querySelector('[data-save]').onclick = save;
  box.querySelector('[data-history]').onclick = () => historyBox(path, text => { area.value = saved = text; setState(); });
  box.querySelector('[data-delete]').onclick = async () => {
    if (!await confirmBox('Delete this file?', `<code>${esc(fileLabel(path))}</code> goes to the trash. Pages that use it may break.`, { ok: 'Delete', danger: true })) return;
    try { await api('files/delete', { method: 'POST', json: { path } }); path = null; area.value = saved = ''; area.disabled = true; load(); } catch (err) { fail(err); }
  };
  const openFile = async p => {
    if (dirty() && !confirm('You have unsaved changes. Open another file anyway?')) return;
    try {
      const text = await api('file?path=' + encodeURIComponent(p));
      path = p; area.value = saved = text; area.disabled = false;
      box.querySelector('.path').textContent = /\.html?$/i.test(p) ? (pageAddress(p) === '/' ? 'Home page' : `Page ${fileLabel(p)}`) : fileLabel(p);
      ['history', 'delete'].forEach(k => { box.querySelector(`[data-${k}]`).disabled = false; });
      files.querySelectorAll('.code__file').forEach(b => b.classList.toggle('on', b.dataset.path === p));
      setState();
    } catch (err) { fail(err); }
  };
  const draw = () => {
    const q = box.querySelector('input').value.toLowerCase();
    files.innerHTML = '';
    for (const f of list.filter(f => !q || (f.path + ' ' + codeLabel(f.path)).toLowerCase().includes(q))) {
      const b = h(`<button class="code__file ${f.path === path ? 'on' : ''}" title="${esc(codeLabel(f.path))} · ${size(f.size)}">${esc(codeLabel(f.path))}</button>`);
      b.dataset.path = f.path;
      b.onclick = () => openFile(f.path);
      files.append(b);
    }
  };
  const load = async () => { list = await api('files').catch(fail) || []; draw(); };
  box.querySelector('input').addEventListener('input', draw);
  await load();
  const want = where().params.get('file');
  if (want) openFile(want);
}

// ================================================================ people

async function usersPage(main) {
  header(main, 'People', 'Who can sign in to the admin, and what their role lets them do.', '<button class="btn btn-primary" data-add>Add a person</button>');
  const data = await api('users').catch(fail);
  if (!data) return;
  main.querySelector('[data-add]').onclick = async () => {
    const v = await formBox('Add a person', [
      { name: 'login', label: 'Email or user name', placeholder: 'name@company.com' },
      { name: 'name', label: 'Name (optional)' },
      { name: 'role', label: 'Role', type: 'select', value: 'editor', options: data.roles.filter(r => r.id !== 'owner' || me.role === 'owner').map(r => [r.id, `${r.name}: ${r.description}`]) },
      { name: 'password', label: 'Password (optional)', type: 'password', hint: data.google ? 'Leave empty for people who sign in with Google.' : 'At least 10 characters.' },
    ], { ok: 'Add', onSave: v => api('users', { method: 'POST', json: v }) });
    if (!v) return;
    toast('Added', 'ok'); route();
  };
  const card = h(`<section class="card"><table class="table"><thead><tr><th>Person</th><th>Role</th><th>Signs in with</th><th>Last sign-in</th><th></th></tr></thead><tbody></tbody></table></section>`);
  for (const u of data.users) {
    const tr = h(`<tr><td><div class="row"><span class="avatar">${esc((u.name || u.login)[0].toUpperCase())}</span><div><div class="title">${esc(u.name || u.login)}${u.you ? ' <span class="badge">You</span>' : ''}</div>${u.name ? `<div class="hint">${esc(u.login)}</div>` : ''}</div></div></td>
      <td><select class="input" style="width:auto" ${u.you ? 'disabled' : ''} title="${esc((data.roles.find(r => r.id === u.role) || {}).description || '')}">${data.roles.map(r => `<option value="${esc(r.id)}">${esc(r.name)}</option>`).join('')}</select></td>
      <td>${[u.login.includes('@') && data.google ? 'Google' : '', u.password ? 'Password' : ''].filter(Boolean).join(', ') || '<span class="hint">Nothing yet</span>'}</td>
      <td class="hint">${u.lastLogin ? ago(u.lastLogin) : 'Never'}</td>
      <td class="actions">${u.you ? '' : '<button class="btn btn-sm" data-pw>Set password</button> <button class="btn btn-sm btn-danger" data-rm>Remove</button>'}</td></tr>`);
    const sel = tr.querySelector('select');
    sel.value = u.role;
    sel.onchange = async () => { try { await api('users', { method: 'POST', json: { login: u.login, role: sel.value } }); toast('Role changed', 'ok'); } catch (err) { fail(err); } };
    const rm = tr.querySelector('[data-rm]');
    if (rm) rm.onclick = async () => {
      if (!await confirmBox('Remove this person?', `${esc(u.login)} is signed out and can no longer sign in${data.google && u.login.includes('@') && data.allowedDomains.some(d => u.login.endsWith('@' + d.replace(/^@/, ''))) ? ', except through the allowed Google domain' : ''}.`, { ok: 'Remove', danger: true })) return;
      try { await api('users/delete', { method: 'POST', json: { login: u.login } }); route(); } catch (err) { fail(err); }
    };
    const pw = tr.querySelector('[data-pw]');
    if (pw) pw.onclick = async () => {
      const v = await formBox(`Set a password for ${u.login}`, [{ name: 'password', label: 'New password', type: 'password', hint: 'At least 10 characters. Tell them in person or in a private message.' }], { ok: 'Set password', onSave: v => api('users', { method: 'POST', json: { login: u.login, role: u.role, password: v.password } }) });
      if (!v) return;
      toast('Password set', 'ok'); route();
    };
    card.querySelector('tbody').append(tr);
  }
  main.append(card);
  main.append(h(`<section class="card"><div class="card__head"><h2>Google sign-in</h2>${data.google ? '<span class="badge badge-ok row-end">On</span>' : '<span class="badge row-end">Not set up</span>'}</div>
    <div class="card__body">${data.google
      ? `<p>Anyone with a Google account at ${data.allowedDomains.length ? data.allowedDomains.map(d => `<strong>@${esc(d.replace(/^@/, ''))}</strong>`).join(', ') : '<em>no domain</em>'}
          ${data.allowedEmails.length ? ` or one of ${data.allowedEmails.map(esc).join(', ')}` : ''} can sign in. They start as <strong>${esc(data.newUserRole)}s</strong>.
          People listed above can sign in with Google too.</p>`
      : '<p>People sign in with a password. To let them use their Google accounts, set up Google in <a href="/admin/settings/sign-in">Settings › Sign-in</a>.</p>'}
      <p class="hint" style="margin-top:8px">Who may sign in with Google (domains and single addresses) is set in <a href="/admin/settings/sign-in">Settings › Sign-in</a>.</p></div></section>`));
}

// ================================================================ settings

// Settings › Branding: the admin's own logo, kept in the database. Shown in the sidebar and on the sign-in page.
// Settings › Site logo: the published site's logo, kept in the database. Publishing puts it where the theme has its own.
function siteLogoCard(s) {
  const card = h(`<section class="card brand-card"><div class="card__head"><div><h2>Site logo</h2><p class="hint">Your logo on the published site. It takes the place of the theme's logo in the header, the menu on phones and the footer, at the size the theme gives its logo.</p></div></div>
    <div class="card__body brand-card__body">
      <div class="brand-card__preview" aria-live="polite">
        <div class="brand-card__site"><span class="brand-card__label">On a light header</span><div class="brand-card__bar"><div class="brand-card__logo" data-logo></div><span class="brand-card__links" aria-hidden="true"><i></i><i></i><i></i></span><span class="brand-card__cta" aria-hidden="true"></span></div></div>
        <div class="brand-card__site"><span class="brand-card__label">On a dark header</span><div class="brand-card__bar brand-card__bar--dark"><div class="brand-card__logo" data-logo></div><span class="brand-card__links" aria-hidden="true"><i></i><i></i><i></i></span><span class="brand-card__cta" aria-hidden="true"></span></div></div>
        <p class="notice notice-warn brand-card__warn" data-warn role="status" hidden></p>
      </div>
      <div class="brand-card__actions">
        <label class="btn btn-primary brand-card__upload"><input type="file" accept="image/png,image/jpeg,image/webp,image/svg+xml" hidden> <span>Upload a logo</span></label>
        <button type="button" class="btn" data-reset hidden>Remove: use the theme's logo</button>
        <p class="hint">PNG, JPG, WebP or SVG, up to 512 KB. A wide logo on a transparent background works best (about 4 : 1, at least 400 pixels wide). Saved in the database, so it moves with the site.</p>
        <p class="hint" data-next hidden>Shown in the preview now. <a href="/admin/publish">Publish</a> to put it on the live site.</p>
      </div></div></section>`);
  const draw = (v, changed) => {
    card.querySelectorAll('[data-logo]').forEach(el => {
      el.innerHTML = v ? `<img src="/admin/brand-logo?v=${encodeURIComponent(v)}" alt="${esc(s.siteName || 'Your logo')}">` : '<span class="brand-card__theme">The theme\'s logo</span>';
    });
    card.querySelector('[data-reset]').hidden = !v;
    card.querySelector('.brand-card__upload span').textContent = v ? 'Upload another' : 'Upload a logo';
    card.querySelector('[data-next]').hidden = !changed;
    s.siteLogo = v;
    logoContrast(card.querySelector('[data-warn]'), v && `/admin/brand-logo?v=${encodeURIComponent(v)}`);
  };
  draw(s.siteLogo || '');
  card.querySelector('input[type=file]').onchange = async e => {
    const f = e.target.files[0]; e.target.value = '';
    if (!f) return;
    if (f.size > 512 * 1024) return toast('That picture is larger than 512 KB. Export a smaller one.', 'error');
    try { const r = await api('branding/logo', { method: 'POST', body: f, headers: { 'Content-Type': f.type } }); draw(r.siteLogo, true); toast('Logo saved', 'ok'); refreshChangeCount(); dispatchEvent(new Event('cms:branding')); }
    catch (err) { fail(err); }
  };
  card.querySelector('[data-reset]').onclick = async () => {
    try { await api('branding/logo/delete', { method: 'POST' }); draw('', true); toast("Removed. The theme's logo shows again once you publish.", 'ok'); refreshChangeCount(); dispatchEvent(new Event('cms:branding')); } catch (err) { fail(err); }
  };
  return card;
}

// A logo with white or very light lettering disappears on a light header, and no setting can fix the picture itself.
// Worked out in the browser: the share of the logo's visible pixels that are light, and the colour behind the site's
// header on the home page's draft (read from a frame that runs no scripts).
const lum = (r, g, b) => (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
async function logoLightShare(url) {
  const img = new Image();
  img.src = url;
  await img.decode();
  const w = 240, ht = Math.max(1, Math.round(w * (img.naturalHeight || 60) / (img.naturalWidth || 240)));
  const c = document.createElement('canvas');
  c.width = w; c.height = Math.min(ht, 480);
  const x = c.getContext('2d', { willReadFrequently: true });
  x.drawImage(img, 0, 0, c.width, c.height);
  const d = x.getImageData(0, 0, c.width, c.height).data;
  let seen = 0, light = 0;
  for (let i = 0; i < d.length; i += 4) {
    if (d[i + 3] < 128) continue;
    seen++;
    if (lum(d[i], d[i + 1], d[i + 2]) > 0.8) light++;
  }
  return seen ? light / seen : 0;
}
let headerBgP = null;
function siteHeaderLuminance() {
  return headerBgP ||= new Promise(done => {
    const f = document.createElement('iframe');
    f.setAttribute('sandbox', 'allow-same-origin');
    f.setAttribute('aria-hidden', 'true');
    f.tabIndex = -1;
    f.style.cssText = 'position:absolute;left:-10000px;top:0;width:1280px;height:600px;border:0;visibility:hidden';
    const finish = v => { f.remove(); done(v); };
    const timer = setTimeout(() => finish(null), 8000);
    f.onload = () => {
      clearTimeout(timer);
      try {
        const doc = f.contentDocument, win = f.contentWindow;
        let el = doc.querySelector('[data-part="header"], header, .site-header, nav');
        for (; el; el = el.parentElement) {
          const m = win.getComputedStyle(el).backgroundColor.match(/[\d.]+/g);
          if (m && (m[3] === undefined || +m[3] > 0.5)) return finish(lum(+m[0], +m[1], +m[2]));
        }
        finish(1);                                // nothing painted behind it: the browser's white
      } catch (e) { finish(null); }
    };
    f.src = '/admin/preview/';
    document.body.append(f);
  });
}
async function logoContrast(box, url) {
  box.hidden = true;
  if (!url) return;
  try {
    const [share, header] = await Promise.all([logoLightShare(url), siteHeaderLuminance()]);
    if (share < 0.6 || header === null || header < 0.6) return;
    box.textContent = `Most of this logo is white or very light, and your site's header is light, so visitors may hardly see it. `
      + 'Upload a version with dark lettering (one made for light backgrounds). The light-on-dark one suits a dark header or footer.';
    box.hidden = false;
  } catch (e) { /* a picture the browser cannot read: no advice */ }
}

async function settingsPage(main) {
  header(main, 'Settings', 'The site, its domain, sign-in and publishing.');
  const s = await api('settings').catch(fail);
  if (!s) return;
  const general = h(`<section class="card"><div class="card__head"><h2>Site</h2></div><form class="card__body">
    <div class="field"><label for="s-name">Site name</label><input id="s-name" type="text" name="siteName"></div>
    <div class="field"><label for="s-url">Site address</label><input id="s-url" type="url" name="siteUrl" placeholder="https://www.example.com">
      <span class="hint">Used for the sitemap and search engines. Leave empty to use the custom domain (Hosting and domain).</span></div>
    <div class="field"><label for="s-lang">Site language</label><select id="s-lang" class="input" name="language">
      ${[['', 'Keep the theme\'s own'], ...LANGUAGES].map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join('')}</select>
      <span class="hint">Written into every page as <code>&lt;html lang&gt;</code>, so browsers, screen readers and search engines read it right.</span></div>
    <p class="hint">Theme: <strong>${esc(s.templateName || 'none')}</strong> · <a href="/admin/themes">Change theme</a></p>
    <button class="btn btn-primary" style="margin-top:12px">Save</button></form></section>`);
  general.querySelector('[name=siteName]').value = s.siteName;
  general.querySelector('[name=siteUrl]').value = s.siteUrl;
  general.querySelector('[name=language]').value = s.language || '';
  general.querySelector('form').onsubmit = async e => {
    e.preventDefault();
    try { await api('settings', { method: 'POST', json: { siteName: e.target.siteName.value, siteUrl: e.target.siteUrl.value, language: e.target.language.value } }); toast('Saved', 'ok'); refreshChangeCount(); }
    catch (err) { fail(err); }
  };

  // ---- the custom domain: features/sitewide.py and sections/sitewide.js (the Domain tab)

  const pub = h(`<section class="card"><div class="card__head"><h2>Publishing</h2></div><div class="card__body">
    <p>Publish builds the finished site on this server, and this server shows it at <a href="/" target="_blank">/</a>. To put it on another host, see <a href="/admin/settings/domain">Hosting and domain</a>.</p>
    <p style="margin-top:10px"><strong>After publishing, run:</strong> ${s.deployCommand ? `<code>${esc(s.deployCommand)}</code>` : '<span class="hint">nothing</span>'}</p>
    ${Object.entries(s.commands || {}).map(([env, cmd]) => `<p style="margin-top:6px"><strong>After publishing to ${esc(env)}, run:</strong> <code>${esc(cmd)}</code></p>`).join('')}
    <p class="hint" style="margin-top:6px">To put the site on Cloudflare, Netlify, Vercel, Firebase, AWS, GitHub Pages or any other host after every publish, connect it in <a href="/admin/settings/domain">Hosting and domain</a>. Whoever runs this server can also set a command to run after each publish (see the README).</p></div></section>`);
  // ---- environments
  const ENV_PRESETS = [
    { id: 'development', name: 'Development', hint: 'Where the team tries things first' },
    { id: 'qa', name: 'QA', hint: 'Checked by whoever tests the site' },
    { id: 'staging', name: 'Staging', hint: 'An exact copy of what goes live next' },
    { id: 'uat', name: 'UAT', hint: 'Signed off by the business before going live' },
    { id: 'beta', name: 'Beta', hint: 'Shown to early users on its own domain' },
  ];
  const envCard = h(`<section class="card"><div class="card__head"><h2>Environments</h2></div><form class="card__body">
    <p class="hint" style="margin-bottom:12px">Drafts are published to the first environment, then moved on one by one. Production, the live site, is always last.
      Test environments are private: signed-in people open them at <code>/admin/env/&lt;name&gt;/</code>, and search engines are always told to stay away.
      With R2 set up, each environment is uploaded to its own folder in the bucket.</p>
    <div class="env-rows"></div>
    <div class="row" style="margin-top:10px;flex-wrap:wrap"><span class="hint">Add:</span>
      ${ENV_PRESETS.map(p => `<button type="button" class="btn btn-sm" data-preset="${p.id}" title="${esc(p.hint)}">+ ${esc(p.name)}</button>`).join('')}
      <button type="button" class="btn btn-sm btn-ghost" data-add-env>+ Other…</button></div>
    <p class="hint" style="margin-top:6px">A usual set: Development → QA → Staging → Production. Beta or UAT sit just before Production.</p>
    <div class="field" style="margin-top:14px"><label class="check" style="font-weight:600"><input type="checkbox" name="r2Upload"> Upload every environment to R2</label>
      <span class="hint">${s.r2.configured ? `Bucket <code>${esc(s.r2.bucket)}</code>, folders <code>${esc(s.r2.prefix)}/&lt;environment&gt;/</code>.` : 'R2 is not set up: add its keys under Keys and connections below.'}</span></div>
    <button class="btn btn-primary" style="margin-top:8px">Save environments</button></form></section>`);
  const rows = envCard.querySelector('.env-rows');
  const envRow = e => {
    const r = h(`<div class="env-row"><span class="drag-dot" aria-hidden="true">⋮⋮</span>
      <input class="input" name="name" placeholder="Name, e.g. QA" aria-label="Name"><input class="input mono" name="id" placeholder="short-name" aria-label="Short name (in addresses and R2 folders)">
      <input class="input mono" name="domain" placeholder="qa.example.com (optional)" aria-label="Domain (optional)">
      <button type="button" class="btn btn-sm btn-ghost" data-up title="Earlier">↑</button><button type="button" class="btn btn-sm btn-ghost" data-down title="Later">↓</button>
      <button type="button" class="btn btn-sm btn-danger" data-del>Remove</button></div>`);
    r.querySelector('[name=name]').value = e.name || ''; r.querySelector('[name=id]').value = e.id || ''; r.querySelector('[name=domain]').value = e.domain || '';
    r.querySelector('[name=name]').oninput = ev => { const id = r.querySelector('[name=id]'); if (!id.dataset.touched) id.value = slugify(ev.target.value); };
    r.querySelector('[name=id]').oninput = ev => { ev.target.dataset.touched = '1'; };
    r.querySelector('[data-up]').onclick = () => r.previousElementSibling && r.parentNode.insertBefore(r, r.previousElementSibling);
    r.querySelector('[data-down]').onclick = () => r.nextElementSibling && r.parentNode.insertBefore(r.nextElementSibling, r);
    r.querySelector('[data-del]').onclick = () => r.remove();
    return r;
  };
  (s.environments || []).forEach(e => rows.append(envRow(e)));
  rows.after(h(`<div class="env-row env-row--fixed"><span class="drag-dot"></span><strong>Production</strong><span class="hint">the live site${s.customDomain ? ': ' + esc(s.customDomain) : ''}. Always last.</span></div>`));
  envCard.querySelector('[data-add-env]').onclick = () => { const r = envRow({}); rows.append(r); r.querySelector('input').focus(); };
  const syncPresets = () => envCard.querySelectorAll('[data-preset]').forEach(b => { b.disabled = [...rows.querySelectorAll('[name=id]')].some(i => i.value === b.dataset.preset); });
  envCard.querySelectorAll('[data-preset]').forEach(b => b.onclick = () => {
    const p = ENV_PRESETS.find(x => x.id === b.dataset.preset);
    const r = envRow(p);
    r.querySelector('[name=id]').dataset.touched = '1';
    // keep the usual order: development, qa, staging, uat, beta
    const after = [...rows.children].filter(x => ENV_PRESETS.findIndex(q => q.id === x.querySelector('[name=id]').value) < ENV_PRESETS.indexOf(p) &&
      ENV_PRESETS.some(q => q.id === x.querySelector('[name=id]').value)).pop();
    after ? after.after(r) : rows.prepend(r);
    syncPresets();
  });
  rows.addEventListener('click', e => { if (e.target.closest('[data-del]')) setTimeout(syncPresets); });
  rows.addEventListener('input', syncPresets);
  syncPresets();
  const envForm = envCard.querySelector('form');
  envForm.r2Upload.checked = s.r2Upload !== false;
  envForm.onsubmit = async e => {
    e.preventDefault();
    const list = [...rows.querySelectorAll('.env-row')].map(r => ({ name: r.querySelector('[name=name]').value.trim(), id: r.querySelector('[name=id]').value.trim(), domain: r.querySelector('[name=domain]').value.trim() }))
      .filter(x => x.name || x.id);
    const gone = (s.environments || []).filter(e => !list.some(x => x.id === e.id));
    if (gone.length && !await confirmBox(gone.length === 1 ? `Remove ${esc(gone[0].name)}?` : `Remove ${gone.length} environments?`,
      `${gone.map(e => `<strong>${esc(e.name)}</strong>`).join(', ')} ${gone.length === 1 ? 'stops' : 'stop'} getting changes. What ${gone.length === 1 ? 'it holds goes' : 'they hold goes'} to the trash, and its address stops working. Production is not touched.`,
      { ok: 'Remove', danger: true })) return;
    try {
      me.settings = await api('settings', { method: 'POST', json: { environments: list, r2Upload: envForm.r2Upload.checked } });
      s.environments = me.settings.environments || list;
      me.environments = (await api('me')).environments;
      toast('Environments saved', 'ok'); refreshChangeCount();
    } catch (err) { fail(err); }
  };

  // ---- search engines and crawlers
  const env = h(`<section class="card"><div class="card__head"><h2>Search engines and crawlers</h2></div><form class="card__body">
    <div class="field"><label class="check" style="font-weight:600"><input type="checkbox" name="liveIndexing"> Let search engines list the live site</label>
      <span class="hint">Off: every live page gets a noindex tag, <code>robots.txt</code> turns crawlers away and no sitemap is written. Use it while the site is not ready.</span></div>
    <div class="field"><label class="check" style="font-weight:600"><input type="checkbox" name="blockAiBots"> Block AI training crawlers</label>
      <span class="hint">Adds them to <code>robots.txt</code>, and this server refuses them: ${s.aiBots.map(esc).join(', ')}. Search engines and answer engines that cite pages (ChatGPT search, Perplexity, Claude search) can still read the site.</span></div>
    <p class="hint">These reach the live site when you next publish to it.</p>
    <button class="btn btn-primary" style="margin-top:12px">Save</button></form></section>`);
  const ef = env.querySelector('form');
  ef.liveIndexing.checked = s.liveIndexing; ef.blockAiBots.checked = s.blockAiBots;
  ef.onsubmit = async e => {
    e.preventDefault();
    try {
      me.settings = await api('settings', { method: 'POST', json: { liveIndexing: ef.liveIndexing.checked, blockAiBots: ef.blockAiBots.checked } });
      toast('Saved. Publish to apply it to the live site.', 'ok'); refreshChangeCount();
    } catch (err) { fail(err); }
  };

  // ---- social media profiles: the theme's icon links point at them, and search engines learn them
  const nets = s.socialNetworks || [], inTheme = new Set(s.socialInTheme || []);
  const socialBox = h(`<section class="card"><div class="card__head"><h2>Social media</h2>${inTheme.size ? `<span class="row-end hint">Your theme has icons for ${inTheme.size} of these</span>` : ''}</div><form class="card__body">
    <p class="hint" style="margin-bottom:14px">Your profiles. The social icons in your theme's header and footer link to them, and search engines learn they belong to your site. Leave a network empty if you are not on it.</p>
    <div class="fields-2">${nets.map(n => `<div class="field"><label for="so-${n.id}">${esc(n.label)}${inTheme.has(n.id) ? ' <span class="badge badge-brand">In your theme</span>' : ''}</label>
      <input id="so-${n.id}" class="input" type="url" name="${n.id}" placeholder="${esc(n.hint)}" spellcheck="false"></div>`).join('')}</div>
    <div class="field"><label class="check" style="font-weight:500"><input type="checkbox" name="socialHideMissing"> Hide the theme's icons for networks left empty</label>
      <span class="hint">Off: those icons keep the theme's own links.</span></div>
    <button class="btn btn-primary" style="margin-top:12px">Save</button></form></section>`);
  const sf = socialBox.querySelector('form');
  nets.forEach(n => { sf.elements[n.id].value = (s.social || {})[n.id] || ''; });
  sf.socialHideMissing.checked = !!s.socialHideMissing;
  sf.onsubmit = async e => {
    e.preventDefault();
    try {
      me.settings = await api('settings', { method: 'POST', json: { social: Object.fromEntries(nets.map(n => [n.id, sf.elements[n.id].value.trim()])), socialHideMissing: sf.socialHideMissing.checked } });
      toast('Saved. Publish to update the live site.', 'ok'); refreshChangeCount();
    } catch (err) { fail(err); }
  };

  // ---- database, keys and sign-in: saved in the database, never shown again
  // ---- tabs, each with its own address: /admin/settings/<tab>. Only the open tab's cards are loaded.
  const TABS = [['general', 'General'], ['branding', 'Branding'], ['domain', 'Hosting and domain'], ['sign-in', 'Sign-in'], ['advanced', 'Advanced']];
  const tab = TABS.some(([id]) => id === where().rest[0]) ? where().rest[0] : 'general';
  main.append(h(`<nav class="tabs sw-tabs" aria-label="Settings">${TABS.map(([id, label]) => `<a class="tab${id === tab ? ' on' : ''}" href="/admin/settings${id === 'general' ? '' : '/' + id}"${id === tab ? ' aria-current="page"' : ''}>${label}</a>`).join('')}</nav>`));
  const sitewide = () => import('./sections/sitewide.js');
  const cards = {
    general: async () => [general, socialBox, ...await import('./design/socialbar.js').then(m => [m.socialFooterCard(socialBox)], () => []), env],
    branding: async () => [siteLogoCard(s), ...await (await sitewide()).brandingCards({ refresh: refreshChangeCount })],
    domain: async () => [await (await sitewide()).domainCard({ refresh: refreshChangeCount })],
    'sign-in': async () => [await signinCard()],
    advanced: async () => {
      const [db, keyCards, purgeBox] = await Promise.all([databaseCard(me), integrationsCards(), purgeCard().catch(() => null)]);
      return [envCard, pub, h('<h2 class="section-head">Keys and connections</h2>'), ...keyCards, db, ...(purgeBox ? [purgeBox] : [])];
    },
  };
  main.append(...await cards[tab]());
}


start();
