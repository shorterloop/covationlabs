// Live thumbnails of blocks, drawn with the site's own stylesheets.
import { revealHidden } from './reveal.js';
import { esc } from './common.js';

// Turn site-root addresses into draft addresses, so previews show unpublished files.
export function toPreview(html, prefix = '/admin/preview/') {
  prefix = prefix.replace(/^(\/admin\/preview\/).*/, '$1');   // a page in a folder: the site's root is still the draft's root
  return html.replace(/(\s(?:src|href|poster|data-src)=["'])\/(?!\/|preview\/|theme-preview\/|admin\/|api\/)/g, `$1${prefix}`)
    .replace(/(\ssrcset=["'])([^"']*)/g, (m, a, set) => a + set.split(',').map(s => s.trim().replace(/^\/(?!\/)/, prefix)).join(', '));
}

// The stylesheets of a page, as head markup for a preview frame.
export function stylesOf(pageHtml, prefix = '/admin/preview/') {
  const doc = new DOMParser().parseFromString(pageHtml, 'text/html');
  const parts = [...doc.head.querySelectorAll('link[rel~="stylesheet"], style')].map(el => el.outerHTML);
  return toPreview(parts.join('\n'), prefix);
}

export function frameDoc(html, head, prefix = '/admin/preview/') {
  return `<!doctype html><html><head><meta charset="utf-8"><base href="${prefix}">${head}
<style>html,body{margin:0;overflow:hidden;pointer-events:none}body{min-height:0!important}body>:only-child:not(section):not(article):not(header):not(footer):not(div){margin:24px!important}</style></head>
<body>${toPreview(html, prefix)}</body></html>`;
}

// A thumbnail button for a block. Frames load only when scrolled into view.
const io = 'IntersectionObserver' in window ? new IntersectionObserver(entries => {
  for (const e of entries) {
    if (!e.isIntersecting) continue;
    const f = e.target;
    f.srcdoc = f.dataset.doc;
    io.unobserve(f);
  }
}, { rootMargin: '200px' }) : null;

export function thumb({ name, description = '', html }, head, prefix) {
  const b = document.createElement('button');
  b.className = 'thumb';
  b.type = 'button';
  b.innerHTML = `<div class="thumb__frame"><iframe tabindex="-1" aria-hidden="true" sandbox="allow-same-origin"></iframe></div>
    <div class="thumb__text"><div class="thumb__name">${esc(name)}</div>${description ? `<div class="thumb__desc">${esc(description)}</div>` : ''}</div>`;
  if (!/^\s*<(section|article|header|footer|main|nav|aside|div|form|figure)\b/i.test(html) || html.length < 260) b.classList.add('thumb--small');
  const f = b.querySelector('iframe');
  f.addEventListener('load', () => { try { revealHidden(f.contentDocument); } catch (e) { /* not ours to read */ } });
  f.dataset.doc = frameDoc(html, head, prefix);
  if (io) io.observe(f); else f.srcdoc = f.dataset.doc;
  b.title = description || name;
  return b;
}

export function groupBy(list, key) {
  const out = new Map();
  for (const item of list) {
    const k = item[key] || 'Other';
    if (!out.has(k)) out.set(k, []);
    out.get(k).push(item);
  }
  return out;
}
