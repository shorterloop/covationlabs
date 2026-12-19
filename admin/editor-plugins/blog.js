// Editor: Add › Blog, blocks that list the latest posts or resources. They fill themselves at every publish
// (features/blog.py transform_html), so the page always shows what is current.
export default function setup(api) {
  let data = null;
  const load = () => (data ||= api.ui.api('blog/blocks').catch(() => ({ blocks: [] })));
  load();
  api.addAddTab({
    id: 'blog', label: 'Blog',
    render: async body => {
      body.innerHTML = '<p class="hint" style="padding:8px">Loading…</p>';
      const { blocks } = await load();
      body.innerHTML = '';
      if (!blocks.length) { body.append(api.ui.h('<p class="hint" style="padding:8px">Blog blocks are not available.</p>')); return; }
      body.append(api.ui.h('<p class="hint" style="padding:0 8px 8px">These lists update themselves with every publish.</p>'));
      let cat = '';
      let grid = null;
      for (const b of blocks) {
        if (b.category !== cat) {
          cat = b.category;
          body.append(api.ui.h(`<div class="cat">${api.ui.esc(cat)}</div>`));
          grid = api.ui.h('<div class="thumbs"></div>');
          body.append(grid);
        }
        const t = api.ui.thumb(b, api.stylesHead, api.prefix + api.page.slice(0, api.page.lastIndexOf('/') + 1));
        t.onclick = () => api.insertHTML(b.html);
        grid.append(t);
      }
    },
  });
}
