# Agent skills for UI work

These skills help Claude Code (and other agents that read `.claude/skills`) build cleaner, better animated and more accessible interfaces for Eterland. They are copied unchanged from their upstream repositories; each folder keeps its own `LICENSE`.

| Skills | Source | License |
|---|---|---|
| `impeccable` | [pbakaus/impeccable](https://github.com/pbakaus/impeccable) (v0.1.51 of the skill) | Apache-2.0 (see `NOTICE.md`) |
| `animate`, `animation-performance`, `animation-vocabulary`, `apple-design`, `ask-emil`, `break-ui`, `choreograph`, `emil-design-eng`, `find-animation-opportunities`, `fix-layout-shift`, `gestures`, `improve-animations`, `interrupt-ui`, `learn-taste`, `mobile-native`, `pick-ui-library`, `prototype`, `remove-animations`, `review-animations` | [emilkowalski/skills](https://github.com/emilkowalski/skills) | MIT |
| `frontend-design` | [anthropics/claude-plugins-official](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/frontend-design) | Apache-2.0 |
| `svelte-code-writer`, `svelte-core-bestpractices` | [sveltejs/ai-tools](https://github.com/sveltejs/ai-tools) | MIT |
| `playwright-cli` | [microsoft/playwright-cli](https://github.com/microsoft/playwright-cli) | Apache-2.0 |
| `web-design-guidelines` | [vercel-labs/agent-skills](https://github.com/vercel-labs/agent-skills) | MIT |

## Requirements

- `playwright-cli`: `npm install -g @playwright/cli@latest` (Node 20+).
- Svelte skills and the `svelte` MCP server in `/.mcp.json` call `npx @sveltejs/mcp`, which needs `svelte.dev` to be reachable. Behind an HTTP proxy, run it with `NODE_USE_ENV_PROXY=1` (Node 22.21+).

## Updating

Re-copy a folder from its upstream repository and keep its `LICENSE` file next to it.
