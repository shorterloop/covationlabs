// Visualizations: the library. Charts comes with the CMS; people with code access upload others (features/visuals.py). They are
// added to pages from Add › Visualizations and to posts from + › Visualization, and customised there.
import { api, esc, h, toast, fail, confirmBox, formBox, modal, upload } from '../common.js';
import { customise, draw, show } from '../visuals.js';

const ICON = '<path d="M4 20h16"/><path d="M7 20v-7M12 20V5M17 20v-10"/>';
const where = list => (list.length ? `On ${list.slice(0, 4).map(esc).join(', ')}${list.length > 4 ? ` and ${list.length - 4} more` : ''}` : 'Not on any page or post yet');

// Choosing the files: a new one ({}), or new files for one ({ id, name }).
function uploadBox(v, again) {
  const body = h(`<div>${v.id ? '<p class="hint">The words and settings made on your pages stay, where the new files still have the same field.</p>'
    : '<div class="field"><label for="vz-new">Name</label><input id="vz-new" class="input" placeholder="Taken from the files when empty"></div>'}
    <div class="field"><label for="vz-file">Files</label><input id="vz-file" type="file" accept=".zip,.html,.htm">
    <p class="hint">A .zip with the built script, styles and pictures, or one .html file. Put a visual.json in the zip to choose the words and settings people can change.</p></div>
    <p class="hint">Its script runs on your site, so upload only code you trust.</p></div>`);
  modal({ title: v.id ? `New files for ${v.name}` : 'Upload a visualization', body, actions: [{ label: 'Cancel' }, { label: 'Upload', kind: 'primary', onClick: async () => {
    const file = body.querySelector('#vz-file').files[0];
    if (!file) { toast('Choose a file first', 'error'); return false; }
    const q = new URLSearchParams({ file: file.name, ...(v.id ? { id: v.id } : { name: body.querySelector('#vz-new').value }) });
    const r = await upload('visuals/upload?' + q, file);
    toast(r.left.length ? `Uploaded. Left out: ${r.left.slice(0, 3).join(', ')}${r.left.length > 3 ? ` and ${r.left.length - 3} more` : ''}` : v.id ? 'Replaced. Publish to update your site.' : 'Uploaded', 'ok');
    again();
  } }] });
}

async function view(main, ctx) {
  const d = await api('visuals').catch(fail);
  if (!d) return;
  ctx.header(main, 'Visualizations', 'Add one to a page or a post, then set its words, numbers and look there.',
    d.canUpload ? '<button class="btn btn-primary" data-new>Upload a visualization</button>' : '');
  if (d.canUpload) main.querySelector('[data-new]').onclick = () => uploadBox({}, ctx.route);
  const grid = h('<div class="grid"></div>');
  for (const v of d.visuals) {
    const mine = d.canUpload && !v.builtin;
    const card = h(`<section class="card"><div class="card__head"><h2>${esc(v.name)}</h2></div><div class="vz-pick__art"></div><div class="card__body">
      ${v.description ? `<p>${esc(v.description)}</p>` : ''}<p class="hint">${v.builtin ? 'Comes with the CMS. ' : ''}${where(d.usedOn[v.id] || [])}</p></div>
      <div class="card__foot"><button class="btn btn-sm" data-try>Try it</button>${mine ? '<button class="btn btn-sm btn-ghost" data-files>Replace files</button><button class="btn btn-sm btn-ghost" data-name>Rename</button><button class="btn btn-sm btn-ghost btn-danger row-end" data-del>Delete</button>' : ''}</div></section>`);
    const art = card.querySelector('.vz-pick__art');
    draw(v.id, {}).then(r => show(art, r)).catch(err => { art.textContent = err.message; });
    card.querySelector('[data-try]').onclick = () => customise({ id: v.id, ok: null }).catch(fail);
    if (mine) {
      card.querySelector('[data-files]').onclick = () => uploadBox(v, ctx.route);
      card.querySelector('[data-name]').onclick = async () => {
        const r = await formBox('Rename', [{ name: 'name', label: 'Name', value: v.name }, { name: 'description', label: 'What it shows', type: 'textarea', value: v.description }],
          { onSave: x => api('visuals/save', { method: 'POST', json: { id: v.id, ...x } }) });
        if (r) ctx.route();
      };
      card.querySelector('[data-del]').onclick = async () => {
        if (!await confirmBox('Delete this visualization?', `${esc(v.name)} and its files are deleted.`, { ok: 'Delete', danger: true })) return;
        try { await api('visuals/delete', { method: 'POST', json: { id: v.id } }); toast('Deleted', 'ok'); ctx.route(); } catch (err) { fail(err); }
      };
    }
    grid.append(card);
  }
  main.append(grid);
}

export default [{ id: 'visuals', label: 'Visualizations', icon: ICON, group: 'Content', order: 66, perm: 'site.view', view }];
