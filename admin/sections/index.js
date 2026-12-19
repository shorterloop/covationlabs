// Admin sections added by features. Each feature module exports a default
// array of { id, label, icon, group, order, perm, view(main, ctx) }.
// To add a feature: create sections/<name>.js and list it below.
const modules = await Promise.all([
  'blog', 'design', 'ai', 'media', 'forms', 'leads', 'team', 'seo', 'grammar', 'webmaster', 'health', 'urls', 'stats', 'githubpush', 'seoskills', 'mcp', 'visuals',
].map(name => import(`./${name}.js`).then(m => m.default || [], e => { console.warn(`Section ${name} did not load`, e); return []; })));

export const SECTIONS = modules.flat();
