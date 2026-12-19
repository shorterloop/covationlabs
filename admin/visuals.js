// Visualizations (features/visuals.py) in the two editors: choosing one from the library, and showing it where a page or a post
// holds its marker, <figure data-cms-visual="charts" data-settings="{…}">. The marker is all that is stored; publishing draws the rest.
import { api, esc, h, modal, fail } from './common.js';

export const ATTR = 'data-cms-visual', SETTINGS = 'data-settings';
export const draw = (id, settings) => api('visuals/preview', { method: 'POST', json: { id, settings } });
// What a marker in a page or a post says: { id, settings }.
export function readMarker(el) {
  let settings = {};
  try { settings = JSON.parse(el.getAttribute(SETTINGS) || '{}'); } catch (e) { /* unreadable: the defaults */ }
  return { id: el.getAttribute(ATTR), settings };
}
export const customise = async what => (await import('./visual-settings.js')).customise(what);

// Cells copied from a spreadsheet (tabs), or CSV with commas or semicolons and "quoted, cells".
export function parseTable(text) {
  text = String(text || '').replace(/^\ufeff/, '').replace(/\r\n?/g, '\n').replace(/\n+$/, '');
  if (!text.trim()) return [];
  const first = text.split('\n', 1)[0];
  const sep = first.includes('\t') ? '\t' : (first.split(';').length > first.split(',').length ? ';' : ',');
  const rows = [[]];
  let cell = '', quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c !== '"') cell += c;
      else if (text[i + 1] === '"') { cell += '"'; i++; } else quoted = false;
    } else if (c === '"' && !cell) quoted = true;
    else if (c === sep || c === '\n') { rows[rows.length - 1].push(cell.trim()); cell = ''; if (c === '\n') rows.push([]); } else cell += c;
  }
  rows[rows.length - 1].push(cell.trim());
  return rows.filter(r => r.some(Boolean));
}

// A box to choose one from the library. Resolves with its id, or null.
export function pickVisual() {
  return new Promise(resolve => {
    let done = null;
    const body = h('<div class="vz-pick"><p class="hint">Loading…</p></div>');
    const box = modal({ title: 'Choose a visualization', body, size: 'wide', actions: [{ label: 'Cancel' }] });
    box.onClose = () => resolve(done);
    api('visuals').then(({ visuals }) => {
      body.innerHTML = '';
      for (const v of visuals) {
        const b = h(`<button type="button" class="vz-pick__item"><span class="vz-pick__art"></span><span class="vz-pick__name">${esc(v.name)}</span></button>`);
        b.onclick = () => { done = v.id; box.close(); };
        const art = b.querySelector('.vz-pick__art');
        draw(v.id, {}).then(r => show(art, r)).catch(() => { art.textContent = 'This one cannot be drawn'; });
        body.append(b);
      }
    }).catch(err => { body.innerHTML = `<p class="error">${esc(err.message)}</p>`; });
  });
}

// A visualization inside an element of the admin, apart from the admin's own styles.
export function show(el, r) {
  const root = el.shadowRoot || el.attachShadow({ mode: 'open' });
  root.innerHTML = `<style>:host{display:block;--cms-accent:${r.accent};--cms-bg:#fff;color:#1f2430;pointer-events:none}${r.styles}.cmsv{margin:0;padding:0}.cmsv .cmsv__data{display:none}</style>${r.html}`;
}

// Draws every marker inside el, now and as they appear, in an element of its own (a <figure> cannot have a shadow root), with
// a button to customise it: onEdit(figure, marker) puts the new marker in the post. The editor saves its own document, not
// what is on the screen, so the drawing never reaches the post. Returns a function that stops.
export function showVisuals(el, onEdit) {
  const drawAll = () => el.querySelectorAll(`figure[${ATTR}]`).forEach(f => {
    if (f.querySelector('.vz-drawn')) return;
    const what = readMarker(f), name = [...f.children];
    const art = h('<div class="vz-drawn" contenteditable="false"></div>'), bar = h('<div class="vz-bar" contenteditable="false"><button type="button" class="btn btn-sm">Customise</button></div>');
    const b = bar.firstElementChild;
    for (const t of ['mousedown', 'pointerdown', 'dblclick', 'keydown']) b.addEventListener(t, e => e.stopPropagation());
    b.onclick = e => {
      e.preventDefault(); e.stopPropagation();
      customise(what).then(r => { if (r) onEdit(f, r.marker); }).catch(fail);
    };
    f.append(art, bar);
    draw(what.id, what.settings).then(r => { show(art, r); name.forEach(n => { n.hidden = true; }); })
      .catch(err => { art.textContent = err.status === 404 ? 'This visualization is no longer in the library.' : err.message; if (err.status === 404) bar.remove(); });
  });
  const seen = new MutationObserver(drawAll);
  seen.observe(el, { childList: true, subtree: true });
  drawAll();
  return () => seen.disconnect();
}
