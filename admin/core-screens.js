// Settings cards for keys, sign-in and the database; the Activity page; the first-time setup.
import { api, esc, h, toast, fail, confirmBox, copyText, ago, modal, pageAddress } from './common.js';

// Pages are named by their address in the log too: "Edited about.html" reads "Edited /about".
const cleanPages = s => String(s || '').replace(/(^|[\s("'])([\w./-]*?[\w-]+)\.html?(?!\w|\.\w)/gi, (m, pre, f) => pre + pageAddress(f + '.html'));

const GROUPS = {
  email: { title: 'Email', intro: 'Sends invitations and form notifications. ZeptoMail or SendGrid.', test: 'email' },
  r2: { title: 'Cloudflare R2 storage', intro: 'Every environment is uploaded to its own folder in this bucket when you publish.', test: 'r2' },
  ai: { title: 'Claude (AI)', intro: 'Powers the AI actions in the editor, the blog and the Search & AI console.' },
  other: { title: 'Other keys', intro: 'Used by features when set.' },
};

// ---------------------------------------------------------------- keys and connections

export async function integrationsCards() {
  const data = await api('integrations');
  const out = [await import('./media/storage.js').then(m => m.storageCard(), () => h('<div hidden></div>'))];
  for (const [group, info] of Object.entries(GROUPS)) {
    const keys = data.keys.filter(k => k.group === group);
    if (!keys.length) continue;
    out.push(keyCard(group, info, keys, data));
    if (group === 'ai') out.push(await import('./ai-skills.js').then(m => m.skillsCard(), () => h('<div hidden></div>')));
  }
  if (data.featureErrors && data.featureErrors.length) out.push(h(`<div class="notice notice-warn"><strong>Some features did not load</strong><ul>${data.featureErrors.map(e => `<li>${esc(e)}</li>`).join("")}</ul></div>`));
  return out;
}

function status(group, data) {
  if (group === 'email') return data.email.configured ? `<span class="badge badge-ok">Working: ${esc(data.email.provider)}</span>` : '<span class="badge">Not set up</span>';
  if (group === 'r2') return data.r2.configured ? '<span class="badge badge-ok">Set up</span>' : '<span class="badge">Not set up</span>';
  if (group === 'ai') return data.ai.configured ? '<span class="badge badge-ok">Set up</span>' : '<span class="badge">Not set up</span>';
  return '';
}

export function keyField(k) {
  const id = 'k-' + k.name;
  const src = k.unreadable ? '<span class="badge badge-warn" title="It was saved with an encryption key this server no longer has, so it cannot be used. Enter it again.">Enter again</span>'
    : k.source === 'saved' ? `<span class="badge badge-ok" title="Saved ${k.updated ? 'by ' + esc(k.by || '') : ''}">Saved</span>`
    : k.source === 'environment' ? '<span class="badge" title="Set in the server\'s environment. Saving here takes over.">From the environment</span>' : '';
  let control;
  if (k.choices) control = `<select id="${id}" class="input" name="${k.name}"><option value="">${k.name === 'ZEPTO_HOST' ? 'api.zeptomail.in (India, default)' : 'Not set'}</option>${k.choices.map(c => `<option value="${esc(c)}">${esc(c)}</option>`).join('')}</select>`;
  else if (k.secret) control = `<div class="keyfield"><input id="${id}" class="input mono" name="${k.name}" type="password" autocomplete="new-password" spellcheck="false"
      placeholder="${k.unreadable ? 'Saved with an old encryption key: paste it again' : k.source ? `Saved ••••${esc(k.last4 || '')}. Type to replace.` : 'Paste the key'}"><button type="button" class="btn btn-sm btn-ghost" data-reveal aria-label="Show what you typed">Show</button></div>`;
  else control = `<input id="${id}" class="input" name="${k.name}" type="text" spellcheck="false" placeholder="${k.unreadable ? 'Saved with an old encryption key: enter it again' : esc(k.hint && !k.hint.includes('›') ? k.hint : '')}">`;
  const f = h(`<div class="field"><label for="${id}"><span>${esc(k.label)}</span><span class="row" style="gap:6px">${src}${k.source === 'saved' ? `<button type="button" class="btn-link" data-clear="${k.name}">Remove</button>` : ''}</span></label>${control}
    ${k.hint && k.hint.includes('›') ? `<span class="hint">${esc(k.hint)}</span>` : ''}</div>`);
  const input = f.querySelector('[name]');
  if (!k.secret && k.value) input.value = k.value;
  const r = f.querySelector('[data-reveal]');
  if (r) r.onclick = () => { input.type = input.type === 'password' ? 'text' : 'password'; r.textContent = input.type === 'password' ? 'Show' : 'Hide'; };
  return f;
}

function keyCard(group, info, keys, data) {
  const card = h(`<section class="card"><div class="card__head"><h2>${esc(info.title)}</h2><span class="row-end">${status(group, data)}</span></div>
    <form class="card__body" autocomplete="off"><p class="hint" style="margin-bottom:14px">${esc(info.intro)} Keys are encrypted in the database and never shown again; they take effect at once.</p>
      <div class="fields-2"></div>
      <div class="row" style="margin-top:4px"><button class="btn btn-primary">Save</button>
        ${info.test === 'email' ? '<input class="input" style="max-width:240px" type="email" placeholder="Send a test to…" data-mailto><button type="button" class="btn" data-test="email">Send test email</button>' : ''}
        ${info.test === 'r2' ? '<button type="button" class="btn" data-test="r2">Test connection</button>' : ''}
        <span class="test-out grow"></span></div></form></section>`);
  const grid = card.querySelector('.fields-2');
  keys.forEach(k => grid.append(keyField(k)));
  const form = card.querySelector('form');
  form.onsubmit = async e => {
    e.preventDefault();
    const values = Object.fromEntries(keys.map(k => [k.name, form.elements[k.name].value]));
    try {
      const r = await api('integrations/keys', { method: 'POST', json: { values } });
      toast(r.changed.length ? `Saved ${r.changed.length} setting${r.changed.length > 1 ? 's' : ''}` : 'Nothing changed', 'ok');
      if (r.changed.includes('ANTHROPIC_API_KEY')) document.dispatchEvent(new CustomEvent('cms:ai-key-saved'));
      card.replaceWith(keyCard(group, info, r.keys.filter(k => k.group === group), { ...data, email: r.email, r2: r.r2, ai: { configured: r.keys.some(k => k.name === 'ANTHROPIC_API_KEY' && k.source) } }));
    } catch (err) { fail(err); }
  };
  card.querySelectorAll('[data-clear]').forEach(b => b.onclick = async () => {
    const k = keys.find(x => x.name === b.dataset.clear);
    if (!await confirmBox('Remove this saved key?', `The saved ${esc(k.label || 'key')} is removed.${k.source === 'saved' ? ' If the server\'s environment has it, that one is used again.' : ''}`, { ok: 'Remove', danger: true })) return;
    try {
      const r = await api('integrations/keys', { method: 'POST', json: { clear: [b.dataset.clear] } });
      card.replaceWith(keyCard(group, info, r.keys.filter(k => k.group === group), { ...data, email: r.email, r2: r.r2, ai: { configured: r.keys.some(k => k.name === 'ANTHROPIC_API_KEY' && k.source) } }));
      if (b.dataset.clear === 'ANTHROPIC_API_KEY') document.dispatchEvent(new CustomEvent('cms:ai-key-saved'));   // the skills card reloads too
      toast('Removed', 'ok');
    } catch (err) { fail(err); }
  });
  card.querySelectorAll('[data-test]').forEach(b => b.onclick = async () => {
    const out = card.querySelector('.test-out');
    out.innerHTML = '<span class="hint">Testing…</span>';
    try {
      const r = await api('integrations/test', { method: 'POST', json: { what: b.dataset.test, to: (card.querySelector('[data-mailto]') || {}).value } });
      out.innerHTML = `<span class="${r.ok ? 'ok-text' : 'error-text'}">${r.ok ? '✓ ' : ''}${esc(r.message)}</span>`;
    } catch (err) { out.innerHTML = `<span class="error-text">${esc(err.message)}</span>`; }
  });
  return card;
}

// ---------------------------------------------------------------- sign-in

export async function signinCard() {
  const [s, keys] = await Promise.all([api('signin'), api('integrations')]);
  const card = h(`<section class="card"><div class="card__head"><h2>Sign-in</h2><span class="row-end">${s.google ? '<span class="badge badge-ok">Google on</span>' : '<span class="badge">Google not set up</span>'}</span></div>
    <form class="card__body" autocomplete="off">
      <h3 class="subhead">Google</h3>
      <ol class="steps hint"><li>In Google Cloud Console › APIs &amp; Services › Credentials, create an <strong>OAuth client ID</strong> of type <em>Web application</em>.</li>
        <li>Add this <strong>authorised redirect URI</strong>:<div class="row" style="margin:6px 0"><input class="input grow mono" readonly value="${esc(s.redirect)}"><button type="button" class="btn btn-sm" data-copy>Copy</button></div></li>
        <li>Paste the client ID and secret here.</li></ol>
      <div class="fields-2 google-keys"></div>
      <div class="fields-2">
        <div class="field"><label for="si-dom">Allowed Google domains</label><input id="si-dom" class="input" name="allowedDomains" placeholder="shorterloop.com"><span class="hint">Anyone with an address on these domains can sign in. Separate with commas.</span></div>
        <div class="field"><label for="si-em">Allowed addresses</label><input id="si-em" class="input" name="allowedEmails" placeholder="someone@gmail.com"><span class="hint">Single people from other domains.</span></div>
        <div class="field"><label for="si-role">Role for people new to the CMS</label><select id="si-role" class="input" name="newUserRole">${s.roles.filter(r => r !== 'owner').map(r => `<option value="${r}">${r[0].toUpperCase() + r.slice(1)}</option>`).join('')}</select><span class="hint">People already in People keep their role.</span></div>
        <div class="field"><label for="si-url">Address of this CMS</label><input id="si-url" class="input" name="publicUrl" placeholder="https://cms.example.com"><span class="hint">Only when it runs behind a proxy or on more than one address.</span></div>
      </div>
      <h3 class="subhead">Passwords</h3>
      <label class="check"><input type="checkbox" name="passwordLogin"> Allow signing in with an email and password</label>
      <p class="hint" style="margin:4px 0 14px 26px">Turn off once everyone uses Google. You can only turn it off while signed in with Google.</p>
      <button class="btn btn-primary">Save sign-in settings</button></form></section>`);
  const f = card.querySelector('form');
  keys.keys.filter(k => k.group === 'google').forEach(k => card.querySelector('.google-keys').append(keyField(k)));
  f.allowedDomains.value = s.allowedDomains.join(', ');
  f.allowedEmails.value = s.allowedEmails.join(', ');
  f.newUserRole.value = s.newUserRole;
  f.publicUrl.value = s.publicUrl;
  f.passwordLogin.checked = s.passwordLogin;
  card.querySelector('[data-copy]').onclick = () => copyText(s.redirect).then(() => toast('Copied'));
  f.onsubmit = async e => {
    e.preventDefault();
    try {
      await api('integrations/keys', { method: 'POST', json: { values: { GOOGLE_CLIENT_ID: f.GOOGLE_CLIENT_ID.value, GOOGLE_CLIENT_SECRET: f.GOOGLE_CLIENT_SECRET.value } } });
      await api('signin', { method: 'POST', json: { allowedDomains: f.allowedDomains.value, allowedEmails: f.allowedEmails.value, newUserRole: f.newUserRole.value,
        publicUrl: f.publicUrl.value, passwordLogin: f.passwordLogin.checked } });
      toast('Sign-in settings saved', 'ok');
      card.replaceWith(await signinCard());
    } catch (err) { fail(err); }
  };
  return card;
}

// ---------------------------------------------------------------- database

export async function databaseCard(me) {
  // How the site's data is kept, in plain words. Where it is stored (server, names, user) is never shown.
  const d = await api('database');
  if (d.backend !== 'mysql') return h(`<section class="card"><div class="card__head"><h2>Storage</h2><span class="row-end"><span class="badge badge-warn">Test mode</span></span></div>
    <div class="card__body"><p class="hint">This copy runs in test mode for automated tests. A real site keeps everything in its database.</p></div></section>`);
  return h(`<section class="card"><div class="card__head"><h2>Storage</h2><span class="row-end">${d.error ? '<span class="badge badge-danger">Not reachable</span>' : `<span class="badge badge-ok">Working${d.secure ? ' · encrypted' : ''}</span>`}</span></div>
    <div class="card__body">${d.error ? `<div class="notice notice-warn" style="margin-bottom:12px">The CMS can't reach its database right now. Changes can't be saved until it can. Ask whoever runs the server to check it.</div>` : ''}
      ${d.counts ? `<p>Your settings, people, keys, activity and content records are kept in the site's database: ${d.counts.users} ${d.counts.users === 1 ? 'person' : 'people'}, ${d.counts.options} settings, ${d.counts.documents} records, ${d.counts.secrets} keys and ${d.counts.activity} activity entries.</p>` : ''}
      <p class="hint" style="margin-top:12px">Pages, pictures and templates are files on the server. Back them up together with the database.</p></div></section>`);
}

// ---------------------------------------------------------------- activity

const KINDS = [['', 'Everything'], ['file:*', 'Pages and files'], ['doc:settings', 'Settings'], ['doc:users', 'People'], ['env:*', 'Publishing'],
  ['media:*', 'Media'], ['doc:blog/*', 'Blog'], ['secret:*', 'Keys'], ['doc:*', 'All records']];

export async function activityPage(main, ctx) {
  ctx.header(main, 'Activity', 'Who changed what, and when. Undo puts something back as it was before that change.');
  const people = ctx.can && ctx.can('users.manage') ? await api('users').catch(() => null) : null;
  const bar = h(`<div class="row filters" style="margin-bottom:14px">
    <select class="input" data-kind aria-label="What">${KINDS.map(([v, l]) => `<option value="${v}">${l}</option>`).join('')}</select>
    <select class="input" data-user aria-label="Who"><option value="">Everyone</option>${people && people.users ? people.users.map(u => `<option value="${esc(u.login)}">${esc(u.name || u.login)}</option>`).join('') : ''}<option value="system">The system</option></select>
  </div>`);
  const card = h('<section class="card"><div class="list activity"></div><div class="card__foot" hidden><button class="btn btn-sm" data-more>Show older</button></div></section>');
  main.append(bar, card);
  const list = card.querySelector('.activity');
  let last = null;
  const load = async (more = false) => {
    if (!more) { list.innerHTML = ''; last = null; }
    const q = new URLSearchParams({ limit: 50 });
    if (bar.querySelector('[data-kind]').value) q.set('target', bar.querySelector('[data-kind]').value);
    if (bar.querySelector('[data-user]').value) q.set('user', bar.querySelector('[data-user]').value);
    if (last) q.set('before', last);
    const rows = await api('activity?' + q).catch(fail) || [];
    if (!rows.length && !more) list.innerHTML = '<div class="empty"><strong>Nothing yet</strong>Changes show here as people make them.</div>';
    rows.forEach(r => list.append(activityRow(r, () => load())));
    last = rows.length ? rows[rows.length - 1].id : last;
    card.querySelector('.card__foot').hidden = rows.length < 50;
  };
  bar.addEventListener('change', () => load());
  card.querySelector('[data-more]').onclick = () => load(true);
  load();
}

const initials = s => (s || '?').replace(/@.*/, '').split(/[.\s_-]+/).filter(Boolean).slice(0, 2).map(x => x[0].toUpperCase()).join('') || '?';

// A record's key in plain words: "blog/posts/9f2…" is "Blog post", never the key itself.
const ITEMS = { posts: 'Blog post', resources: 'Resource', glossary: 'Glossary term', faqs: 'FAQ', faq: 'FAQ' };
const RECORDS = [[/^users$/, 'People'], [/^settings$/, 'Settings'], [/^config$/, 'Sign-in and publishing'],
  [/^blog\/revisions\/([\w-]+)\//, m => `${ITEMS[m[1]] || 'Item'} history`], [/^(?:blog|collections)\/([\w-]+)\/[\w-]+$/, m => ITEMS[m[1]]],
  [/^blog\/(?:categories|categories-migrated)$/, 'Blog categories'], [/^blog\/resource-categories$/, 'Resource categories'],
  [/^blog\/authors$/, 'Authors'], [/^blog\/home$/, 'Blog home page'], [/^forms\/defs\//, 'Form'], [/^forms\//, 'Form messages'],
  [/^faq\//, 'FAQs'], [/^design\//, 'Colours and fonts'], [/^theme-meta\//, 'Theme'], [/^library\/heroes\//, 'Hero'], [/^library\/menus\//, 'Mega menu'],
  [/^components\//, 'Saved block'], [/^parts\//, 'Shared part'], [/^branding\//, 'Branding'], [/^seo\//, 'Search & AI'], [/^perf\//, 'Speed']];
const idLike = s => /^[0-9a-f]{8,}$/i.test(s) || /^\d{8,}/.test(s);
function recordName(key) {
  for (const [re, name] of RECORDS) { const m = key.match(re); if (m) { const n = typeof name === 'function' ? name(m) : name; if (n) return n; } }
  const words = key.split('/').filter(s => s && !idLike(s)).map(s => s.replace(/[-_]+/g, ' ')).join(' › ');
  return words ? words[0].toUpperCase() + words.slice(1) : 'A record';
}

function describeTarget(t) {
  const [kind, ...rest] = t.split(':'), what = rest.join(':');
  return { file: cleanPages(what), doc: recordName(what), env: `Environment ${what}`, secret: `Key ${what}`, media: what,
    blog: 'Blog', urls: 'Addresses', part: `Shared part ${what}`, github: 'GitHub', webmaster: 'Search engines', seo: 'Search & AI', hosting: 'Hosting', mcp: 'AI apps' }[kind] || t;
}

function activityRow(r, reload) {
  const row = h(`<div class="act">
    <span class="act__who" title="${esc(r.user)}">${esc(initials(r.user))}</span>
    <div class="act__main"><div><strong>${esc(r.user === 'system' ? 'The system' : r.user)}</strong>${r.via ? ` <span class="hint">with ${esc(r.via)}</span>` : ''} <span>${esc(cleanPages(r.summary))}</span></div>
      <div class="hint">${esc(describeTarget(r.target))} · <time title="${esc(new Date(r.time * 1000).toLocaleString())}">${esc(ago(new Date(r.time * 1000).toISOString()))}</time>${r.revertedAt ? ` · <span class="badge">Undone by ${esc(r.revertedBy || '')}</span>` : ''}</div>
      <div class="act__detail" hidden></div></div>
    <div class="act__actions">${r.kind === 'doc' && r.details !== false ? '<button class="btn btn-xs btn-ghost" data-show>Details</button>' : ''}${r.revertible ? '<button class="btn btn-xs" data-undo>Undo</button>' : ''}</div></div>`);
  const show = row.querySelector('[data-show]');
  if (show) show.onclick = async () => {
    const box = row.querySelector('.act__detail');
    if (!box.hidden) { box.hidden = true; show.textContent = 'Details'; return; }
    const e = await api('activity/entry?id=' + r.id).catch(fail);
    if (!e) return;
    box.innerHTML = diffHtml(e.before, e.after);
    box.hidden = false; show.textContent = 'Hide';
  };
  const undo = row.querySelector('[data-undo]');
  if (undo) undo.onclick = async () => {
    if (!await confirmBox('Undo this change?', `${esc(describeTarget(r.target))} goes back to how it was before ${esc(r.user)} changed it ${esc(ago(new Date(r.time * 1000).toISOString()))}. Later changes to it are replaced. This is logged too, so it can be undone.`, { ok: 'Undo' })) return;
    try { await api('activity/revert', { method: 'POST', json: { id: r.id } }); toast('Undone', 'ok'); reload(); } catch (err) { fail(err); }
  };
  return row;
}

const show = v => v === undefined ? '<span class="hint">(none)</span>' : v === '__kept__' ? '<span class="hint">(hidden)</span>' : esc(typeof v === 'string' ? v : JSON.stringify(v, null, 1)).slice(0, 600);

function diffHtml(before, after) {
  if (before && after && typeof before === 'object' && typeof after === 'object' && !Array.isArray(before)) {
    const keys = [...new Set([...Object.keys(before), ...Object.keys(after)])].filter(k => JSON.stringify(before[k]) !== JSON.stringify(after[k]));
    if (!keys.length) return '<p class="hint">No visible difference.</p>';
    return `<table class="diff"><thead><tr><th>Field</th><th>Before</th><th>After</th></tr></thead><tbody>${keys.slice(0, 40).map(k =>
      `<tr><td><code>${esc(k)}</code></td><td class="diff__old">${show(before[k])}</td><td class="diff__new">${show(after[k])}</td></tr>`).join('')}</tbody></table>`;
  }
  return `<table class="diff"><tbody><tr><td class="diff__old">${show(before ?? undefined)}</td><td class="diff__new">${show(after ?? undefined)}</td></tr></tbody></table>`;
}

// ---------------------------------------------------------------- first-time setup

export const LANGUAGES = [['en', 'English'], ['en-US', 'English (United States)'], ['en-GB', 'English (UK)'], ['en-IN', 'English (India)'],
  ['en-AU', 'English (Australia)'], ['en-CA', 'English (Canada)'], ['hi', 'हिन्दी (Hindi)'], ['bn', 'বাংলা (Bengali)'], ['ta', 'தமிழ் (Tamil)'],
  ['te', 'తెలుగు (Telugu)'], ['mr', 'मराठी (Marathi)'], ['gu', 'ગુજરાતી (Gujarati)'], ['kn', 'ಕನ್ನಡ (Kannada)'], ['ml', 'മലയാളം (Malayalam)'],
  ['pa', 'ਪੰਜਾਬੀ (Punjabi)'], ['ur', 'اردو (Urdu)'], ['ar', 'العربية (Arabic)'], ['de', 'Deutsch'], ['es', 'Español'], ['es-MX', 'Español (México)'],
  ['fr', 'Français'], ['fr-CA', 'Français (Canada)'], ['it', 'Italiano'], ['nl', 'Nederlands'], ['pt', 'Português'], ['pt-BR', 'Português (Brasil)'],
  ['pl', 'Polski'], ['sv', 'Svenska'], ['da', 'Dansk'], ['nb', 'Norsk bokmål'], ['fi', 'Suomi'], ['tr', 'Türkçe'], ['ru', 'Русский'], ['uk', 'Українська'],
  ['el', 'Ελληνικά'], ['he', 'עברית (Hebrew)'], ['fa', 'فارسی (Persian)'], ['id', 'Bahasa Indonesia'], ['ms', 'Bahasa Melayu'], ['th', 'ไทย (Thai)'],
  ['vi', 'Tiếng Việt'], ['zh-CN', '简体中文 (Chinese, simplified)'], ['zh-TW', '繁體中文 (Chinese, traditional)'], ['ja', '日本語 (Japanese)'], ['ko', '한국어 (Korean)']];

const SQL = (db = 'shorterloop_cms', user = 'cms') => `CREATE DATABASE ${db} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER '${user}'@'localhost' IDENTIFIED BY 'choose-a-strong-password';
GRANT ALL PRIVILEGES ON ${db}.* TO '${user}'@'localhost';`;

function strongPassword() {
  const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#$%^&*()-_=+';
  const a = crypto.getRandomValues(new Uint32Array(20));
  return [...a].map(x => chars[x % chars.length]).join('');
}

export function passwordStrength(pw, words = []) {
  if (!pw) return { score: 0, label: '' };
  let score = 0;
  if (pw.length >= 10) score++;
  if (pw.length >= 14) score++;
  if (/[a-z]/.test(pw) && /[A-Z]/.test(pw)) score++;
  if (/\d/.test(pw)) score++;
  if (/[^A-Za-z0-9]/.test(pw)) score++;
  const low = pw.toLowerCase();
  if (/^(.)\1+$/.test(pw) || /(password|qwerty|123456|letmein|admin)/.test(low) || words.some(w => w && w.length > 2 && low.includes(w.toLowerCase()))) score = Math.min(score, 1);
  if (pw.length < 10) score = Math.min(score, 1);
  return score >= 5 ? { score: 4, label: 'Strong' } : score >= 4 ? { score: 3, label: 'Medium' } : score >= 2 ? { score: 2, label: 'Weak' } : { score: 1, label: 'Very weak' };
}

// The database form, with port, socket and encryption under "More options".
function dbForm(code = false, values = {}) {
  return `<table class="setup__table"><tbody>
    <tr><th><label for="db-name">Database name</label></th><td><input id="db-name" class="input" name="name" value="${esc(values.name || '')}" placeholder="shorterloop_cms" required spellcheck="false"></td>
      <td class="hint">The name of the database you want to use with this CMS.</td></tr>
    <tr><th><label for="db-user">Username</label></th><td><input id="db-user" class="input" name="user" value="${esc(values.user || '')}" placeholder="cms" required autocomplete="off" spellcheck="false"></td>
      <td class="hint">Your database username.</td></tr>
    <tr><th><label for="db-pass">Password</label></th><td><div class="keyfield"><input id="db-pass" class="input" name="password" type="password" autocomplete="new-password" spellcheck="false"><button type="button" class="btn btn-sm btn-ghost" data-reveal>Show</button></div></td>
      <td class="hint">Your database password.</td></tr>
    <tr><th><label for="db-host">Database host</label></th><td><input id="db-host" class="input" name="host" value="${esc(values.host || 'localhost')}" spellcheck="false"></td>
      <td class="hint">Usually localhost. Add a port or socket if needed: <code>localhost:3307</code> or <code>localhost:/tmp/mysql.sock</code>.</td></tr>
    <tr><th><label for="db-prefix">Table prefix</label></th><td><input id="db-prefix" class="input" name="prefix" value="${esc(values.prefix || 'cms_')}" spellcheck="false"></td>
      <td class="hint">To run more than one site in a single database, change this.</td></tr>
  </tbody></table>
  <details class="setup__more"><summary>More options</summary><div class="fields-2" style="margin-top:12px">
    <div class="field"><label for="db-port">Port</label><input id="db-port" class="input" name="port" value="3306" inputmode="numeric"></div>
    <div class="field"><label for="db-socket">Socket</label><input id="db-socket" class="input" name="socket" placeholder="Not needed with a host" spellcheck="false"></div>
    <div class="field"><label for="db-tls">Encryption</label><select id="db-tls" class="input" name="tls"><option value="preferred" data-hint="Encrypted when the server offers it">When available</option><option value="required" data-hint="Refuse servers without TLS">Always</option><option value="verify" data-hint="Also check the server certificate">Always, and check the certificate</option><option value="off" data-hint="Only on this computer">Off</option></select></div>
  </div></details>
  ${code ? '<div class="field" style="margin-top:14px"><label for="db-code">Setup code</label><input id="db-code" class="input mono" name="code" placeholder="From the terminal" required><span class="hint">Shown in the terminal where the CMS was started. Needed because you are not on the same computer.</span></div>' : ''}`;
}

const dbValues = form => Object.fromEntries(['host', 'port', 'name', 'prefix', 'user', 'password', 'tls', 'socket', 'code']
  .filter(n => form.elements[n]).map(n => [n, form.elements[n].value.trim()]));

function wireReveal(root) {
  root.querySelectorAll('[data-reveal]').forEach(r => {
    const input = r.parentElement.querySelector('input');
    r.onclick = () => { input.type = input.type === 'password' ? 'text' : 'password'; r.textContent = input.type === 'password' ? 'Show' : 'Hide'; };
  });
}

function beforeYouStart(next, { intro }) {
  const el = h(`<div><h1>Before getting started</h1>
    <p>${intro}</p>
    <ul class="setup__needs">
      <li><strong>A MySQL database</strong><span>Its name, for example <code>my_site</code>. It doesn't have to exist yet: the next screen can create it.</span></li>
      <li><strong>A MySQL username and password</strong><span>On your own computer this is often <code>root</code>. Your host gives you one otherwise.</span></li>
      <li><strong>Where MySQL runs</strong><span>Usually <code>localhost</code>. Your host tells you if it's somewhere else.</span></li>
    </ul>
    <p class="hint">No MySQL on this computer yet? Carry on: the next screen shows how to install or start it.</p>
    <p class="hint">The connection is saved in <code>cms-config.py</code> next to the site. Everything else (people, settings, keys, blog, forms, the activity log) goes into the database.</p>
    <div class="row setup__go"><button class="btn btn-primary btn-lg" data-next>Continue</button></div></div>`);
  el.querySelector('[data-next]').onclick = next;
  return el;
}

// The database step. On submit it tests, then connects; errors stay next to the button.
function databaseStep({ code, route, onConnected, title, lead, button, values = {} }) {
  const el = h(`<form autocomplete="off" novalidate><h1>${title}</h1><p>${lead}</p>${dbForm(code, values)}
    <div class="row setup__go"><button class="btn btn-primary btn-lg" data-go>${button}</button><span class="test-out grow" role="status"></span></div>
    <div class="db-help" hidden></div></form>`);
  wireReveal(el);
  const out = el.querySelector('.test-out'), go = el.querySelector('[data-go]'), help = el.querySelector('.db-help');
  const say = (html, kind = 'hint') => { out.innerHTML = `<span class="${kind === 'ok' ? 'ok-text' : kind === 'error' ? 'error-text' : 'hint'}">${html}</span>`; };

  const connected = async (v, r) => {
    help.hidden = true; help.innerHTML = '';
    say(`✓ ${r.created ? `Created the database <strong>${esc(v.name)}</strong> and connected` : 'Connected'} to MySQL ${esc(r.version)}${r.secure ? ', encrypted' : ''}.`, 'ok');
    await onConnected(v, r, out);
  };

  // MySQL is not answering on this computer: how to install or start it, for this system.
  const installHelp = m => {
    help.hidden = false;
    help.innerHTML = `<div class="db-help__card">
      <div class="db-help__head"><span class="db-help__icon" aria-hidden="true"><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><ellipse cx="12" cy="5.5" rx="7.5" ry="2.8"/><path d="M4.5 5.5v13c0 1.5 3.4 2.8 7.5 2.8s7.5-1.3 7.5-2.8v-13M4.5 12c0 1.5 3.4 2.8 7.5 2.8s7.5-1.3 7.5-2.8"/></svg></span><div><h2>${m.installed ? 'Start MySQL' : 'Install MySQL'} on ${esc(m.os)}</h2>
        <p class="hint">${m.installed ? `MySQL is installed here (<code>${esc(m.path)}</code>) but not running.` : 'The CMS keeps everything in MySQL, a free database. It takes a few minutes to install.'} Then press <strong>Check again</strong>.</p></div></div>
      <ol class="db-help__steps">${m.steps.map(s => `<li><span>${esc(s.text)}</span>${s.code ? `<div class="db-help__code"><code>${esc(s.code)}</code><button type="button" class="btn btn-sm" data-copy="${esc(s.code)}">Copy</button></div>` : ''}${s.link ? `<a class="btn btn-sm" href="${esc(s.link)}" target="_blank" rel="noopener">Open the download page ↗</a>` : ''}</li>`).join('')}</ol>
      <details class="db-help__more"><summary>Prefer Docker?</summary><p class="hint">One command runs MySQL in a container:</p>
        <div class="db-help__code"><code>${esc(m.docker)}</code><button type="button" class="btn btn-sm" data-copy="${esc(m.docker)}">Copy</button></div></details>
      <details class="db-help__more"><summary>Using a hosting company?</summary><p class="hint">Create a MySQL database in your host's control panel (it gives you the name, username, password and host) and enter them above. No install needed.</p></details>
      <div class="row"><button type="button" class="btn btn-primary" data-again>Check again</button></div></div>`;
    help.querySelectorAll('[data-copy]').forEach(b => b.onclick = () => copyText(b.dataset.copy).then(() => toast('Copied', 'ok')));
    help.querySelector('[data-again]').onclick = () => el.requestSubmit();
  };

  // The account may not create the database (or does not exist): do it once with an administrator account.
  const adminHelp = (v, r) => {
    help.hidden = false;
    help.innerHTML = `<div class="db-help__card">
      <div class="db-help__head"><span class="db-help__icon" aria-hidden="true"><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><circle cx="8" cy="15" r="4.5"/><path d="M11.2 11.8 20 3M16.5 6.5l2.5 2.5M14 9l2 2"/></svg></span><div><h2>Create it for me</h2>
        <p class="hint">Enter a MySQL administrator account, usually <strong>root</strong> (the password you chose when installing MySQL). The CMS creates the database <strong>${esc(v.name)}</strong>${r.code === 'denied' ? ` and the user <strong>${esc(v.user)}</strong> with the password above` : ''}, gives that user the database, and forgets the administrator password straight away.</p></div></div>
      <div class="fields-2"><div class="field"><label for="db-admin-user">Administrator username</label><input id="db-admin-user" class="input" name="adminUser" value="root" autocomplete="off" spellcheck="false"></div>
        <div class="field"><label for="db-admin-pass">Administrator password</label><div class="keyfield"><input id="db-admin-pass" class="input" name="adminPassword" type="password" autocomplete="off"><button type="button" class="btn btn-sm btn-ghost" data-reveal>Show</button></div>
          <span class="hint">Leave empty if root has no password (common on a fresh Mac install).</span></div></div>
      <div class="row"><button type="button" class="btn btn-primary" data-create>Create the database</button><span class="hint" data-create-out role="status"></span></div>
      <p class="hint db-help__or">Or run these lines yourself in a MySQL window as the administrator, then press ${esc(button)} again:</p>
      <div class="db-help__code db-help__code--block"><code>${esc(SQL(v.name || 'shorterloop_cms', v.user || 'cms').replace('choose-a-strong-password', v.password ? '(the password above)' : 'choose-a-strong-password'))}</code><button type="button" class="btn btn-sm" data-copy-sql2>Copy</button></div></div>`;
    wireReveal(help);
    help.querySelector('[data-copy-sql2]').onclick = () => copyText(SQL(v.name || 'shorterloop_cms', v.user || 'cms').replace('choose-a-strong-password', v.password || 'choose-a-strong-password')).then(() => toast('Copied', 'ok'));
    const btn = help.querySelector('[data-create]'), o = help.querySelector('[data-create-out]');
    btn.onclick = async () => {
      btn.disabled = true; o.textContent = 'Creating…';
      try {
        const res = await api(route.create, { method: 'POST', json: { ...dbValues(el), adminUser: help.querySelector('[name=adminUser]').value.trim(), adminPassword: help.querySelector('[name=adminPassword]').value } });
        help.querySelector('[name=adminPassword]').value = '';
        if (!res.ok) { o.textContent = res.message; return; }
        await connected(dbValues(el), { ...res, created: true });
      } catch (err) { o.textContent = err.message; }
      finally { btn.disabled = false; }
    };
  };

  el.onsubmit = async e => {
    e.preventDefault();
    const v = dbValues(el);
    if (!v.name || !v.user) { say('Enter the database name and username.', 'error'); return; }
    go.disabled = true;
    say('Connecting…');
    try {
      const r = await api(route.test, { method: 'POST', json: v });
      if (r.ok) return await connected(v, r);
      say(esc(r.message), 'error');
      if (r.code === 'unreachable' && r.mysql) installHelp(r.mysql);
      else if (r.needsAdmin && route.create) adminHelp(v, r);
      else { help.hidden = true; help.innerHTML = ''; }
    } catch (err) { say(esc(err.message), 'error'); }
    finally { go.disabled = false; }
  };
  return el;
}

export async function setupWizard(root, status, done) {
  const steps = ['Language', 'Database', 'Your site', 'Done'];
  const shell = h(`<div class="setup"><div class="setup__card">
    <div class="setup__brand"><img src="/admin/brand/logo-color.svg" alt="Covation Labs" width="125" height="40"></div>
    <div class="setup__steps">${steps.map((s, i) => `<span>${i + 1} ${s}</span>`).join('')}</div>
    <div class="setup__body"></div></div></div>`);
  root.innerHTML = '';
  root.append(shell);
  const body = shell.querySelector('.setup__body');
  const at = i => { shell.querySelectorAll('.setup__steps span').forEach((s, j) => { s.classList.toggle('on', j === i); s.classList.toggle('done', j < i); }); body.innerHTML = ''; window.scrollTo(0, 0); };
  let code = '', language = navigator.language && LANGUAGES.some(l => l[0] === navigator.language) ? navigator.language : 'en';

  const chooseLanguage = () => {
    at(0);
    const el = h(`<form><h1>Choose a language</h1><p>The language your site is written in. It tells browsers, screen readers and search engines how to read your pages. The admin stays in English.</p>
      <div class="field"><label for="su-lang">Site language</label><select id="su-lang" class="input" name="language">${LANGUAGES.map(([v, l]) => `<option value="${v}" ${v === language ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select></div>
      <div class="row setup__go"><button class="btn btn-primary btn-lg">Continue</button></div></form>`);
    el.onsubmit = e => { e.preventDefault(); language = el.language.value; status.database === 'mysql' ? siteInfo() : intro(); };
    body.append(el);
  };

  const intro = () => {
    at(1);
    body.append(beforeYouStart(dbStep, { intro: 'Welcome. Setting up takes about two minutes. Your site keeps everything in a MySQL database, so have these ready:' }));
  };

  const dbStep = () => {
    at(1);
    if (status.keepWarning) body.append(h(`<div class="notice notice-warn" style="margin-bottom:16px">${esc(status.keepWarning)}</div>`));
    else if (status.configFile) body.append(h(`<div class="notice" style="margin-bottom:16px">What you enter here is saved in <code>${esc(status.configFile)}</code>${status.keptOn === 'volume' ? ' on this server\'s volume' : ''}, and read back after every restart and redeploy. You enter it once.</div>`));
    body.append(databaseStep({
      code: status.codeNeeded, route: { test: 'setup/test', create: 'setup/create' }, title: 'Connect your database', button: 'Connect', values: status.db || {},
      lead: 'Enter where your database is. If it doesn\'t exist yet, or MySQL isn\'t running, this screen tells you exactly what to do.',
      onConnected: async (values, info, out) => {
        code = values.code || '';
        const r = await api('setup/database', { method: 'POST', json: values });
        if (r.users) { toast('This database already holds a site. Sign in to it.', 'ok'); done(); return; }
        ready();
      },
    }));
  };

  const ready = () => {
    at(1);
    const el = h(`<div><h1>Your database is connected</h1><p>Everything your site keeps will be stored there from now on. One step left: name your site and create your account.</p>
      <div class="row setup__go"><button class="btn btn-primary btn-lg">Continue</button></div></div>`);
    el.querySelector('button').onclick = siteInfo;
    body.append(el);
  };

  const siteInfo = () => {
    at(2);
    const pw = strongPassword();
    const f = h(`<form novalidate><h1>Name your site and create your account</h1><p>You'll be the owner: you can invite the rest of your team once you're in. All of this can be changed later.</p>
      <table class="setup__table"><tbody>${status.codeNeeded && !code ? `
        <tr><th><label for="su-code">Setup code</label></th><td colspan="2"><input id="su-code" class="input mono" name="code" placeholder="From the terminal" autocomplete="off" spellcheck="false" required>
          <span class="hint">Shown in the terminal or log where the CMS runs. It shows that this is your server.</span></td></tr>` : ''}
        <tr><th><label for="su-site">Site title</label></th><td colspan="2"><input id="su-site" class="input" name="siteName" value="${esc(status.siteName === 'My website' ? '' : status.siteName)}" required></td></tr>
        <tr><th><label for="su-user">Username</label></th><td colspan="2"><input id="su-user" class="input" name="username" autocomplete="username" spellcheck="false" required>
          <span class="hint">Letters, numbers, dots, dashes and underscores. You can sign in with it or with your email.</span></td></tr>
        <tr><th><label for="su-pass">Password</label></th><td colspan="2"><div class="keyfield"><input id="su-pass" class="input mono" name="password" type="text" value="${esc(pw)}" autocomplete="new-password" spellcheck="false" required><button type="button" class="btn btn-sm btn-ghost" data-reveal>Hide</button></div>
          <div class="setup__meter" data-meter><span></span></div><span class="hint" data-strength></span>
          <span class="hint">We made a strong one for you. Save it in your password manager before you continue.</span>
          <label class="check setup__weak" hidden><input type="checkbox" name="weak"> Confirm use of weak password</label></td></tr>
        <tr><th><label for="su-name">Your name</label></th><td colspan="2"><input id="su-name" class="input" name="name" autocomplete="name"></td></tr>
        <tr><th><label for="su-email">Your email</label></th><td colspan="2"><input id="su-email" class="input" name="email" type="email" autocomplete="email" required>
          <span class="hint">Used to sign in with Google and to reset your password, so check it's right.</span></td></tr>
        <tr><th>Search engines</th><td colspan="2"><label class="check"><input type="checkbox" name="discourage"> Keep the site out of search results for now</label>
          <span class="hint">Useful while you're still building. Turn it off in Settings when you launch.</span></td></tr>
      </tbody></table>
      <div class="msg"></div><div class="row setup__go"><button class="btn btn-primary btn-lg">Create my site</button></div></form>`);
    body.append(f);
    wireReveal(f);
    const meter = f.querySelector('[data-meter]'), label = f.querySelector('[data-strength]'), weak = f.querySelector('.setup__weak');
    const rate = () => {
      const s = passwordStrength(f.password.value, [f.username.value, f.email.value.split('@')[0], f.siteName.value]);
      meter.dataset.score = s.score; label.textContent = s.label;
      weak.hidden = s.score >= 3 || !f.password.value;
      if (weak.hidden) f.weak.checked = false;
    };
    f.addEventListener('input', rate);
    rate();
    f.onsubmit = async e => {
      e.preventDefault();
      const msg = f.querySelector('.msg');
      const problem = f.code && !f.code.value.trim() ? 'Enter the setup code.' : !f.siteName.value.trim() ? 'Enter the site title.' : !/^[a-z0-9._-]{3,60}$/i.test(f.username.value.trim()) ? 'Choose a username of 3 to 60 letters, numbers, dots, dashes or underscores.'
        : f.password.value.length < 10 ? 'Use a password of at least 10 characters.' : !weak.hidden && !f.weak.checked ? 'Confirm that you want to use a weak password, or choose a stronger one.'
        : !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(f.email.value.trim()) ? 'Enter a valid email address.' : '';
      if (problem) { msg.innerHTML = `<div class="error">${esc(problem)}</div>`; return; }
      try {
        await api('setup/admin', { method: 'POST', json: { siteName: f.siteName.value.trim(), username: f.username.value.trim(), name: f.name.value.trim(), email: f.email.value.trim(),
          password: f.password.value, discourage: f.discourage.checked, language, code: f.code ? f.code.value.trim() : code } });
        success(f.username.value.trim());
      } catch (err) { msg.innerHTML = `<div class="error">${esc(err.message)}</div>`; }
    };
  };

  const success = username => {
    at(3);
    const el = h(`<div><h1>Your site is ready</h1><p>Sign in with the username below and the password you saved. Start with Pages to change your home page, or Settings to add your domain.</p>
      <table class="setup__table"><tbody><tr><th>Username</th><td>${esc(username)}</td></tr><tr><th>Password</th><td class="hint">Your chosen password.</td></tr></tbody></table>
      <div class="row setup__go"><button class="btn btn-primary btn-lg">Sign in</button></div></div>`);
    el.querySelector('button').onclick = done;
    body.append(el);
  };

  chooseLanguage();
}

// An existing site that still keeps its data in files moves it into MySQL once, before anything else.
export function databaseGate(root, me, done) {
  const owner = me.role === 'owner' || me.role === 'admin';
  const shell = h(`<div class="setup"><div class="setup__card"><div class="setup__brand"><img src="/admin/brand/logo-color.svg" alt="Covation Labs" width="125" height="40"></div><div class="setup__body"></div></div></div>`);
  root.innerHTML = '';
  root.append(shell);
  const body = shell.querySelector('.setup__body');
  if (!owner) {
    body.append(h(`<div><h1>The site is being moved to its database</h1><p>An owner or admin needs to connect the MySQL database before the admin can be used. Ask them, then reload this page.</p>
      <div class="row setup__go"><button class="btn" onclick="location.reload()">Reload</button></div></div>`));
    return;
  }
  const form = () => {
    body.innerHTML = '';
    body.append(databaseStep({
      code: false, route: { test: 'database/test', create: 'database/create' }, title: 'Connect your database', button: 'Move the site into this database',
      lead: 'Enter where your database is. People, settings, keys, the blog, forms and the activity log are copied into it and read back to check them; then the old files are deleted.',
      onConnected: async (values, info, out) => {
        const mode = info.users ? 'use' : 'copy';
        if (mode === 'use' && !await confirmBox('Use the site already in this database?', `This database already holds a site with ${info.users} people. The CMS switches to it, and the data kept in files here is deleted.`, { ok: 'Use it' })) return;
        const r = await api('database/connect', { method: 'POST', json: { ...values, mode } });
        toast(r.moved ? `Moved ${r.moved} records into MySQL` : 'Connected to MySQL', 'ok');
        done();
      },
    }));
  };
  body.append(beforeYouStart(form, { intro: 'From now on your site keeps everything in a MySQL database. Have these ready:' }));
}


// ---------------------------------------------------------------- purge

const n = (count, one, many = one + 's') => `${count} ${count === 1 ? one : many}`;

export async function purgeCard() {
  const p = await api('purge');
  const card = h(`<section class="card card--danger"><div class="card__head"><h2>Purge templates</h2></div>
    <div class="card__body">
      <p class="hint" style="margin-bottom:12px">Deletes for good every uploaded template and everything that came with it, so you can start again from a new one. This cannot be undone.</p>
      <div class="purge__cols">
        <div><div class="subhead">Deleted</div><ul class="purge__list">
          <li>${n(p.themes.length, 'uploaded template')}${p.themes.length ? ` <span class="hint">${esc(p.themes.join(', '))}</span>` : ''}</li>
          <li>The template's ${n(p.pages, 'page')}, styles, scripts and pictures (${n(p.files, 'file')})</li>
          <li>${n(p.parts, 'shared part')} taken from the template, page history and trash</li>
          <li>The drafts are left with one empty page</li></ul></div>
        <div><div class="subhead">Kept</div><ul class="purge__list purge__list--kept">
          <li>Blog, resources and glossary</li><li>Forms and their messages, FAQs</li>
          <li>Saved blocks and the section library</li><li>Design settings${p.fonts ? ` and ${n(p.fonts, 'uploaded font file')}` : ''}</li>
          <li>Cookies, analytics and SEO settings</li><li>People, settings, keys and the database</li></ul></div>
      </div>
      <label class="check purge__opt"><input type="checkbox" name="media">
        <span><strong>Also delete the Media library</strong><span class="hint">${n(p.media, 'picture or file', 'pictures and files')} in Media. Blog posts and forms that show them lose their pictures.</span></span></label>
      <label class="check purge__opt"><input type="checkbox" name="live">
        <span><strong>Also take down the published site${p.environments.length ? ' and ' + esc(p.environments.join(', ')) : ''}</strong><span class="hint">${p.published ? `${n(p.published, 'file')} on the live site. Your live site goes blank at once. ` : 'Nothing is published yet. '}Copies already uploaded to Cloudflare R2 or another host are not touched.</span></span></label>
      <div class="row" style="margin-top:14px"><button class="btn btn-danger" data-purge ${p.allowed ? '' : 'disabled'}>Purge…</button>
        ${p.allowed ? '' : '<span class="hint">Only an owner can purge the site.</span>'}</div>
    </div></section>`);
  card.querySelector('[data-purge]').onclick = () => {
    const media = card.querySelector('[name=media]').checked, live = card.querySelector('[name=live]').checked;
    const what = ['every uploaded template and its files', media && 'the Media library', live && 'the published site'].filter(Boolean);
    const body = h(`<div><p>This deletes ${esc(what.join(', ').replace(/, ([^,]*)$/, ' and $1'))} for good. There is no undo.</p>
      <div class="field" style="margin-top:14px"><label for="purge-word"><span>Type <strong>${esc(p.word)}</strong> to confirm</span></label>
        <input id="purge-word" class="input" autocomplete="off" spellcheck="false"></div></div>`);
    const input = body.querySelector('input');
    const m = modal({ title: 'Purge for good?', body, actions: [{ label: 'Cancel' }, { label: 'Purge for good', kind: 'danger', onClick: async () => {
      if (input.value.trim().toLowerCase() !== p.word.toLowerCase()) { input.focus(); toast(`Type ${p.word} to confirm`, 'error'); return false; }
      const r = await api('purge', { method: 'POST', json: { confirm: input.value, media, live } });
      toast(`Purged: ${n(r.themes, 'template')}, ${n(r.files, 'file')}, ${n(r.records, 'record')}`, 'ok');
      setTimeout(() => location.reload(), 900);
    } }] });
    const go = m.el.querySelector('.btn-danger');
    go.disabled = true;
    input.addEventListener('input', () => { go.disabled = input.value.trim().toLowerCase() !== p.word.toLowerCase(); });
  };
  return card;
}
