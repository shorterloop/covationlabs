// The page editor: click to select, type to edit, drag to move, add blocks, save drafts, publish.
import { api, esc, h, toast, fail, modal, confirmBox, formBox, popMenu, copyText, codeArea, ago, pageSlug, pageAddress, editUrl } from './common.js';
import { pickMedia, mediaView } from './media.js';
import { thumb, stylesOf, groupBy } from './blocks.js';
import { historyBox } from './history.js';
import { revealHidden, SHOWN } from './reveal.js';
import { PLUGINS } from './editor-plugins/index.js';
import { publishDialog, publishWidget } from './publish.js';
import { setupLayers, nameFor } from './editor-layers.js';

const $ = id => document.getElementById(id);
const frame = $('frame'), stage = $('stage'), statusEl = $('status');
const ID = 'data-cms-e';                    // every element gets an id, so the view and the saved copy stay in step
const SKIP = 'script, style, svg, noscript, template, video, audio, iframe, select, textarea, canvas, object';
const PREFIX = '/admin/preview/';
const CLIP_KEY = 'cms-clipboard';

// The page comes from its clean address: /admin/edit/ is the home page, /admin/edit/about is /about. Old links
// (/admin/edit/about.html, /admin/editor.html?page=about.html) move to the clean address without a reload.
const askedFor = (location.pathname.startsWith('/admin/edit/') ? location.pathname.slice('/admin/edit/'.length).split('/').map(decodeURIComponent).join('/') : '')
  || new URLSearchParams(location.search).get('page') || '';
if (location.pathname !== editUrl(askedFor)) {
  const q = new URLSearchParams(location.search);
  q.delete('page');
  history.replaceState(null, '', editUrl(askedFor) + (q.toString() ? '?' + q : ''));
}
// The real file (about.html or about/index.html) is only used to talk to the server, never shown.
let pagePath = askedFor || 'index.html';
let pageDir = '';
const dirOf = p => (p.includes('/') ? p.slice(0, p.lastIndexOf('/') + 1) : '');
function resolvePage(list) {
  const slug = pageSlug(askedFor);
  const hits = (list || []).filter(p => pageSlug(p.path) === slug);
  const best = hits.find(p => /\.html?$/i.test(p.path) && !/(^|\/)index\.html?$/i.test(p.path)) || hits[0];
  return best ? best.path : (askedFor || 'index.html');
}

let src, doctype = '<!doctype html>', nextId = 0;
let doc = null, ui = null, sel = null, restore = null;
let undoStack = [], redoStack = [], typingIn = null;
let dirty = false, saving = false, saveAgain = false, saveTimer = null;
let me = null, tpl = { blocks: [], layouts: [], blockStyles: [] }, pages = [], parts = [], components = [], stylesHead = '';
let insertAfter = null;                     // where Add puts the next block (an element in the view), or null for the end

// ================================================================ load

async function init() {
  let raw;
  try {
    [me, raw, pages] = await Promise.all([api('me'), api('page?path=' + encodeURIComponent(askedFor || 'index.html')), api('pages').catch(() => [])]);
    pagePath = resolvePage(pages);
    pageDir = dirOf(pagePath);
    doctype = (raw.match(/^\s*<!doctype[^>]*>/i) || ['<!doctype html>'])[0].trim();
    stylesHead = stylesOf(raw, PREFIX + pageDir);
    src = parse(raw);
    setupPlugins();
  } catch (err) {
    setStatus('');
    $('pageTitle').textContent = pageAddress(askedFor);
    const box = $('loading');
    box.classList.add('ed-loading--error');
    $('publishBtn').hidden = $('previewBtn').hidden = true;       // nothing to preview or publish from here
    box.innerHTML = `<strong>This page could not be opened</strong><span class="hint">${esc(err.status === 404 ? `There is no page at ${pageAddress(askedFor)}.` : err.message)}</span><a class="btn btn-sm" style="margin-top:10px" href="/admin/pages">Back to pages</a>`;
    return;
  }
  publishWidget();
  showPageName();
  $('previewBtn').href = PREFIX + pageSlug(pagePath);
  $('publishBtn').hidden = !(me.perms || []).includes('publish');
  render();
  drawPageUrls();
  Promise.all([api('template'), api('parts'), api('components')]).then(([t, pa, c]) => {
    tpl = t; parts = pa; components = c;
    if ($('addPanel').classList.contains('open')) drawAdd();
  }).catch(fail);
}

// The page's name in the top bar and the tab: its title and the address people visit, never a file name.
function showPageName() {
  const info = pages.find(p => p.path === pagePath);
  const title = (src && src.title.trim()) || (info && info.title) || 'Untitled page';
  document.title = `Edit ${title}`;
  $('pageTitle').textContent = title;
  $('pageAddr').textContent = pageAddress(pagePath);
  $('pageBtn').title = `${title} (${pageAddress(pagePath)}). Switch page`;
}
function drawPageUrls() {
  $('pageUrls').innerHTML = pages.map(x => `<option value="${esc(pageAddress(x.path))}">${esc(x.title || pageAddress(x.path))}</option>`).join('');
}

function parse(html) {
  const d = new DOMParser().parseFromString(html, 'text/html');
  tagIds(d.documentElement);
  return d;
}
function tagIds(root) {
  for (const el of [root, ...root.querySelectorAll('*')]) if (!el.hasAttribute(ID)) el.setAttribute(ID, nextId++);
}
const srcOf = el => el && src.querySelector(`[${ID}="${el.getAttribute(ID)}"]`);
const viewOf = id => doc && doc.querySelector(`[${ID}="${id}"]`);

// Site-root addresses point at the drafts while editing.
const URL_ATTRS = ['src', 'href', 'poster', 'data-src'];
function previewize(root) {
  for (const el of [root, ...root.querySelectorAll('*')]) {
    if (el.nodeType !== 1) continue;
    for (const a of URL_ATTRS) {
      const v = el.getAttribute(a);
      if (v && v.startsWith('/') && !v.startsWith('//') && !v.startsWith(PREFIX)) el.setAttribute(a, PREFIX.slice(0, -1) + v);
    }
    const set = el.getAttribute('srcset');
    if (set) el.setAttribute('srcset', set.split(',').map(s => s.trim().replace(/^\/(?!\/)/, PREFIX)).join(', '));
    const style = el.getAttribute('style');
    if (style && style.includes('url(')) el.setAttribute('style', style.replace(/url\((['"]?)\/(?!\/)/g, `url($1${PREFIX}`));
    for (const attr of [...el.attributes]) if (/^on/i.test(attr.name)) el.removeAttribute(attr.name);   // theme scripts never run here
  }
}
const unpreview = html => html
  .replace(/(\s(?:src|href|poster|data-src)=["'])\/(?:admin\/)?preview\//g, '$1/')
  .replace(/(\ssrcset=["'][^"']*)/g, m => m.replace(/\/(?:admin\/)?preview\//g, '/'))
  .replace(/url\((['"]?)\/(?:admin\/)?preview\//g, 'url($1/');

// What can be typed into: elements with their own words, unless an ancestor already is one.
function prepareView(root) {
  root.querySelectorAll('script').forEach(s => s.remove());
  previewize(root);
  markEditable(root);
}
// Words become editable in place; buttons open a small box. Nothing inside a locked layer (Layers › Lock) is editable.
function markEditable(root) {
  if (viewOnly()) return;                    // a role that can't change pages only looks
  for (const el of [root, ...root.querySelectorAll('*')]) {
    if (!el.hasAttribute(ID) || el.closest(SKIP) || el.closest('[data-cms-lock]')) continue;
    if (el.parentElement && el.parentElement.closest('[contenteditable], [data-cms-button]')) continue;
    if (![...el.childNodes].some(c => c.nodeType === 3 && c.textContent.trim())) continue;
    if (el.closest('button, select, option')) el.setAttribute('data-cms-button', '');
    else el.setAttribute('contenteditable', 'true');
  }
}

function render() {
  const win = frame.contentWindow;
  restore = { x: win ? win.scrollX : 0, y: win ? win.scrollY : 0, selId: sel && sel.getAttribute(ID) };
  const view = src.documentElement.cloneNode(true);
  view.querySelectorAll('script').forEach(s => s.remove());
  view.querySelectorAll('meta[http-equiv]').forEach(m => m.remove());
  prepareView(view.querySelector('body') || view);
  const head = view.querySelector('head');
  previewize(head);
  const base = src.createElement('base');
  base.href = PREFIX + pageDir;
  head.prepend(base);
  const style = src.createElement('style');
  style.textContent = `
    [contenteditable] { cursor: text; outline: none; }
    [contenteditable]:focus { outline: 2px solid #B4597F73 !important; outline-offset: 3px; border-radius: 2px; }
    html.cms-show-hidden [hidden]:not([data-scrim]) { display: block !important; opacity: 1 !important; visibility: visible !important; position: static !important; transform: none !important; }
    html.cms-dragging, html.cms-dragging * { cursor: grabbing !important; user-select: none !important; }`;
  head.append(style);
  frame.srcdoc = doctype + '\n' + view.outerHTML;
  refreshSeo(); refreshLinks();
}

frame.addEventListener('load', () => {
  doc = frame.contentDocument;
  doc.documentElement.classList.toggle('cms-show-hidden', $('showHidden').checked);
  layers.viewCss();
  revealHidden(doc);                         // content the theme's own script would show
  mountOverlay();
  bindPage();
  if (restore) {
    frame.contentWindow.scrollTo(restore.x, restore.y);
    select(restore.selId != null ? viewOf(restore.selId) : null);
  }
  if (viewOnly()) setStatus('View only');
  else if (!saving) setStatus(dirty ? 'Not saved' : 'Saved', dirty ? 'dirty' : '');
  $('loading').classList.add('done');
  showWidth();
  emit('load', doc);
  if ($('layersPanel').classList.contains('open')) drawLayers();
});

// ================================================================ status, saving, undo

// The saving state people can trust: Saved (green), Unsaved changes (amber, click to save now), Saving…, Not saved (red, click to retry).
let savedAt = null;
function setStatus(text, cls = '') {
  if (text === 'View only') {
    statusEl.className = 'ed-save';
    statusEl.querySelector('.ed-save__text').textContent = 'View only';
    statusEl.title = 'Your role can look at pages but not change them.';
    statusEl.setAttribute('aria-label', statusEl.title);
    return;
  }
  const state = cls === 'err' ? 'err' : cls === 'dirty' ? 'dirty' : /^Saving/.test(text) ? 'saving' : (cls === 'ok' || text === 'Saved') ? 'ok' : '';
  statusEl.className = 'ed-save' + (state ? ' is-' + state : '');
  const at = savedAt ? savedAt.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' }) : '';
  statusEl.querySelector('.ed-save__text').textContent = { ok: 'Saved', dirty: 'Unsaved changes', saving: 'Saving…', err: 'Not saved. Retry' }[state] || text;
  statusEl.title = {
    ok: `Your draft is saved${at ? ` (${at})` : ''}. Visitors see it once you publish.`,
    dirty: 'Your changes save by themselves in a moment. Click to save now (⌘S).',
    saving: 'Saving your draft…',
    err: 'The last change was not saved. Click to try again.',
  }[state] || '';
  statusEl.setAttribute('aria-label', statusEl.title || text);
}
statusEl.addEventListener('click', () => { if (dirty) save(); });

// People whose role can't change pages (authors, reviewers) can open a page to look at it; nothing they do is saved.
const viewOnly = () => !!me && !(me.perms || []).includes('pages.edit');
let viewOnlyTold = 0;
function refuseChange() {                    // true (and says why, at most every few seconds) when this person only looks
  if (!viewOnly()) return false;
  if (Date.now() - viewOnlyTold > 4000) { viewOnlyTold = Date.now(); toast('Your role can look at pages but not change them. Nothing here is saved.', 'error'); }
  return true;
}
function markDirty() {
  if (refuseChange()) { emit('change'); scheduleLayers(); return; }
  dirty = true;
  setStatus('Not saved', 'dirty');
  clearTimeout(saveTimer);
  saveTimer = setTimeout(save, 2500);        // drafts save themselves; nothing goes live until Publish
  emit('change');
  scheduleLayers();
}

function serialize() {
  const out = src.documentElement.cloneNode(true);
  out.querySelectorAll(`[${ID}]`).forEach(el => el.removeAttribute(ID));
  out.removeAttribute(ID);
  // The parser moves whitespace after </body> and </html> into the body, so each save would add a line: keep one.
  const body = [...out.children].find(el => el.localName === 'body');
  if (body) {
    while (body.lastChild && body.lastChild.nodeType === 3 && !body.lastChild.data.trim()) body.lastChild.remove();
    body.append(out.ownerDocument.createTextNode('\n'));
  }
  return doctype + '\n' + out.outerHTML.replace(/ (?!alt=|value=|content=)([a-z][\w-]*)=""/gi, ' $1') + '\n';
}

async function save() {
  clearTimeout(saveTimer);
  if (!dirty) return true;
  if (saving) { saveAgain = true; return false; }
  saving = true; dirty = false;
  setStatus('Saving…');
  try {
    const res = await api('page?path=' + encodeURIComponent(pagePath), { method: 'POST', body: serialize() });
    savedAt = new Date();
    if (!dirty) setStatus('Saved', 'ok');
    showPageName();
    emit('save');
    if (res.updatedPages && res.updatedPages.length) toast(`Shared parts updated on ${res.updatedPages.length} other page${res.updatedPages.length > 1 ? 's' : ''}`, 'ok');
    return true;
  } catch (err) {
    dirty = true;
    setStatus('Not saved', 'err');
    fail(err);
    return false;
  } finally {
    saving = false;
    if (saveAgain) { saveAgain = false; save(); }
  }
}
addEventListener('beforeunload', e => { if (dirty || saving) { e.preventDefault(); e.returnValue = ''; } });

function snapshot() {
  undoStack.push(src.documentElement.outerHTML);
  if (undoStack.length > 100) undoStack.shift();
  redoStack = [];
  syncHistoryButtons();
}
function travel(from, to) {
  if (!from.length) return;
  to.push(src.documentElement.outerHTML);
  src = parse(doctype + from.pop());
  typingIn = null;
  markDirty(); syncHistoryButtons(); render();
}
const undo = () => travel(undoStack, redoStack);
const redo = () => travel(redoStack, undoStack);
function syncHistoryButtons() { $('undoBtn').disabled = !undoStack.length; $('redoBtn').disabled = !redoStack.length; }
$('undoBtn').onclick = undo;
$('redoBtn').onclick = redo;

// ================================================================ blocks: select, move, insert

function blockOf(t) {
  let el = t && t.nodeType === 1 ? t : t && t.parentElement;
  if (el && el.closest('svg')) el = el.closest('svg').parentElement;
  while (el && el !== doc.body && el !== doc.documentElement) {
    if (el.hasAttribute(ID)) {
      const d = doc.defaultView.getComputedStyle(el).display;
      if (d !== 'inline' && d !== 'contents' && d !== 'none') return el;
    }
    el = el.parentElement;
  }
  return null;
}
const NAMES = { H1: 'Heading', H2: 'Heading', H3: 'Heading', H4: 'Heading', H5: 'Heading', H6: 'Heading', P: 'Text', A: 'Link', BUTTON: 'Button',
  IMG: 'Picture', PICTURE: 'Picture', VIDEO: 'Video', UL: 'List', OL: 'List', LI: 'List item', SECTION: 'Section', HEADER: 'Header', FOOTER: 'Footer',
  NAV: 'Menu', FIGURE: 'Figure', FORM: 'Form', ARTICLE: 'Article', ASIDE: 'Aside', MAIN: 'Main', BLOCKQUOTE: 'Quote', TABLE: 'Table', IFRAME: 'Embed', DETAILS: 'Question' };
// What people call a part: the name they gave it in Layers, else its kind and its words ("Button “Get started”"), never a CSS class.
function nameOf(el) {
  try { return nameFor(el); } catch (e) { return NAMES[el.tagName] || 'Part'; }
}
const lockedOf = el => el && el.closest('[data-cms-lock]');
const lockedSay = el => { toast(`${nameOf(lockedOf(el))} is locked. Unlock it in Layers to change it.`, 'error'); return true; };
const isBlock = el => el && el.nodeType === 1 && el.hasAttribute(ID) && el !== doc.body && el.tagName !== 'CMS-UI';
const prevBlock = el => { let p = el.previousElementSibling; while (p && !isBlock(p)) p = p.previousElementSibling; return p; };
const nextBlock = el => { let n = el.nextElementSibling; while (n && !isBlock(n)) n = n.nextElementSibling; return n; };
const only = list => (list.length === 1 ? list[0] : null);
const linkOf = el => el && (el.closest('a[href]') || only(el.querySelectorAll('a[href]')));
const mediaOf = el => el && (el.matches('img, video') ? el : only(el.querySelectorAll('img, video')));
const bgOf = el => el && /url\(/.test(el.getAttribute('style') || '') ? el : null;
const partOf = el => el && el.closest('[data-part]');

function select(el) {
  sel = isBlock(el) ? el : null;
  if (sel) insertAfter = sel;                // + Add puts the next block below what is selected
  if (ui && sel) {
    ui.name.textContent = nameOf(sel);
    const lk = lockedOf(sel);
    ui.btn('up').disabled = !prevBlock(sel) || !!lk;
    ui.btn('down').disabled = !nextBlock(sel) || !!lk;
    ui.btn('del').disabled = !!lk;
    ui.btn('link').hidden = !linkOf(sel);
    const media = mediaOf(sel);
    ui.btn('media').hidden = !media && !bgOf(sel);
    const mediaLabel = media ? (media.tagName === 'VIDEO' ? 'Change video' : 'Change picture') : 'Change background picture';
    ui.btn('media').title = mediaLabel; ui.btn('media').setAttribute('aria-label', mediaLabel);
    const p = partOf(sel);
    ui.note.hidden = !p && !lk;
    if (lk) ui.note.textContent = `Locked${lk !== sel ? ` with ${nameOf(lk)}` : ''}: unlock it in Layers to edit or move it`;
    else if (p) ui.note.textContent = `Shared: changes on every page that has the ${p.getAttribute('data-part')}`;
    for (const b of toolButtons) { const el = ui.btn(b.id); if (el) el.hidden = !!(b.when && !safely(() => b.when(sel))); }
  }
  emit('select', sel);
  place();
  drawInspector();
  drawCrumbs();
  if ($('addPanel').classList.contains('open')) describeInsertPoint();
  if ($('layersPanel').classList.contains('open')) markLayer();
}

function remove() {
  if (!sel || refuseChange()) return;
  if (lockedOf(sel)) { lockedSay(sel); return; }
  snapshot();
  const name = nameOf(sel);
  const next = nextBlock(sel) || prevBlock(sel) || blockOf(sel.parentElement);
  srcOf(sel).remove(); sel.remove();
  select(next); markDirty(); refreshLinks();
  layers.undoToast(`Deleted ${name}`);
}
function moveBefore(el, ref) {
  if (refuseChange()) return;
  if (lockedOf(el)) { lockedSay(el); return; }
  snapshot();
  const s = srcOf(el);
  s.parentElement.insertBefore(s, ref ? srcOf(ref) : null);
  el.parentElement.insertBefore(el, ref);
  select(el); markDirty(); refreshLinks();
  el.scrollIntoView({ block: 'nearest' });
}
const moveUp = () => { const p = sel && prevBlock(sel); if (p) moveBefore(sel, p); };
const moveDown = () => { const n = sel && nextBlock(sel); if (n) moveBefore(sel, nextBlock(n) || null); };
function duplicate() {
  if (!sel || refuseChange()) return;
  snapshot();
  const copy = srcOf(sel).cloneNode(true);
  [copy, ...copy.querySelectorAll('*')].forEach(e => { e.removeAttribute(ID); if (e.id) e.id = `${e.id}-${nextId}`; });
  copy.removeAttribute('data-part');
  tagIds(copy);
  srcOf(sel).after(copy);
  const v = doc.importNode(copy, true);
  prepareView(v);
  sel.after(v);
  revealHidden(doc);
  select(v); markDirty(); refreshLinks();
}
const selectParent = () => { if (sel) { const p = blockOf(sel.parentElement); if (p) select(p); } };

// ---- Adding HTML to the page
const SECTION_TAGS = /^(SECTION|ARTICLE|HEADER|FOOTER|ASIDE|NAV|MAIN|FORM)$/;
const SECTION_CLASS = /(^|[\s_-])(section|container|wrapper|hero|cta|band|banner|panel|feature)/i;
// A whole section (not a heading, a paragraph or a row of buttons): it goes between sections, not inside one.
const isSectionLike = n => n.nodeType === 1 && (SECTION_TAGS.test(n.tagName) || SECTION_CLASS.test(n.getAttribute('class') || '')
  || (n.tagName === 'DIV' && !!n.querySelector('div, section, article, ul, ol, h1, h2, h3, h4, figure, table')));
function contentRoot() {
  return doc.querySelector('main') || doc.body;
}
// The section an element sits in: climb out of centred containers and only-children, and stop at the first level
// where the element is full width beside other blocks. In a one-page theme that is a section inside its "page".
function sectionOf(el) {
  const rootEl = contentRoot();
  const full = (rootEl.getBoundingClientRect().width || doc.documentElement.clientWidth) * 0.9;
  let t = el;
  while (t.parentElement && t.parentElement !== rootEl && t.parentElement !== doc.body && t.parentElement !== doc.documentElement) {
    const narrow = t.getBoundingClientRect().width < full;
    const alone = [...t.parentElement.children].filter(c => isBlock(c) && c.getBoundingClientRect().height > 0).length <= 1;
    if (!narrow && !alone) break;
    t = t.parentElement;
  }
  return t;
}
// Where to put new content: [parent, the element to put it before (null: at the end)], both in the view.
function insertPoint(nodes, after) {
  const rootEl = contentRoot();
  const end = () => {
    if (rootEl !== doc.body) return [rootEl, null];
    let ref = ui && ui.host;                                  // without <main>: above the footer and other parts at the end
    for (let p = ref ? ref.previousElementSibling : doc.body.lastElementChild; p && (p.matches('footer, script, [data-part]')); p = p.previousElementSibling) ref = p;
    return [doc.body, ref];
  };
  if (!after || !after.isConnected || after.ownerDocument !== doc) return end();   // gone, or left over from before a redraw
  if (!nodes.some(isSectionLike)) return [after.parentElement, after.nextElementSibling];
  const part = partOf(after);
  if (part && !part.contains(rootEl) && !rootEl.contains(part)) {           // a section is never added inside a shared header or footer
    if (rootEl === doc.body) return [part.parentElement, part.nextElementSibling];
    return part.compareDocumentPosition(rootEl) & Node.DOCUMENT_POSITION_FOLLOWING ? [rootEl, rootEl.firstElementChild] : [rootEl, null];
  }
  const s = sectionOf(part || after);
  return [s.parentElement, s.nextElementSibling];
}
// Ids must stay unique on a page, or links to #id and labels stop working.
function uniqueIds(node) {
  const renamed = {};
  for (const el of [node, ...node.querySelectorAll('[id]')]) {
    if (!el.id || !src.getElementById(el.id)) continue;
    let n = 2;
    while (src.getElementById(`${el.id}-${n}`) || node.querySelector(`#${CSS.escape(el.id)}-${n}`)) n++;
    renamed[el.id] = `${el.id}-${n}`;
    el.id = renamed[el.id];
  }
  if (!Object.keys(renamed).length) return;
  for (const el of [node, ...node.querySelectorAll('*')]) {
    for (const a of ['for', 'aria-labelledby', 'aria-controls', 'aria-describedby', 'href']) {
      const v = el.getAttribute(a);
      if (!v) continue;
      const next = a === 'href' ? (v[0] === '#' && renamed[v.slice(1)] ? '#' + renamed[v.slice(1)] : v) : v.split(/\s+/).map(x => renamed[x] || x).join(' ');
      if (next !== v) el.setAttribute(a, next);
    }
  }
}
function insertHTML(html, after = insertAfter) {
  if (refuseChange()) return;
  const tmp = src.createElement('template');
  tmp.innerHTML = unpreview(html.trim());
  const nodes = [...tmp.content.childNodes].filter(n => n.nodeType === 1 || (n.nodeType === 3 && n.textContent.trim()));
  if (!nodes.length) { toast('There is nothing to add', 'error'); return; }
  const [parentV, beforeV] = insertPoint(nodes, after);
  const parentS = parentV === doc.body ? src.body : srcOf(parentV);
  if (!parentS) { toast('That cannot be added here. Select another block first.', 'error'); return; }
  snapshot();
  ensureBlockStyles();
  const added = [];
  for (const n of nodes) {
    const node = n.nodeType === 1 ? n : src.createElement('p');
    if (n.nodeType !== 1) node.textContent = n.textContent.trim();
    uniqueIds(node);
    tagIds(node);
    const v = doc.importNode(node, true);
    prepareView(v);
    const beforeS = beforeV && beforeV.hasAttribute(ID) ? srcOf(beforeV) : null;
    parentS.insertBefore(node, beforeS);
    parentV.insertBefore(v, beforeV);
    added.push(v);
  }
  revealHidden(doc);
  markDirty(); refreshLinks();
  const first = added[0];
  first.scrollIntoView({ block: 'center', behavior: 'smooth' });
  select(blockOf(first) || first);
  insertAfter = added[added.length - 1];
  setTimeout(place, 400);
}

// Blocks may need the theme's block stylesheet on this page.
function ensureBlockStyles() {
  for (const href of tpl.blockStyles || []) {
    const name = href.replace(/^\//, '');
    const has = [...src.head.querySelectorAll('link[rel~="stylesheet"]')].some(l => (l.getAttribute('href') || '').replace(/^\/|^\.\//, '').endsWith(name));
    if (has) continue;
    const link = src.createElement('link');
    link.rel = 'stylesheet'; link.href = href;
    tagIds(link);
    src.head.append(src.createTextNode('\n'), link);
    const v = doc.importNode(link, true);
    previewize(v);
    doc.head.append(v);
  }
}

// ================================================================ clipboard

function cleanOuter(el) {
  const c = srcOf(el).cloneNode(true);
  [c, ...c.querySelectorAll('*')].forEach(n => n.removeAttribute(ID));
  return c.outerHTML;
}
function copyBlock(cut = false) {
  if (!sel) return;
  const html = cleanOuter(sel);
  localStorage.setItem(CLIP_KEY, JSON.stringify({ html, name: nameOf(sel), from: pagePath, time: new Date().toISOString() }));
  copyText(html).catch(() => {});
  toast(cut ? 'Cut. Paste it on any page.' : 'Copied. Paste it on any page.');
  if (cut) remove();
}
function clip() { try { return JSON.parse(localStorage.getItem(CLIP_KEY)); } catch (e) { return null; } }
function pasteBlock() {
  if (refuseChange()) return;
  const c = clip();
  if (!c) { toast('Copy a block first', 'error'); return; }
  insertHTML(c.html.replace(/\sdata-part="[^"]*"/, ''), sel);
}

// ================================================================ overlay: hover box, selection, toolbar, drop line, text bar

function mountOverlay() {
  const host = doc.createElement('cms-ui');
  host.setAttribute('style', 'all: initial; position: fixed; inset: 0; pointer-events: none; z-index: 2147483647;');
  const root = host.attachShadow({ mode: 'open' });
  root.innerHTML = `
    <style>
      .box { position: fixed; pointer-events: none; box-sizing: border-box; display: none; border-radius: 2px; }
      .hover { outline: 1px solid rgba(180, 89, 127, .75); outline-offset: -1px; background: rgba(180, 89, 127, .04); }
      .sel { outline: 2px solid #B4597F; outline-offset: -1px; }
      .part.sel { outline-color: #B7791F; }
      .tag { position: absolute; left: -1px; top: -20px; background: #B4597F; color: #fff; font: 600 11px/20px "Libre Franklin", system-ui, sans-serif; padding: 0 7px; border-radius: 4px 4px 0 0; white-space: nowrap; max-width: 260px; overflow: hidden; text-overflow: ellipsis; }
      .tag.below { top: auto; bottom: -20px; border-radius: 0 0 4px 4px; }
      .bar { position: fixed; display: none; pointer-events: auto; background: #fff; border: 1px solid #E5E5EC; border-radius: 9px; padding: 3px; gap: 1px; flex-wrap: wrap; max-width: calc(100vw - 8px); box-sizing: border-box;
             box-shadow: 0 10px 28px -10px rgba(42, 45, 58, .4), 0 1px 3px rgba(42, 45, 58, .1); font: 500 12.5px/1 "Libre Franklin", system-ui, sans-serif; align-items: center; white-space: nowrap; color: #2A2D3A; }
      .bar button { all: unset; box-sizing: border-box; display: inline-flex; align-items: center; justify-content: center; gap: 5px; height: 30px; min-width: 30px; padding: 0 7px; border-radius: 6px; cursor: pointer; color: #2A2D3A; }
      .bar button:hover { background: #F1F1F5; }
      .bar button:focus-visible { outline: 2px solid #4A5279; outline-offset: -2px; }
      .bar button:disabled { opacity: .3; cursor: default; background: none; }
      .bar button[hidden] { display: none; }
      .bar svg { width: 16px; height: 16px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; flex: none; }
      .sep { width: 1px; height: 20px; background: #E5E5EC; margin: 0 3px; }
      .del:hover { background: #FBECEA !important; color: #A63A30; }
      .grab { cursor: grab !important; color: #8B8E9C !important; min-width: 22px !important; padding: 0 2px !important; }
      .name { background: #F8EEF3 !important; color: #8C4265 !important; font-weight: 600; height: 24px !important; padding: 0 8px !important; margin-right: 2px; max-width: 200px; overflow: hidden; text-overflow: ellipsis; display: inline-block !important; line-height: 24px; }
      .name:hover { background: #F2DFE8 !important; }
      .note { position: fixed; display: none; background: #FBF2E3; color: #8A5B14; font: 500 12px/1.3 "Libre Franklin", system-ui, sans-serif; padding: 5px 9px; border-radius: 6px; pointer-events: none; box-shadow: 0 2px 8px rgba(42, 45, 58, .12); }
      .drop { position: fixed; background: #B4597F; pointer-events: none; display: none; border-radius: 2px; box-shadow: 0 0 0 3px rgba(180, 89, 127, .2); }
      .plus { position: fixed; display: none; pointer-events: auto; all: unset; box-sizing: border-box; position: fixed; width: 26px; height: 26px; border-radius: 50%; background: #B4597F; color: #fff; cursor: pointer;
              display: none; align-items: center; justify-content: center; box-shadow: 0 0 0 3px #fff, 0 4px 12px rgba(42, 45, 58, .3); }
      .plus svg { width: 16px; height: 16px; fill: none; stroke: currentColor; stroke-width: 2.2; stroke-linecap: round; }
      .plus:hover, .plus:focus-visible { background: #9E4A6E; }
      .plus span { position: absolute; left: 32px; top: 50%; transform: translateY(-50%); background: #2A2D3A; color: #fff; font: 600 11.5px/1 "Libre Franklin", system-ui, sans-serif; padding: 5px 8px; border-radius: 5px; white-space: nowrap; opacity: 0; transition: opacity .12s; pointer-events: none; }
      .plus:hover span, .plus:focus-visible span { opacity: 1; }
      .ins { position: fixed; display: none; height: 0; border-top: 3px solid #B4597F; pointer-events: none; box-shadow: 0 0 0 4px rgba(180, 89, 127, .16); border-radius: 2px; }
      .ins span { position: absolute; left: 50%; top: -14px; transform: translateX(-50%); background: #B4597F; color: #fff; font: 600 12px/1 "Libre Franklin", system-ui, sans-serif; padding: 6px 11px; border-radius: 13px; white-space: nowrap; box-shadow: 0 4px 12px rgba(42, 45, 58, .25); }
      .fmt b, .fmt i { font-family: Georgia, serif; font-size: 14px; }
    </style>
    <div class="box hover"><span class="tag"></span></div>
    <div class="box sel"></div>
    <div class="drop"></div>
    <div class="ins" role="presentation"><span>New content goes here</span></div>
    <button class="plus" data-act="add" aria-label="Add below this"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 6v12M6 12h12"/></svg><span>Add below</span></button>
    <div class="note"></div>
    <div class="bar tools" role="toolbar" aria-label="Selected part">
      <button class="grab" title="Drag to move" aria-label="Drag to move"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="9" cy="6" r=".9"/><circle cx="15" cy="6" r=".9"/><circle cx="9" cy="12" r=".9"/><circle cx="15" cy="12" r=".9"/><circle cx="9" cy="18" r=".9"/><circle cx="15" cy="18" r=".9"/></svg></button>
      <button class="name" data-act="parents" title="Select what it sits in"></button>
      <button data-act="up" title="Move up (⌥↑)" aria-label="Move up"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5M6 11l6-6 6 6"/></svg></button>
      <button data-act="down" title="Move down (⌥↓)" aria-label="Move down"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M6 13l6 6 6-6"/></svg></button>
      <span class="sep"></span>
      <button data-act="link" title="Change where this link goes" aria-label="Change where this link goes"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7"/><path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"/></svg></button>
      <button data-act="media" title="Change this picture" aria-label="Change this picture"><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="m21 16-5-5-9 9"/></svg></button>
      <button data-act="dup" title="Duplicate (⌘D)" aria-label="Duplicate"><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/></svg></button>
      ${toolButtons.map(b => `<button data-act="${esc(b.id)}" title="${esc(b.title || b.label)}">${b.html || esc(b.label)}</button>`).join('')}
      <button data-act="settings" title="Settings of this part" aria-label="Settings of this part"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/></svg></button>
      <button data-act="more" title="More actions" aria-label="More actions"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="5" cy="12" r="1.1"/><circle cx="12" cy="12" r="1.1"/><circle cx="19" cy="12" r="1.1"/></svg></button>
      <button data-act="del" class="del" title="Delete (Del)" aria-label="Delete"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/></svg></button>
    </div>
    <div class="bar fmt" role="toolbar" aria-label="Text">
      <button data-fmt="bold" title="Bold (⌘B)"><b>B</b></button>
      <button data-fmt="italic" title="Italic (⌘I)"><i>I</i></button>
      <button data-fmt="link" title="Link (⌘K)">Link</button>
      <button data-fmt="unlink" title="Remove link">Unlink</button>
      <button data-fmt="clear" title="Plain text">Clear</button>
    </div>`;
  doc.body.append(host);
  ui = {
    host, hover: root.querySelector('.hover'), hoverTag: root.querySelector('.hover .tag'), sel: root.querySelector('.sel'),
    tools: root.querySelector('.tools'), name: root.querySelector('.name'), drop: root.querySelector('.drop'), note: root.querySelector('.note'),
    grab: root.querySelector('.grab'), fmt: root.querySelector('.fmt'), btn: a => root.querySelector(`.tools [data-act="${a}"]`),
    plus: root.querySelector('.plus'), ins: root.querySelector('.ins'), selTag: null,
  };
  ui.note.hidden = true;
  for (const bar of [ui.tools, ui.fmt, ui.plus]) bar.addEventListener('mousedown', e => e.preventDefault());   // keep the caret
  ui.plus.addEventListener('click', () => { insertAfter = sel; openPanel('add'); });
  ui.tools.addEventListener('click', e => {
    const b = e.target.closest('[data-act]');
    if (!b) return;
    ({
      up: moveUp, down: moveDown, dup: duplicate, del: remove,
      add: () => { insertAfter = sel; openPanel('add'); },
      parents: () => parentsMenu(b),
      settings: () => showInspector('element', true),
      link: () => editLink(linkOf(sel)),
      media: () => { const m = mediaOf(sel); m ? (m.tagName === 'VIDEO' ? editVideo(m) : editPicture(m)) : editBackground(bgOf(sel)); },
      more: () => moreMenu(b),
    }[b.dataset.act] || (() => { const p = toolButtons.find(x => x.id === b.dataset.act); if (p && sel) Promise.resolve(p.onClick(sel, editorApi)).catch(fail); }))();
  });
  ui.fmt.addEventListener('click', e => {
    const b = e.target.closest('[data-fmt]');
    if (b) formatText(b.dataset.fmt);
  });
  ui.grab.addEventListener('pointerdown', startDrag);
}

function boxTo(box, el) {
  if (!el || !el.isConnected) { box.style.display = 'none'; return null; }
  const r = el.getBoundingClientRect();
  if (!r.width && !r.height) { box.style.display = 'none'; return null; }
  Object.assign(box.style, { display: 'block', left: r.left + 'px', top: r.top + 'px', width: r.width + 'px', height: r.height + 'px' });
  return r;
}
function place() {
  if (!ui) return;
  ui.sel.classList.toggle('part', !!(sel && partOf(sel)));
  placeInsert();
  const r = boxTo(ui.sel, sel);
  if (!r || quietTools) { ui.tools.style.display = 'none'; ui.note.style.display = 'none'; ui.plus.style.display = 'none'; return; }
  ui.tools.style.display = 'flex';
  const w = ui.tools.offsetWidth, hh = ui.tools.offsetHeight, vw = doc.documentElement.clientWidth, vh = doc.defaultView.innerHeight;
  const top = r.top >= hh + 8 ? r.top - hh - 6 : Math.min(Math.max(r.bottom + 6, 4), vh - hh - 4);
  const left = Math.min(Math.max(r.left, 4), vw - w - 4);
  Object.assign(ui.tools.style, { left: left + 'px', top: top + 'px' });
  // "Add below": a round + on the bottom edge of the selection, while that edge is on screen
  const plusTop = r.bottom - 13, below = top > r.top;
  const showPlus = !below && plusTop > 4 && plusTop < vh - 30 && r.height > 24 && !$('addPanel').classList.contains('open');
  ui.plus.style.display = showPlus ? 'flex' : 'none';
  if (showPlus) Object.assign(ui.plus.style, { left: Math.min(Math.max(r.left + r.width / 2 - 13, 4), vw - 30) + 'px', top: plusTop + 'px' });
  if (!ui.note.hidden) {
    ui.note.style.display = 'block';
    const nt = top < r.top ? Math.min(r.bottom + 6, vh - 30) : Math.max(r.top + 6, 4);
    Object.assign(ui.note.style, { left: left + 'px', top: nt + 'px' });
  } else ui.note.style.display = 'none';
}
function placeFormatBar() {
  if (textTool) { ui.fmt.style.display = 'none'; return; }   // a plugin draws the text toolbar
  const s = doc.getSelection();
  const inText = s && s.rangeCount && !s.isCollapsed && s.anchorNode && (s.anchorNode.nodeType === 1 ? s.anchorNode : s.anchorNode.parentElement).closest('[contenteditable]');
  if (!inText) { ui.fmt.style.display = 'none'; return; }
  const r = s.getRangeAt(0).getBoundingClientRect();
  ui.fmt.style.display = 'flex';
  const w = ui.fmt.offsetWidth;
  ui.fmt.style.left = Math.min(Math.max(r.left + r.width / 2 - w / 2, 4), doc.documentElement.clientWidth - w - 4) + 'px';
  ui.fmt.style.top = Math.max(r.top - 40, 4) + (r.top - 40 < 4 ? r.height + 44 : 0) + 'px';
}
async function formatText(kind) {
  if (kind === 'bold' || kind === 'italic') doc.execCommand(kind);
  if (kind === 'unlink') doc.execCommand('unlink');
  if (kind === 'clear') { doc.execCommand('removeFormat'); doc.execCommand('unlink'); }
  if (kind === 'link') {
    const range = doc.getSelection().getRangeAt(0).cloneRange();
    const asked = formBox('Link', [{ name: 'url', label: 'Link goes to', placeholder: '/pricing or https://…', hint: 'Start typing a page address.' }], { ok: 'Add link' });
    const input = document.querySelector('.modal input[name=url]');
    if (input) input.setAttribute('list', 'pageUrls');
    const v = await asked;
    if (!v || !v.url) return;
    frame.contentWindow.focus();
    const s = doc.getSelection(); s.removeAllRanges(); s.addRange(range);
    doc.execCommand('createLink', false, v.url);
  }
  placeFormatBar();
}

function moreMenu(anchorInFrame) {
  const anchor = frameAnchor(anchorInFrame);
  const p = sel && sel.getAttribute('data-part');
  const inPart = sel && partOf(sel);
  const c = clip();
  popMenu(anchor, [
    { label: 'Copy', kbd: '⌘C', onClick: () => copyBlock() },
    { label: 'Cut', kbd: '⌘X', onClick: () => copyBlock(true) },
    { label: c ? `Paste below: ${c.name}` : 'Paste below', kbd: '⌘V', disabled: !c, onClick: pasteBlock },
    '-',
    { label: 'Edit HTML', onClick: editBlockHTML },
    { label: 'Save as block…', onClick: saveAsComponent },
    p ? { label: `Stop sharing on this page`, onClick: () => unshare(sel) }
      : { label: 'Share on every page…', disabled: !!inPart, onClick: () => share(sel) },
    '-',
    { label: 'Select what it sits in', kbd: 'Esc', disabled: !blockOf(sel.parentElement), onClick: selectParent },
    { label: 'Settings of this part', onClick: () => showInspector('element', true) },
    ...pluginMoreItems(),
  ]);
}

// The parts the selection sits in, innermost first: pick one to select it.
const ancestorsOf = el => { const out = []; for (let p = el && blockOf(el.parentElement); p; p = blockOf(p.parentElement)) out.push(p); return out; };
function frameAnchor(elInFrame) {
  const fr = frame.getBoundingClientRect(), r = elInFrame.getBoundingClientRect();
  return { getBoundingClientRect: () => new DOMRect(fr.left + r.left, fr.top + r.top, r.width, r.height), focus() {} };
}
function parentsMenu(anchorInFrame) {
  if (!sel) return;
  const list = ancestorsOf(sel);
  if (!list.length) { toast('This is already the outermost part'); return; }
  popMenu(frameAnchor(anchorInFrame), list.slice(0, 8).map((el, i) => ({ label: nameOf(el), kbd: i === 0 ? 'Esc' : '', onClick: () => select(el) })));
}

// ---- where new content goes: a line on the page while the Add panel is open
let insertHint = null;                       // HTML being hovered in the Add panel, to show exactly where it lands
function insertEdge() {
  if (!doc || !doc.body) return null;
  const nodes = insertHint ? (() => { const t = document.createElement('template'); t.innerHTML = insertHint; return [...t.content.children]; })() : [document.createElement('section')];
  if (!nodes.length) return null;
  const [parent, before] = insertPoint(nodes, insertAfter);
  if (!parent) return null;
  const visible = el => el && el.nodeType === 1 && el !== ui.host && (r => r.width || r.height)(el.getBoundingClientRect());
  if (visible(before)) { const r = before.getBoundingClientRect(); return { y: r.top, left: r.left, width: r.width }; }
  let prev = before ? before.previousElementSibling : parent.lastElementChild;
  while (prev && !visible(prev)) prev = prev.previousElementSibling;
  const r = (prev || parent).getBoundingClientRect();
  return { y: prev ? r.bottom : r.top + 4, left: r.left, width: r.width };
}
function placeInsert() {
  if (!ui) return;
  const open = $('addPanel').classList.contains('open');
  const e = open && insertEdge();
  if (!e) { ui.ins.style.display = 'none'; return; }
  const vw = doc.documentElement.clientWidth, vh = doc.defaultView.innerHeight;
  const left = Math.max(e.left, 0), width = Math.max(Math.min(e.width, vw - left), 40);
  Object.assign(ui.ins.style, { display: 'block', left: left + 'px', width: width + 'px', top: Math.min(Math.max(e.y - 1, 14), vh - 4) + 'px' });
  ui.ins.querySelector('span').textContent = e.y < 0 ? '↑ New content goes above the screen' : e.y > vh ? '↓ New content goes further down' : 'New content goes here';
}
// Bring the place where new content lands into view (when the Add panel opens).
function revealInsert() {
  const e = insertEdge();
  if (!e) return;
  const vh = doc.defaultView.innerHeight;
  if (e.y < 60 || e.y > vh - 60) doc.defaultView.scrollBy({ top: e.y - vh * 0.45, behavior: 'smooth' });
  setTimeout(place, 450);
}

// ================================================================ drag to move

function startDrag(e) {
  if (!sel) return;
  e.preventDefault();
  if (lockedOf(sel)) { lockedSay(sel); return; }
  ui.grab.setPointerCapture(e.pointerId);
  doc.documentElement.classList.add('cms-dragging');
  let target = null, after = false, scroll = 0;
  const dragged = sel, parent = dragged.parentElement;
  const sideBySide = (a, b) => a.top < b.bottom - 2 && b.top < a.bottom - 2;
  const onMove = ev => {
    const vh = doc.defaultView.innerHeight;
    scroll = ev.clientY < 50 ? -18 : ev.clientY > vh - 50 ? 18 : 0;
    // Look through whatever is on top (a pinned header, a floating button) for a block beside the dragged one.
    let el = null;
    for (let hit of doc.elementsFromPoint(ev.clientX, ev.clientY)) {
      while (hit && hit.parentElement !== parent) hit = hit.parentElement;
      if (hit) { el = hit; break; }
    }
    if (!el) return;
    if (el === dragged || !isBlock(el)) { target = null; ui.drop.style.display = 'none'; return; }
    const r = el.getBoundingClientRect();
    const horizontal = sideBySide(r, dragged.getBoundingClientRect());
    after = horizontal ? ev.clientX > r.left + r.width / 2 : ev.clientY > r.top + r.height / 2;
    target = el;
    Object.assign(ui.drop.style, horizontal
      ? { display: 'block', left: (after ? r.right : r.left) - 2 + 'px', top: r.top + 'px', width: '4px', height: r.height + 'px' }
      : { display: 'block', left: r.left + 'px', top: (after ? r.bottom : r.top) - 2 + 'px', width: r.width + 'px', height: '4px' });
  };
  const tick = setInterval(() => { if (scroll) { doc.defaultView.scrollBy(0, scroll); place(); } }, 16);
  const onUp = () => {
    clearInterval(tick);
    ui.grab.removeEventListener('pointermove', onMove);
    ui.grab.removeEventListener('pointerup', onUp);
    ui.grab.removeEventListener('pointercancel', onUp);
    doc.documentElement.classList.remove('cms-dragging');
    ui.drop.style.display = 'none';
    if (!target) return;
    const ref = after ? target.nextElementSibling : target;
    if (ref !== dragged && ref !== dragged.nextElementSibling) moveBefore(dragged, ref);
  };
  ui.grab.addEventListener('pointermove', onMove);
  ui.grab.addEventListener('pointerup', onUp);
  ui.grab.addEventListener('pointercancel', onUp);
}

// ================================================================ page events

function bindPage() {
  let raf = 0;
  doc.addEventListener('mousemove', e => {
    if (raf) return;
    raf = requestAnimationFrame(() => {
      raf = 0;
      const b = e.target === ui.host ? null : blockOf(e.target);
      if (b && b !== sel) { const r = boxTo(ui.hover, b); ui.hoverTag.textContent = nameOf(b); ui.hoverTag.classList.toggle('below', !!r && r.top < 22); } else ui.hover.style.display = 'none';
    });
  });
  doc.addEventListener('mouseleave', () => { ui.hover.style.display = 'none'; });
  doc.addEventListener('scroll', () => { place(); placeFormatBar(); }, true);
  let resized = 0;
  doc.defaultView.addEventListener('resize', () => { place(); clearTimeout(resized); resized = setTimeout(() => { revealHidden(doc); place(); }, 300); });
  doc.addEventListener('selectionchange', placeFormatBar);

  doc.addEventListener('beforeinput', e => {
    const el = e.target.closest && e.target.closest('[contenteditable]');
    if (el && typingIn !== el) { snapshot(); typingIn = el; }
  });
  doc.addEventListener('input', e => {
    const el = e.target.closest && e.target.closest('[contenteditable]');
    if (!el) return;
    tagIds(el);                                  // new elements from typing (a link, bold text) get ids in both copies
    const s = srcOf(el);
    if (s) s.innerHTML = cleanInner(el);
    markDirty(); place();
  });
  doc.addEventListener('focusout', () => { typingIn = null; });
  doc.addEventListener('paste', e => {
    if (!e.target.closest || !e.target.closest('[contenteditable]')) return;
    e.preventDefault();
    doc.execCommand('insertText', false, e.clipboardData.getData('text/plain'));
  });
  doc.addEventListener('click', e => {
    if (e.target === ui.host) return;
    const t = e.target;
    if (t.closest('a, button, label, summary, input, select')) e.preventDefault();   // never navigate or submit while editing
    if (e.altKey) { e.preventDefault(); const l = linkOf(t), m = t.closest('img, video'); if (m) (m.tagName === 'VIDEO' ? editVideo(m) : editPicture(m)); else if (l) editLink(l); return; }
    const bt = t.closest('[data-cms-button]');
    if (bt) editButtonText(bt);
    if (!t.closest('[contenteditable]') && doc.activeElement && doc.activeElement.isContentEditable) doc.activeElement.blur();
    select(blockOf(t));
  }, true);
  doc.addEventListener('dblclick', e => {
    const m = e.target.closest('img, video');
    if (m) { e.preventDefault(); m.tagName === 'VIDEO' ? editVideo(m) : editPicture(m); }
  });
  doc.addEventListener('keydown', onKey);
}

function cleanInner(el) {
  const tmp = src.createElement('div');
  tmp.innerHTML = unpreview(el.innerHTML);
  tmp.querySelectorAll(`[contenteditable], [data-cms-button], [${SHOWN}]`).forEach(n => { n.removeAttribute('contenteditable'); n.removeAttribute('data-cms-button'); n.removeAttribute(SHOWN); });
  // What the view shows of a build but must never be saved (editor-plugins/buildview.js, the theme kit's classes)
  tmp.querySelectorAll('[data-cms-view-only]').forEach(n => n.remove());
  tmp.querySelectorAll('[data-cms-view-hidden]').forEach(n => n.removeAttribute('data-cms-view-hidden'));
  tmp.querySelectorAll('[data-cms-view-orig]').forEach(n => { const s = srcOf(n); if (s) n.replaceWith(s.cloneNode(true)); else n.removeAttribute('data-cms-view-orig'); });
  tmp.querySelectorAll('[data-cms-view-attrs]').forEach(n => {
    const s = srcOf(n);
    for (const a of n.getAttribute('data-cms-view-attrs').split(' ')) { const v = s && s.getAttribute(a); if (v == null) n.removeAttribute(a); else n.setAttribute(a, v); }
    n.removeAttribute('data-cms-view-attrs');
  });
  tmp.querySelectorAll('[data-cms-tk]').forEach(n => { n.classList.remove('cms-tk', ...n.getAttribute('data-cms-tk').split(' ').filter(c => c && !c.startsWith('lib-'))); n.removeAttribute('data-cms-tk'); });
  return tmp.innerHTML;
}

function setBoth(el, attr, value) {
  const s = srcOf(el);
  if (value == null) { el.removeAttribute(attr); s && s.removeAttribute(attr); return; }
  s && s.setAttribute(attr, value);
  el.setAttribute(attr, value);
  if (URL_ATTRS.includes(attr) || attr === 'style' || attr === 'srcset') previewize(el);
}

function onKey(e) {
  const mod = e.metaKey || e.ctrlKey, k = e.key.toLowerCase();
  const t = e.target;
  const typing = t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName);
  const inFrame = doc && t.ownerDocument === doc;
  if (document.querySelector('.modal-back')) return;
  if (mod && k === 's') { e.preventDefault(); save(); return; }
  if (mod && k === 'z' && !(typing && !inFrame)) { e.preventDefault(); e.shiftKey ? redo() : undo(); return; }
  if (mod && k === 'y' && !(typing && !inFrame)) { e.preventDefault(); redo(); return; }
  if (!typing && !mod && !e.altKey && e.key === '?') { e.preventDefault(); keysSheet(); return; }
  if (!typing && !mod && !e.altKey && e.key === '/') { e.preventDefault(); insertAfter = sel; openPanel('add'); setTimeout(() => addSearch.focus(), 0); return; }
  if (!inFrame && e.key === 'Escape' && !typing && closeSidePanel()) { e.preventDefault(); return; }
  if (!inFrame) return;
  if (e.altKey && !mod && (e.key === 'ArrowUp' || e.key === 'ArrowDown') && sel && !t.isContentEditable) { e.preventDefault(); e.key === 'ArrowUp' ? moveUp() : moveDown(); return; }
  if (mod && k === 'k' && t.isContentEditable) { e.preventDefault(); if (textTool) textTool('link'); else formatText('link'); return; }
  if (e.key === 'Enter' && t.isContentEditable && !e.shiftKey) { e.preventDefault(); doc.execCommand('insertLineBreak'); return; }
  if (mod && k === 'd') { e.preventDefault(); duplicate(); return; }
  if (e.key === 'Escape') { e.preventDefault(); if (typing) t.blur(); selectParent(); return; }
  const textSelected = doc.getSelection() && !doc.getSelection().isCollapsed;
  if (!typing || !textSelected) {
    if (mod && k === 'c' && !typing && sel) { e.preventDefault(); copyBlock(); return; }
    if (mod && k === 'x' && !typing && sel) { e.preventDefault(); copyBlock(true); return; }
    if (mod && k === 'v' && !typing) { e.preventDefault(); pasteBlock(); return; }
  }
  if (!typing && (e.key === 'Delete' || e.key === 'Backspace')) { e.preventDefault(); remove(); }
}
document.addEventListener('keydown', onKey);

// ================================================================ links, pictures, video, backgrounds, button text

async function editLink(a) {
  if (!a) return;
  const body = h(`<form><div class="field"><label for="l-url">Link goes to</label><input id="l-url" type="text" list="pageUrls" placeholder="/pricing or https://…"></div>
    <div class="field"><label class="check" style="font-weight:500"><input type="checkbox" id="l-new"> Open in a new tab</label></div>
    <p class="hint">Pages of this site: start typing their address. Email: <code>mailto:name@example.com</code>. Phone: <code>tel:+441234567890</code>.</p></form>`);
  const url = body.querySelector('#l-url'), nt = body.querySelector('#l-new');
  url.value = srcOf(a).getAttribute('href') || '';
  nt.checked = a.getAttribute('target') === '_blank';
  const apply = () => {
    snapshot();
    setBoth(a, 'href', url.value.trim());
    if (nt.checked) { setBoth(a, 'target', '_blank'); setBoth(a, 'rel', 'noopener'); }
    else { setBoth(a, 'target', null); if (/^\s*noopener\s*(noreferrer)?\s*$/.test(a.getAttribute('rel') || '')) setBoth(a, 'rel', null); }
    markDirty(); refreshLinks();
  };
  const m = modal({ title: 'Edit link', body, actions: [{ label: 'Cancel' }, { label: 'Save', kind: 'primary', onClick: apply }] });
  body.onsubmit = e => { e.preventDefault(); apply(); m.close(); };
}

async function editPicture(img) {
  const item = await pickMedia({ kind: 'image', title: 'Choose a picture' });
  if (!item) return;
  snapshot();
  setBoth(img, 'src', item.url);
  for (const a of ['srcset', 'sizes']) setBoth(img, a, null);
  if (img.parentElement && img.parentElement.tagName === 'PICTURE') {
    [...img.parentElement.querySelectorAll('source')].forEach(s => { srcOf(s) && srcOf(s).remove(); s.remove(); });
  }
  markDirty(); place();
  const v = await formBox('Describe the picture', [{ name: 'alt', label: 'What the picture shows', value: srcOf(img).getAttribute('alt') || '',
    hint: 'Read aloud by screen readers and used by Google. Leave empty if the picture is only decoration.' }], { ok: 'Save' });
  if (v) { setBoth(img, 'alt', v.alt); markDirty(); }
  if (sel) drawInspector();                    // the panel shows the new picture and its description
}

async function editBackground(el) {
  if (!el) return;
  const item = await pickMedia({ kind: 'image', title: 'Choose a background picture' });
  if (!item) return;
  snapshot();
  const style = srcOf(el).getAttribute('style') || '';
  setBoth(el, 'style', style.replace(/url\((['"]?)[^'")]*\1\)/, `url('${item.url}')`));
  markDirty();
}

function editVideo(video) {
  const sources = [...video.querySelectorAll('source')];
  const rows = [['poster', 'Picture shown before it plays', srcOf(video).getAttribute('poster') || '', 'image']];
  if (!sources.length) rows.push(['src', 'Video file', srcOf(video).getAttribute('src') || '', 'video']);
  sources.forEach((s, i) => rows.push([`source-${i}`, `Video file${sources.length > 1 ? ` ${i + 1}` : ''}${s.getAttribute('media') ? ` (used when ${s.getAttribute('media')})` : ''}`, srcOf(s).getAttribute('src') || '', 'video']));
  const body = h('<form></form>');
  for (const [key, label, value, kind] of rows) {
    const f = h(`<div class="field"><label>${esc(label)}</label><div class="row"><input class="input grow mono" name="${key}"><button type="button" class="btn btn-sm">Choose</button></div></div>`);
    f.querySelector('input').value = value;
    f.querySelector('button').onclick = async () => { const m = await pickMedia({ kind, title: label }); if (m) f.querySelector('input').value = m.url; };
    body.append(f);
  }
  modal({
    title: 'Video', body, actions: [{ label: 'Cancel' }, {
      label: 'Save', kind: 'primary', onClick: () => {
        snapshot();
        setBoth(video, 'poster', body.elements.poster.value || null);
        if (body.elements.src) setBoth(video, 'src', body.elements.src.value);
        sources.forEach((s, i) => setBoth(s, 'src', body.elements[`source-${i}`].value));
        video.load(); markDirty();
      },
    }],
  });
}

async function editButtonText(el) {
  const node = [...el.childNodes].find(c => c.nodeType === 3 && c.textContent.trim());
  if (!node) return;
  const v = await formBox('Button text', [{ name: 'text', label: 'Text', value: node.textContent.trim() }], { ok: 'Save' });
  if (!v) return;
  snapshot();
  node.textContent = node.textContent.replace(node.textContent.trim(), v.text);
  srcOf(el).innerHTML = cleanInner(el);
  markDirty();
}

// ================================================================ HTML, saved blocks, shared parts

function codeBox(title, value, onApply, hint = '') {
  const body = h(`<div style="display:flex;flex-direction:column;height:100%;gap:8px">${hint ? `<p class="hint">${hint}</p>` : ''}<textarea class="code-area" style="flex:1"></textarea></div>`);
  const area = body.querySelector('textarea');
  area.value = value;
  const m = modal({ title, body, size: 'full', actions: [{ label: 'Cancel' }, { label: 'Apply', kind: 'primary', onClick: () => onApply(area.value) }] });
  codeArea(area, () => m.el.querySelector('.btn-primary').click());
}

function editBlockHTML() {
  if (!sel) return;
  const id = sel.getAttribute(ID);
  codeBox('Edit HTML', cleanOuter(sel), text => {
    const tmp = src.createElement('template');
    tmp.innerHTML = text.trim();
    const nodes = [...tmp.content.childNodes];
    snapshot();
    const s = src.querySelector(`[${ID}="${id}"]`);
    nodes.forEach(n => n.nodeType === 1 && tagIds(n));
    s.replaceWith(...nodes);
    const first = nodes.find(n => n.nodeType === 1);
    sel = null;
    restore = null;
    markDirty(); render();
    if (first) frame.addEventListener('load', () => select(viewOf(first.getAttribute(ID))), { once: true });
  }, 'Change the HTML of this block. Scripts are kept but do not run in the editor.');
}

function editPageHTML() {
  codeBox('HTML of ' + pageAddress(pagePath), serialize(), text => {
    if (!/<html/i.test(text)) { toast('That is not a whole page', 'error'); return false; }
    snapshot();
    doctype = (text.match(/^\s*<!doctype[^>]*>/i) || [doctype])[0].trim();
    src = parse(text);
    markDirty(); render();
  }, 'The whole page. Everything here is saved as you write it.');
}

async function saveAsComponent() {
  if (!sel) return;
  const v = await formBox('Save as block', [
    { name: 'name', label: 'Name', value: (sel.querySelector('h1, h2, h3') || sel).textContent.trim().slice(0, 40) },
    { name: 'category', label: 'Group', value: 'Saved', hint: 'Blocks with the same group are listed together.' },
  ], { ok: 'Save block', intro: 'Your team can add it to any page from Add › Saved.' });
  if (!v || !v.name) return;
  try {
    await api('components', { method: 'POST', json: { name: v.name, category: v.category, html: cleanOuter(sel).replace(/\sdata-part="[^"]*"/, '') } });
    components = await api('components');
    toast('Saved as a block', 'ok');
  } catch (err) { fail(err); }
}

async function share(el) {
  if (refuseChange()) return;
  // A shared part needs a box that holds things: a picture or a line on its own can't be one
  if (/^(IMG|HR|BR|INPUT|SOURCE|EMBED|WBR|AREA|TRACK)$/.test(el.tagName)) { toast('Select the section or block around it to share it on every page', 'error'); return; }
  const guess = el.tagName === 'HEADER' ? 'header' : el.tagName === 'FOOTER' ? 'footer' : el.tagName === 'NAV' ? 'menu'
    : ((el.getAttribute('class') || '').split(/\s+/)[0] || el.tagName.toLowerCase());
  const v = await formBox('Share on every page', [{ name: 'name', label: 'Name of the shared part', value: guess.toLowerCase().replace(/[^a-z0-9]+/g, '-') }], {
    ok: 'Share', intro: 'A shared part is the same on every page that has it. When you change it here and save, every page with it changes too. New pages from a layout get it automatically.',
  });
  if (!v || !v.name) return;
  const name = v.name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  if (parts.some(p => p.name === name) && !await confirmBox(`Replace the shared ${name}?`, `A shared part called <strong>${esc(name)}</strong> exists. Saving makes this block the shared ${esc(name)} on every page that has it.`, { ok: 'Replace', danger: true })) return;
  if (src.querySelector(`[data-part="${name}"]`)) { toast(`This page already has a shared ${name}`, 'error'); return; }
  snapshot();
  setBoth(el, 'data-part', name);
  markDirty(); select(el);
  toast(`Shared as ${name}. Add it to other pages from Add › Shared.`, 'ok');
  setTimeout(async () => { parts = await api('parts').catch(() => parts); }, 3500);
}

function unshare(el) {
  if (refuseChange()) return;
  snapshot();
  setBoth(el, 'data-part', null);
  markDirty(); select(el);
  toast('This page keeps its own copy now');
}

// ================================================================ side panels

// Left: panels from the rail (Add, Layers, Pages, SEO, Links and plugin panels), sliding over the page so it never jumps.
// Right: the settings panel of the selected part, with plugin tabs (Style).
const PANELS = { add: [$('addBtn'), $('addPanel')], layers: [$('layersBtn'), $('layersPanel')], pages: [$('pagesBtn'), $('pagesPanel')],
  seo: [$('seoBtn'), $('seoPanel')], links: [$('linksBtn'), $('linksPanel')] };
const narrow = () => matchMedia('(max-width: 900px)').matches;
function openPanel(key, toggle = false) {
  if (inspectorTabs[key]) { if (toggle && inspectorTabOpen(key)) showInspector('element'); else showInspector(key, true); return; }
  if (!PANELS[key]) return;
  const [btn, panel] = PANELS[key];
  const open = toggle ? !panel.classList.contains('open') : true;
  for (const [b, p] of Object.values(PANELS)) { b.classList.remove('on'); b.setAttribute('aria-expanded', 'false'); p.classList.remove('open'); }
  btn.classList.toggle('on', open);
  btn.setAttribute('aria-expanded', String(open));
  $('pageBtn').setAttribute('aria-expanded', String(open && key === 'pages'));
  panel.classList.toggle('open', open);
  if (!open) insertHint = null;
  if (open && narrow()) hideInspectorSheet();
  if (open && key === 'add') { drawAdd(); setTimeout(revealInsert, 0); }
  if (open && key === 'layers') drawLayers();
  if (open && key === 'pages') drawPages();
  if (open && key === 'seo') refreshSeo();
  if (open && key === 'links') refreshLinks();
  if (open && pluginPanels[key]) safely(() => pluginPanels[key].render(pluginPanels[key].body, editorApi));
  if (open && !narrow() && ['add', 'layers', 'pages'].includes(key)) setTimeout(() => { const f = panel.querySelector('.ed__panel-head input[type=search]'); if (f && !panel.contains(document.activeElement)) f.focus({ preventScroll: true }); }, 0);
  setTimeout(place, 0);
}
// Escape closes an open side panel (not while a menu or popover is open).
function closeSidePanel() {
  if (document.querySelector('.menu, .ed-pop, .sel__pop')) return false;
  const hit = Object.entries(PANELS).find(([, [, p]]) => p.classList.contains('open'));
  if (!hit) { if (narrow() && !inspector.hidden) { setInspectorVisible(false, false); return true; } return false; }
  openPanel(hit[0], true);
  hit[1][0].focus();
  return true;
}
function wirePanel(key, btn, panel) {
  btn.addEventListener('click', () => { if (key === 'add') insertAfter = sel; openPanel(key, true); });
  panel.querySelector('[data-close]').onclick = () => { openPanel(key, true); btn.focus(); };
}
for (const [key, [btn, panel]] of Object.entries(PANELS)) wirePanel(key, btn, panel);
$('pageBtn').onclick = () => openPanel('pages', true);

// ---- the settings panel (right)
const inspector = $('inspector');
const inspectorTabs = {};                    // plugin panels shown as tabs here: id -> { render, body }
const inspectorSections = [];                // plugin sections in the Settings tab: { id, title, when(sel), render(body, sel, api) }
const INSPECTOR_PANELS = new Set(['design']);  // plugin panels about the selected part: tabs of the settings panel, not rail panels
const PANEL_ICON = { checks: 'check', grammar: 'spell', design: 'palette' };
let itab = 'element';
const INSP_KEY = 'cms-editor-settings-panel';
function setInspectorVisible(on, remember = true) {
  inspector.hidden = !on;
  $('inspectorBtn').setAttribute('aria-pressed', String(on));
  if (remember && !narrow()) localStorage.setItem(INSP_KEY, on ? '1' : '0');
  if (on) showInspector(itab);
  setTimeout(() => { place(); showWidth(); }, 0);
}
function showInspector(tab = itab, reveal = false) {
  if (reveal && inspector.hidden) {
    if (narrow()) for (const [b, p] of Object.values(PANELS)) { b.classList.remove('on'); p.classList.remove('open'); }
    itab = tab;
    setInspectorVisible(true, !narrow());
    return;
  }
  itab = tab === 'element' || inspectorTabs[tab] ? tab : 'element';
  inspector.querySelectorAll('[data-itab]').forEach(b => { const on = b.dataset.itab === itab; b.classList.toggle('on', on); b.setAttribute('aria-selected', String(on)); });
  inspector.querySelectorAll('[data-ipane]').forEach(p => p.classList.toggle('on', p.dataset.ipane === itab));
  if (inspector.hidden) return;
  if (itab === 'element') drawInspector();
  else { const t = inspectorTabs[itab]; safely(() => t.render(t.body, editorApi)); }
}
const inspectorTabOpen = id => !inspector.hidden && itab === id;
function hideInspectorSheet() { if (narrow() && !inspector.hidden) setInspectorVisible(false, false); }
inspector.querySelector('.ed-insp__tabs').addEventListener('click', e => { const b = e.target.closest('[data-itab]'); if (b) showInspector(b.dataset.itab); });
$('inspectorBtn').onclick = () => setInspectorVisible(inspector.hidden);
$('inspectorClose').onclick = () => setInspectorVisible(false);
{
  const v = localStorage.getItem(INSP_KEY);
  inspector.hidden = narrow() ? true : v == null ? innerWidth < 1100 : v !== '1';
  $('inspectorBtn').setAttribute('aria-pressed', String(!inspector.hidden));
}

const ICON = {
  heading: '<path d="M6 4v16M18 4v16M6 12h12"/>', text: '<path d="M4 6h16M4 11h16M4 16h10"/>',
  link: '<path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7"/><path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"/>',
  picture: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="m21 16-5-5-9 9"/>',
  video: '<rect x="3" y="5" width="14" height="14" rx="2"/><path d="m17 10 4-2v8l-4-2"/>',
  list: '<path d="M9 6h11M9 12h11M9 18h11"/><circle cx="4.5" cy="6" r=".8"/><circle cx="4.5" cy="12" r=".8"/><circle cx="4.5" cy="18" r=".8"/>',
  section: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18"/>', button: '<rect x="3" y="8" width="18" height="8" rx="4"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>', form: '<rect x="3" y="4" width="18" height="5" rx="1.5"/><rect x="3" y="12" width="18" height="5" rx="1.5"/>',
  quote: '<path d="M7 7h4v4c0 3-2 5-4 6M15 7h4v4c0 3-2 5-4 6"/>', box: '<rect x="4" y="4" width="16" height="16" rx="2"/>',
  shared: '<rect x="3" y="3" width="18" height="5" rx="1.5"/><rect x="3" y="16" width="18" height="5" rx="1.5"/><path d="M8 11h8"/>',
  up: '<path d="M12 19V5M6 11l6-6 6 6"/>', down: '<path d="M12 5v14M6 13l6 6 6-6"/>', dup: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
  copy: '<rect x="8" y="3" width="8" height="4" rx="1"/><path d="M16 5h2a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h2"/>',
  parent: '<path d="M9 14 4 9l5-5"/><path d="M4 9h9a7 7 0 0 1 7 7v4"/>', del: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/>',
  pointer: '<path d="m4 4 7 17 2.5-7.5L21 11 4 4Z"/>', bulb: '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-4 10.5c.7.7 1 1.5 1 2.5h6c0-1 .3-1.8 1-2.5A6 6 0 0 0 12 3Z"/>',
  page: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5Z"/><path d="M14 3v5h5"/>',
  pin: '<path d="M12 21s-6-5.5-6-11a6 6 0 0 1 12 0c0 5.5-6 11-6 11Z"/><circle cx="12" cy="10" r="2"/>', search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  chev: '<path d="m9 6 6 6-6 6"/>', grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  spark: '<path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6"/>',
  chart: '<path d="M4 20h16M7 20v-7M12 20V5M17 20v-10"/>',
  news: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 8h6M7 12h10M7 16h10"/>', help: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6V14M12 17h.01"/>',
  check: '<path d="M9 12l2 2 4-4"/><path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6l-8-3Z"/>', spell: '<path d="m3 16 4-11 4 11M4.5 12h5"/><path d="m13 15 3 3 5-6"/>',
  palette: '<circle cx="12" cy="12" r="9"/><circle cx="8" cy="10" r="1"/><circle cx="12" cy="7.5" r="1"/><circle cx="16" cy="10" r="1"/><path d="M12 21a2 2 0 0 1 0-4h2a3 3 0 0 0 3-3"/>',
  plug: '<path d="M9 2v6M15 2v6M6 8h12v3a6 6 0 0 1-12 0V8ZM12 17v5"/>',
};
const icon = k => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICON[k] || ICON.box}</svg>`;
function kindOf(el) {
  if (el.getAttribute('data-part')) return 'shared';
  const t = el.tagName;
  if (/^H[1-6]$/.test(t)) return 'heading';
  if (t === 'IMG' || t === 'PICTURE' || t === 'FIGURE') return 'picture';
  if (t === 'VIDEO' || t === 'IFRAME') return 'video';
  if (t === 'UL' || t === 'OL' || t === 'LI' || t === 'DL') return 'list';
  if (t === 'A') return el.matches('[class*="btn"], [class*="button"]') ? 'button' : 'link';
  if (t === 'BUTTON') return 'button';
  if (t === 'NAV') return 'menu';
  if (t === 'FORM') return 'form';
  if (t === 'BLOCKQUOTE') return 'quote';
  if (t === 'P' || t === 'SPAN' || t === 'LABEL' || t === 'SMALL') return 'text';
  if (/^(SECTION|HEADER|FOOTER|MAIN|ARTICLE|ASIDE)$/.test(t)) return 'section';
  return 'box';
}
// A short reminder of what an element says, for Layers and the settings panel.
function snippetOf(el) {
  const head = /^H[1-6]$/.test(el.tagName) ? el : el.querySelector('h1, h2, h3, h4');
  const text = ((head || el).textContent || '').replace(/\s+/g, ' ').trim();
  if (!text && el.tagName === 'IMG') return el.getAttribute('alt') || '';
  return text.length > 48 ? text.slice(0, 46) + '…' : text;
}

function drawInspector() {
  if (inspector.hidden || itab !== 'element') return;
  const body = $('inspBody');
  const forId = sel ? sel.getAttribute(ID) : '';
  // Someone typing in a field here for the same part: leave the panel as it is.
  if (body.dataset.for === forId && body.contains(document.activeElement) && document.activeElement.matches('input, textarea')) return;
  body.innerHTML = '';
  body.dataset.for = forId;
  if (!sel) { body.append(inspectorEmpty()); return; }
  const tagLine = `<${sel.tagName.toLowerCase()}${sel.id ? ` id="${sel.id}"` : ''}${sel.getAttribute('class') ? ` class="${(sel.getAttribute('class') || '').trim().split(/\s+/).slice(0, 3).join(' ')}"` : ''}>`;
  const head = h(`<div><div class="ed-insp__head"><span class="ed-insp__badge">${icon(kindOf(sel))}</span><div style="min-width:0"><div class="ed-insp__name"></div><div class="ed-insp__meta"></div></div></div>
    <div class="ed-insp__actions" role="toolbar" aria-label="Selected part">
      <button type="button" class="ed-icon" data-a="up" title="Move up (⌥↑)" aria-label="Move up">${icon('up')}</button>
      <button type="button" class="ed-icon" data-a="down" title="Move down (⌥↓)" aria-label="Move down">${icon('down')}</button>
      <button type="button" class="ed-icon" data-a="dup" title="Duplicate (⌘D)" aria-label="Duplicate">${icon('dup')}</button>
      <button type="button" class="ed-icon" data-a="copy" title="Copy (⌘C)" aria-label="Copy">${icon('copy')}</button>
      <button type="button" class="ed-icon" data-a="parent" title="Select what it sits in (Esc)" aria-label="Select what it sits in">${icon('parent')}</button>
      <button type="button" class="ed-icon ed-icon--danger" data-a="del" title="Delete (Del)" aria-label="Delete">${icon('del')}</button>
    </div></div>`);
  head.querySelector('.ed-insp__name').textContent = nameOf(sel);
  head.querySelector('.ed-insp__meta').textContent = snippetOf(sel) || tagLine;
  head.querySelector('.ed-insp__meta').title = tagLine;
  head.querySelector('[data-a="up"]').disabled = !prevBlock(sel);
  head.querySelector('[data-a="down"]').disabled = !nextBlock(sel);
  head.querySelector('[data-a="parent"]').disabled = !blockOf(sel.parentElement);
  head.querySelector('.ed-insp__actions').onclick = e => {
    const b = e.target.closest('[data-a]');
    if (!b) return;
    ({ up: moveUp, down: moveDown, dup: duplicate, copy: () => copyBlock(), parent: selectParent, del: remove })[b.dataset.a]();
  };
  body.append(head);
  const p = partOf(sel);
  if (p) body.append(h(`<p class="ed-insp__note">Part of the shared ${esc(p.getAttribute('data-part'))}: saving changes it on every page that has it.</p>`));

  const section = (title, ...nodes) => { const s = h(`<div class="ed-insp__sec"><h3>${esc(title)}</h3></div>`); s.append(...nodes); body.append(s); return s; };

  for (const s of inspectorSections) {
    if (s.when && !safely(() => s.when(sel))) continue;
    const box = h('<div></div>');
    section(s.title, box);
    safely(() => s.render(box, sel, editorApi));
  }

  const a = linkOf(sel);
  if (a && srcOf(a)) {
    const f = h(`<div><div class="field"><label for="insp-href">Goes to</label><input id="insp-href" class="input" type="text" list="pageUrls" placeholder="/pricing or https://…" autocomplete="off"></div>
      <label class="check hint" style="margin-top:8px"><input type="checkbox" id="insp-nt"> Open in a new tab</label></div>`);
    const url = f.querySelector('#insp-href'), nt = f.querySelector('#insp-nt');
    url.value = srcOf(a).getAttribute('href') || '';
    nt.checked = a.getAttribute('target') === '_blank';
    url.addEventListener('input', () => { editedField(url); setBoth(a, 'href', url.value.trim()); markDirty(); refreshLinks(); });
    nt.addEventListener('change', () => {
      snapshot();
      if (nt.checked) { setBoth(a, 'target', '_blank'); setBoth(a, 'rel', 'noopener'); }
      else { setBoth(a, 'target', null); if (/^\s*noopener\s*(noreferrer)?\s*$/.test(a.getAttribute('rel') || '')) setBoth(a, 'rel', null); }
      markDirty();
    });
    section('Link', f);
  }

  const m = mediaOf(sel);
  if (m && m.tagName === 'IMG' && srcOf(m)) {
    const f = h(`<div style="display:grid;gap:10px"><div class="ed-insp__pic"><img alt=""><div class="row"><button type="button" class="btn btn-sm" data-pic>Replace…</button></div></div>
      <div class="field"><label for="insp-alt">Description</label><textarea id="insp-alt" class="input" rows="2" placeholder="What the picture shows"></textarea>
      <span class="hint">Read aloud by screen readers and used by Google. Leave empty if it is only decoration.</span></div></div>`);
    f.querySelector('img').src = m.currentSrc || m.src;
    const alt = f.querySelector('#insp-alt');
    alt.value = srcOf(m).getAttribute('alt') || '';
    alt.addEventListener('input', () => { editedField(alt); setBoth(m, 'alt', alt.value); markDirty(); });
    f.querySelector('[data-pic]').onclick = () => editPicture(m);
    section('Picture', f);
  } else if (m && m.tagName === 'VIDEO') {
    const b = h('<button type="button" class="btn btn-sm">Change video…</button>');
    b.onclick = () => editVideo(m);
    section('Video', b);
  } else if (bgOf(sel)) {
    const b = h('<button type="button" class="btn btn-sm">Change background picture…</button>');
    b.onclick = () => editBackground(bgOf(sel));
    section('Background', b);
  }

  const tools = toolButtons.filter(b => !(b.id === 'style' && inspectorTabs.design) && (!b.when || safely(() => b.when(sel))));
  const more = h('<div class="ed-insp__list"></div>');
  for (const t of tools) {
    const b = h(`<button type="button" class="btn btn-sm btn-ghost">${t.html || esc(t.label)}</button>`);
    b.title = t.title || t.label;
    b.onclick = () => Promise.resolve(t.onClick(sel, editorApi)).catch(fail);
    more.append(b);
  }
  const core = [
    ['Edit HTML', editBlockHTML],
    ['Save as block…', saveAsComponent],
    sel.getAttribute('data-part') ? ['Stop sharing on this page', () => unshare(sel)] : (!p ? ['Share on every page…', () => share(sel)] : null),
  ].filter(Boolean);
  for (const [label, fn] of core) { const b = h('<button type="button" class="btn btn-sm btn-ghost"></button>'); b.textContent = label; b.onclick = fn; more.append(b); }
  section('More', more);
}

function inspectorEmpty() {
  const count = sel_ => src ? src.body.querySelectorAll(sel_).length : 0;
  const box = h(`<div>
    <div class="ed-insp__empty">${icon('pointer')}<strong>Select something on the page</strong><span>Click a heading, a picture, a button or a section to change it here.</span></div>
    <h3>This page</h3>
    <ul class="ed-insp__facts">
      <li><span>Title</span><span data-f="title"></span></li>
      <li><span>Address</span><span data-f="addr"></span></li>
      <li><span>Sections</span><span>${count('section, header, footer')}</span></li>
      <li><span>Links</span><span>${count('a[href]')}</span></li>
      <li><span>Pictures</span><span>${count('img')}</span></li>
    </ul>
    <div class="row" style="margin-top:12px"><button type="button" class="btn btn-sm" data-go="seo">SEO and sharing</button><button type="button" class="btn btn-sm" data-go="layers">Layers</button></div>
    <h3>Good to know</h3>
    <ul class="ed-insp__tips">
      <li>${icon('text')}<span>Type straight into any text on the page.</span></li>
      <li>${icon('palette')}<span>Select words to change their colour, font and size.</span></li>
      <li>${icon('picture')}<span>Double-click a picture to replace it.</span></li>
      <li>${icon('bulb')}<span>Press <span class="ed-kbd">?</span> for keyboard shortcuts.</span></li>
    </ul></div>`);
  box.querySelector('[data-f="title"]').textContent = (src && src.title) || 'No title';
  box.querySelector('[data-f="addr"]').textContent = pageAddress(pagePath);
  box.querySelectorAll('[data-go]').forEach(b => { b.onclick = () => openPanel(b.dataset.go); });
  return box;
}

// ---- breadcrumbs under the page: where the selected part sits
function drawCrumbs() {
  const box = $('crumbs');
  box.innerHTML = '';
  if (!sel) {
    box.append(h('<span class="ed-crumbs__hint">Click anything on the page to select it. Double-click a picture to replace it. Press ? for shortcuts.</span>'));
    return;
  }
  const chain = [...ancestorsOf(sel).reverse(), sel];
  const shown = chain.length > 6 ? chain.slice(-6) : chain;
  if (shown.length < chain.length) box.append(h('<span class="ed-crumbs__sep">…</span>'));
  shown.forEach((el, i) => {
    if (i || shown.length < chain.length) box.append(h('<span class="ed-crumbs__sep" aria-hidden="true">›</span>'));
    const b = h('<button type="button"></button>');
    b.textContent = nameOf(el);
    if (el === sel) b.setAttribute('aria-current', 'true');
    b.onclick = () => { select(el); el.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); setTimeout(place, 350); };
    b.onmouseenter = () => { if (el !== sel && ui) { boxTo(ui.hover, el); ui.hoverTag.textContent = nameOf(el); } };
    b.onmouseleave = () => { if (ui) ui.hover.style.display = 'none'; };
    box.append(b);
  });
  box.scrollLeft = box.scrollWidth;
}

// ---- Layers: the page as a tree (editor-layers.js)
const layers = setupLayers({
  ID, SHOWN, get doc() { return doc; }, get src() { return src; }, get sel() { return sel; }, get ui() { return ui; }, get page() { return pagePath; },
  select, srcOf, viewOf, blockOf, snapshot, markDirty, place, boxTo, tagIds, uniqueIds, prepareView, markEditable, revealHidden, refreshLinks,
  headStyle, setBoth, setAttr: (el, a, v) => setAttr(el, a, v), undo: () => undo(), isSectionLike, copyBlock, pasteBlock, hasClip: () => !!clip(),
  saveAsComponent, share, unshare, showHidden: on => setShowHidden(on),
  aiAction: () => { const b = toolButtons.find(x => x.id === 'ai'); return b && (!b.when || safely(() => b.when(sel))) ? el => b.onClick(el, editorApi) : null; },
});
const scheduleLayers = () => layers.schedule();
const drawLayers = () => layers.draw();
const markLayer = () => layers.mark();

// ---- Pages: every page of the site, by title and address
function drawPages() {
  const q = $('pageFilter').value.trim().toLowerCase();
  const list = $('pageList');
  list.innerHTML = '';
  const shown = pages.filter(p => !q || `${p.title} ${pageAddress(p.path)}`.toLowerCase().includes(q))
    .sort((a, b) => (pageSlug(a.path) === '' ? -1 : pageSlug(b.path) === '' ? 1 : pageAddress(a.path).localeCompare(pageAddress(b.path))));
  if (!shown.length) list.append(h(`<div class="ed-empty">${pages.length ? 'No page matches.' : 'Loading the pages…'}</div>`));
  for (const p of shown) {
    const here = p.path === pagePath;
    const changed = p.status && p.status !== 'published';
    const a = h(`<a class="ed-pagerow${here ? ' on' : ''}" role="listitem" href="${esc(editUrl(p.path))}">${icon('page')}
      <span class="ed-pagerow__text"><span class="ed-pagerow__title"></span><span class="ed-pagerow__addr"></span></span>
      ${here ? '<span class="badge badge-brand">Open</span>' : changed ? `<span class="badge badge-warn" title="Changed since the last publish">${p.status === 'added' || p.status === 'new' ? 'New' : 'Changed'}</span>` : ''}</a>`);
    a.querySelector('.ed-pagerow__title').textContent = p.title || pageAddress(p.path);
    a.querySelector('.ed-pagerow__addr').textContent = pageAddress(p.path);
    if (here) a.setAttribute('aria-current', 'page');
    a.addEventListener('click', async e => {
      if (e.metaKey || e.ctrlKey || e.shiftKey) return;
      e.preventDefault();
      if (here) { openPanel('pages', true); return; }
      if (dirty || saving) { setStatus('Saving…'); if (!await save()) return; }
      location.href = editUrl(p.path);
    });
    list.append(a);
  }
}
$('pageFilter').addEventListener('input', drawPages);

// ---- keyboard shortcuts
function keysSheet() {
  const mac = /Mac|iPhone|iPad/.test(navigator.platform);
  const k = s => s.split(' ').map(x => `<span class="ed-kbd">${esc(x.replace('Mod', mac ? '⌘' : 'Ctrl').replace('Alt', mac ? '⌥' : 'Alt').replace('Shift', mac ? '⇧' : 'Shift'))}</span>`).join('');
  const rows = [
    ['Saving and history'], ['Save now', 'Mod S'], ['Undo', 'Mod Z'], ['Redo', 'Mod Shift Z'],
    ['The selected part'], ['Select what it sits in', 'Esc'], ['Move up / down', 'Alt ↑'], ['Duplicate', 'Mod D'], ['Copy / cut / paste', 'Mod C'], ['Delete', 'Del'],
    ['Text'], ['Bold', 'Mod B'], ['Italic', 'Mod I'], ['Underline', 'Mod U'], ['Link', 'Mod K'], ['New line', 'Enter'],
    ['Panels'], ['Add to the page', '/'], ['Close a panel', 'Esc'], ['These shortcuts', '?'], ['Edit a link or picture on the page', 'Alt Click'],
  ];
  const box = h('<div class="ed-keys"></div>');
  for (const [label, keys] of rows) box.append(keys ? h(`<div class="ed-keys__row"><span>${esc(label)}</span><span>${k(keys)}</span></div>`) : h(`<h3>${esc(label)}</h3>`));
  modal({ title: 'Keyboard shortcuts', body: box, size: 'wide' });
}
$('helpBtn').onclick = keysSheet;

// ---- Add panel: categories on the left, real previews on the right, one search across everything, and a line on the
// page that shows where new content goes (it follows the card under the pointer).
let addTab = 'blocks';
const addBody = document.querySelector('.addBody'), addSearch = document.querySelector('.addSearch');
const ADD_GROUP = { library: 'ready', blocks: 'ready', ai: 'create', html: 'create' };
const ADD_ICON = { library: 'grid', ai: 'spark', blog: 'news', 'cms-forms': 'form', 'cms-faq': 'help', 'cms-visuals': 'chart' };
function pickAddTab(id) {
  addTab = id;
  addSearch.value = '';
  document.querySelectorAll('#addPanel .tab').forEach(x => { const on = x.dataset.tab === id; x.classList.toggle('on', on); x.setAttribute('aria-selected', String(on)); });
  drawAdd();
  addBody.scrollTop = 0;
}
document.querySelector('#addPanel .tabs').addEventListener('click', e => { const b = e.target.closest('.tab'); if (b) pickAddTab(b.dataset.tab); });
document.querySelector('#addPanel .tabs').addEventListener('keydown', e => {
  if (!['ArrowDown', 'ArrowUp', 'ArrowLeft', 'ArrowRight'].includes(e.key)) return;
  const all = [...document.querySelectorAll('#addPanel .tab')], i = all.indexOf(document.activeElement);
  if (i < 0) return;
  e.preventDefault();
  const next = all[(i + (e.key === 'ArrowDown' || e.key === 'ArrowRight' ? 1 : all.length - 1)) % all.length];
  next.focus(); pickAddTab(next.dataset.tab);
});
let addSearchTimer = 0;
addSearch.addEventListener('input', () => { clearTimeout(addSearchTimer); addSearchTimer = setTimeout(drawAdd, 120); });
addSearch.addEventListener('keydown', e => { if (e.key === 'Escape' && addSearch.value) { e.stopPropagation(); addSearch.value = ''; drawAdd(); } });

function describeInsertPoint() {
  const where = document.querySelector('.addWhere');
  const target = insertAfter && insertAfter.isConnected && doc && insertAfter.ownerDocument === doc ? insertAfter : null;
  where.innerHTML = `${icon('pin')}<span class="ed-where__text">${target
    ? `Goes after <strong></strong>, where the line is on the page. Click another part to move it.`
    : 'Goes at the <strong>end of the page</strong>. Click a part of the page to add after it.'}</span>${target ? '<button type="button" class="link" data-end>At the end</button>' : ''}`;
  if (target) where.querySelector('strong').textContent = nameOf(target);
  const end = where.querySelector('[data-end]');
  if (end) end.onclick = () => { select(null); insertAfter = null; describeInsertPoint(); place(); revealInsert(); };
  placeInsert();
}

// Previews are drawn at full width and scaled to the card.
const thumbFit = new ResizeObserver(() => fitThumbs());
thumbFit.observe(addBody);
function fitThumbs() {
  for (const t of addBody.querySelectorAll('.thumb')) {
    const f = t.querySelector('.thumb__frame'), w = f && f.clientWidth;
    if (w) t.style.setProperty('--thumb-scale', String(w / (t.classList.contains('thumb--small') ? 520 : 1280)));
  }
}
function addCard(it, onPick = () => insertHTML(it.html)) {
  const t = thumb(it, stylesHead, PREFIX + pageDir);
  t.setAttribute('aria-label', `Add ${it.name}${it.description ? `: ${it.description}` : ''}`);
  t.onclick = onPick;
  const hint = () => { insertHint = it.html; placeInsert(); };
  const unhint = () => { insertHint = null; placeInsert(); };
  t.addEventListener('mouseenter', hint); t.addEventListener('focus', hint);
  t.addEventListener('mouseleave', unhint); t.addEventListener('blur', unhint);
  return t;
}
const addGrid = items => { const g = h('<div class="thumbs"></div>'); for (const it of items) g.append(it instanceof Element ? it : addCard(it)); return g; };
const addEmpty = (title, text, ico = 'search') => h(`<div class="ed-empty">${icon(ico)}<strong>${esc(title)}</strong><span>${text}</span></div>`);
const partCard = (p, here) => {
  const t = addCard({ name: p.name, description: `Shared on ${p.pages.length} page${p.pages.length === 1 ? '' : 's'}`, html: p.html });
  if (here.has(p.name)) { t.disabled = true; t.title = 'Already on this page'; }
  return t;
};
function addCounts() {
  const n = { blocks: (tpl.blocks || []).length, saved: components.length, parts: parts.length };
  for (const [id, c] of Object.entries(n)) {
    const b = document.querySelector(`#addPanel .tab[data-tab="${id}"]`);
    if (!b) continue;
    let s = b.querySelector('.ed-add__count');
    if (!s) { s = h('<span class="ed-add__count"></span>'); b.append(s); }
    s.textContent = c ? String(c) : '';
  }
}

function drawAdd() {
  if (sel) insertAfter = sel;
  describeInsertPoint();
  addCounts();
  insertHint = null;
  const q = addSearch.value.trim().toLowerCase();
  addBody.innerHTML = '';
  const match = x => !q || `${x.name} ${x.category || ''} ${x.description || ''}`.toLowerCase().includes(q);
  const here = new Set([...src.querySelectorAll('[data-part]')].map(e => e.getAttribute('data-part')));
  if (q) {                                           // one search across every kind of thing that can be added
    const groups = [
      ['Theme blocks', (tpl.blocks || []).filter(match).map(it => addCard(it))],
      ['Saved blocks', components.filter(match).map(it => addCard(it))],
      ['Shared parts', parts.filter(match).map(p => partCard(p, here))],
      ...addTabs.filter(t => t.items).map(t => [t.label, (safely(() => t.items(editorApi)) || []).filter(match).map(it => addCard(it))]),
    ].filter(([, list]) => list.length);
    const total = groups.reduce((n, [, l]) => n + l.length, 0);
    addBody.append(h(`<div class="ed-results__head"><strong>${total ? `${total} result${total === 1 ? '' : 's'}` : 'No results'}</strong><span class="hint">for “${esc(q)}”</span></div>`));
    for (const [label, list] of groups) addBody.append(h(`<div class="cat">${esc(label)}</div>`), addGrid(list));
    if (!total) addBody.append(addEmpty('Nothing matches', 'Try another word, or look in the places below.'));
    const also = addTabs.filter(t => t.render);
    if (also.length) {
      const box = h('<div class="ed-also"><span class="hint">Also look in</span></div>');
      for (const t of also) {
        const b = h(`<button type="button" class="btn btn-sm">${icon(ADD_ICON[t.id] || 'plug')}<span></span></button>`);
        b.querySelector('span').textContent = `${t.label}: “${addSearch.value.trim()}”`;
        b.onclick = () => { const query = addSearch.value.trim(); pickAddTab(t.id); forwardSearch(query); };
        box.append(b);
      }
      addBody.append(box);
    }
    requestAnimationFrame(fitThumbs);
    return;
  }
  const pluginTab = addTabs.find(x => x.id === addTab);
  if (pluginTab) {
    if (pluginTab.render) { safely(() => pluginTab.render(addBody, editorApi)); requestAnimationFrame(fitThumbs); return; }
    const list = safely(() => pluginTab.items(editorApi)) || [];
    if (!list.length) addBody.append(addEmpty('Nothing here yet', '', 'box'));
    for (const [cat, items] of groupBy(list, 'category')) addBody.append(h(`<div class="cat">${esc(cat)}</div>`), addGrid(items));
  } else if (addTab === 'blocks') {
    const list = tpl.blocks || [];
    if (!list.length) addBody.append(addEmpty('This theme has no blocks', 'Use the Library for ready-made sections, or paste HTML.', 'grid'));
    for (const [cat, items] of groupBy(list, 'category')) addBody.append(h(`<div class="cat">${esc(cat)}</div>`), addGrid(items));
  } else if (addTab === 'saved') {
    if (!components.length) addBody.append(addEmpty('No saved blocks yet', 'Select a section on any page, then ••• › Save as block. Your team can add it anywhere.', 'copy'));
    for (const [cat, items] of groupBy(components, 'category')) addBody.append(h(`<div class="cat">${esc(cat)}</div>`), addGrid(items));
  } else if (addTab === 'parts') {
    if (!parts.length) addBody.append(addEmpty('No shared parts yet', 'Select a header, footer or any part, then ••• › Share on every page.', 'shared'));
    else addBody.append(h('<p class="hint" style="margin-bottom:12px">The same on every page that has them. Change one and save: every page changes.</p>'), addGrid(parts.map(p => partCard(p, here))));
  } else if (addTab === 'clip') {
    const c = clip();
    if (!c) addBody.append(addEmpty('Nothing copied', 'Select a part and press ⌘C, on this page or any other. It waits here.', 'copy'));
    else {
      addBody.append(h(`<p class="hint" style="margin-bottom:12px">Copied from ${esc(pageAddress(c.from))} ${ago(c.time)}</p>`));
      addBody.append(addGrid([addCard({ name: c.name, html: c.html }, pasteBlock)]));
    }
  } else {
    const box = h(`<div><p class="hint" style="margin-bottom:10px">Paste an embed code (a video, a map, a booking widget), a form, or a section of HTML.</p>
      <textarea class="code-area" style="min-height:260px" aria-label="HTML to add" placeholder="<iframe src=&quot;https://…&quot;></iframe>"></textarea><button type="button" class="btn btn-primary" style="margin-top:10px">Add to the page</button></div>`);
    codeArea(box.querySelector('textarea'));
    box.querySelector('button').onclick = () => { const v = box.querySelector('textarea').value; if (v.trim()) insertHTML(v); };
    addBody.append(box);
  }
  requestAnimationFrame(fitThumbs);
}
// A search started in the Add panel carries on in a tab that has its own search box (the Library).
function forwardSearch(query) {
  if (!query) return;
  let tries = 0;
  const go = () => {
    const box = addBody.querySelector('input[type=search]');
    if (box) { box.value = query; box.dispatchEvent(new Event('input', { bubbles: true })); box.focus(); return; }
    if (++tries < 12) setTimeout(go, 100);
  };
  go();
}

// ---- SEO panel
function headTag(selector, make, attr) {
  return {
    get: () => { const el = src.head.querySelector(selector); return el ? el.getAttribute(attr) || '' : ''; },
    set: v => {
      let el = src.head.querySelector(selector);
      if (!v.trim()) { if (el) el.remove(); return; }
      if (!el) {
        el = make(); tagIds(el);
        const anchor = [...src.head.querySelectorAll('title, meta, link[rel="canonical"]')].pop() || src.head.firstElementChild;
        anchor ? anchor.after(src.createTextNode('\n'), el) : src.head.append(el);
      }
      el.setAttribute(attr, v);
    },
  };
}
const meta = (kind, name) => headTag(`meta[${kind}="${name}"]`, () => { const m = src.createElement('meta'); m.setAttribute(kind, name); return m; }, 'content');
const canonical = headTag('link[rel="canonical"]', () => { const l = src.createElement('link'); l.rel = 'canonical'; return l; }, 'href');
const robots = meta('name', 'robots');
const liveBase = () => (me && me.settings && me.settings.liveUrl) || '';
const pageUrl = () => pageAddress(pagePath);

const SEO = [
  { group: 'Search results' },
  { label: 'Title', max: 60, get: () => src.title, set: v => { src.title = v; }, note: 'The blue link in Google and the browser tab. Aim for 50 to 60 characters.' },
  { label: 'Description', area: true, max: 160, ...meta('name', 'description'), note: 'The grey text under the link. Aim for 120 to 160 characters.' },
  { label: 'Canonical address', ...canonical, placeholderFn: () => liveBase() ? liveBase() + pageUrl() : 'https://www.example.com' + pageUrl(), note: 'The one true address of this page, so Google does not count copies.' },
  { label: 'Hide this page from Google', check: true, get: () => /noindex/i.test(robots.get()), set: on => robots.set(on ? 'noindex, nofollow' : '') },
  { label: 'Language', get: () => src.documentElement.lang, set: v => { src.documentElement.lang = v; }, placeholder: 'en', note: 'en, en-GB, de, …' },
  { group: 'When shared on LinkedIn, Slack, X', share: true },
  { label: 'Share title', ...meta('property', 'og:title'), fallback: () => src.title, max: 70 },
  { label: 'Share description', area: true, ...meta('property', 'og:description'), max: 200, fallback: () => meta('name', 'description').get() },
  { label: 'Share picture', ...meta('property', 'og:image'), pick: true, placeholder: 'https://…/share.png', note: '1200 by 630 pixels.' },
  { label: 'Card size on X', select: [['', 'Not set'], ['summary_large_image', 'Large picture'], ['summary', 'Small picture']], ...meta('name', 'twitter:card') },
];
const seoInputs = [];
let fieldTyping = null;
const editedField = input => { if (fieldTyping !== input) { snapshot(); fieldTyping = input; } };
document.addEventListener('focusout', () => { fieldTyping = null; });
(function buildSeo() {
  const box = $('seoFields');
  for (const f of SEO) {
    if (f.group) {
      box.append(h(`<h3>${esc(f.group)}</h3>`));
      if (f.share) box.append(h('<div class="share"><img class="share__img" id="shImg" alt=""><div class="share__body"><div class="share__site" id="shSite"></div><div class="share__title" id="shTitle"></div><div class="share__desc" id="shDesc"></div></div></div>'));
      continue;
    }
    let wrap, input;
    if (f.check) {
      wrap = h(`<div class="field"><label class="check" style="font-weight:600"><input type="checkbox"> ${esc(f.label)}</label></div>`);
      input = wrap.querySelector('input');
      input.onchange = () => { snapshot(); f.set(input.checked); markDirty(); updatePreviews(); };
    } else {
      wrap = h(`<div class="field"><label><span>${esc(f.label)}</span>${f.max ? '<span class="count"></span>' : ''}</label></div>`);
      if (f.select) { input = h('<select></select>'); f.select.forEach(([v, t]) => input.add(new Option(t, v))); }
      else { input = h(f.area ? '<textarea></textarea>' : '<input type="text">'); }
      if (f.placeholder) input.placeholder = f.placeholder;
      if (f.pick) {
        const row = h('<div class="row"></div>');
        input.classList.add('grow');
        const b = h('<button type="button" class="btn btn-sm">Choose</button>');
        b.onclick = async () => {
          const m = await pickMedia({ kind: 'image', title: 'Picture shown when the page is shared' });
          if (!m) return;
          input.value = (liveBase() || '') + m.url;
          input.dispatchEvent(new Event('input'));
        };
        row.append(input, b); wrap.append(row);
      } else wrap.append(input);
      input.addEventListener(f.select ? 'change' : 'input', () => { editedField(input); f.set(input.value); markDirty(); updatePreviews(); });
    }
    if (f.note) wrap.append(h(`<span class="hint">${esc(f.note)}</span>`));
    box.append(wrap);
    seoInputs.push({ f, input, count: wrap.querySelector('.count') });
  }
})();
function refreshSeo() {
  if (!src) return;
  for (const { f, input } of seoInputs) {
    if (input === document.activeElement) continue;
    if (f.check) input.checked = f.get(); else input.value = f.get();
    if (f.placeholderFn) input.placeholder = f.placeholderFn();
  }
  updatePreviews();
}
function updatePreviews() {
  for (const { f, input, count } of seoInputs) {
    if (f.fallback) input.placeholder = f.fallback() || '';
    if (count) { const n = (input.value || input.placeholder || '').length; count.textContent = `${n} / ${f.max}`; count.classList.toggle('over', n > f.max); }
  }
  const desc = meta('name', 'description').get();
  const url = canonical.get() || (liveBase() || 'https://www.example.com') + pageUrl();
  $('pvUrl').textContent = url.replace(/^https?:\/\//, '').replace(/\/$/, '').replace(/\//g, ' › ');
  const over = $('seoPanel').dataset;              // Search & AI's title and description win when the page is published
  $('pvTitle').textContent = over.title || src.title || '(no title)';
  $('pvDesc').textContent = over.desc || desc || '(no description: Google picks some text from the page)';
  const img = meta('property', 'og:image').get();
  $('shImg').src = img ? (img.startsWith('/') ? PREFIX + img.slice(1) : img.replace(liveBase(), PREFIX.slice(0, -1))) : '';
  $('shImg').style.visibility = img ? 'visible' : 'hidden';
  $('shSite').textContent = url.replace(/^https?:\/\//, '').split('/')[0];
  $('shTitle').textContent = meta('property', 'og:title').get() || src.title;
  $('shDesc').textContent = meta('property', 'og:description').get() || desc;
}

// ---- Links panel
function whereIs(a) {
  const p = a.closest('[data-part]');
  if (p) return `Shared ${p.getAttribute('data-part')}${a.closest('[hidden]') ? ' (tick Hidden parts to see it)' : ''}`;
  if (a.closest('footer')) return 'Footer';
  if (a.closest('[hidden]')) return 'Hidden (tick Hidden parts to see it)';
  if (a.closest('header')) return 'Header';
  const sec = a.closest('section, article');
  if (sec) { const hd = sec.querySelector('h1, h2, h3'); return 'Section · ' + (hd ? hd.textContent.trim().slice(0, 40) : (sec.getAttribute('class') || '').split(' ')[0] || 'page'); }
  return 'Page';
}
// A link's words as people read them: "Feedback Collect what…" when a title and a line sit in separate elements, never "FeedbackCollect…".
const INLINE_TAGS = /^(STRONG|EM|B|I|U|S|CODE|SMALL|MARK|SUB|SUP|ABBR|TIME|BR|A)$/;
function linkWords(a) {
  const w = a.ownerDocument.createTreeWalker(a, NodeFilter.SHOW_TEXT);
  let out = '', prev = null;
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    if (!n.data.trim()) { out += ' '; continue; }
    if (prev && prev.parentNode !== n.parentNode && !INLINE_TAGS.test(n.parentNode.nodeName) && !INLINE_TAGS.test(prev.parentNode.nodeName)) out += ' ';
    out += n.data; prev = n;
  }
  return out.replace(/\s+/g, ' ').trim();
}
function refreshLinks() {
  if (!src || !$('linksPanel').classList.contains('open')) return;
  const q = $('linkFilter').value.trim().toLowerCase();
  const list = $('linkList');
  list.innerHTML = '';
  let shown = 0;
  for (const a of src.body.querySelectorAll('a[href]')) {
    const labelled = a.querySelector('[aria-label]');
    const text = linkWords(a) || a.getAttribute('aria-label') || (labelled && labelled.getAttribute('aria-label')) || '(icon)';
    const href = a.getAttribute('href');
    if (q && !(text + ' ' + href).toLowerCase().includes(q)) continue;
    shown++;
    const row = h(`<div class="link-row"><div class="link-row__text"></div><div class="link-row__where"></div><input class="input mono" type="text" list="pageUrls">
      <label class="check hint" style="margin-top:4px"><input type="checkbox"> Opens in a new tab</label></div>`);
    row.querySelector('.link-row__text').textContent = text;
    row.querySelector('.link-row__where').textContent = whereIs(a);
    const hrefIn = row.querySelector('input[type=text]'), nt = row.querySelector('input[type=checkbox]');
    hrefIn.value = href;
    nt.checked = a.getAttribute('target') === '_blank';
    const id = a.getAttribute(ID);
    hrefIn.addEventListener('focus', () => reveal(id));
    hrefIn.addEventListener('input', () => {
      editedField(hrefIn);
      a.setAttribute('href', hrefIn.value);
      const v = viewOf(id); if (v) { v.setAttribute('href', hrefIn.value); previewize(v); }
      markDirty();
    });
    nt.addEventListener('change', () => {
      snapshot();
      const v = viewOf(id);
      for (const el of [a, v].filter(Boolean)) {
        if (nt.checked) { el.setAttribute('target', '_blank'); el.setAttribute('rel', 'noopener'); }
        else { el.removeAttribute('target'); if (/^\s*noopener\s*(noreferrer)?\s*$/.test(el.getAttribute('rel') || '')) el.removeAttribute('rel'); }
      }
      markDirty();
    });
    list.append(row);
  }
  if (!shown) list.innerHTML = '<p class="hint" style="margin-top:10px">No links match.</p>';
}
$('linkFilter').addEventListener('input', refreshLinks);
function reveal(id) {
  const v = viewOf(id);
  if (!v) return;
  const r = v.getBoundingClientRect();
  if (!r.width && !r.height) return;
  v.scrollIntoView({ block: 'center', behavior: 'smooth' });
  select(blockOf(v));
  setTimeout(place, 400);
}
$('replBtn').onclick = () => {
  const find = $('findText').value, repl = $('replText').value;
  if (!find) return;
  const hits = [...src.body.querySelectorAll('a[href]')].filter(a => a.getAttribute('href').includes(find));
  if (!hits.length) { $('replNote').textContent = `No link contains "${find}".`; return; }
  snapshot();
  for (const a of hits) {
    const v = a.getAttribute('href').split(find).join(repl);
    a.setAttribute('href', v);
    const view = viewOf(a.getAttribute(ID)); if (view) { view.setAttribute('href', v); previewize(view); }
  }
  $('replNote').textContent = `Changed ${hits.length} link${hits.length === 1 ? '' : 's'}. Undo puts them back.`;
  markDirty(); refreshLinks();
};

// ================================================================ top bar

const setShowHidden = on => {
  $('showHidden').checked = on;
  if (doc) doc.documentElement.classList.toggle('cms-show-hidden', on);
  layers.viewCss();
  place(); scheduleLayers();
};
$('showHidden').onchange = () => setShowHidden($('showHidden').checked);
const DEVICE_NAMES = { '': 'Desktop', tablet: 'Tablet', mobile: 'Phone' };
function showWidth() {
  const w = frame.clientWidth;
  $('widthLabel').textContent = w ? `${w} px` : '';
}
function setDevice(device) {
  document.querySelectorAll('[data-device]').forEach(x => { const on = x.dataset.device === device; x.classList.toggle('on', on); x.setAttribute('aria-pressed', String(on)); });
  stage.className = 'ed__stage ' + device;
  setTimeout(() => { place(); showWidth(); }, 260);
}
document.querySelectorAll('[data-device]').forEach(b => b.onclick = () => setDevice(b.dataset.device));
let resizing = 0;
addEventListener('resize', () => { clearTimeout(resizing); resizing = setTimeout(() => { showWidth(); place(); }, 120); });

async function openHistory() {
  if (dirty) await save();
  historyBox(pagePath, text => {
    doctype = (text.match(/^\s*<!doctype[^>]*>/i) || [doctype])[0].trim();
    src = parse(text); undoStack = []; redoStack = []; syncHistoryButtons();
    dirty = false; render();
  }, { title: `History of ${pageAddress(pagePath)}` });
}
function openMedia() {
  const box = h('<div></div>');
  modal({ title: 'Media library', body: box, size: 'full' });
  mediaView(box);
}
$('mediaBtn').onclick = openMedia;
$('moreBtn').onclick = () => {
  const device = stage.classList.contains('mobile') ? 'mobile' : stage.classList.contains('tablet') ? 'tablet' : '';
  const hiddenOn = $('showHidden').checked;
  popMenu($('moreBtn'), [
    { label: 'HTML of this page', onClick: editPageHTML },
    { label: 'History of this page', onClick: openHistory },
    { label: 'Media library', onClick: openMedia },
    '-',
    ...(narrow() ? [
      ...Object.entries(DEVICE_NAMES).map(([k, l]) => ({ label: `${k === device ? '✓ ' : ''}${l} width`, onClick: () => document.querySelector(`[data-device="${k}"]`).click() })),
      { label: hiddenOn ? 'Hide hidden parts' : 'Show hidden parts', onClick: () => setShowHidden(!hiddenOn) },
      '-',
    ] : [{ label: inspector.hidden ? 'Show the settings panel' : 'Hide the settings panel', onClick: () => setInspectorVisible(inspector.hidden) }]),
    { label: 'Keyboard shortcuts', kbd: '?', onClick: keysSheet },
    { label: 'All pages', onClick: () => { location.href = '/admin/pages'; } },
  ]);
};
const firstEnv = () => (me && me.environments && me.environments[0]) || { id: 'production', name: 'Production' };
const staged = () => firstEnv().id !== 'production';
$('publishBtn').onclick = async () => {
  if (dirty || saving) await save();
  $('publishBtn').disabled = true;
  try { await publishDialog(me, { note: `From the editor: ${pageAddress(pagePath)}`, page: pagePath }); }
  catch (err) { fail(err); }
  $('publishBtn').disabled = false;
};

// ================================================================ plugins: what feature modules can add to the editor

const toolButtons = [], moreItems = [], addTabs = [], pluginPanels = {}, listeners = {};
let textTool = null;                         // a plugin's text toolbar (editor-plugins/text.js): it replaces the small built-in one
let quietTools = false;                      // the selected part's toolbar steps aside while text is being formatted

// Change the words of an editable element in the view by hand (formatting), then copy them to the saved copy, with undo.
function editText(host, change) {
  const s = srcOf(host);
  if (!s) throw new Error('This text cannot be changed here');
  snapshot();
  change();
  tagIds(host);
  s.innerHTML = cleanInner(host);
  typingIn = null;
  markDirty(); place();
}
function safely(fn) { try { return fn(); } catch (err) { console.error(err); fail(err); return undefined; } }
function emit(event, ...args) { for (const fn of listeners[event] || []) safely(() => fn(...args)); }
function pluginMoreItems() {
  const shown = moreItems.filter(m => !m.when || safely(() => m.when(sel)));
  return shown.length ? ['-', ...shown.map(m => ({ label: m.label, onClick: () => Promise.resolve(m.onClick(sel, editorApi)).catch(fail) }))] : [];
}

// Replace an element with new HTML in both copies; returns the new elements in the view.
function replaceBlock(el, html) {
  const s = srcOf(el);
  if (!s) throw new Error('That part of the page cannot be replaced');
  if (lockedOf(el)) throw new Error(`${nameOf(lockedOf(el))} is locked. Unlock it in Layers first.`);
  const tmp = src.createElement('template');
  tmp.innerHTML = unpreview(String(html).trim());
  const nodes = [...tmp.content.children];
  if (!nodes.length) throw new Error('There is nothing to put in its place');
  snapshot();
  ensureBlockStyles();
  const parentS = s.parentElement, nextS = s.nextSibling, parentV = el.parentElement, nextV = el.nextSibling;
  s.remove(); el.remove();
  const added = [];
  for (const node of nodes) {
    uniqueIds(node); tagIds(node);
    const v = doc.importNode(node, true);
    prepareView(v);
    parentS.insertBefore(node, nextS);
    parentV.insertBefore(v, nextV);
    added.push(v);
  }
  revealHidden(doc);
  markDirty(); refreshLinks();
  select(blockOf(added[0]) || added[0]);
  return added;
}

// Replace several neighbouring parts (or a whole page's sections) with new HTML: one undo step.
function replaceParts(els, html) {
  els = els.filter(Boolean);
  if (els.length === 1) return replaceBlock(els[0], html);
  for (const el of els) { if (!srcOf(el)) throw new Error('That part of the page cannot be replaced'); if (lockedOf(el)) throw new Error(`${nameOf(lockedOf(el))} is locked. Unlock it in Layers first.`); }
  const tmp = src.createElement('template');
  tmp.innerHTML = unpreview(String(html).trim());
  const nodes = [...tmp.content.children];
  if (!nodes.length) throw new Error('There is nothing to put in its place');
  snapshot();
  ensureBlockStyles();
  const first = els[0], parentS = srcOf(first).parentElement, parentV = first.parentElement;
  const markS = src.createComment(''), markV = doc.createComment('');
  srcOf(first).before(markS); first.before(markV);
  for (const el of els) { srcOf(el).remove(); el.remove(); }
  const added = [];
  for (const node of nodes) {
    uniqueIds(node); tagIds(node);
    const v = doc.importNode(node, true);
    prepareView(v);
    parentS.insertBefore(node, markS);
    parentV.insertBefore(v, markV);
    added.push(v);
  }
  markS.remove(); markV.remove();
  revealHidden(doc);
  markDirty(); refreshLinks();
  select(blockOf(added[0]) || added[0]);
  return added;
}
// Put new HTML right above or below a part (where: 'before' | 'after'): one undo step. Returns the new elements.
function insertNear(el, html, where = 'after') {
  const s = srcOf(el);
  if (!s) throw new Error('That part of the page cannot be used as a place');
  const tmp = src.createElement('template');
  tmp.innerHTML = unpreview(String(html).trim());
  const nodes = [...tmp.content.children];
  if (!nodes.length) throw new Error('There is nothing to add');
  snapshot();
  ensureBlockStyles();
  const added = [];
  let refS = where === 'before' ? s : s.nextSibling, refV = where === 'before' ? el : el.nextSibling;
  for (const node of nodes) {
    uniqueIds(node); tagIds(node);
    const v = doc.importNode(node, true);
    prepareView(v);
    s.parentElement.insertBefore(node, refS);
    el.parentElement.insertBefore(v, refV);
    added.push(v);
  }
  revealHidden(doc);
  markDirty(); refreshLinks();
  added[0].scrollIntoView({ block: 'center', behavior: 'smooth' });
  select(blockOf(added[0]) || added[0]);
  return added;
}

// A <style data-cms-style="name"> in the page head, kept in both copies. Empty css removes it.
function headStyle(name, css) {
  const q = `style[data-cms-style="${CSS.escape(name)}"]`;
  let s = src.head.querySelector(q), v = doc && doc.head.querySelector(q);
  if (css == null) return s ? s.textContent : '';
  snapshot();
  if (!css.trim()) { s && s.remove(); v && v.remove(); markDirty(); return ''; }
  if (!s) { s = src.createElement('style'); s.setAttribute('data-cms-style', name); tagIds(s); src.head.append(s); }
  s.textContent = css;
  if (doc) { if (!v) { v = doc.importNode(s, true); doc.head.append(v); } v.textContent = css; }
  markDirty(); place();
  return css;
}

// Set or change one attribute in both copies, with undo.
function setAttr(el, attr, value) { snapshot(); setBoth(el, attr, value); markDirty(); place(); }

const editorApi = {
  get doc() { return doc; },                // the page in the editor (view)
  get src() { return src; },                // the copy that is saved
  get selected() { return sel; },
  get me() { return me; },
  get template() { return tpl; },
  get page() { return pagePath; },          // the page's file, for the server; show pageAddress(api.page) to people
  get pages() { return pages; },            // every page: { path, title, url, status }
  get frame() { return frame; },
  pageAddress, prefix: PREFIX, get stylesHead() { return stylesHead; },
  // Formatting by hand: editText(host, () => { ...change host's children... }) keeps the saved copy and undo in step.
  editText,
  // A plugin that draws its own text toolbar: handler(kind) is called for ⌘K ('link').
  takeTextToolbar(handler) { textTool = handler || (() => {}); if (ui) ui.fmt.style.display = 'none'; },
  // Hide the selected part's toolbar on the page (true) while another toolbar sits there, or show it again (false).
  quietBlockToolbar(on) { if (quietTools !== !!on) { quietTools = !!on; place(); } },
  // A section in the settings panel of the selected part: { id, title, when(sel), render(body, sel, api) }.
  addInspectorSection(section) { inspectorSections.push(section); drawInspector(); },
  redrawInspector: () => drawInspector(),
  refreshSeo: () => { if (src) updatePreviews(); },
  srcOf, viewOf, blockOf, nameOf, sectionOf, cleanOuter, cleanInner, unpreview, prepareView,
  select, snapshot, markDirty, place, save, refresh: render,
  insertHTML: (html, after) => insertHTML(html, after === undefined ? insertAfter : after),
  replaceBlock, replaceParts, insertNear, headStyle, setAttr, setBoth, layerName: el => nameOf(el), contentRoot: () => contentRoot(),
  ui: { api, esc, h, toast, fail, modal, confirmBox, formBox, popMenu, codeArea, thumb, pickMedia },
  can: perm => !!(me && me.perms && me.perms.includes(perm)),
  on(event, fn) { (listeners[event] ||= []).push(fn); },
  // A button on the selected block's toolbar. when(sel) decides if it shows.
  addToolbarButton(b) { toolButtons.push(b); },
  // An item in the ••• menu of the selected block.
  addMoreItem(m) { moreItems.push(m); },
  // A button in the top bar, before Undo.
  addTopButton({ id, label, title, html, onClick }) {
    const btn = h(`<button type="button" class="btn btn-sm btn-ghost" id="${esc(id)}" title="${esc(title || label)}">${html || esc(label)}</button>`);
    btn.onclick = () => Promise.resolve(onClick(editorApi)).catch(fail);
    $('topExtras').append(btn);
    return btn;
  },
  // A side panel with its own button in the rail. render(body, api) runs each time it opens.
  // side: 'inspector' puts it as a tab of the settings panel instead (the Style panel goes there).
  addPanel({ id, label, title, html, render: draw, width, icon: ico, side }) {
    if (side === 'inspector' || INSPECTOR_PANELS.has(id)) {
      const tab = h(`<button type="button" class="ed-insp__tab" role="tab" aria-selected="false" data-itab="${esc(id)}" id="itab-${esc(id)}">${esc(label)}</button>`);
      const pane = h(`<section class="ed-insp__pane" id="${esc(id)}Panel" data-ipane="${esc(id)}" role="tabpanel" aria-labelledby="itab-${esc(id)}"><div class="ed__panel-body"></div></section>`);
      inspector.querySelector('.ed-insp__tabs-end').before(tab);
      inspector.append(pane);
      inspectorTabs[id] = { render: draw, body: pane.querySelector('.ed__panel-body') };
      return { open: () => showInspector(id, true), close: () => inspectorTabOpen(id) && showInspector('element'),
               isOpen: () => inspectorTabOpen(id), redraw: () => inspectorTabOpen(id) && safely(() => draw(inspectorTabs[id].body, editorApi)) };
    }
    const btn = h(`<button type="button" class="ed-rail__btn" id="${esc(id)}Btn" title="${esc(title || label)}" aria-controls="${esc(id)}Panel" aria-expanded="false">
      ${icon(ico || PANEL_ICON[id] || 'plug')}<span class="ed-rail__label">${html || esc(label)}</span></button>`);
    const panel = h(`<aside class="ed__panel" id="${esc(id)}Panel" aria-label="${esc(title || label)}"${width ? ` style="width:${Math.max(Number(width), 340)}px"` : ''}>
      <div class="ed__panel-head"><h2>${esc(title || label)} <button type="button" class="ed-icon ed-close row-end" data-close aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg></button></h2></div>
      <div class="ed__panel-body"></div></aside>`);
    $('railPlugins').append(btn);
    $('stage').before(panel);
    PANELS[id] = [btn, panel];
    pluginPanels[id] = { render: draw, body: panel.querySelector('.ed__panel-body') };
    wirePanel(id, btn, panel);
    return { open: () => openPanel(id), close: () => panel.classList.contains('open') && openPanel(id, true),
             isOpen: () => panel.classList.contains('open'), redraw: () => panel.classList.contains('open') && safely(() => draw(pluginPanels[id].body, editorApi)) };
  },
  // A tab in the Add panel: items(api) returns [{name, category, description, html}], or render(body, api) draws it.
  // group: 'ready' | 'yours' | 'content' | 'create' (where it is listed); first: true makes it the tab that opens first.
  addAddTab(tab) {
    addTabs.push(tab);
    const b = h(`<button type="button" class="tab" role="tab" aria-selected="false" data-tab="${esc(tab.id)}">${icon(tab.icon || ADD_ICON[tab.id] || 'plug')}<span>${esc(tab.label)}</span></button>`);
    const group = document.querySelector(`#addPanel .ed-add__group[data-group="${tab.group || ADD_GROUP[tab.id] || 'content'}"]`) || document.querySelector('#addPanel .ed-add__group[data-group="content"]');
    if (tab.first) group.querySelector('.ed-add__gtitle').after(b);
    else if (group.querySelector('[data-tab="html"]')) group.querySelector('[data-tab="html"]').before(b);
    else group.append(b);
    if (tab.first) { addTab = tab.id; document.querySelectorAll('#addPanel .tab').forEach(x => { x.classList.toggle('on', x === b); x.setAttribute('aria-selected', String(x === b)); }); }
  },
  openPanel, drawAdd,
};
window.cmsEditor = editorApi;                // for debugging in the console

// Plugins are set up once the signed-in person is known (inside init), so api.can() answers truthfully.
let pluginsReady = false;
function setupPlugins() { if (pluginsReady) return; pluginsReady = true; for (const setup of PLUGINS) safely(() => setup(editorApi)); }

init();
