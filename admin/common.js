// Helpers shared by the admin and the page editor.
import "./select.js";                       // every <select> in the admin gets the professional select box

// Times without a zone are the server's own clock; every answer says how far that is from UTC.
let serverZone = '';
export const moment = iso => new Date(/T\d\d:\d\d(:\d\d(\.\d+)?)?$/.test(iso) ? iso + serverZone : iso);

export async function api(path, { method = 'GET', json, body, headers = {} } = {}) {
  const opts = { method, headers: { ...headers }, credentials: 'same-origin' };
  if (method !== 'GET') opts.headers['X-CMS'] = '1';
  if (json !== undefined) {
    opts.body = JSON.stringify(json);
    opts.headers['Content-Type'] = 'application/json';
  } else if (body !== undefined) {
    opts.body = body;
  }
  const res = await fetch('/admin/api/' + path, opts);
  serverZone = res.headers.get('X-CMS-Zone') || serverZone;
  const type = res.headers.get('Content-Type') || '';
  const data = type.includes('json') ? await res.json() : await res.text();
  if (res.status === 401 && !path.startsWith('login') && !location.pathname.match(/^\/admin\/?$/)) {
    location.href = '/admin';
  }
  if (!res.ok) {
    const err = new Error((data && data.error) || data || res.statusText);
    err.status = res.status;
    throw err;
  }
  return data;
}

// Upload a file with progress. Resolves with the server's answer.
export function upload(path, file, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', '/admin/api/' + path);
    xhr.setRequestHeader('X-CMS', '1');
    xhr.upload.onprogress = e => e.lengthComputable && onProgress && onProgress(e.loaded / e.total);
    xhr.onload = () => {
      let data = {};
      try { data = JSON.parse(xhr.responseText); } catch (e) { /* not JSON */ }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data);
      else reject(new Error(data.error || xhr.statusText || 'Upload failed'));
    };
    xhr.onerror = () => reject(new Error('The connection dropped'));
    xhr.send(file);
  });
}

// ---- addresses. The admin uses real paths: /admin/<section>/<more>?<params>, never #hashes.
// go('blog') or go('/admin/blog/edit/abc?tab=seo') moves there without a reload; every screen redraws from the address.
export function go(path, { replace = false } = {}) {
  const url = path.startsWith('/') ? path : '/admin/' + path.replace(/^\/+/, '');
  if (url === location.pathname + location.search) return;
  history[replace ? 'replaceState' : 'pushState'](null, '', url);
  dispatchEvent(new Event('cms:navigate'));
}

// Where the admin is: { section: 'blog', rest: ['edit', 'abc'], params: URLSearchParams }.
export function where() {
  const parts = location.pathname.replace(/^\/admin\/?/, '').split('/').filter(Boolean).map(decodeURIComponent);
  return { section: parts[0] || 'overview', rest: parts.slice(1), params: new URLSearchParams(location.search) };
}

// Change the address's query without a new history step or a redraw (filters, tabs, the open item).
export function setParams(values, { push = false } = {}) {
  const q = new URLSearchParams(location.search);
  for (const [k, v] of Object.entries(values)) (v === null || v === undefined || v === '') ? q.delete(k) : q.set(k, v);
  const s = q.toString();
  history[push ? 'pushState' : 'replaceState'](null, '', location.pathname + (s ? '?' + s : ''));
}

export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export function h(html) {
  const t = document.createElement('template');
  t.innerHTML = html.trim();
  return t.content.childElementCount === 1 ? t.content.firstElementChild : t.content;
}

export function size(n) {
  if (n < 1024) return n + ' B';
  if (n < 1024 * 1024) return (n / 1024).toFixed(n < 10240 ? 1 : 0) + ' KB';
  return (n / 1024 / 1024).toFixed(1) + ' MB';
}

export function ago(iso) {
  if (!iso) return '';
  const t = moment(iso), s = (Date.now() - t) / 1000;
  if (s < 60) return 'just now';
  if (s < 3600) return Math.round(s / 60) + ' min ago';
  if (s < 86400) return Math.round(s / 3600) + ' h ago';
  if (s < 86400 * 7) return Math.round(s / 86400) + ' days ago';
  return t.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
}

export function when(iso) {
  return iso ? moment(iso).toLocaleString(undefined, { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '';
}

export const slugify = s => String(s).toLowerCase().normalize('NFKD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');

// Pages are shown by the address people visit, never by file name: index.html is "/", about.html and
// about/index.html are "/about", blog/post.html is "/blog/post". The page API takes either form.
export const pageSlug = file => String(file || '').replace(/^\/+/, '').replace(/(^|\/)index\.html?$/i, '$1').replace(/\.html?$/i, '').replace(/\/+$/, '');
export const pageAddress = file => '/' + pageSlug(file);
export const editUrl = file => '/admin/edit/' + pageSlug(file).split('/').filter(Boolean).map(encodeURIComponent).join('/');

// ---- toasts
export function toast(message, kind = '') {
  let box = document.querySelector('.toasts');
  if (!box) { box = h('<div class="toasts" role="status" aria-live="polite"></div>'); document.body.append(box); }
  const t = h(`<div class="toast ${kind ? 'toast-' + kind : ''}"></div>`);
  t.textContent = message;
  box.append(t);
  setTimeout(() => t.remove(), kind === 'error' ? 7000 : 3500);
}
export const fail = err => toast(err.message || String(err), 'error');

// ---- modal dialogs
// actions: [{ label, kind: 'primary'|'danger'|'', onClick(close) -> false keeps it open }]
// keep: a click outside or Escape does not close it, for boxes that hold a lot of typed work.
export function modal({ title, body, actions = [], size: width = '', keep = false }) {
  const back = h(`<div class="modal-back"><div class="modal ${width}" role="dialog" aria-modal="true">
    <div class="modal__head"><h2></h2><button class="btn btn-ghost btn-sm modal__close" aria-label="Close">✕</button></div>
    <div class="modal__body"></div><div class="modal__foot"></div></div></div>`);
  back.querySelector('h2').textContent = title;
  const bodyEl = back.querySelector('.modal__body');
  if (typeof body === 'string') bodyEl.innerHTML = body; else if (body) bodyEl.append(body);
  const foot = back.querySelector('.modal__foot');
  if (!actions.length) foot.remove();
  let closed = false;
  const previous = document.activeElement;
  const close = () => {
    if (closed) return;
    closed = true;
    back.remove();
    document.removeEventListener('keydown', onKey, true);
    if (previous && previous.focus) previous.focus();
    api_.onClose && api_.onClose();
  };
  const onKey = e => { if (e.key === 'Escape' && !keep) { e.stopPropagation(); close(); } };
  document.addEventListener('keydown', onKey, true);
  back.addEventListener('mousedown', e => { if (e.target === back && !keep) close(); });
  back.querySelector('.modal__close').onclick = close;
  for (const a of actions) {
    const b = h(`<button class="btn ${a.kind === 'primary' ? 'btn-primary' : a.kind === 'danger' ? 'btn-danger btn-solid' : ''}"></button>`);
    b.textContent = a.label;
    b.onclick = async () => {
      if (!a.onClick) return close();
      b.disabled = true;
      try { if ((await a.onClick(close)) !== false) close(); }
      catch (err) { fail(err); }
      finally { b.disabled = false; }
    };
    foot.append(b);
  }
  document.body.append(back);
  const first = back.querySelector('input, select, textarea') || foot.querySelector('.btn-primary') || back.querySelector('.modal__close');
  setTimeout(() => first && first.focus(), 0);
  const api_ = { close, el: back, body: bodyEl };
  return api_;
}

export function confirmBox(title, message, { ok = 'OK', danger = false } = {}) {
  return new Promise(resolve => {
    let answer = false;
    const m = modal({
      title, body: `<p>${message}</p>`,
      actions: [{ label: 'Cancel' }, { label: ok, kind: danger ? 'danger' : 'primary', onClick: () => { answer = true; } }],
    });
    m.onClose = () => resolve(answer);
  });
}

// fields: [{ name, label, value, type: 'text'|'textarea'|'select'|'checkbox'|'password', options: [[value, label]], hint, placeholder }]
// onSave(values): runs while the dialog is open. When it throws, the error shows and the dialog stays open
// with what was typed; when it succeeds the dialog closes and resolves with what it returned (or the values).
export function formBox(title, fields, { ok = 'Save', intro = '', onInput, onSave } = {}) {
  return new Promise(resolve => {
    let result = null;
    const form = h('<form></form>');
    if (intro) form.append(h(`<p class="hint" style="margin-bottom:14px">${intro}</p>`));
    for (const f of fields) {
      const id = 'f-' + f.name;
      let control;
      if (f.type === 'textarea') control = `<textarea id="${id}" name="${f.name}" placeholder="${esc(f.placeholder || '')}"></textarea>`;
      else if (f.type === 'select') control = `<select id="${id}" name="${f.name}">${f.options.map(([v, l]) => `<option value="${esc(v)}">${esc(l)}</option>`).join('')}</select>`;
      else if (f.type === 'checkbox') control = '';
      else control = `<input id="${id}" name="${f.name}" type="${f.type || 'text'}" placeholder="${esc(f.placeholder || '')}" autocomplete="off">`;
      const wrap = f.type === 'checkbox'
        ? h(`<div class="field"><label class="check" style="font-weight:500"><input type="checkbox" name="${f.name}"> ${esc(f.label)}</label>${f.hint ? `<span class="hint">${esc(f.hint)}</span>` : ''}</div>`)
        : h(`<div class="field"><label for="${id}">${esc(f.label)}</label>${control}${f.hint ? `<span class="hint">${f.hint}</span>` : ''}</div>`);
      const input = wrap.querySelector(`[name="${f.name}"]`);
      if (f.type === 'checkbox') input.checked = !!f.value; else if (f.value != null) input.value = f.value;
      form.append(wrap);
    }
    const values = () => Object.fromEntries(fields.map(f => {
      const el = form.elements[f.name];
      return [f.name, f.type === 'checkbox' ? el.checked : el.value];
    }));
    if (onInput) form.addEventListener('input', e => onInput(e, form, values()));
    const accept = async () => {
      const v = values();
      if (onSave) { const r = await onSave(v); result = r === undefined ? v : r; } else result = v;
    };
    const m = modal({ title, body: form, actions: [{ label: 'Cancel' }, { label: ok, kind: 'primary', onClick: accept }] });
    form.addEventListener('submit', e => {
      e.preventDefault();
      const btn = m.el.querySelector('.modal__foot .btn-primary');
      if (btn && !btn.disabled) btn.click();               // the same path as pressing the button
    });
    m.onClose = () => resolve(result);
  });
}

// ---- a small menu under a button
export function popMenu(anchor, items) {
  document.querySelectorAll('.menu').forEach(m => m.remove());
  const menu = h('<div class="menu" role="menu"></div>');
  for (const it of items) {
    if (it === '-') { menu.append(h('<hr>')); continue; }
    const b = h(`<button role="menuitem"><span></span>${it.kbd ? `<span class="kbd">${esc(it.kbd)}</span>` : ''}</button>`);
    b.firstElementChild.textContent = it.label;
    if (it.disabled) b.disabled = true;
    b.onclick = () => { menu.remove(); it.onClick(); };
    menu.append(b);
  }
  document.body.append(menu);
  const r = anchor.getBoundingClientRect();
  const w = menu.offsetWidth, hgt = menu.offsetHeight;
  menu.style.left = Math.min(r.left, innerWidth - w - 8) + 'px';
  menu.style.top = (r.bottom + hgt + 8 > innerHeight ? Math.max(8, r.top - hgt - 4) : r.bottom + 4) + 'px';
  const close = e => { if (!menu.contains(e.target) && e.target !== anchor) { menu.remove(); document.removeEventListener('mousedown', close, true); } };
  setTimeout(() => document.addEventListener('mousedown', close, true), 0);
  menu.querySelector('button:not(:disabled)')?.focus();
  menu.addEventListener('keydown', e => {
    const btns = [...menu.querySelectorAll('button:not(:disabled)')];
    const i = btns.indexOf(document.activeElement);
    if (e.key === 'ArrowDown') { e.preventDefault(); btns[(i + 1) % btns.length].focus(); }
    if (e.key === 'ArrowUp') { e.preventDefault(); btns[(i - 1 + btns.length) % btns.length].focus(); }
    if (e.key === 'Escape') { menu.remove(); anchor.focus(); }
  });
  return menu;
}

// Copies text. Resolves once copied; when the browser refuses, says so and never resolves (callers' "Copied" stays unsaid).
export function copyText(text) {
  const fallback = () => {
    const t = h('<textarea style="position:fixed;opacity:0"></textarea>');
    t.value = text; document.body.append(t); t.select();
    let done = false;
    try { done = document.execCommand('copy'); } catch { done = false; }
    t.remove();
    if (done) return Promise.resolve();
    toast('This browser blocked copying. Select the text and copy it yourself.', 'error');
    return new Promise(() => {});
  };
  if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text).catch(fallback);
  return fallback();
}

// Tab inserts two spaces in code areas; Cmd/Ctrl+S calls onSave.
export function codeArea(textarea, onSave) {
  textarea.spellcheck = false;
  textarea.addEventListener('keydown', e => {
    if (e.key === 'Tab' && !e.shiftKey) {
      e.preventDefault();
      document.execCommand('insertText', false, '  ');
    }
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 's' && onSave) { e.preventDefault(); onSave(); }
  });
}
