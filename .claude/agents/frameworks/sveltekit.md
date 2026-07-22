# SvelteKit layer hints

SvelteKit projects use a file-based routing system under `src/routes/` for the interface layer and `src/lib/` for shared application logic. Hooks act as middleware interceptors at the interface boundary, while params provide route parameter matchers.

When you see these directory names, prefer these canonical layers:
- `routes/` → interface
- `lib/` → application
- `hooks/` → interface
- `params/` → interface

Notes:
- `src/routes/` contains both pages (+page.svelte) and server endpoints (+server.ts); both are interface.
- `src/lib/server/` inside `lib/` is application or infrastructure depending on content (DB access = infrastructure).
- `static/` is infrastructure (served assets); treat as outlier if it contains no importable modules.
