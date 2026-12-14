import { defineConfig } from 'vite';
import { svelte } from '@sveltejs/vite-plugin-svelte';

// Dev: `bun run dev` proxies /api to the local backend (python -m server.main).
export default defineConfig({
  plugins: [svelte()],
  server: { proxy: { '/api': 'http://127.0.0.1:8710' } },
  build: { target: 'es2022', assetsInlineLimit: 0 },
});
