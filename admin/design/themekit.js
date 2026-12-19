// The template's look in the admin and the editor: what the theme kit found (GET /api/design/themekit), colour
// choices that start from the template's own colours, and the template's classes on library blocks in the view.
// No imports: callers pass their api() so this works in the admin and in the editor alike.

const PRIMARY = ['lib-btn--primary', 'lib-btn--gradient', 'lib-btn--light'];
const SECONDARY = ['lib-btn--outline', 'lib-btn--secondary'];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

let cached = null;
export async function themeKit(api, fresh = false) {
  if (!fresh && cached) return cached;
  cached = api('design/themekit').catch(() => null);
  return cached;
}
export const forgetKit = () => { cached = null; };

// ---- the classes our markup gets (mirror of features/_themekit.py)
export function btnClasses(kit, kind = 'primary', size = '') {
  const b = (kit && kit.buttons) || {};
  const v = kind === 'primary' || kind === 'secondary' ? b[kind] : b.primary;
  if (v == null) return `cms-btn cms-btn--${kind}${size === 'sm' || size === 'lg' ? ` cms-btn--${size}` : ''}`;
  const extra = size === 'sm' ? b.small : size === 'lg' ? b.large : '';
  return [v, extra].filter(Boolean).join(' ');
}
export function inputClasses(kit, tag = 'input') {
  const i = (kit && kit.input) || {};
  if (i.own || (!i.class && !i.field && !i.form && !i.bare)) return 'cms-input';
  return i[tag === 'select' ? 'select' : tag === 'textarea' ? 'textarea' : 'class'] || '';
}

// Library blocks: add the template's classes to their buttons, fields, forms and headings (the build does the same).
export function themeClasses(root, kit) {
  if (!kit || !root) return;
  for (const el of root.querySelectorAll('[data-lib] [class*="lib-"]')) {
    const cls = [...el.classList];
    if (cls.includes('cms-tk')) continue;
    const tag = el.tagName.toLowerCase();
    let add = [];
    if (cls.includes('lib-btn')) {
      const kind = cls.some(c => PRIMARY.includes(c)) ? 'primary' : cls.some(c => SECONDARY.includes(c)) ? 'secondary' : '';
      if (kind && kit.buttons && kit.buttons[kind] != null) add = btnClasses(kit, kind, cls.includes('lib-btn--sm') ? 'sm' : cls.includes('lib-btn--lg') ? 'lg' : '').split(' ');
    } else if (cls.includes('lib-input') && ['input', 'select', 'textarea'].includes(tag)) {
      const c = inputClasses(kit, tag);
      if (c === 'cms-input') continue;
      add = c.split(' ');
      if (!add.filter(Boolean).length) { el.classList.add('cms-tk'); continue; }
    } else if (tag === 'form' && (cls.includes('lib-form') || cls.includes('lib-form-card'))) {
      add = ((kit.input || {}).form || (kit.input || {}).field || '').split(' ');
    } else if ((tag === 'h1' || tag === 'h2') && cls.includes('lib-' + tag)) {
      add = ((kit.heading || {})[tag] || '').split(' ');
    }
    add = add.filter(Boolean);
    if (!add.length) continue;
    el.classList.add(...add, 'cms-tk');
    el.dataset.cmsTk = add.join(' ');
  }
}
// Take them off again before the page is saved: the drafts keep only lib-* classes.
export function unthemeClasses(root) {
  for (const el of root.querySelectorAll('[data-cms-tk]')) {
    const own = el.dataset.cmsTk.split(' ');
    el.classList.remove('cms-tk', ...own.filter(c => !c.startsWith('lib-')));
    el.removeAttribute('data-cms-tk');
  }
}
// The same on a piece of HTML (library thumbnails).
export function themeHtml(html, kit) {
  if (!kit) return html;
  const t = document.createElement('template');
  t.innerHTML = html;
  themeClasses(t.content, kit);
  t.content.querySelectorAll('[data-cms-tk]').forEach(el => el.removeAttribute('data-cms-tk'));
  return t.innerHTML;
}

const OURS = ['data-cms-theme', 'data-cms-forms', 'data-cms-faq', 'data-cms-visuals', 'data-cms-consent', 'data-cms-blog', 'data-cms-preview'];
// Put a <style> or <link> into a document's head before the template's stylesheets, so the template wins every tie.
export function beforeTheme(doc, node) {
  const first = [...doc.head.querySelectorAll('link[rel~="stylesheet"], style')]
    .find(n => !/^(cms-|blog-css)/.test(n.id || '') && !OURS.some(a => n.hasAttribute(a)));
  doc.head.insertBefore(node, first || null);
  return node;
}
// The bridge (--cms-* variables pointing at the template's own) and our fallback look, first in the head.
export function addBridge(doc, kit) {
  if (!kit || !kit.bridge || doc.querySelector('style[data-cms-theme]')) return;
  const st = doc.createElement('style');
  st.setAttribute('data-cms-theme', '');
  st.textContent = kit.bridge;
  doc.head.prepend(st);
}

// ---- colour choices that start from the template
// The template's value of one colour role, for a swatch: { css: 'var(--accent-crimson)', hex: '#C92A2A' }.
export function templateColour(kit, role) {
  if (!kit) return null;
  const css = (kit.colors || {})[role] || '', hex = (kit.resolved || {})[role] || '';
  return css || hex ? { css, hex: /^#[0-9a-f]{6}$/i.test(hex) ? hex : '' } : null;
}

// One colour setting: "From your template" (the value is '') or "Your colour" (a #hex), with a way back.
// opts: { label, value, kit, role, fallback, onChange(v), disabled, h }; inherited: { value, label } when '' means
// another setting of ours (the forms' default colour) rather than the template.
export function colourChoice({ label, value, kit, role, fallback = '#445dad', onChange, disabled = false, h, note = '', inherited = null }) {
  const t = inherited && inherited.value ? { css: '', hex: inherited.value, label: inherited.label } : templateColour(kit, role);
  const el = h(`<div class="fx-tc" role="group" aria-label="${esc(label)}">
    <span class="fx-tc__sw" aria-hidden="true"></span>
    <span class="fx-tc__text"><strong>${esc(label)}</strong><span class="hint" data-src></span></span>
    <input type="color" aria-label="${esc(label)}: your colour"${disabled ? ' disabled' : ''}>
    <button type="button" class="btn btn-xs btn-ghost" data-swap${disabled ? ' disabled' : ''}></button></div>`);
  const sw = el.querySelector('.fx-tc__sw'), src = el.querySelector('[data-src]'), pick = el.querySelector('input'), swap = el.querySelector('[data-swap]');
  let own = value || '';
  const fromTemplate = () => (t && (t.hex || t.css)) || '';
  const draw = () => {
    if (own) {
      sw.style.background = own;
      src.textContent = `Your colour · ${own}`;
      pick.hidden = false; pick.value = /^#[0-9a-f]{6}$/i.test(own) ? own : fallback;
      swap.textContent = t && !t.label ? 'Back to the template’s' : 'Back to the default';
    } else {
      sw.style.background = fromTemplate() || fallback;
      src.textContent = t ? `${t.label || 'From your template'} · ${t.hex || t.css}${note ? ' · ' + note : ''}` : (note || 'Default');
      pick.hidden = true;
      swap.textContent = 'Use my own colour';
    }
    el.classList.toggle('fx-tc--own', !!own);
  };
  pick.oninput = () => { own = pick.value; draw(); onChange && onChange(own); };
  swap.onclick = () => {
    if (own) { own = ''; draw(); onChange && onChange(''); return; }
    own = (t && t.hex) || fallback; draw(); onChange && onChange(own); pick.click();
  };
  draw();
  return el;
}

// The site's own stylesheets (from the home page's draft), with root addresses pointed at /preview/, so admin
// previews look like the live site. Our own (data-cms) styles are left out: the caller adds them first.
let headP = null;
export function siteHead(api) {
  return headP ||= api('page?path=index.html').then(raw => {
    const head = (String(raw).match(/<head[^>]*>([\s\S]*?)<\/head>/i) || ['', ''])[1];
    return (head.match(/<link[^>]+rel=["']?stylesheet[^>]*>|<style[\s\S]*?<\/style>/gi) || [])
      .filter(x => !/data-cms|id=["']?(cms-|blog-css)/i.test(x))
      .map(x => x.replace(/(href=["']?)\/(?!\/|preview\/)/i, '$1/preview/').replace(/url\((['"]?)\/(?!\/|preview\/)/g, 'url($1/preview/'))
      .join('\n');
  }).catch(() => '');
}
