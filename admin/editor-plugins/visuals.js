// Editor: Add › Visualizations, and customising one on the page. The page keeps a marker with the settings; it is drawn in
// the view only, as publishing does.
import { beforeTheme } from '../design/themekit.js';
import { ATTR, customise, draw, readMarker } from '../visuals.js';

export default function setup(api) {
  const { esc, h, fail } = api.ui;
  const drawn = new WeakSet();

  async function dress() {
    const doc = api.doc;
    if (!doc) return;
    await Promise.all([...doc.querySelectorAll(`[${ATTR}]`)].filter(el => !drawn.has(el)).map(async el => {
      drawn.add(el);
      try {
        const { id, settings } = readMarker(el);
        const r = await draw(id, settings);
        if (!el.isConnected) return;
        if (!doc.getElementById('cms-visuals-view')) beforeTheme(doc, Object.assign(doc.createElement('style'), { id: 'cms-visuals-view', textContent: r.css }));
        const t = doc.createElement('template');
        t.innerHTML = r.html;
        const fresh = t.content.firstElementChild;
        el.classList.add(...fresh.classList);
        el.innerHTML = fresh.innerHTML;
      } catch (e) { /* one that is no longer in the library keeps its name */ }
    }));
    doc.querySelectorAll(`[${ATTR}] [contenteditable]`).forEach(el => el.removeAttribute('contenteditable'));
  }
  api.on('load', dress);
  api.on('change', () => setTimeout(dress, 0));

  const visualOf = sel => sel && sel.closest(`[${ATTR}]`);
  const edit = sel => {
    const el = visualOf(sel);
    customise(readMarker(api.srcOf(el) || el)).then(r => { if (r) { api.replaceBlock(el, r.marker); setTimeout(dress, 0); } }).catch(fail);
  };

  api.addAddTab({
    id: 'cms-visuals', label: 'Visualizations',
    render: async body => {
      body.innerHTML = '<p class="hint">Loading…</p>';
      try {
        const { visuals } = await api.ui.api('visuals');
        body.innerHTML = '';
        const grid = h('<div class="thumbs"></div>');
        body.append(grid, h('<p class="hint fx-gap">Choose one, set its words and numbers, and add it. <a href="/admin/visuals" target="_blank" rel="noopener">Open the library</a></p>'));
        for (const v of visuals) {
          const r = await draw(v.id, {}).catch(() => null);
          if (!r) continue;
          const t = api.ui.thumb({ name: v.name, html: r.html }, `<style>${r.css}</style>${api.stylesHead}`, api.prefix + api.page.slice(0, api.page.lastIndexOf('/') + 1));
          t.classList.add('thumb--small');
          t.setAttribute('aria-label', `Add ${v.name}`);
          t.onclick = () => customise({ id: v.id, ok: 'Add to the page' }).then(x => { if (x) { api.insertHTML(x.marker); setTimeout(dress, 0); } }).catch(fail);
          grid.append(t);
        }
      } catch (err) { body.innerHTML = `<p class="error">${esc(err.message)}</p>`; }
    },
  });

  api.addToolbarButton({ id: 'cms-visual-edit', label: 'Customise', title: 'Change its words, numbers and look', when: s => !!visualOf(s), onClick: edit });
  api.addInspectorSection({ id: 'cms-visual', title: 'Visualization', when: s => !!visualOf(s), render: (body, sel) => {
    const b = h('<button type="button" class="btn btn-primary">Customise</button>');
    b.onclick = () => edit(sel);
    body.append(h('<p class="hint fx-gap-s">Change its words, numbers and look.</p>'), b);
  } });
}
