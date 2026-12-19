// Editor plugins added by features. Each module's default export is setup(api);
// see the plugin API at the end of editor.js. To add one, create editor-plugins/<name>.js and list it below.
const modules = await Promise.all([
  'design', 'ai', 'media', 'forms', 'seo', 'blog', 'team', 'grammar', 'text', 'buildview', 'visuals',
].map(name => import(`./${name}.js`).then(m => m.default, e => { console.warn(`Editor plugin ${name} did not load`, e); return null; })));

export const PLUGINS = modules.filter(f => typeof f === 'function');
