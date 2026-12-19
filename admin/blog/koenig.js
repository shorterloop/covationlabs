// The writing editor for the body of posts, resources and glossary terms: Koenig (@tryghost/koenig-lexical 2.5.2, MIT),
// vendored prebuilt in /admin/vendor/koenig-lexical-2.5.2/ with React 18.3.1 from /admin/vendor/react-18.3.1/ (see
// SOURCE.txt in each). It loads only when a post is opened.
//
//   const body = writingEditor({ html, doc, onChange, placeholder, onWords, checkGrammar });
//   checkGrammar   false for a second editor on the same page (the glossary definition): the first one checks the whole page
//   body.el        the element to put on the page
//   body.ready     resolves with true (the editor) or false (it fell back to the simple editor)
//   getHTML, setHTML, focus, insertHTML, selectedText, replaceSelection   the same as richEditor() in rich.js
//   getDoc()       the editor's document (Lexical JSON, site addresses), stored as bodyDoc next to the HTML
//   askAI()        Ask AI about the selected words, or the blocks the cursor is in
//
// What is stored and published is HTML (convert.js, docToHtml). Pictures and files go through the media library
// (pictures become WebP); drafts' files are shown from /admin/preview/… in the editor and stored as /media/….
import { api, esc, h, toast, fail, modal } from '../common.js';
import { pickMedia } from '../media.js';
import { uploadFile } from '../media/convert.js';
import { aiDialog, aiStatus } from '../ai.js';
import { richEditor } from './rich.js';
import { ATTR as VISUAL, pickVisual, showVisuals, customise } from '../visuals.js';
import { htmlToDoc, docToHtml, toPreviewDoc, fromPreviewDoc, previewUrl, fromPreviewHtml, safeEmbedHtml } from './convert.js';

const VENDOR = new URL('../vendor/', import.meta.url).pathname;
const KOENIG = VENDOR + 'koenig-lexical-2.5.2/';
const REACT = VENDOR + 'react-18.3.1/';

// Cards that need Ghost's own services (members, newsletters, paywall, products, podcasts): not offered here.
const HIDDEN_CARDS = new Set(['paywall', 'product', 'email', 'email-cta', 'signup', 'transistor', 'call-to-action', 'collection']);

// ---------------------------------------------------------------- loading

let loading = null;
const addCss = href => {
  if (document.querySelector(`link[data-kg="${href}"]`)) return Promise.resolve();
  const l = Object.assign(document.createElement('link'), { rel: 'stylesheet', href });
  l.dataset.kg = href;
  const p = new Promise(r => { l.onload = r; l.onerror = r; });
  document.head.append(l);
  return p;
};
const addScript = src => new Promise((resolve, reject) => {
  const s = Object.assign(document.createElement('script'), { src, async: false });
  s.onload = resolve;
  s.onerror = () => reject(new Error('The editor could not be loaded'));
  document.head.append(s);
});
export const loadStats = { start: 0, scripts: 0, ready: 0 };

export function loadKoenig() {
  if (loading) return loading;
  loadStats.start = performance.now();
  loading = (async () => {
    const css = addCss(KOENIG + 'style.css');
    if (!window.React) await addScript(REACT + 'react.production.min.js');
    if (!window.ReactDOM) await addScript(REACT + 'react-dom.production.min.js');
    const K = await import(KOENIG + 'koenig-lexical.js');
    await css;
    loadStats.scripts = performance.now() - loadStats.start;
    setupMenu(K);
    return K;
  })();
  loading.catch(() => { loading = null; });
  return loading;
}

// ---------------------------------------------------------------- the card menu (+ button and /)

// Commands of our own: Lexical commands are compared by identity, so any object will do.
const CMD = { library: { cms: 'library-image' }, gallery: { cms: 'library-gallery' }, code: { cms: 'code' }, visual: { cms: 'visual' } };
const TABLE = '<table>\n  <thead><tr><th>Heading</th><th>Heading</th><th>Heading</th></tr></thead>\n  <tbody>\n    <tr><td>Cell</td><td>Cell</td><td>Cell</td></tr>\n    <tr><td>Cell</td><td>Cell</td><td>Cell</td></tr>\n  </tbody>\n</table>';

function nodeClass(K, type) { return K.DEFAULT_NODES.find(n => n.getType && n.getType() === type); }
const menuOf = k => (!k || !k.kgMenu ? [] : Array.isArray(k.kgMenu) ? k.kgMenu : [k.kgMenu]);

function setupMenu(K) {
  if (setupMenu.done) return;
  setupMenu.done = true;
  for (const k of K.DEFAULT_NODES) {
    if (!k.getType || !HIDDEN_CARDS.has(k.getType())) continue;
    for (const item of menuOf(k)) item.isHidden = () => true;
  }
  const image = nodeClass(K, 'image'), gallery = nodeClass(K, 'gallery'), html = nodeClass(K, 'html'), code = nodeClass(K, 'codeblock');
  const imgItem = menuOf(image)[0], galItem = menuOf(gallery)[0], htmlItem = menuOf(html)[0];
  if (imgItem) {
    imgItem.desc = 'Upload a picture, or paste an address after /image';
    image.kgMenu = [...menuOf(image), { label: 'Picture from the library', desc: 'Choose one already in the media library', Icon: imgItem.Icon,
      insertCommand: CMD.library, matches: ['library', 'media', 'picture', 'image'], priority: 2 }];
  }
  if (galItem) gallery.kgMenu = [...menuOf(gallery), { label: 'Gallery from the library', desc: 'Choose several pictures from the media library', Icon: galItem.Icon,
    insertCommand: CMD.gallery, matches: ['library', 'gallery', 'pictures'], priority: 6 }];
  if (htmlItem) {
    htmlItem.desc = 'Write or paste HTML';
    html.kgMenu = [htmlItem, { label: 'Table', desc: 'A table, edited as HTML', Icon: htmlItem.Icon, insertCommand: htmlItem.insertCommand,
      insertParams: { html: TABLE }, matches: ['table', 'grid'], priority: 19 },
      { label: 'Visualization', desc: 'A chart, or another one from the library', Icon: htmlItem.Icon, insertCommand: CMD.visual, matches: ['chart', 'graph', 'visual', 'figures'], priority: 13 }];
  }
  if (code && htmlItem) code.kgMenu = { label: 'Code', desc: 'A block of code with its language', Icon: htmlItem.Icon, insertCommand: CMD.code,
    matches: ['code', 'snippet-code', 'pre'], priority: 12, shortcut: '```' };
}

// ---------------------------------------------------------------- media

const IMAGE_TYPES = ['image/gif', 'image/jpg', 'image/jpeg', 'image/png', 'image/svg+xml', 'image/webp', 'image/avif', 'image/heic', 'image/heif', 'image/bmp', 'image/tiff'];
const FILE_TYPES = {
  image: { mimeTypes: IMAGE_TYPES },
  mediaThumbnail: { mimeTypes: ['image/gif', 'image/jpg', 'image/jpeg', 'image/png', 'image/webp'] },
  video: { mimeTypes: ['video/mp4', 'video/webm', 'video/ogg', 'video/quicktime'] },
  audio: { mimeTypes: ['audio/mp3', 'audio/mpeg', 'audio/ogg', 'audio/wav', 'audio/vnd.wav', 'audio/wave', 'audio/x-wav', 'audio/mp4', 'audio/x-m4a', 'audio/aac', 'audio/webm'] },
  file: { mimeTypes: ['application/pdf', 'application/zip', 'text/csv', 'text/plain', 'application/epub+zip', 'application/msword',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'application/vnd.ms-excel',
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'application/vnd.ms-powerpoint',
    'application/vnd.openxmlformats-officedocument.presentationml.presentation', 'application/json', 'image/*', 'video/*', 'audio/*'] },
};

// Koenig's upload hook: every file goes through the media library's upload, pictures become WebP.
function useFileUpload() {
  const R = window.React;
  const [state, setState] = R.useState({ isLoading: false, progress: 0, errors: [], filesNumber: 0 });
  const upload = R.useCallback(async files => {
    const list = [...(files || [])];
    if (!list.length) return null;
    setState({ isLoading: true, progress: 0, errors: [], filesNumber: list.length });
    const out = [], errors = [];
    for (const [i, f] of list.entries()) {
      try {
        const r = await uploadFile(f, { folder: 'media', onStage: (t, p) => setState(s => ({ ...s, progress: Math.round(((i + (p || 0)) / list.length) * 100) })) });
        out.push({ url: previewUrl(r.item.url), fileName: r.item.name || f.name, fileSize: r.item.size || f.size });
      } catch (err) { errors.push({ message: `${f.name}: ${err.message}` }); }
    }
    setState({ isLoading: false, progress: 100, errors, filesNumber: list.length });
    if (errors.length) toast(errors[0].message, 'error');
    return out.length ? out : null;
  }, []);
  return { ...state, upload };
}
const FILE_UPLOADER = { useFileUpload, fileTypes: FILE_TYPES };

const naturalSize = src => new Promise(resolve => {
  const im = new Image();
  im.onload = () => resolve({ width: im.naturalWidth || null, height: im.naturalHeight || null });
  im.onerror = () => resolve({ width: null, height: null });
  im.src = src;
});
async function libraryImage(it) {
  const src = previewUrl(it.url);
  const size = it.width && it.height ? { width: it.width, height: it.height } : await naturalSize(src);
  return { src, alt: it.alt || '', ...size, fileName: it.name || '' };
}

// Several pictures at once, for galleries.
function pickMany({ title = 'Choose pictures' } = {}) {
  return new Promise(resolve => {
    let items = [], chosen = [];
    const body = h(`<div class="kgm"><div class="kgm__bar"><input class="input" type="search" placeholder="Search by name" aria-label="Search by name">
      <label class="btn btn-sm"><input type="file" multiple accept="image/*" hidden> Upload</label><span class="hint kgm__count"></span></div>
      <div class="kgm__grid" role="listbox" aria-multiselectable="true" aria-label="Pictures"><p class="hint">Loading…</p></div></div>`);
    let result = null;
    const box = modal({ title, body, size: 'wide', actions: [{ label: 'Cancel' }, { label: 'Add pictures', kind: 'primary', onClick: () => { result = chosen.slice(); } }] });
    box.onClose = () => resolve(result);
    const grid = body.querySelector('.kgm__grid'), q = body.querySelector('input[type=search]');
    const okBtn = box.el ? box.el.querySelector('.modal__foot .btn-primary') : null;
    const draw = () => {
      const t = q.value.toLowerCase();
      const shown = items.filter(m => m.kind === 'image' && (!t || m.path.toLowerCase().includes(t)));
      grid.innerHTML = shown.length ? '' : '<p class="hint">No pictures yet. Upload some.</p>';
      for (const m of shown) {
        const on = chosen.some(c => c.path === m.path);
        const b = h(`<button type="button" class="kgm__item ${on ? 'on' : ''}" role="option" aria-selected="${on}" title="${esc(m.name)}">
          <img src="${esc(previewUrl((m.variants && m.variants[0] && m.variants[0].url) || m.url))}" alt="" loading="lazy"><span>${esc(m.name)}</span></button>`);
        b.onclick = () => { chosen = on ? chosen.filter(c => c.path !== m.path) : [...chosen, m]; draw(); };
        grid.append(b);
      }
      body.querySelector('.kgm__count').textContent = chosen.length ? `${chosen.length} chosen` : '';
      if (okBtn) { okBtn.textContent = chosen.length ? `Add ${chosen.length} picture${chosen.length === 1 ? '' : 's'}` : 'Add pictures'; okBtn.disabled = !chosen.length; }
    };
    const load = () => api('media').then(r => { items = Array.isArray(r) ? r : (r.items || []); draw(); }).catch(fail);
    q.addEventListener('input', draw);
    body.querySelector('input[type=file]').addEventListener('change', async ev => {
      for (const f of [...ev.target.files]) {
        try { const r = await uploadFile(f, { folder: 'media' }); chosen.push(r.item); } catch (err) { fail(err); }
      }
      ev.target.value = '';
      load();
    });
    load();
  });
}

// ---------------------------------------------------------------- links, embeds, snippets

let linkIndex = null;
function links() {
  if (!linkIndex) {
    linkIndex = Promise.all([
      api('pages').catch(() => []),
      ...['posts', 'resources', 'glossary'].map(c => api(`blog/items?coll=${c}`).then(r => r.items.map(i => ({ ...i, coll: c }))).catch(() => [])),
    ]).then(([pages, ...colls]) => [
      ...(Array.isArray(pages) ? pages : []).map(p => ({ title: p.title || p.path, url: '/' + String(p.path || '').replace(/(^|\/)index\.html?$/, '$1').replace(/\.html?$/, '/'), type: 'Pages' })),
      ...colls.flat().filter(i => i.url).map(i => ({ title: i.title || i.url, url: i.url, type: { posts: 'Posts', resources: 'Resources', glossary: 'Glossary' }[i.coll], status: i.status })),
    ]);
    setTimeout(() => { linkIndex = null; }, 60000);
  }
  return linkIndex;
}
// Koenig's link search (the link box, bookmarks and @ links): our pages, posts, resources and terms.
export async function searchLinks(term = '') {
  const q = String(term || '').trim().toLowerCase();
  const all = await links();
  const groups = new Map();
  for (const l of all) {
    if (q && !l.title.toLowerCase().includes(q) && !l.url.toLowerCase().includes(q)) continue;
    const g = groups.get(l.type) || [];
    if (g.length >= (q ? 8 : 4)) continue;
    g.push({ title: l.title, url: l.url, metaText: l.status && l.status !== 'published' ? l.status : l.url });
    groups.set(l.type, g);
  }
  return [...groups].map(([label, items]) => ({ label, items }));
}

// Embeds and link previews come from the server: players only from the embed hosts, previews of other pages from a
// fetch that never reaches this network (features/blog.py, api_oembed).
async function fetchEmbed(url, { type } = {}) {
  const r = await api(`blog/oembed?url=${encodeURIComponent(url)}&type=${type === 'bookmark' ? 'bookmark' : 'embed'}`);
  if (r.type !== 'bookmark') r.html = safeEmbedHtml(r.html);
  return r;
}

// Ready-made groups of blocks, offered under Snippets until the team saves its own.
const P = (text, extra = {}) => ({ children: text ? [{ detail: 0, format: 0, mode: 'normal', style: '', text, type: 'extended-text', version: 1 }] : [], direction: 'ltr', format: '', indent: 0, type: 'paragraph', version: 1, textFormat: 0, textStyle: '', ...extra });
const H = (tag, text, format = '') => ({ ...P(text), type: 'extended-heading', tag, format });
const LIST = items => ({ children: items.map((t, i) => ({ ...P(t), type: 'listitem', value: i + 1 })), direction: 'ltr', format: '', indent: 0, type: 'list', version: 1, listType: 'bullet', start: 1, tag: 'ul' });
const BUTTON = (text, url, alignment = 'left') => ({ type: 'button', version: 1, buttonText: text, alignment, buttonUrl: url });
const snippet = (name, nodes) => ({ name, value: JSON.stringify({ namespace: 'KoenigEditor', nodes }) });
export const DEFAULT_SNIPPETS = [
  snippet('Call to action', [H('h2', 'Ready to try it?', 'center'), P('Start free. No credit card needed.', { format: 'center' }), BUTTON('Get started', '/contact/', 'center')]),
  snippet('Download resource', [H('h3', 'Get the free guide'), LIST(['What it covers', 'Who it is for']), BUTTON('Download the guide', '/media/')]),
  snippet('Key takeaways', [{ type: 'callout', version: 1, calloutText: '<p><b><strong>Key takeaways</strong></b><br>The first thing to remember<br>The second thing<br>What to do next</p>', calloutEmoji: '📌', backgroundColor: 'grey' }]),
];

let snippetState = null;
async function loadSnippets() {
  if (!snippetState) snippetState = api('blog/snippets').then(r => (Array.isArray(r.snippets) ? r.snippets : DEFAULT_SNIPPETS)).catch(() => DEFAULT_SNIPPETS);
  return snippetState;
}
async function saveSnippets(list) {
  const r = await api('blog/snippets', { method: 'POST', json: { snippets: list } });
  snippetState = Promise.resolve(r.snippets || list);
  return snippetState;
}

// ---------------------------------------------------------------- the editor

let aiOn = false;
const e = (...a) => window.React.createElement(...a);

// The document inside the editor, read straight from its state.
const stateOf = editor => editor._pendingEditorState || editor.getEditorState();
const rootOf = editor => stateOf(editor)._nodeMap.get('root');

export function writingEditor({ html = '', doc = null, source = '', onChange = () => {}, placeholder = 'Begin writing…', onWords = null, checkGrammar = true } = {}) {
  const el = h(`<div class="kg"><div class="kg__loading" role="status"><span class="ai-spinner" aria-hidden="true"></span> Loading the editor…</div></div>`);
  let original = html || '', editor = null, kapi = null, fallback = null, root = null, grammar = null, baseline = null, touched = false, stopVisuals = () => {};
  let readyResolve;
  const ready = new Promise(r => { readyResolve = r; });

  // The document to open: the stored one when it still makes the stored HTML, else the HTML read again (from the
  // server's rendering of it for older block markup, which carries the layouts and players).
  const openDoc = (bodyHtml, bodyDoc, from = '') => {
    let d = null;
    try { if (bodyDoc && bodyDoc.root && docToHtml(bodyDoc) === String(bodyHtml || '').trim()) d = bodyDoc; } catch (err) { d = null; }
    if (!d) d = htmlToDoc(from || bodyHtml || '');
    d = JSON.parse(JSON.stringify(d));
    sanitizeDoc(d.root);
    return toPreviewDoc(d);
  };
  const json = () => (editor ? editor.getEditorState().toJSON() : null);
  const currentDoc = () => fromPreviewDoc(json());
  // Koenig fills in a few things by itself after opening (a picture's size, once it has loaded). Until the person does
  // something in the editor, such changes are taken as the starting point, so a post that is only opened stays as stored.
  let acted = false;
  const act = () => { acted = true; };
  for (const t of ['keydown', 'beforeinput', 'paste', 'drop', 'mousedown', 'touchstart']) el.addEventListener(t, act, true);
  const markChanged = () => {
    if (!editor) return;
    const now = JSON.stringify(json());
    if (baseline === null || (!acted && !touched)) { baseline = now; return; }
    if (now === baseline) return;
    touched = true;
    onChange();
  };
  const setDoc = d => {
    if (!editor) return;
    acted = true;
    const st = editor.parseEditorState(JSON.stringify(d));
    editor.setEditorState(st);
    touched = true;
    onChange();
  };
  // Top-level blocks the selection touches (indices into the root's children).
  const selectedBlocks = () => {
    if (!editor) return null;
    let out = null;
    editor.getEditorState().read(() => {
      const sel = editor.getEditorState()._selection;
      if (!sel) return;
      const tops = [];
      if (sel.anchor && sel.focus) tops.push(sel.anchor.getNode(), sel.focus.getNode());
      else if (sel._nodes) for (const k of sel._nodes) { const n = editor.getEditorState()._nodeMap.get(k); if (n) tops.push(n); }
      const top = n => { let x = n; while (x && x.getParent && x.getParent() && x.getParent().getKey() !== 'root') x = x.getParent();
        return x && x.getParent && x.getParent() ? x.getIndexWithinParent() : -1; };       // -1: the root itself, or a node in a card's own editor
      const idx = tops.map(top).filter(i => i >= 0);
      if (idx.length) out = [Math.min(...idx), Math.max(...idx)];
    });
    return out;
  };
  const selectionInEditor = () => {
    const s = window.getSelection();
    const area = editor && editor.getRootElement();
    return s && s.rangeCount && !s.isCollapsed && area && area.contains(s.anchorNode) && area.contains(s.focusNode) ? s : null;
  };
  // Replaces the selected words with text, in the editor's own update so undo works.
  const replaceWords = (saved, text) => {
    editor.update(() => {
      const st = editor._pendingEditorState;
      const sel = saved.clone();
      sel.dirty = true;
      st._selection = sel;
      sel.insertText(text);
    });
  };
  const savedSelection = () => {
    const s = editor && editor.getEditorState()._selection;
    return s && s.anchor && s.focus && typeof s.clone === 'function' && !s.isCollapsed() ? s.clone() : null;
  };
  // Nodes put in place of blocks first..last, or after block `after` (-1: at the start; null: at the end).
  const spliceBlocks = (nodes, first, last) => {
    const d = json();
    const kids = d.root.children;
    if (first == null) kids.push(...nodes);
    else kids.splice(first, last - first + 1, ...nodes);
    if (!kids.length) kids.push({ children: [], direction: null, format: '', indent: 0, type: 'paragraph', version: 1 });
    setDoc(d);
  };
  const nodesFromHtml = v => { const d = toPreviewDoc(htmlToDoc(fromPreviewHtml(v))); sanitizeDoc(d.root); return d.root.children; };

  const api_ = {
    el, ready,
    getHTML() {
      if (fallback) return fallback.getHTML();
      if (!editor || !touched) return original;                  // untouched: exactly what was stored
      return fromPreviewHtml(docToHtml(currentDoc()));
    },
    getDoc() {
      if (fallback || !editor || !touched) return null;
      return currentDoc();
    },
    isTouched: () => touched,
    setHTML(v, d = null) {
      if (fallback) return fallback.setHTML(v);
      original = v || '';
      if (!editor) return;
      setDoc(openDoc(original, d));
    },
    focus() {
      if (fallback) return fallback.focus();
      if (kapi) kapi.focusEditor({ position: 'top' });
    },
    insertHTML(v) {
      if (fallback) return fallback.insertHTML(v);
      const b = selectedBlocks();
      const nodes = nodesFromHtml(v);
      if (!b) return spliceBlocks(nodes, null);
      spliceBlocks(nodes, b[1] + 1, b[1]);
    },
    selectedText() {
      if (fallback) return fallback.selectedText();
      const s = selectionInEditor();
      return s ? s.toString() : '';
    },
    replaceSelection(v) {
      if (fallback) return fallback.replaceSelection(v);
      const saved = savedSelection();
      const text = new DOMParser().parseFromString(String(v || ''), 'text/html').body.textContent.replace(/\s*\n\s*/g, ' ').trim();
      if (saved) { replaceWords(saved, text); return; }
      api_.insertHTML(v);
    },
    // AI on the selected words, or on the blocks the cursor or selection is in.
    askAI() {
      if (!editor) return;
      const s = selectionInEditor();
      const saved = savedSelection();
      if (s && saved && s.toString().trim()) {
        aiDialog({ title: 'Ask AI about the selected words', mode: 'text', task: 'blog', text: s.toString(), accept: 'Replace the selection',
          onAccept: out => { replaceWords(saved, String(out).replace(/\s*\n\s*/g, ' ').trim()); toast('Replaced', 'ok'); } });
        return;
      }
      const b = selectedBlocks();
      if (!b) { toast('Put the cursor in a paragraph, or select some words, first'); return; }
      const kids = json().root.children.slice(b[0], b[1] + 1);
      const htmlIn = fromPreviewHtml(docToHtml(fromPreviewDoc({ root: { children: kids } })));
      if (!htmlIn.trim()) { toast('Write something first, or select some words'); return; }
      const n = b[1] - b[0] + 1;
      aiDialog({ title: n > 1 ? `Ask AI about ${n} blocks` : 'Ask AI about this block', mode: 'html', task: 'blog', html: htmlIn, accept: 'Replace the block' + (n > 1 ? 's' : ''),
        context: 'This is part of an article. Answer with the same kind of plain HTML elements (p, h2 to h4, ul, ol, li, blockquote, table, figure, img, a, strong, em, code), with no wrapping sections or divs, no classes and no styles.',
        onAccept: out => {
          const nodes = nodesFromHtml(out);
          if (!nodes.length) throw new Error('The answer was empty');
          spliceBlocks(nodes, b[0], b[1]);
          toast('Replaced', 'ok');
        } });
    },
    editor: () => editor,
    destroy() {
      if (grammar && grammar.detach) grammar.detach();
      if (aiPill) aiPill.remove();
      stopVisuals();
      document.removeEventListener('selectionchange', onSel);
      if (root) root.unmount();
    },
  };

  // A small "Ask AI" button under selected words, when AI is set up.
  let aiPill = null;
  const onSel = () => {
    if (!aiOn || !aiPill) return;
    const s = selectionInEditor();
    if (!s || !s.toString().trim()) { aiPill.hidden = true; return; }
    const r = s.getRangeAt(0).getBoundingClientRect();
    const host = el.getBoundingClientRect();
    aiPill.hidden = false;
    aiPill.style.top = `${r.bottom - host.top + 10}px`;
    aiPill.style.left = `${Math.max(0, Math.min(host.width - 120, r.left - host.left + r.width / 2 - 50))}px`;
  };

  Promise.all([loadKoenig(), loadSnippets()]).then(([K, snippets]) => {
    const R = window.React;
    const start = openDoc(original, doc, source);
    function Editor() {
      const [snips, setSnips] = R.useState(snippets);
      const cardConfig = R.useMemo(() => ({
        siteUrl: location.origin,
        visibilitySettings: 'none',
        image: { allowedWidths: ['regular', 'wide', 'full'] },
        fetchEmbed,
        searchLinks,
        snippets: snips,
        createSnippet: async ({ name, value }) => {
          const list = [...snips.filter(s => s.name !== name), { name, value }];
          try { setSnips(await saveSnippets(list)); toast(`Snippet "${name}" saved`, 'ok'); } catch (err) { fail(err); }
        },
        deleteSnippet: async ({ name }) => {
          try { setSnips(await saveSnippets(snips.filter(s => s.name !== name))); } catch (err) { fail(err); }
        },
        feature: {},
        renderLabels: false,
      }), [snips]);
      return e(K.KoenigComposer, { initialEditorState: JSON.stringify(start), fileUploader: FILE_UPLOADER, cardConfig, darkMode: false,
        onError: err => { console.error(err); } },
      e(K.KoenigEditor, { onChange: markChanged, placeholderText: placeholder, registerAPI: a => { kapi = a; }, className: 'kg__editor',
        cursorDidExitAtTop: () => { const t = el.closest('.be')?.querySelector('.be__excerpt, .be__title'); if (t) t.focus(); } },
      onWords ? e(K.WordCountPlugin, { onChange: onWords }) : null));
    }
    const mount = document.createElement('div');
    mount.className = 'kg__root';
    el.innerHTML = '';
    el.append(mount);
    root = window.ReactDOM.createRoot(mount);
    root.render(e(Editor));
    // the editor instance arrives through registerAPI
    const wait = () => new Promise((resolve, reject) => {
      const t0 = performance.now();
      (function tick() {
        if (kapi && kapi.editorInstance) return resolve(kapi.editorInstance);
        if (performance.now() - t0 > 15000) return reject(new Error('The editor did not start'));
        requestAnimationFrame(tick);
      })();
    });
    return wait().then(ed => {
      editor = ed;
      registerCommands(K, ed);
      stopVisuals = showVisuals(mount, (figure, marker) => {          // customised: the card that holds it gets the new marker
        const nth = [...mount.querySelectorAll(`figure[${VISUAL}]`)].filter(f => f.closest('[data-lexical-decorator]') === figure.closest('[data-lexical-decorator]')).indexOf(figure);
        acted = true;
        ed.update(() => {
          for (const [key, node] of ed._pendingEditorState._nodeMap) {
            if (node.getType() !== 'html' || !(ed.getElementByKey(key) || { contains: () => false }).contains(figure)) continue;
            const t = document.createElement('template');
            t.innerHTML = node.getLatest().html;
            const old = t.content.querySelectorAll(`figure[${VISUAL}]`)[nth];
            if (!old) return;
            old.replaceWith(...Object.assign(document.createElement('template'), { innerHTML: marker }).content.childNodes);
            node.getWritable().html = t.innerHTML;
          }
        });
      });
      baseline = JSON.stringify(json());
      loadStats.ready = performance.now() - loadStats.start;
      el.classList.add('kg--ready');
      aiPill = h('<button type="button" class="kg__ai" hidden>✦ Ask AI</button>');
      aiPill.addEventListener('mousedown', ev => ev.preventDefault());
      aiPill.onclick = () => { aiPill.hidden = true; api_.askAI(); };
      el.append(aiPill);
      document.addEventListener('selectionchange', onSel);
      aiStatus().then(s => { aiOn = !!(s && s.configured); }).catch(() => {});
      links();      // warm the link search so the first search answers at once
      readyResolve(true);
      // Grammar (admin/grammar, Harper) underlines the title, the summary and the text being written, when it is there.
      if (checkGrammar) import('../grammar/index.js').then(m => {
        const paper = el.closest('.be__paper') || el;
        grammar = m.attachGrammar(paper, { doc: paper.ownerDocument });
      }).catch(() => {});
    });
  }).catch(err => {
    // The simple editor, so writing never stops.
    console.error(err);
    el.innerHTML = '';
    fallback = richEditor({ html: original, onChange });
    el.append(fallback.el);
    toast(err.message + '. The simple editor is used instead.', 'error');
    readyResolve(false);
  });
  el.kg = api_;            // for tests and other admin code: document.querySelector('.kg').kg
  return api_;
}

// Embed cards only ever hold one player from the embed hosts, whatever was stored.
function sanitizeDoc(node) {
  if (!node || typeof node !== 'object') return;
  if (node.type === 'embed') node.html = safeEmbedHtml(node.html || '');
  if (Array.isArray(node.children)) node.children.forEach(sanitizeDoc);
}

// The commands behind our own card menu items.
function registerCommands(K, editor) {
  const HIGH = 3;
  const topKey = () => {
    const sel = editor._pendingEditorState && editor._pendingEditorState._selection;
    const n = sel && sel.anchor ? sel.anchor.getNode() : null;
    const top = n ? (n.getKey() === 'root' ? null : n.getTopLevelElement() || n) : null;
    return top ? top.getKey() : null;
  };
  const insertAt = (key, command, dataset) => {
    editor.update(() => {
      const st = editor._pendingEditorState;
      const n = key && st._nodeMap.get(key);
      if (n && n.isAttached && n.isAttached() && n.selectStart) n.selectStart();
      else rootOf(editor).selectEnd();
      editor.dispatchCommand(command, dataset);
    });
  };
  const imageCmd = (menuOf(nodeClass(K, 'image'))[0] || {}).insertCommand;
  const galleryCmd = (menuOf(nodeClass(K, 'gallery'))[0] || {}).insertCommand;
  editor.registerCommand(CMD.library, () => {
    const key = topKey();
    pickMedia({ kind: 'image', title: 'Choose a picture' }).then(async it => {
      if (!it) return;
      insertAt(key, imageCmd, await libraryImage(it));
    }).catch(fail);
    return true;
  }, HIGH);
  editor.registerCommand(CMD.gallery, () => {
    const key = topKey();
    pickMany({ title: 'Choose pictures for the gallery' }).then(async list => {
      if (!list || !list.length) return;
      const images = await Promise.all(list.map(libraryImage));
      insertAt(key, galleryCmd, { images: images.map((im, i) => ({ ...im, row: Math.floor(i / 3), caption: '' })) });
    }).catch(fail);
    return true;
  }, HIGH);
  const htmlCmd = (menuOf(nodeClass(K, 'html'))[0] || {}).insertCommand;
  editor.registerCommand(CMD.visual, () => {
    const key = topKey();
    pickVisual().then(id => id && customise({ id, ok: 'Add to the post' })).then(v => { if (v) insertAt(key, htmlCmd, { html: v.marker }); }).catch(fail);
    return true;
  }, HIGH);
  editor.registerCommand(CMD.code, () => {
    const Code = nodeClass(K, 'codeblock');
    const sel = editor._pendingEditorState._selection;
    const n = sel && sel.anchor ? sel.anchor.getNode() : null;
    const top = n && n.getKey() !== 'root' ? n.getTopLevelElement() || n : null;
    const node = new Code({ language: '', code: '', _openInEditMode: true });
    if (top) {
      top.insertAfter(node);
      if (!top.getTextContent().trim() && top.getType() === 'paragraph') top.remove();
    } else rootOf(editor).append(node);
    K.$selectDecoratorNode(node);
    return true;
  }, HIGH);
}
