// Forms, FAQs, cookie consent and analytics: four admin screens.
import { api, esc, h, toast, fail, confirmBox, formBox, popMenu, modal, ago, when, go as goTo } from '../common.js';
import { colourChoice, siteHead } from '../design/themekit.js';

const ICONS = {
  forms: '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/>',
  faqs: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6V14M12 17.5v.01"/>',
  consent: '<path d="M12 3a9 9 0 1 0 9 9 3 3 0 0 1-3-3 3 3 0 0 1-3-3 3 3 0 0 1-3-3Z"/><path d="M8.5 11v.01M14 15v.01M9 16v.01"/>',
  analytics: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
};

// ================================================================ shared bits

const siteStyles = () => siteHead(api);

// A live preview in the site's own look: our CSS (the template bridge first) goes before the site's stylesheets,
// as on the published page, so the template wins. Returns { el, set(html, css, extraHead) }.
export function previewFrame(height = 520) {
  const el = h(`<iframe class="fx-preview" title="Preview" style="height:${height}px"></iframe>`);
  let last = '';
  return {
    el,
    async set(html, css = '', extra = '') {
      const doc = `<!doctype html><html><head><meta charset="utf-8"><base href="/admin/preview/"><style data-cms-preview>${css}</style>
        ${await siteStyles()}<style>html,body{margin:0;min-height:0}body{padding:24px 0}</style>${extra}</head><body>${html}</body></html>`;
      if (doc === last) return;
      last = doc;
      el.srcdoc = doc;
    },
  };
}

export const debounce = (fn, ms = 350) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
const query = () => Object.fromEntries(new URLSearchParams(location.search));
const go = to => goTo('/admin/' + to);

// Design choices drawn in the template's accent colour, so they look like the site.
export function designTiles(designs, current, name, kit) {
  const acc = ((kit && kit.resolved) || {}).accent;
  const art = /^#[0-9a-f]{3,8}$/i.test(acc || '') ? ` style="--brand:${acc}"` : '';
  return `<div class="fx-tiles" role="radiogroup">${designs.map(d => `<label class="fx-tile${d.id === current ? ' on' : ''}">
    <input type="radio" name="${name}" value="${esc(d.id)}"${d.id === current ? ' checked' : ''}>
    <span class="fx-tile__art fx-art--${esc(name)}-${esc(d.id)}" aria-hidden="true"${art}><i></i><i></i><i></i></span>
    <strong>${esc(d.name)}</strong><span class="hint">${esc(d.description)}</span></label>`).join('')}</div>`;
}
export function bindTiles(root, onPick) {
  root.querySelectorAll('.fx-tiles').forEach(g => g.addEventListener('change', e => {
    g.querySelectorAll('.fx-tile').forEach(t => t.classList.toggle('on', t.querySelector('input').checked));
    onPick && onPick(e.target.value);
  }));
}

// ================================================================ FORMS

async function formsView(main, ctx) {
  const q = query();
  if (q.id && q.view === 'subs') return submissionsView(main, ctx, q.id);
  if (q.id) return formEditor(main, ctx, q.id);
  const manage = ctx.can('forms.manage');
  ctx.header(main, 'Forms', 'Contact, newsletter and other forms. Put them on any page from the editor’s Add › Forms.',
    manage ? '<button class="btn btn-primary" data-new>New form</button>' : '');
  const d = await api('forms').catch(fail);
  if (!d) return;
  if (!d.email.configured) main.append(h(`<div class="notice notice-warn fx-gap">Email is not set up, so nobody is emailed about new messages. They are all kept here.
    ${ctx.can('settings.manage') ? 'Add the email keys in <a href="/admin/settings/advanced">Settings › Advanced › Keys and connections</a>.' : 'Ask an admin to set up email.'}</div>`));
  if (manage) main.querySelector('[data-new]').onclick = e => popMenu(e.currentTarget, Object.entries(d.templates).map(([id, name]) => ({
    label: id === 'blank' ? 'Blank form' : `${name} form`,
    onClick: async () => { try { const f = await api('forms/new', { method: 'POST', json: { template: id } }); go('forms?id=' + f.id); } catch (err) { fail(err); } },
  })));
  if (!d.forms.length) {
    main.append(h(`<div class="card"><div class="empty"><strong>No forms yet</strong>Start from a contact, newsletter, demo or feedback form.</div></div>`));
  } else {
    const grid = h('<div class="grid"></div>');
    for (const f of d.forms) {
      const used = d.usedOn[f.id] || [];
      const card = h(`<section class="card"><div class="card__head"><h2>${esc(f.name)}</h2>
          ${f.unread ? `<span class="badge badge-brand">${f.unread} new</span>` : ''}</div>
        <div class="card__body"><p class="hint">${f.fields.length} field${f.fields.length === 1 ? '' : 's'} · ${esc(d.designs.find(x => x.id === f.design)?.name || f.design)}</p>
          <p class="hint">${f.count} message${f.count === 1 ? '' : 's'}${f.last ? `, last ${ago(f.last)}` : ''}${f.spam ? ` · ${f.spam} held as spam` : ''}</p>
          <p class="hint">${used.length ? `On ${used.map(esc).join(', ')}` : 'Not on any page yet'}</p></div>
        <div class="card__foot">${manage ? '<button class="btn btn-sm" data-edit>Edit</button>' : ''}
          ${ctx.can('forms.view') ? '<button class="btn btn-sm" data-subs>Messages</button>' : ''}
          ${manage ? '<button class="btn btn-sm btn-ghost btn-danger row-end" data-del>Delete</button>' : ''}</div></section>`);
      card.querySelector('[data-edit]')?.addEventListener('click', () => go('forms?id=' + f.id));
      card.querySelector('[data-subs]')?.addEventListener('click', () => go(`forms?id=${f.id}&view=subs`));
      card.querySelector('[data-del]')?.addEventListener('click', async () => {
        if (!await confirmBox('Delete this form?', `${esc(f.name)} and its ${f.count + f.spam} messages are deleted.`, { ok: 'Delete', danger: true })) return;
        try { await api('forms/delete', { method: 'POST', json: { id: f.id } }); toast('Deleted', 'ok'); ctx.route(); } catch (err) { fail(err); }
      });
      grid.append(card);
    }
    main.append(grid);
  }
  if (d.siteForms.length) main.append(siteFormsCard(d, ctx, manage));
  if (manage) main.append(formsSettings(d));
}

// The forms the theme brings with it: how each is sent, what kind of lead it makes and who is emailed.
const MODES = { send: ['Leads', 'This site sends the form to Leads and thanks the visitor. The theme’s own sending is not used.'],
  copy: ['Theme and Leads', 'The theme sends the form its own way, as before. Leads gets a copy.'],
  off: ['Theme only', 'Only the theme sends it. Nothing reaches Leads.'] };

function siteFormsCard(d, ctx, manage) {
  const types = Object.fromEntries(d.leadTypes.map(t => [t.id, t.label]));
  const card = h(`<section class="card fx-gap"><div class="card__head"><h2>Forms in your theme</h2></div>
    <div class="card__body"><p class="hint">These forms came with your pages. Each publish connects them to Leads, so a change here goes live at the next publish.</p>
      ${d.noAddress ? `<div class="notice notice-warn fx-gap-s">Your site is hosted somewhere else, and the CMS does not know its own public address yet. Until you fill in “Form server address” under Form settings › Spam check and hosting elsewhere, these forms stay as they are.</div>` : ''}</div>
    <div class="fx-table-wrap"><table class="table"><thead><tr><th>Form</th><th>Type</th><th>How it is sent</th><th>Emailed to</th><th>Messages</th><th></th></tr></thead><tbody></tbody></table></div></section>`);
  const tb = card.querySelector('tbody');
  for (const f of d.siteForms) {
    const on = f.on || [];
    const tr = h(`<table><tbody><tr><td><strong>${esc(f.name)}</strong><div class="hint">${on.length ? `On ${on.slice(0, 3).map(esc).join(', ')}${on.length > 3 ? ` and ${on.length - 3} more` : ''}` : 'Not on any page now'}</div></td>
      <td>${esc(types[f.type] || '')}</td><td>${esc(MODES[f.mode][0])}</td><td>${f.notify.to.length ? esc(f.notify.to.join(', ')) : '<span class="hint">Nobody</span>'}</td>
      <td>${f.count}${f.unread ? ` <span class="badge badge-brand">${f.unread} new</span>` : ''}${f.spam ? `<div class="hint">${f.spam} spam</div>` : ''}</td>
      <td class="fx-nowrap">${manage ? '<button class="btn btn-sm" data-edit>Edit</button> ' : ''}<button class="btn btn-sm" data-subs>Messages</button></td></tr></tbody></table>`).querySelector('tr');
    tr.querySelector('[data-edit]')?.addEventListener('click', () => siteFormBox(f, d, ctx));
    tr.querySelector('[data-subs]').onclick = () => go(`forms?id=${f.id}&view=subs`);
    tb.append(tr);
  }
  return card;
}

function siteFormBox(f, d, ctx) {
  const body = h(`<div>
    <div class="fx-cols"><div class="field"><label for="sf-name">Name</label><input id="sf-name" class="input"></div>
      <div class="field"><label for="sf-type">Type of lead</label><select id="sf-type" class="input">${d.leadTypes.map(t => `<option value="${t.id}">${esc(t.label)}</option>`).join('')}</select></div></div>
    <h3 class="fx-h3">How it is sent</h3>
    ${Object.entries(MODES).map(([k, [l, hint]]) => `<label class="check fx-gap-s"><input type="radio" name="sf-mode" value="${k}"> <span>${l}<span class="hint" style="display:block">${hint}</span></span></label>`).join('')}
    <div data-send><div class="field fx-gap"><label for="sf-msg">Thank-you message</label><textarea id="sf-msg" class="input" rows="2"></textarea></div>
      ${f.mailto ? '<div class="field"><label for="sf-btn">Button text</label><input id="sf-btn" class="input"><span class="hint">It replaces the theme’s text, such as “Write the email”.</span></div>' : ''}</div>
    <div data-told><h3 class="fx-h3">Who is told</h3>
      ${d.email.configured ? '' : '<div class="notice notice-warn">Email is not set up, so nobody is emailed until it is. Leads keeps every message.</div>'}
      <div class="field fx-gap"><label for="sf-to">Email new messages to</label><input id="sf-to" class="input" placeholder="sales@company.com, you@company.com"></div>
      <div class="field"><label for="sf-subj">Subject (optional)</label><input id="sf-subj" class="input" placeholder="${esc(d.leadTypes.find(t => t.id === f.type)?.label || '')} from the person’s name"></div></div></div>`);
  const $ = s => body.querySelector(s);
  $('#sf-name').value = f.name; $('#sf-type').value = f.type; $('#sf-msg').value = f.success.message; $('#sf-to').value = f.notify.to.join(', '); $('#sf-subj').value = f.notify.subject;
  if (f.mailto) $('#sf-btn').value = f.submitLabel;
  const mode = () => body.querySelector('[name=sf-mode]:checked').value;
  const show = () => { $('[data-send]').hidden = mode() !== 'send'; $('[data-told]').hidden = mode() === 'off'; };
  body.querySelectorAll('[name=sf-mode]').forEach(r => { r.checked = r.value === f.mode; r.onchange = show; });
  show();
  modal({ title: 'Form in your theme', body, actions: [{ label: 'Cancel' }, { label: 'Save', kind: 'primary', onClick: async () => {
    try {
      await api('forms/site', { method: 'POST', json: { id: f.id, name: $('#sf-name').value, leadType: $('#sf-type').value, mode: mode(), submitLabel: f.mailto ? $('#sf-btn').value : f.submitLabel,
        success: { ...f.success, message: $('#sf-msg').value }, notify: { to: $('#sf-to').value, subject: $('#sf-subj').value } } });
      toast('Saved. Publish to put it on the site.', 'ok');
      ctx.route();
    } catch (err) { fail(err); return false; }
  } }] });
}

function formsSettings(d) {
  const s = d.settings;
  const card = h(`<section class="card"><div class="card__head"><h2>Form settings</h2></div><form class="card__body">
    <div class="fx-cols">
      <div class="field"><label for="fs-ret">Keep messages for (days)</label><input id="fs-ret" class="input" type="number" min="0" name="retentionDays">
        <span class="hint">Older ones are deleted. 0 keeps them for ever. Keep only as long as you need them (privacy law).</span></div>
      <div class="field"><label for="fs-rate">Messages from one address per 10 minutes</label><input id="fs-rate" class="input" type="number" min="1" max="100" name="rateLimit"></div>
      <div class="field"><label for="fs-min">Fastest a person fills a form (seconds)</label><input id="fs-min" class="input" type="number" min="0" max="60" name="minSeconds">
        <span class="hint">Faster than this is a robot, kept as spam.</span></div>
    </div>
    <div class="field"><label>Default button colour</label><div data-acc></div>
      <span class="hint">Forms use the template’s own buttons. Pick a colour only to paint them differently.</span></div>
    <label class="check fx-gap"><input type="checkbox" name="storeSpam"> Keep spam in a Spam folder (to rescue real messages caught by mistake)</label>
    <details class="fx-more"><summary>Spam check and hosting elsewhere</summary>
      <div class="field"><label for="fs-ts">Cloudflare Turnstile site key (optional)</label><input id="fs-ts" class="input mono" name="turnstileSiteKey" placeholder="0x4AAAAAAA…">
        <span class="hint">Adds Cloudflare’s invisible check to every form. The secret goes in Settings › Advanced › Keys and connections (Cloudflare Turnstile secret)${d.turnstileSecret ? ' (saved)' : ' (not saved yet: without it the check is not enforced)'}.</span></div>
      <div class="field"><label for="fs-ep">Form server address</label><input id="fs-ep" class="input mono" name="endpoint" placeholder="https://cms.example.com">
        <span class="hint">Only when the published site is hosted somewhere else (R2, Netlify…): the address of this CMS, where forms send to. Now: <code>${esc(d.endpoint)}</code></span></div>
      <div class="field"><label for="fs-or">Other sites allowed to send forms here</label><input id="fs-or" class="input mono" name="allowedOrigins" placeholder="https://www.example.com">
        <span class="hint">The live domain and environment domains are allowed already.</span></div>
    </details>
    <button class="btn btn-primary fx-gap">Save</button></form></section>`);
  const f = card.querySelector('form');
  for (const k of ['retentionDays', 'rateLimit', 'minSeconds', 'turnstileSiteKey', 'endpoint']) f[k].value = s[k] ?? '';
  let accent = s.accent || '';
  card.querySelector('[data-acc]').append(colourChoice({ h, label: 'Buttons', value: accent, kit: d.theme, role: 'accent', fallback: '#1f2937', onChange: v => { accent = v; } }));
  f.allowedOrigins.value = (s.allowedOrigins || []).join(', ');
  f.storeSpam.checked = !!s.storeSpam;
  f.onsubmit = async e => {
    e.preventDefault();
    try {
      await api('forms/settings', { method: 'POST', json: { retentionDays: +f.retentionDays.value, rateLimit: +f.rateLimit.value, minSeconds: +f.minSeconds.value,
        turnstileSiteKey: f.turnstileSiteKey.value, endpoint: f.endpoint.value, allowedOrigins: f.allowedOrigins.value, accent, storeSpam: f.storeSpam.checked } });
      toast('Saved. Publish to apply it to the live forms.', 'ok');
    } catch (err) { fail(err); }
  };
  return card;
}

const TYPE_NAMES = { text: 'Short text', email: 'Email', tel: 'Phone', url: 'Web address', number: 'Number', date: 'Date', textarea: 'Long text',
  select: 'Drop-down', radio: 'One choice', checkbox: 'Tick boxes', consent: 'Consent box', hidden: 'Hidden value' };

async function formEditor(main, ctx, id) {
  const d = await api('forms').catch(fail);
  if (!d) return;
  const saved = d.forms.find(f => f.id === id);
  if (!saved && d.siteForms.some(f => f.id === id)) { go('forms'); return; }       // a theme's form is changed from the list
  if (!saved) { main.append(h('<div class="empty"><strong>This form does not exist</strong><a href="/admin/forms">All forms</a></div>')); return; }
  const form = JSON.parse(JSON.stringify(saved));
  let dirty = false;
  ctx.header(main, esc(form.name), `<a href="/admin/forms">Forms</a> › Edit. ${(d.usedOn[id] || []).length ? 'Saving changes it on every page at the next publish.' : 'Add it to a page from the editor: Add › Forms.'}`,
    `<button class="btn" data-subs>Messages</button> <button class="btn btn-primary" data-save>Save</button>`);
  const saveBtn = main.querySelector('[data-save]');
  main.querySelector('[data-subs]').onclick = () => go(`forms?id=${id}&view=subs`);
  const tabs = h('<div class="tabs"><button class="tab on" data-t="fields">Fields</button><button class="tab" data-t="look">Look</button><button class="tab" data-t="after">After sending</button></div>');
  const left = h('<div class="fx-editor"></div>');
  const pv = previewFrame(640);
  const layout = h('<div class="fx-split"><div class="fx-split__main"></div><div class="fx-split__aside"><div class="fx-sticky"><p class="hint fx-gap-s">Preview in your site’s style</p></div></div></div>');
  layout.firstElementChild.append(tabs, left);
  layout.querySelector('.fx-sticky').append(pv.el);
  main.append(layout);
  const refresh = debounce(async () => {
    try { const r = await api('forms/preview', { method: 'POST', json: form }); pv.set(r.html, r.css); }
    catch (err) { pv.set(`<p style="padding:20px;font:14px system-ui;color:#b91c1c">${esc(err.message)}</p>`); }
  });
  const changed = () => { dirty = true; saveBtn.textContent = 'Save changes'; refresh(); };
  addEventListener('beforeunload', e => { if (dirty && (location.pathname === '/admin/forms' && location.search.startsWith('?id='))) { e.preventDefault(); e.returnValue = ''; } });

  saveBtn.onclick = async () => {
    try {
      const f = await api('forms/save', { method: 'POST', json: form });
      Object.assign(form, f); dirty = false; saveBtn.textContent = 'Save'; toast('Form saved', 'ok');
      if (tab === 'fields') drawFields();
    } catch (err) { fail(err); }
  };

  let tab = 'fields';
  tabs.onclick = e => {
    const b = e.target.closest('[data-t]');
    if (!b) return;
    tab = b.dataset.t;
    tabs.querySelectorAll('.tab').forEach(t => t.classList.toggle('on', t === b));
    ({ fields: drawFields, look: drawLook, after: drawAfter })[tab]();
  };

  function drawFields() {
    left.innerHTML = '';
    const list = h('<div class="fx-fields"></div>');
    form.fields.forEach((f, i) => list.append(fieldRow(f, i)));
    const add = h(`<div class="row fx-gap"><select class="input fx-w-auto" aria-label="Kind of field">${Object.entries(TYPE_NAMES).map(([k, v]) => `<option value="${k}">${v}</option>`).join('')}</select>
      <button class="btn" type="button">+ Add field</button></div>`);
    add.querySelector('button').onclick = () => {
      const t = add.querySelector('select').value;
      const f = { id: '', type: t, label: TYPE_NAMES[t], required: false, width: 'full' };
      if (['select', 'radio', 'checkbox'].includes(t)) f.options = ['First choice', 'Second choice'];
      if (t === 'consent') { f.label = 'I agree that you store my details to answer me.'; f.required = true; }
      f._open = true;   // the new field opens, ready to name
      form.fields.push(f); changed(); drawFields();
    };
    left.append(list, add);
  }

  function fieldRow(f, i) {
    const row = h(`<div class="fx-field"><details${f._open ? ' open' : ''}><summary><span class="fx-field__name">${esc(f.label.replace(/<[^>]+>/g, ''))}</span>
        <span class="badge">${esc(TYPE_NAMES[f.type] || f.type)}</span>${f.required ? '<span class="badge badge-warn">Required</span>' : ''}
        <span class="row-end fx-field__btns"><button type="button" class="btn btn-xs btn-ghost" data-up title="Move up" aria-label="Move up">↑</button>
        <button type="button" class="btn btn-xs btn-ghost" data-down title="Move down" aria-label="Move down">↓</button>
        <button type="button" class="btn btn-xs btn-ghost btn-danger" data-del>Remove</button></span></summary>
      <div class="fx-field__body fx-cols"></div></details></div>`);
    const body = row.querySelector('.fx-field__body');
    const input = (key, label, opts = {}) => {
      const wrap = h(`<div class="field${opts.wide ? ' fx-wide' : ''}"><label>${label}</label></div>`);
      let el;
      if (opts.type === 'select') { el = h(`<select class="input">${opts.options.map(([v, l]) => `<option value="${v}">${l}</option>`).join('')}</select>`); el.value = f[key] ?? opts.options[0][0]; }
      else if (opts.type === 'textarea') { el = h('<textarea class="input" rows="4"></textarea>'); el.value = key === 'options' ? (f.options || []).join('\n') : (f[key] ?? ''); }
      else if (opts.type === 'checkbox') { const c = h(`<label class="check"><input type="checkbox"> ${label}</label>`); el = c.querySelector('input'); el.checked = !!f[key]; wrap.innerHTML = ''; wrap.append(c); }
      else { el = h(`<input class="input" type="${opts.type || 'text'}">`); el.value = f[key] ?? ''; if (opts.placeholder) el.placeholder = opts.placeholder; }
      if (opts.type !== 'checkbox') wrap.append(el);
      if (opts.hint) wrap.append(h(`<span class="hint">${opts.hint}</span>`));
      el.addEventListener(opts.type === 'checkbox' || opts.type === 'select' ? 'change' : 'input', () => {
        f[key] = opts.type === 'checkbox' ? el.checked : key === 'options' ? el.value.split('\n').map(s => s.trim()).filter(Boolean)
          : ['maxlength', 'min', 'max'].includes(key) ? (el.value === '' ? undefined : +el.value) : el.value;
        if (key === 'label') row.querySelector('.fx-field__name').textContent = el.value.replace(/<[^>]+>/g, '');
        if (key === 'required') {
          const badge = row.querySelector('.badge-warn');
          if (el.checked && !badge) row.querySelector('summary .badge').after(h('<span class="badge badge-warn">Required</span>'));
          if (!el.checked && badge) badge.remove();
        }
        changed();
      });
      body.append(wrap);
    };
    input('label', f.type === 'consent' ? 'Text next to the box (links allowed: &lt;a href="/privacy"&gt;privacy policy&lt;/a&gt;)' : 'Label', { wide: true, type: f.type === 'consent' ? 'textarea' : 'text' });
    if (f.type !== 'hidden') input('required', 'Must be filled in', { type: 'checkbox' });
    if (!['hidden', 'consent', 'radio', 'checkbox'].includes(f.type)) input('width', 'Width', { type: 'select', options: [['full', 'Full width'], ['half', 'Half (side by side)']] });
    if (['text', 'email', 'tel', 'url', 'number', 'textarea'].includes(f.type)) input('placeholder', 'Example text inside the field');
    if (f.type !== 'hidden') input('help', 'Help under the field', { wide: true });
    if (['select', 'radio', 'checkbox'].includes(f.type)) input('options', 'Choices, one per line', { type: 'textarea', wide: true, hint: f.type === 'checkbox' ? 'With no choices it is one tick box.' : '' });
    if (['text', 'textarea', 'email', 'tel', 'url'].includes(f.type)) input('maxlength', 'Most characters', { type: 'number' });
    if (f.type === 'number') { input('min', 'Lowest', { type: 'number' }); input('max', 'Highest', { type: 'number' }); }
    if (f.type === 'hidden') input('value', 'Value sent with every message', { hint: 'For example the campaign or the page it is on.' });
    input('id', 'Field name in exports', { placeholder: 'made from the label', hint: 'Letters, digits and dashes.' });
    row.querySelector('details').addEventListener('toggle', e => { f._open = e.target.open; });
    const move = dir => { const j = i + dir; if (j < 0 || j >= form.fields.length) return; [form.fields[i], form.fields[j]] = [form.fields[j], form.fields[i]]; changed(); drawFields(); };
    row.querySelector('[data-up]').onclick = e => { e.preventDefault(); move(-1); };
    row.querySelector('[data-down]').onclick = e => { e.preventDefault(); move(1); };
    row.querySelector('[data-del]').onclick = e => { e.preventDefault(); form.fields.splice(i, 1); changed(); drawFields(); };
    return row;
  }

  function drawLook() {
    left.innerHTML = '';
    const box = h(`<div><div class="field"><label>Design</label>${designTiles(d.designs, form.design, 'fdesign', d.theme)}</div>
      <div class="fx-cols"><div class="field"><label for="fl-name">Name in the admin</label><input id="fl-name" class="input" data-k="name"></div>
      <div class="field"><label for="fl-btn">Button text</label><input id="fl-btn" class="input" data-k="submitLabel"></div>
      <div class="field"><label for="fl-type">Type of lead</label><select id="fl-type" class="input" data-k="leadType"><option value="">From its name (${esc(d.leadTypes.find(t => t.id === saved.type)?.label || '')})</option>${d.leadTypes.map(t => `<option value="${t.id}">${esc(t.label)}</option>`).join('')}</select>
        <span class="hint">Messages from this form get this type in Leads.</span></div></div>
      <div class="field"><label for="fl-title">Heading above the form (optional)</label><input id="fl-title" class="input" data-k="title"></div>
      <div class="field"><label for="fl-intro">Line under the heading (optional)</label><textarea id="fl-intro" class="input" rows="2" data-k="intro"></textarea></div>
      <div class="field"><label for="fl-note">Small print under the fields (optional)</label><textarea id="fl-note" class="input" rows="2" data-k="note" placeholder="We never share your details. See our &lt;a href=&quot;/privacy/&quot;&gt;privacy policy&lt;/a&gt;."></textarea>
        <span class="hint">Links allowed.</span></div>
      <div class="fx-cols"><div class="field"><label>Button colour</label><div data-acc></div></div>
      <div class="field"><label for="fl-img">Picture (card design)</label><div class="row"><input id="fl-img" class="input grow" data-k="image" placeholder="/media/team.webp"><button type="button" class="btn btn-sm" data-pick>Choose…</button></div></div></div>
      <div class="field"><label for="fl-alt">What the picture shows</label><input id="fl-alt" class="input" data-k="imageAlt"></div></div>`);
    box.querySelectorAll('[data-k]').forEach(el => {
      el.value = form[el.dataset.k] || '';
      el.addEventListener('input', () => { form[el.dataset.k] = el.value; changed(); });
    });
    box.querySelector('[data-acc]').append(colourChoice({ h, label: 'Submit button', value: form.accent || '', kit: d.theme, role: 'accent', fallback: '#1f2937',
      inherited: d.settings.accent ? { value: d.settings.accent, label: 'Default for forms' } : null, onChange: v => { form.accent = v; changed(); } }));
    box.querySelector('[data-pick]').onclick = async () => {
      try {
        const { pickMedia } = await import('../media.js');
        const item = await pickMedia({ kind: 'image', title: 'Choose a picture' });
        if (item) { form.image = item.url; box.querySelector('#fl-img').value = item.url; changed(); }
      } catch (err) { fail(err); }
    };
    bindTiles(box, v => { form.design = v; changed(); });
    left.append(box);
  }

  function drawAfter() {
    left.innerHTML = '';
    const s = form.success, n = form.notify, a = form.autoresponder;
    const box = h(`<div>
      <h3 class="fx-h3">What people see</h3>
      <label class="check"><input type="radio" name="smode" value="message"> Show a thank-you message</label>
      <label class="check fx-gap-s"><input type="radio" name="smode" value="redirect"> Go to another page</label>
      <div class="field fx-gap" data-msg><label for="fa-msg">Thank-you message</label><textarea id="fa-msg" class="input" rows="2"></textarea></div>
      <div class="field fx-gap" data-url><label for="fa-url">Page to go to</label><input id="fa-url" class="input" placeholder="/thank-you/" list="fx-pages">
        <span class="hint">A page of this site (/thank-you/) or a full address.</span></div>
      <h3 class="fx-h3">Who is told</h3>
      ${d.email.configured ? '' : '<div class="notice notice-warn">Email is not set up, so these emails are not sent until it is. Messages are always kept in Forms.</div>'}
      <div class="field"><label for="fa-to">Email new messages to</label><input id="fa-to" class="input" placeholder="sales@company.com, you@company.com">
        <span class="hint">Replying to the email answers the person who wrote.</span></div>
      <div class="field"><label for="fa-subj">Subject</label><input id="fa-subj" class="input" placeholder="New message from the ${esc(form.name)} form"></div>
      <h3 class="fx-h3">Automatic reply</h3>
      <label class="check"><input type="checkbox" id="fa-ar"> Send the person a confirmation email</label>
      <div data-ar><div class="field fx-gap"><label for="fa-ars">Subject</label><input id="fa-ars" class="input" placeholder="Thank you for contacting {site}"></div>
      <div class="field"><label for="fa-arb">Message</label><textarea id="fa-arb" class="input" rows="5" placeholder="Thank you for your message. We will get back to you within one working day."></textarea>
        <span class="hint">{site} and {form} are filled in. What the person wrote is never repeated in it, so the form cannot be used to send spam to others.</span></div></div></div>`);
    const $ = s_ => box.querySelector(s_);
    box.querySelectorAll('[name=smode]').forEach(r => { r.checked = r.value === s.mode; r.onchange = () => { s.mode = r.value; show(); changed(); }; });
    const show = () => { $('[data-msg]').hidden = s.mode !== 'message'; $('[data-url]').hidden = s.mode !== 'redirect'; $('[data-ar]').hidden = !a.enabled; };
    const bind = (sel, obj, key, fn = v => v) => { const el = $(sel); el.value = Array.isArray(obj[key]) ? obj[key].join(', ') : (obj[key] || ''); el.oninput = () => { obj[key] = fn(el.value); changed(); }; };
    bind('#fa-msg', s, 'message'); bind('#fa-url', s, 'url'); bind('#fa-to', n, 'to', v => v.split(/[\s,;]+/).filter(Boolean)); bind('#fa-subj', n, 'subject');
    bind('#fa-ars', a, 'subject'); bind('#fa-arb', a, 'body');
    $('#fa-ar').checked = !!a.enabled; $('#fa-ar').onchange = () => { a.enabled = $('#fa-ar').checked; show(); changed(); };
    if (!form.fields.some(f => f.type === 'email')) $('#fa-ar').parentElement.after(h('<p class="hint">Needs an Email field in the form.</p>'));
    show();
    left.append(box);
    api('pages').then(pages => { if (!document.getElementById('fx-pages')) document.body.append(h(`<datalist id="fx-pages">${pages.map(p => `<option value="${esc(p.url)}">${esc(p.title)}</option>`).join('')}</datalist>`)); }).catch(() => {});
  }

  drawFields();
  refresh();
}

async function submissionsView(main, ctx, id) {
  const d = await api('forms').catch(fail);
  if (!d) return;
  const form = [...d.forms, ...d.siteForms].find(f => f.id === id);
  if (!form) { main.append(h('<div class="empty"><strong>This form does not exist</strong><a href="/admin/forms">All forms</a></div>')); return; }
  ctx.header(main, `Messages: ${esc(form.name)}`, '<a href="/admin/forms">Forms</a> › Messages',
    `<a class="btn" href="/admin/api/forms/export?id=${encodeURIComponent(id)}" download>Download CSV</a>${ctx.can('forms.manage') && !form.site ? ' <button class="btn" data-edit>Edit form</button>' : ''}`);
  main.querySelector('[data-edit]')?.addEventListener('click', () => go('forms?id=' + id));
  const bar = h(`<div class="row fx-gap"><div class="tabs fx-tabs-inline"><button class="tab on" data-spam="0">Inbox <span class="badge">${form.count}</span></button>
    <button class="tab" data-spam="1">Spam <span class="badge">${form.spam}</span></button></div>
    <input class="input grow fx-search" type="search" placeholder="Search messages" aria-label="Search messages"></div>`);
  const card = h('<div class="card"></div>');
  main.append(bar, card);
  let spam = '0';
  const cols = form.fields.filter(f => !['hidden', 'consent'].includes(f.type)).slice(0, 3);
  const load = async () => {
    const r = await api(`forms/submissions?id=${encodeURIComponent(id)}&spam=${spam}&q=${encodeURIComponent(bar.querySelector('input').value)}`).catch(fail);
    if (!r) return;
    if (!r.submissions.length) { card.innerHTML = `<div class="empty"><strong>${spam === '1' ? 'No spam' : 'No messages yet'}</strong>${spam === '1' ? 'Messages robots sent end up here.' : 'When someone sends the form, it shows here.'}</div>`; return; }
    card.innerHTML = '';
    const table = h(`<table class="table"><thead><tr><th class="fx-check-col"><input type="checkbox" aria-label="Select all"></th><th>Received</th>
      ${cols.map(c => `<th>${esc(c.label.replace(/<[^>]+>/g, ''))}</th>`).join('')}${spam === '1' ? '<th>Why</th>' : ''}</tr></thead><tbody></tbody></table>`);
    const tb = table.querySelector('tbody');
    for (const s of r.submissions) {
      const tr = h(`<tr class="fx-row${s.read ? '' : ' fx-unread'}"><td><input type="checkbox" data-id="${esc(s.id)}" aria-label="Select"></td>
        <td title="${esc(when(s.time))}">${esc(ago(s.time))}</td>${cols.map(c => `<td class="fx-cell">${esc(s.data[c.id] || '')}</td>`).join('')}
        ${spam === '1' ? `<td class="hint">${esc(s.reason || 'marked by hand')}</td>` : ''}</tr>`);
      tr.onclick = e => { if (!e.target.matches('input')) openSub(s); };
      tb.append(tr);
    }
    const actions = h(`<div class="card__foot"><span class="hint" data-n>Select messages to act on them</span>
      <button class="btn btn-sm" data-act="${spam === '1' ? 'notspam' : 'spam'}" disabled>${spam === '1' ? 'Not spam' : 'Mark as spam'}</button>
      ${ctx.can('forms.manage') ? '<button class="btn btn-sm btn-danger" data-act="delete" disabled>Delete</button>' : ''}
      <span class="hint row-end">${r.total} in all</span></div>`);
    const picked = () => [...tb.querySelectorAll('input:checked')].map(i => i.dataset.id);
    const sync = () => { const n = picked().length; actions.querySelectorAll('[data-act]').forEach(b => b.disabled = !n); actions.querySelector('[data-n]').textContent = n ? `${n} selected` : 'Select messages to act on them'; };
    table.querySelector('thead input').onchange = e => { tb.querySelectorAll('input').forEach(i => { i.checked = e.target.checked; }); sync(); };
    tb.addEventListener('change', sync);
    actions.onclick = async e => {
      const b = e.target.closest('[data-act]');
      if (!b) return;
      const ids = picked();
      if (b.dataset.act === 'delete' && !await confirmBox('Delete these messages?', `${ids.length} message${ids.length > 1 ? 's are' : ' is'} deleted for good.`, { ok: 'Delete', danger: true })) return;
      try { await api('forms/submissions', { method: 'POST', json: { id, ids, action: b.dataset.act } }); toast('Done', 'ok'); ctx.route(); } catch (err) { fail(err); }
    };
    card.append(h('<div class="fx-table-wrap"></div>'));
    card.firstElementChild.append(table);
    card.append(actions);
  };
  const openSub = s => {
    const rows = form.fields.map(f => [f.label.replace(/<[^>]+>/g, ''), s.data[f.id]]).concat(Object.keys(s.data).filter(k => !form.fields.some(f => f.id === k)).map(k => [k, s.data[k]]));
    const body = h(`<div><dl class="fx-dl">${rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${v ? esc(v) : '<span class="hint">empty</span>'}</dd>`).join('')}</dl>
      <p class="hint fx-gap">Received ${esc(when(s.time))} from ${s.page ? `<a href="${esc(s.page)}" target="_blank" rel="noopener">${esc(s.page)}</a>` : 'a page'}.
      ${s.notified ? esc(s.notified) + '.' : ''}${s.autoresponder ? ` Confirmation email ${esc(s.autoresponder)}.` : ''}${s.spam ? ` Held as spam: ${esc(s.reason || 'marked by hand')}.` : ''}</p></div>`);
    const email = form.fields.find(f => f.type === 'email' && s.data[f.id]);
    modal({ title: 'Message', body, actions: [
      ...(email ? [{ label: 'Reply by email', onClick: () => { location.href = `mailto:${s.data[email.id]}`; } }] : []),
      { label: s.spam ? 'Not spam' : 'Mark as spam', onClick: async () => { await api('forms/submissions', { method: 'POST', json: { id, ids: [s.id], action: s.spam ? 'notspam' : 'spam' } }); ctx.route(); } },
      { label: 'Close', kind: 'primary' },
    ] });
    if (!s.read) api('forms/submissions', { method: 'POST', json: { id, ids: [s.id], action: 'read' } }).then(() => { s.read = true; }).catch(() => {});
  };
  bar.querySelector('.tabs').onclick = e => {
    const b = e.target.closest('[data-spam]');
    if (!b) return;
    spam = b.dataset.spam;
    bar.querySelectorAll('.tab').forEach(t => t.classList.toggle('on', t === b));
    load();
  };
  bar.querySelector('input').addEventListener('input', debounce(load, 300));
  load();
}

// ================================================================ FAQS

async function faqView(main, ctx) {
  const q = query();
  if (q.id) return faqEditor(main, ctx, q.id);
  ctx.header(main, 'FAQs', 'Questions and answers to put on pages from the editor’s Add › FAQ. Pages with an FAQ tell search engines about it (FAQ structured data).',
    '<button class="btn btn-primary" data-new>New FAQ</button>');
  const d = await api('faq').catch(fail);
  if (!d) return;
  main.querySelector('[data-new]').onclick = async () => {
    const v = await formBox('New FAQ', [{ name: 'name', label: 'Name', placeholder: 'Pricing questions' },
      { name: 'sample', label: 'Start with sample questions', type: 'checkbox', value: true }], { ok: 'Create', onSave: v => api('faq/new', { method: 'POST', json: v }) });
    if (v) go('faqs?id=' + v.id);
  };
  if (!d.sets.length) { main.append(h('<div class="card"><div class="empty"><strong>No FAQs yet</strong>Make one, then add it to a page in the editor.</div></div>')); return; }
  const grid = h('<div class="grid"></div>');
  for (const fs of d.sets) {
    const used = d.usedOn[fs.id] || [];
    const card = h(`<section class="card"><div class="card__head"><h2>${esc(fs.name)}</h2></div><div class="card__body">
      <p class="hint">${fs.items.length} question${fs.items.length === 1 ? '' : 's'} · ${esc(d.designs.find(x => x.id === fs.design)?.name || '')}</p>
      <p class="hint">${used.length ? `On ${used.map(esc).join(', ')}` : 'Not on any page yet'}</p></div>
      <div class="card__foot"><button class="btn btn-sm" data-edit>Edit</button><button class="btn btn-sm btn-ghost btn-danger row-end" data-del>Delete</button></div></section>`);
    card.querySelector('[data-edit]').onclick = () => go('faqs?id=' + fs.id);
    card.querySelector('[data-del]').onclick = async () => {
      if (!await confirmBox('Delete this FAQ?', `${esc(fs.name)} and its ${fs.items.length} questions are deleted.`, { ok: 'Delete', danger: true })) return;
      try { await api('faq/delete', { method: 'POST', json: { id: fs.id } }); toast('Deleted', 'ok'); ctx.route(); } catch (err) { fail(err); }
    };
    grid.append(card);
  }
  main.append(grid);
}

async function faqEditor(main, ctx, id) {
  const d = await api('faq').catch(fail);
  if (!d) return;
  const saved = d.sets.find(s => s.id === id);
  if (!saved) { main.append(h('<div class="empty"><strong>This FAQ does not exist</strong><a href="/admin/faqs">All FAQs</a></div>')); return; }
  const fs = JSON.parse(JSON.stringify(saved));
  let dirty = false;
  ctx.header(main, esc(fs.name), '<a href="/admin/faqs">FAQs</a> › Edit', '<button class="btn btn-primary" data-save>Save</button>');
  const saveBtn = main.querySelector('[data-save]');
  const layout = h('<div class="fx-split"><div class="fx-split__main"></div><div class="fx-split__aside"><div class="fx-sticky"><p class="hint fx-gap-s">Preview in your site’s style</p></div></div></div>');
  const pv = previewFrame(620);
  const ld = h('<details class="fx-more fx-gap"><summary>What search engines get (FAQPage structured data)</summary><pre class="fx-code"></pre></details>');
  layout.querySelector('.fx-sticky').append(pv.el, ld);
  main.append(layout);
  const left = layout.firstElementChild;
  const refresh = debounce(async () => {
    try {
      const r = await api('faq/preview', { method: 'POST', json: fs });
      pv.set(r.html, r.css, '<script src="/admin/preview/_cms/faq.js" defer></script>');
      ld.querySelector('pre').textContent = r.schema ? JSON.stringify(r.schema, null, 2) : 'No questions yet.';
    } catch (err) { pv.set(`<p style="padding:20px;font:14px system-ui;color:#b91c1c">${esc(err.message)}</p>`); }
  });
  const changed = () => { dirty = true; saveBtn.textContent = 'Save changes'; refresh(); };
  saveBtn.onclick = async () => {
    try { Object.assign(fs, await api('faq/save', { method: 'POST', json: fs })); dirty = false; saveBtn.textContent = 'Save'; toast('FAQ saved', 'ok'); }
    catch (err) { fail(err); }
  };
  addEventListener('beforeunload', e => { if (dirty && (location.pathname === '/admin/faqs' && location.search.startsWith('?id='))) { e.preventDefault(); e.returnValue = ''; } });

  const top = h(`<div><div class="fx-cols"><div class="field"><label for="fq-name">Name in the admin</label><input id="fq-name" class="input" data-k="name"></div>
    <div class="field"><label for="fq-title">Heading on the page</label><input id="fq-title" class="input" data-k="title" placeholder="Frequently asked questions"></div></div>
    <div class="field"><label for="fq-intro">Line under the heading (optional)</label><input id="fq-intro" class="input" data-k="intro"></div>
    <div class="field"><label>Design</label>${designTiles(d.designs, fs.design, 'qdesign', d.theme)}</div>
    <label class="check"><input type="checkbox" data-k="openFirst"> Open the first question</label>
    <h3 class="fx-h3">Questions</h3><div class="fx-items"></div>
    <button class="btn fx-gap" type="button" data-add>+ Add a question</button>
    <datalist id="fx-groups"></datalist></div>`);
  top.querySelectorAll('[data-k]').forEach(el => {
    if (el.type === 'checkbox') el.checked = !!fs[el.dataset.k]; else el.value = fs[el.dataset.k] || '';
    el.addEventListener(el.type === 'checkbox' ? 'change' : 'input', () => { fs[el.dataset.k] = el.type === 'checkbox' ? el.checked : el.value; changed(); });
  });
  bindTiles(top, v => { fs.design = v; changed(); drawItems(); });
  const items = top.querySelector('.fx-items');
  const drawItems = () => {
    items.innerHTML = '';
    top.querySelector('#fx-groups').innerHTML = [...new Set(fs.items.map(i => i.group).filter(Boolean))].map(g => `<option value="${esc(g)}">`).join('');
    fs.items.forEach((it, i) => items.append(itemRow(it, i)));
    if (!fs.items.length) items.append(h('<p class="hint">No questions yet.</p>'));
  };
  const itemRow = (it, i) => {
    const row = h(`<div class="fx-item"><div class="row"><span class="fx-num">${i + 1}</span><input class="input grow" aria-label="Question" placeholder="The question, as people ask it">
      <button type="button" class="btn btn-xs btn-ghost" data-up aria-label="Move up">↑</button><button type="button" class="btn btn-xs btn-ghost" data-down aria-label="Move down">↓</button>
      <button type="button" class="btn btn-xs btn-ghost btn-danger" data-del>Remove</button></div>
      <div class="fx-rte"><div class="fx-rte__bar" role="toolbar" aria-label="Answer formatting">
        <button type="button" data-cmd="bold" title="Bold"><b>B</b></button><button type="button" data-cmd="italic" title="Italic"><i>I</i></button>
        <button type="button" data-cmd="insertUnorderedList" title="List">• List</button><button type="button" data-cmd="link" title="Link">Link</button>
        <button type="button" data-cmd="unlink" title="Remove link">Unlink</button></div>
        <div class="fx-rte__area" contenteditable="true" role="textbox" aria-multiline="true" aria-label="Answer"></div></div>
      ${fs.design === 'tabs' ? '<div class="row fx-gap-s"><label class="hint" for="g-' + i + '">Group (tab)</label><input id="g-' + i + '" class="input fx-w-auto" list="fx-groups" placeholder="General"></div>' : ''}</div>`);
    const qi = row.querySelector('input'), area = row.querySelector('.fx-rte__area'), gi = row.querySelector('[list]');
    qi.value = it.q; area.innerHTML = it.a || '';
    if (gi) { gi.value = it.group || ''; gi.oninput = () => { it.group = gi.value; changed(); }; }
    qi.oninput = () => { it.q = qi.value; changed(); };
    area.oninput = () => { it.a = area.innerHTML; changed(); };
    area.addEventListener('paste', e => { e.preventDefault(); document.execCommand('insertText', false, e.clipboardData.getData('text/plain')); });
    row.querySelector('.fx-rte__bar').addEventListener('mousedown', e => e.preventDefault());
    row.querySelector('.fx-rte__bar').onclick = async e => {
      const b = e.target.closest('[data-cmd]');
      if (!b) return;
      area.focus();
      if (b.dataset.cmd === 'link') {
        const sel = document.getSelection(), range = sel.rangeCount ? sel.getRangeAt(0).cloneRange() : null;
        const v = await formBox('Link', [{ name: 'url', label: 'Link goes to', placeholder: '/pricing/ or https://…' }], { ok: 'Add link' });
        if (!v || !v.url || !range) return;
        area.focus(); sel.removeAllRanges(); sel.addRange(range);
        document.execCommand('createLink', false, v.url);
      } else document.execCommand(b.dataset.cmd);
      it.a = area.innerHTML; changed();
    };
    const move = dir => { const j = i + dir; if (j < 0 || j >= fs.items.length) return; [fs.items[i], fs.items[j]] = [fs.items[j], fs.items[i]]; changed(); drawItems(); };
    row.querySelector('[data-up]').onclick = () => move(-1);
    row.querySelector('[data-down]').onclick = () => move(1);
    row.querySelector('[data-del]').onclick = () => { fs.items.splice(i, 1); changed(); drawItems(); };
    return row;
  };
  top.querySelector('[data-add]').onclick = () => {
    fs.items.push({ q: '', a: '', group: fs.items.at(-1)?.group || '' }); drawItems();
    items.lastElementChild.querySelector('input').focus();
  };
  left.append(top);
  drawItems();
  refresh();
}

// ================================================================ COOKIES AND CONSENT

// Only the colours someone picked (as features/consent.py colors_css): the rest stay the template's.
function coloursCss(col) {
  const names = { bg: '--cmsc-bg', text: '--cmsc-text', accent: '--cmsc-accent', accentText: '--cmsc-accent-text' };
  const own = Object.entries(col).filter(([k, v]) => v && names[k]).map(([k, v]) => `${names[k]}:${v}`).join(';');
  let css = own ? `.cmsc,.cmsc-reopen{${own}}` : '';
  if (col.accent) css += '.cmsc .cmsc__btn--main{background:var(--cmsc-accent);border-color:var(--cmsc-accent);color:var(--cmsc-accent-text)}.cmsc .cmsc__btn--choose{border-color:var(--cmsc-accent)}';
  else if (col.accentText) css += '.cmsc .cmsc__btn--main{color:var(--cmsc-accent-text)}';
  if (col.text) css += '.cmsc .cmsc__btn--choose{color:var(--cmsc-text)}';
  return css;
}

async function consentView(main, ctx) {
  ctx.header(main, 'Cookies and consent', 'The cookie banner visitors see, and the cookie policy. Tools that need consent stay off until people agree.',
    '<a class="btn" href="/admin/preview/cookie-policy/" target="_blank" data-policy>Open the cookie policy</a> <button class="btn btn-primary" data-save>Save</button>');
  const d = await api('consent').catch(fail);
  if (!d) return;
  const s = JSON.parse(JSON.stringify(d.settings));
  if (d.ownPolicy) main.querySelector('[data-policy]').href = '/admin/preview' + d.policyUrl;
  const status = d.active
    ? `<div class="notice fx-gap">${d.inUse.length ? `The banner is on: it asks about ${d.inUse.map(c => `<strong>${esc(s.categories[c].label.toLowerCase().replace(/\s*cookies$/, ''))}</strong>`).join(' and ')} cookies, for ${d.tools.map(esc).join(', ') || 'your tools'}.` : 'The banner is on. No tool that needs consent is set up yet, so it only shows the choice.'}</div>`
    : `<div class="notice fx-gap">${s.enabled ? 'The banner is not shown: no tool that needs consent is set up in Analytics. Turn on “Always show” if the site sets other cookies (embedded videos, chat).' : 'The banner is switched off.'}</div>`;
  main.append(h(status));
  const layout = h('<div class="fx-split"><div class="fx-split__main"></div><div class="fx-split__aside"><div class="fx-sticky"><div class="row fx-gap-s"><span class="hint">Preview</span><span class="row-end"><button class="btn btn-xs" data-w="1200">Desktop</button> <button class="btn btn-xs" data-w="390">Phone</button> <button class="btn btn-xs" data-replay>Show again</button></span></div></div></div></div>');
  const pv = previewFrame(560);
  layout.querySelector('.fx-sticky').append(pv.el);
  main.append(layout);
  let width = '100%';
  layout.querySelectorAll('[data-w]').forEach(b => b.onclick = () => { width = b.dataset.w === '390' ? '390px' : '100%'; pv.el.style.width = width; });
  const kit = d.theme || {};
  const h1 = (kit.heading || {}).h1 || '';
  const sample = `<main style="max-width:720px;margin:0 auto;padding:40px 20px"><h1${h1 ? ` class="${esc(h1)}"` : ''}>Your page</h1><p>This is how the banner sits on the site. Choices made here are not saved.</p><p style="height:600px"></p></main>`;
  const refresh = debounce(async () => {
    const cfg = { ...d.config, v: 'preview-' + Date.now(), design: s.design, corner: s.corner, reopen: s.reopenButton, text: s.text, days: 1,
      cats: d.config.cats.map(c => ({ ...c, label: s.categories[c.id].label, description: s.categories[c.id].description })) };
    if (cfg.cats.length < 2) cfg.cats.push({ id: 'analytics', label: s.categories.analytics.label, description: s.categories.analytics.description });
    const css = (kit.bridge || '') + d.ownCss + coloursCss(s.colors);
    pv.set(sample, css, `<script type="application/json" id="cms-consent-config">${JSON.stringify(cfg).replace(/</g, '\\u003c')}</script><script src="/admin/preview/_cms/consent.js" defer></script>`);
  }, 250);
  layout.querySelector('[data-replay]').onclick = () => { pv.el.srcdoc = pv.el.srcdoc + ' '; };
  const changed = () => refresh();
  const T = s.text, C = s.categories, P = s.policy;
  const form = h(`<form>
    <label class="check"><input type="checkbox" data-b="enabled"> Ask visitors before using cookies that need consent</label>
    <label class="check fx-gap-s"><input type="checkbox" data-b="alwaysShow"> Always show the banner, even with no analytics tool</label>
    <div class="field fx-gap"><label>Design</label>${designTiles(d.designs, s.design, 'cdesign', kit)}</div>
    <div class="fx-cols">
      <div class="field"><label for="c-corner">Corner (card and button)</label><select id="c-corner" class="input" data-v="corner"><option value="left">Bottom left</option><option value="right">Bottom right</option></select></div>
      <div class="field"><label for="c-days">Ask again after (days)</label><input id="c-days" class="input" type="number" min="1" max="395" data-v="expiryDays"><span class="hint">At most 13 months under EU guidance. Changing the tools asks again.</span></div>
    </div>
    <h3 class="fx-h3">Colours</h3>
    <div class="fx-tcs" data-colours></div>
    <p class="hint">The banner uses your template’s colours and its own buttons. Pick a colour only to change it. Accept and Reject share one style on purpose: regulators ask for both to be equally easy.</p>
    <h3 class="fx-h3">Words</h3>
    <div class="fx-cols">${[['title', 'Heading'], ['accept', 'Accept button'], ['reject', 'Reject button'], ['customise', 'Choose button'], ['save', 'Save button'], ['policy', 'Policy link'], ['reopen', 'Settings button label']]
      .map(([k, l]) => `<div class="field"><label>${l}</label><input class="input" data-t="${k}"></div>`).join('')}</div>
    <div class="field"><label>Message</label><textarea class="input" rows="3" data-t="body"></textarea></div>
    <h3 class="fx-h3">Kinds of cookies</h3>
    ${Object.keys(C).map(k => `<div class="fx-cat"><input class="input" data-cl="${k}" aria-label="Name"><input class="input" data-cd="${k}" aria-label="What it covers">${d.inUse.includes(k) || k === 'necessary' ? '' : '<span class="badge">not in use</span>'}</div>`).join('')}
    <h3 class="fx-h3">Other</h3>
    <label class="check"><input type="checkbox" data-b="reopenButton"> Show a small cookie button so people can change their mind</label>
    <p class="hint">Any link to <code>#cookie-settings</code> (for example in your footer) opens the settings too.</p>
    ${d.themeNotice ? '<label class="check fx-gap-s"><input type="checkbox" data-b="hideThemeNotice"> Hide the theme’s own cookie notice while this banner is on</label>' : ''}
    <h3 class="fx-h3">Cookie policy</h3>
    ${d.ownPolicy ? `<p class="hint">Your site has its own policy page at <code>${esc(d.policyUrl)}</code>; the banner links to it.</p>` : `
    <label class="check"><input type="checkbox" data-p="auto"> Write the cookie policy page for me at <code>/cookie-policy/</code></label>
    <p class="hint">It lists every tool set up in Analytics with its cookies, and updates itself when tools change.</p>`}
    <label class="check fx-gap-s"><input type="checkbox" data-p="footerLink"> Link to the cookie policy in the footer of every page</label>
    <p class="hint">It goes next to your privacy link and looks like it. A footer that already links to the policy stays as it is.</p>
    <div class="fx-cols"><div class="field"><label>Company name</label><input class="input" data-p="company"></div>
      <div class="field"><label>Email for questions</label><input class="input" type="email" data-p="email"></div>
      <div class="field"><label>Last updated</label><input class="input" type="date" data-p="updated"><span class="hint">Changing it asks everyone again.</span></div></div>
    <div class="field"><label>More text for the policy (optional)</label><textarea class="input" rows="4" data-p="extra" placeholder="&lt;p&gt;…&lt;/p&gt;"></textarea></div>
  </form>`);
  const bindAll = (sel, get, set) => form.querySelectorAll(sel).forEach(el => {
    const v = get(el);
    if (el.type === 'checkbox') el.checked = !!v; else el.value = v ?? '';
    el.addEventListener(el.type === 'checkbox' || el.tagName === 'SELECT' ? 'change' : 'input', () => { set(el, el.type === 'checkbox' ? el.checked : el.value); changed(); });
  });
  bindAll('[data-b]', el => s[el.dataset.b], (el, v) => { s[el.dataset.b] = v; });
  bindAll('[data-v]', el => s[el.dataset.v], (el, v) => { s[el.dataset.v] = el.type === 'number' ? +v : v; });
  for (const [k, l, role, fb] of [['bg', 'Background', 'bg', '#ffffff'], ['text', 'Text', 'text', '#111827'], ['accent', 'Buttons', 'accent', '#111827'], ['accentText', 'Button text', 'onAccent', '#ffffff']])
    form.querySelector('[data-colours]').append(colourChoice({ h, label: l, value: s.colors[k] || '', kit, role, fallback: fb, onChange: v => { s.colors[k] = v; changed(); } }));
  bindAll('[data-t]', el => T[el.dataset.t], (el, v) => { T[el.dataset.t] = v; });
  bindAll('[data-cl]', el => C[el.dataset.cl].label, (el, v) => { C[el.dataset.cl].label = v; });
  bindAll('[data-cd]', el => C[el.dataset.cd].description, (el, v) => { C[el.dataset.cd].description = v; });
  bindAll('[data-p]', el => P[el.dataset.p], (el, v) => { P[el.dataset.p] = v; });
  bindTiles(form, v => { s.design = v; changed(); });
  form.onsubmit = e => e.preventDefault();
  layout.firstElementChild.append(form);
  main.querySelector('[data-save]').onclick = async () => {
    try { await api('consent', { method: 'POST', json: s }); toast('Saved. Publish to put the new banner on the site.', 'ok'); ctx.route(); } catch (err) { fail(err); }
  };
  refresh();
}

// ================================================================ ANALYTICS

async function analyticsView(main, ctx) {
  ctx.header(main, 'Analytics', 'Google Analytics, Clarity and other tools, added to every page of the environments you choose.',
    '<button class="btn btn-primary" data-save>Save</button>');
  const d = await api('analytics').catch(fail);
  if (!d) return;
  const s = JSON.parse(JSON.stringify(d.settings));
  const tabs = h('<div class="tabs"><button class="tab on" data-t="tools">Tools</button><button class="tab" data-t="test">What goes on the page</button></div>');
  const body = h('<div></div>');
  main.append(tabs, body);
  main.querySelector('[data-save]').onclick = async () => {
    try { Object.assign(s, await api('analytics', { method: 'POST', json: s })); toast('Saved. Publish to put it on the site.', 'ok'); drawTools(); } catch (err) { fail(err); }
  };
  tabs.onclick = e => {
    const b = e.target.closest('[data-t]');
    if (!b) return;
    tabs.querySelectorAll('.tab').forEach(t => t.classList.toggle('on', t === b));
    b.dataset.t === 'tools' ? drawTools() : drawTest();
  };
  const catName = c => ({ necessary: 'Runs without asking', preferences: 'Needs consent: preferences', analytics: 'Needs consent: analytics', marketing: 'Needs consent: marketing' })[c];
  const catOf = t => t.type === 'custom' ? t.category : t.type === 'gtm' && t.options?.beforeConsent ? 'necessary' : t.type === 'posthog' && t.options?.cookieless ? 'necessary' : d.tools[t.type].category;

  function drawTools() {
    body.innerHTML = '';
    const envs = h(`<section class="card"><div class="card__head"><h2>Where the tools run</h2></div><div class="card__body">
      <div class="row">${d.environments.map(e => `<label class="check fx-env"><input type="checkbox" value="${esc(e.id)}"${s.envs.includes(e.id) ? ' checked' : ''}> ${esc(e.name)}</label>`).join('')}</div>
      <p class="hint fx-gap-s">Usually Production only, so testing on QA or staging does not count as real visits. Previews in the admin never run them.</p></div></section>`);
    envs.addEventListener('change', () => { s.envs = [...envs.querySelectorAll('input:checked')].map(i => i.value); });
    const list = h(`<section class="card"><div class="card__head"><h2>Your tools</h2>${d.gated ? '<span class="badge badge-ok">Cookie banner on</span>' : ''}</div><div class="fx-tools"></div></section>`);
    const box = list.querySelector('.fx-tools');
    if (!s.tools.length) box.append(h('<div class="empty"><strong>No tools yet</strong>Add one below.</div>'));
    s.tools.forEach((t, i) => box.append(toolRow(t, i)));
    const add = h(`<section class="card"><div class="card__head"><h2>Add a tool</h2></div><div class="card__body"><div class="fx-addtools">${Object.entries(d.tools)
      .filter(([k]) => k !== 'custom' || d.canCode).map(([k, v]) => `<button type="button" class="fx-addtool" data-k="${k}"><strong>${esc(v.name)}</strong><span class="hint">${esc(v.purpose || 'Any snippet a tool gives you.')}</span></button>`).join('')}</div>
      ${d.canCode ? '' : '<p class="hint fx-gap-s">Custom code needs the permission to edit code.</p>'}</div></section>`);
    add.onclick = e => {
      const b = e.target.closest('[data-k]');
      if (!b) return;
      const spec = d.tools[b.dataset.k];
      s.tools.push({ type: b.dataset.k, value: '', enabled: true, options: Object.fromEntries((spec.options || []).map(o => [o.id, o.type === 'checkbox' ? false : o.type === 'select' ? o.choices[0][0] : ''])), category: 'analytics', _open: true });
      drawTools();
      body.querySelectorAll('.fx-tool').forEach((r, i) => { if (i === s.tools.length - 1) r.querySelector('input.input')?.focus(); });
    };
    body.append(envs, list, add);
  }

  function toolRow(t, i) {
    const spec = d.tools[t.type];
    const row = h(`<div class="fx-tool"><div class="row"><label class="check"><input type="checkbox" data-en${t.enabled !== false ? ' checked' : ''}> <strong>${esc(spec.name)}</strong></label>
      <span class="badge${catOf(t) === 'necessary' ? ' badge-ok' : ''}" data-cat>${esc(catName(catOf(t)))}</span>
      <button type="button" class="btn btn-xs btn-ghost btn-danger row-end" data-del>Remove</button></div>
      <div class="fx-cols fx-gap-s"><div class="field"><label>${esc(spec.label)}</label><input class="input mono" data-val placeholder="${esc(spec.placeholder)}"><span class="hint">${esc(spec.help)}</span><span class="error" data-err></span></div></div></div>`);
    const val = row.querySelector('[data-val]'), err = row.querySelector('[data-err]');
    val.value = t.value || '';
    const re = new RegExp('^(?:' + spec.pattern + ')$', t.type === 'custom' ? '' : '');
    const check = () => {
      const v = t.type === 'ga4' || t.type === 'gtm' ? val.value.trim().toUpperCase() : t.type === 'custom' ? val.value.trim() : val.value.trim().toLowerCase();
      err.textContent = v && !re.test(v) ? `That is not a ${spec.label} (${spec.placeholder}).` : '';
    };
    val.oninput = () => { t.value = val.value; check(); };
    check();
    row.querySelector('[data-en]').onchange = e => { t.enabled = e.target.checked; };
    row.querySelector('[data-del]').onclick = () => { s.tools.splice(i, 1); drawTools(); };
    const cols = row.querySelector('.fx-cols');
    for (const o of spec.options || []) {
      const cur = (t.options ||= {})[o.id];
      let el;
      if (o.type === 'checkbox') el = h(`<div class="field fx-wide"><label class="check"><input type="checkbox"${cur ? ' checked' : ''}> ${esc(o.label)}</label>${o.hint ? `<span class="hint">${esc(o.hint)}</span>` : ''}</div>`);
      else if (o.type === 'select') el = h(`<div class="field"><label>${esc(o.label)}</label><select class="input">${o.choices.map(([v, l]) => `<option value="${esc(v)}"${v === cur ? ' selected' : ''}>${esc(l)}</option>`).join('')}</select></div>`);
      else if (o.type === 'code') el = h(`<div class="field fx-wide"><label>${esc(o.label)}</label><textarea class="input mono" rows="6" placeholder="${esc(o.placeholder || '')}"></textarea></div>`);
      else el = h(`<div class="field"><label>${esc(o.label)}</label><input class="input" placeholder="${esc(o.placeholder || '')}">${o.hint ? `<span class="hint">${esc(o.hint)}</span>` : ''}</div>`);
      const input = el.querySelector('input, select, textarea');
      if (o.type !== 'checkbox' && o.type !== 'select') input.value = cur || '';
      input.addEventListener(o.type === 'checkbox' || o.type === 'select' ? 'change' : 'input', () => {
        t.options[o.id] = o.type === 'checkbox' ? input.checked : input.value;
        row.querySelector('[data-cat]').textContent = catName(catOf(t));
      });
      cols.append(el);
    }
    if (t.type === 'custom') {
      const el = h(`<div class="field"><label>Kind of cookies it sets</label><select class="input">${d.categories.map(c => `<option value="${c}"${c === t.category ? ' selected' : ''}>${esc(catName(c))}</option>`).join('')}</select></div>`);
      el.querySelector('select').onchange = e => { t.category = e.target.value; row.querySelector('[data-cat]').textContent = catName(catOf(t)); };
      cols.append(el);
    }
    return row;
  }

  function drawTest() {
    body.innerHTML = '';
    const card = h(`<section class="card"><div class="card__head"><h2>What goes into every page</h2>
      <select class="input fx-w-auto row-end" aria-label="Environment">${d.environments.map(e => `<option value="${esc(e.id)}"${e.id === 'production' ? ' selected' : ''}>${esc(e.name)}</option>`).join('')}</select></div>
      <div class="card__body"><p class="hint">From the saved settings. Save first to see a change. Tags marked <code>type="text/plain"</code> do nothing until the visitor agrees.</p><div data-out></div></div></section>`);
    const out = card.querySelector('[data-out]');
    const load = async () => {
      const r = await api('analytics/test?env=' + encodeURIComponent(card.querySelector('select').value)).catch(fail);
      if (!r) return;
      out.innerHTML = !r.on ? '<p class="fx-gap">No tools run on this environment.</p>' + (r.head ? '' : '')
        : `<p class="fx-gap">${r.tools.length ? 'Tools: ' + r.tools.map(esc).join(', ') : 'No tools.'}</p>`;
      if (r.head) out.append(h('<h3 class="fx-h3">In &lt;head&gt;</h3>'), Object.assign(h('<pre class="fx-code"></pre>'), { textContent: r.head.replace(/></g, '>\n<') }));
      if (r.body) out.append(h('<h3 class="fx-h3">At the end of &lt;body&gt;</h3>'), Object.assign(h('<pre class="fx-code"></pre>'), { textContent: r.body.replace(/></g, '>\n<') }));
    };
    card.querySelector('select').onchange = load;
    body.append(card);
    load();
  }
  drawTools();
}

export default [
  { id: 'forms', label: 'Forms', icon: ICONS.forms, group: 'Content', order: 60, perm: 'forms.view', view: formsView },
  { id: 'faqs', label: 'FAQs', icon: ICONS.faqs, group: 'Content', order: 65, perm: 'faq.manage', view: faqView },
  { id: 'consent', label: 'Cookies', icon: ICONS.consent, group: 'Site', order: 40, perm: 'consent.manage', view: consentView },
  { id: 'analytics', label: 'Analytics', icon: ICONS.analytics, group: 'Site', order: 45, perm: 'analytics.manage', view: analyticsView },
];
