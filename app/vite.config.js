import { defineConfig } from 'vite';
import { svelte } from '@sveltejs/vite-plugin-svelte';

// A phone keeps :hover on what was last tapped (a card stays lifted, a button stays grey). Every hover rule of the
// app, in any component, is therefore written for devices that really hover: no rule to remember when adding one.
const hoverOnlyWithAMouse = {
  postcssPlugin: 'hover-only-with-a-mouse',
  OnceExit(root, { AtRule }) {
    const rules = [];
    root.walkRules((rule) => {
      if (!rule.selector.includes(':hover')) return;
      for (let p = rule.parent; p; p = p.parent) if (p.type === 'atrule' && (/keyframes$/.test(p.name) || p.params.includes('hover: hover'))) return;
      rules.push(rule);
    });
    for (const rule of rules) {
      const kept = rule.selectors.filter((s) => !s.includes(':hover'));
      if (kept.length) rule.cloneBefore({ selectors: kept });
      const media = new AtRule({ name: 'media', params: '(hover: hover) and (pointer: fine)', source: rule.source });
      const copy = rule.clone({ selectors: rule.selectors.filter((s) => s.includes(':hover')) });
      media.append(copy);
      rule.replaceWith(media);
    }
  },
};

// Dev: `bun run dev` proxies /api to the local backend (python -m server.main).
export default defineConfig({
  plugins: [svelte()],
  css: { postcss: { plugins: [hoverOnlyWithAMouse] } },
  server: { proxy: { '/api': 'http://127.0.0.1:8710' } },
  build: { target: 'es2022', assetsInlineLimit: 0 },
});
