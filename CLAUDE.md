# Eterland: notes for coding agents

- Stack: FastAPI + SQLite (`core/db.py`) on the server, Svelte 5 + Vite in `app/`.
- UI work: use the skills in `.claude/skills` (see its README). Start with `impeccable` or `frontend-design` for new screens, the animation skills for motion, `web-design-guidelines` for an accessibility pass, and `playwright-cli` to take screenshots on desktop and phone sizes, light and dark.
- Svelte: follow `svelte-code-writer`. Behind an HTTP proxy (cloud sessions), run `NODE_USE_ENV_PROXY=1 npx @sveltejs/mcp ...` so it can reach svelte.dev.
