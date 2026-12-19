// The box that customises a visualization where it is placed: in the page editor and in the post editor. It knows Charts and
// the fields of uploaded ones (features/visuals.py), shows the result as you type, and gives back the marker to keep.
import { api, esc, h, toast, fail, modal } from './common.js';
import { previewFrame, designTiles, bindTiles, debounce } from './sections/forms.js';
import { pickMedia } from './media.js';
import { parseTable, draw } from './visuals.js';

const HELP = {
  column: 'The first column holds the names under the columns. Every further column is a series.',
  bar: 'The first column holds the names beside the bars. Every further column is a series.',
  line: 'The first column holds the dates or steps, in order. Every further column is a line. An empty cell is a gap.',
  area: 'The first column holds the dates or steps, in order. Every further column is a series.',
  pie: 'One row for each part: its name and its amount. From the seventh part on, the smallest ones become “Other”.',
  numbers: 'One row for each figure: what it is, the figure, and a short note if you like.',
};

// Resolves with { marker }, or null. ok: the words on the button; null shows it only to try it out.
export async function customise({ id, settings = {}, ok = 'Save' }) {
  const d = await api('visuals');
  const t = d.visuals.find(x => x.id === id);
  if (!t) throw new Error('This visualization is no longer in the library');
  return new Promise(resolve => {
    let done = null, asked = 0, latest = null;
    const body = h(`<div class="fx-split vz-box"><div class="fx-split__main"></div><div class="fx-split__aside"><div class="fx-sticky">
      <div class="row fx-gap-s"><span class="hint">Preview in your site’s style</span><span class="row-end"><button type="button" class="btn btn-xs" data-w="">Desktop</button> <button type="button" class="btn btn-xs" data-w="390px">Phone</button></span></div>
      <p class="error" role="alert" hidden></p></div></div></div>`);
    const pv = previewFrame(560), problem = body.querySelector('.error');
    body.querySelector('.fx-sticky').append(pv.el);
    body.querySelectorAll('[data-w]').forEach(b => { b.onclick = () => { pv.el.style.width = b.dataset.w; }; });
    const form = { changed: () => refresh() };
    const ask = () => draw(id, form.value());
    const show = async () => {
      const n = ++asked;
      try {
        const r = await ask();
        if (n !== asked) return;
        problem.hidden = true;
        latest = r;
        pv.set(r.live, r.css);
        if (form.drawn) form.drawn(r);
      } catch (err) { if (n === asked) { problem.textContent = err.message; problem.hidden = false; } }
    };
    const refresh = debounce(show);
    const main = body.querySelector('.fx-split__main');
    (async () => {
      const first = await draw(id, settings).catch(() => draw(id, {}));     // the settings as the server reads them, defaults filled in
      main.append(id === 'charts' ? chartForm(form, first.settings, d) : fieldsForm(form, first.settings, t));
      show();
    })().catch(err => { main.append(h(`<p class="error">${esc(err.message)}</p>`)); });
    const actions = ok ? [{ label: 'Cancel' }, { label: ok, kind: 'primary', onClick: async () => {
      if (!form.value) return false;
      const r = await ask();
      done = { marker: r.marker };
      return true;
    } }] : [{ label: 'Close' }];
    modal({ title: t.name, body, size: 'full', actions, keep: !!ok }).onClose = () => resolve(done);
  });
}

// Inputs marked data-k, kept in step with s.
function bind(el, s, changed) {
  el.querySelectorAll('[data-k]').forEach(i => {
    const box = i.type === 'checkbox', k = i.dataset.k;
    if (box) i.checked = !!s[k]; else i.value = s[k] ?? '';
    i.addEventListener(i.matches('select') || box ? 'change' : 'input', () => { s[k] = box ? i.checked : i.value; changed(); });
  });
}

// ---------------------------------------------------------------- Charts

function chartForm(form, s, d) {
  const changed = () => form.changed();
  const el = h(`<div><div class="field"><label>Kind</label>${designTiles(d.kinds, s.kind, 'vtype', d.theme)}</div>
    <div class="field"><label for="vz-title">Title above it</label><input id="vz-title" class="input" data-k="title" placeholder="What it shows"></div>
    <div class="field"><label for="vz-intro">Line under the title (optional)</label><input id="vz-intro" class="input" data-k="intro"></div>
    <h3 class="fx-h3">Numbers</h3><p class="hint fx-gap-s" data-help></p><div data-grid></div>
    <h3 class="fx-h3">Details</h3>
    <label class="check" data-only="column bar"><input type="checkbox" data-k="stacked"> Stack the series on top of each other</label>
    <div class="fx-cols fx-gap-s"><div class="field"><label for="vz-prefix">Before every number</label><input id="vz-prefix" class="input" data-k="prefix" maxlength="8" placeholder="$"></div>
    <div class="field"><label for="vz-suffix">After every number</label><input id="vz-suffix" class="input" data-k="suffix" maxlength="12" placeholder="%"></div></div>
    <div class="field" data-colors><label>Colours</label><div class="fx-colors"></div></div>
    <div class="field"><label for="vz-source">Source (optional)</label><input id="vz-source" class="input" data-k="source" placeholder="Source: company survey, 2026"></div>
    <div data-only="column bar line area pie"><label class="check"><input type="checkbox" data-k="showTable"> Let visitors open the numbers as a table</label>
    <p class="hint fx-gap-s">Search engines and screen readers always get the table.</p>
    <div class="field"><label for="vz-label">Words on the link that opens it</label><input id="vz-label" class="input" data-k="tableLabel" placeholder="Show the data"></div></div></div>`);
  const colours = el.querySelector('.fx-colors'), box = el.querySelector('[data-grid]');
  let names = '';
  const fit = () => {
    el.querySelector('[data-help]').textContent = HELP[s.kind];
    el.querySelectorAll('[data-only]').forEach(x => { x.hidden = !x.dataset.only.split(' ').includes(s.kind); });
  };
  const fillGrid = () => { box.innerHTML = ''; box.append(dataGrid(s, changed)); };
  bind(el, s, changed);
  bindTiles(el, kind => {
    if (JSON.stringify(s.cells) === JSON.stringify(d.samples[s.kind])) { s.cells = JSON.parse(JSON.stringify(d.samples[kind])); fillGrid(); }   // still the sample: the new kind's own
    s.kind = kind;
    fit(); changed();
  });
  fillGrid();
  fit();
  form.value = () => s;
  form.drawn = ({ series }) => {
    el.querySelector('[data-colors]').hidden = !series.length;
    if (names === JSON.stringify(series)) return;
    names = JSON.stringify(series);
    colours.innerHTML = '';
    for (const x of series) {
      const usual = /^#/.test(x.color) ? x.color : (d.theme.resolved || {}).accent;
      const c = h(`<span class="fx-color"><input type="color" aria-label="Colour of ${esc(x.name)}"><span>${esc(x.name)}</span><button type="button" class="link" hidden>Reset</button></span>`);
      const input = c.querySelector('input'), reset = c.querySelector('button');
      const show = () => { input.value = s.colors[x.name] || (/^#[0-9a-f]{6}$/i.test(usual || '') ? usual : '#257de0'); reset.hidden = !s.colors[x.name]; };
      input.oninput = () => { s.colors[x.name] = input.value; show(); changed(); };
      reset.onclick = () => { delete s.colors[x.name]; show(); changed(); };
      show();
      colours.append(c);
    }
  };
  return el;
}

// The table of numbers. Pasting cells copied from a spreadsheet fills it from the cell the cursor is in.
function dataGrid(v, changed, what = 'numbers') {
  const el = h(`<div><div class="vz-grid"><table><tbody></tbody></table></div>
    <div class="row fx-gap-s"><button type="button" class="btn btn-sm" data-row>+ Row</button><button type="button" class="btn btn-sm" data-col>+ Column</button>
    <button type="button" class="btn btn-sm btn-ghost" data-csv>Paste or upload a table</button></div></div>`);
  const body = el.querySelector('tbody');
  const width = () => Math.max(2, ...v.cells.map(r => r.length));
  const square = () => { const w = width(); while (v.cells.length < 2) v.cells.push([]); v.cells.forEach(r => { while (r.length < w) r.push(''); }); };
  const draw = () => {
    square();
    body.innerHTML = '';
    v.cells.forEach((row, y) => {
      const tr = document.createElement('tr');
      row.forEach((cell, x) => {
        const td = document.createElement(y ? 'td' : 'th');
        const input = h(`<input class="vz-cell" aria-label="${y ? `Row ${y}` : 'Heading'}, column ${x + 1}">`);
        input.value = cell;
        input.oninput = () => { v.cells[y][x] = input.value; changed(); };
        input.onpaste = e => {
          const t = e.clipboardData.getData('text/plain');
          if (!/[\t\n]/.test(t.trim())) return;
          e.preventDefault();
          parseTable(t).forEach((r, dy) => r.forEach((c, dx) => {
            while (v.cells.length <= y + dy) v.cells.push([]);
            while (v.cells[y + dy].length < x + dx) v.cells[y + dy].push('');
            v.cells[y + dy][x + dx] = c;
          }));
          draw(); changed();
        };
        input.onkeydown = e => {
          if (e.key !== 'Enter') return;
          e.preventDefault();
          if (y === v.cells.length - 1) { v.cells.push([]); draw(); changed(); }
          body.rows[y + 1].cells[x].querySelector('input').focus();
        };
        td.append(input);
        if (!y && x && row.length > 2) td.append(remove(`Remove column ${x + 1}`, () => v.cells.forEach(r => r.splice(x, 1))));
        tr.append(td);
      });
      const end = document.createElement('td');
      end.className = 'vz-end';
      if (y && v.cells.length > 2) end.append(remove(`Remove row ${y}`, () => v.cells.splice(y, 1)));
      tr.append(end);
      body.append(tr);
    });
  };
  const remove = (label, act) => {
    const b = h(`<button type="button" class="vz-x" aria-label="${label}" title="${label}">×</button>`);
    b.onclick = () => { act(); draw(); changed(); };
    return b;
  };
  el.querySelector('[data-row]').onclick = () => { v.cells.push([]); draw(); body.rows[body.rows.length - 1].querySelector('input').focus(); };
  el.querySelector('[data-col]').onclick = () => { const w = width(); v.cells.forEach(r => { r[w] = ''; }); draw(); body.rows[0].cells[w].querySelector('input').focus(); };
  el.querySelector('[data-csv]').onclick = () => {
    const box = h(`<div><p class="hint">The first row holds the headings, the first column the names. This replaces what is in the table.</p>
      <div class="field"><label for="vz-csv">Cells copied from a spreadsheet, or CSV</label><textarea id="vz-csv" class="input vz-csv" spellcheck="false"></textarea></div>
      <label class="btn btn-sm"><input type="file" accept=".csv,.tsv,.txt,text/csv" hidden> Choose a CSV file</label></div>`);
    const area = box.querySelector('textarea');
    box.querySelector('input').onchange = async e => { const f = e.target.files[0]; if (f) area.value = await f.text(); e.target.value = ''; };
    modal({ title: 'Paste or upload a table', body: box, actions: [{ label: 'Cancel' }, { label: 'Use this table', kind: 'primary', onClick: () => {
      const cells = parseTable(area.value);
      if (cells.length < 2) { toast('Paste the headings and at least one row', 'error'); return false; }
      v.cells = cells; draw(); changed();
    } }] });
  };
  draw();
  return el;
}

// ---------------------------------------------------------------- uploaded ones: a control for each of their fields

function fieldsForm(form, s, t) {
  const changed = () => form.changed(), vals = s.values;
  const el = h('<div><div data-fields></div><h3 class="fx-h3">Details</h3></div>'), rows = el.firstElementChild;
  if (!t.fields.length) rows.append(h('<p class="hint">This one has no words or settings to change.</p>'));
  t.fields.forEach((f, i) => {
    const id = `vz-f${i}`, hint = f.help ? `<p class="hint">${esc(f.help)}</p>` : '';
    const control = {
      long: `<textarea id="${id}" class="input" rows="4" data-k="${f.key}"></textarea>`,
      number: `<input id="${id}" class="input" inputmode="decimal" data-k="${f.key}">`,
      color: `<input id="${id}" type="color" data-k="${f.key}">`,
      choice: `<select id="${id}" class="input" data-k="${f.key}">${(f.options || []).map(o => `<option>${esc(o)}</option>`).join('')}</select>`,
      image: `<div class="row"><input id="${id}" class="input" data-k="${f.key}" placeholder="/media/picture.webp"><button type="button" class="btn btn-sm" data-pick>Choose</button></div>`,
      link: `<input id="${id}" class="input" data-k="${f.key}" placeholder="/pricing or https://…">`,
    }[f.type] || `<input id="${id}" class="input" data-k="${f.key}">`;
    let row;
    if (f.type === 'check') row = h(`<div class="field"><label class="check"><input type="checkbox" data-k="${f.key}"> ${esc(f.label)}</label>${hint}</div>`);
    else if (f.type === 'table') {
      row = h(`<div class="field"><label>${esc(f.label)}</label>${hint}<div data-grid></div></div>`);
      const v = { get cells() { return vals[f.key]; }, set cells(x) { vals[f.key] = x; } };
      row.querySelector('[data-grid]').append(dataGrid(v, changed));
    } else row = h(`<div class="field"><label for="${id}">${esc(f.label)}</label>${control}${hint}</div>`);
    const pick = row.querySelector('[data-pick]');
    if (pick) pick.onclick = async () => {
      const m = await pickMedia({ kind: 'image', title: 'Choose a picture' });
      if (m) { const i = row.querySelector('input'); i.value = m.url; i.dispatchEvent(new Event('input')); }
    };
    rows.append(row);
  });
  bind(rows, vals, changed);
  const more = h(`<div><div class="field"><label for="vz-title">Title above it (optional)</label><input id="vz-title" class="input" data-k="title"></div>
    <div class="field"><label for="vz-said">What it shows, in words</label><textarea id="vz-said" class="input" rows="3" data-k="description" placeholder="${esc(t.description || '')}"></textarea>
    <p class="hint">For screen readers, search engines and news feeds.</p></div></div>`);
  bind(more, s, changed);
  el.append(more);
  form.value = () => s;
  return el;
}
