# Next.js layer hints

Next.js projects use either the Pages Router (`pages/`) or the App Router (`app/`) for the interface layer. Shared components, utilities, and library code live in `lib/` or `utils/` as application-layer helpers. The `public/` directory holds static assets at infrastructure level.

When you see these directory names, prefer these canonical layers:
- `pages/` → interface
- `app/` → interface
- `components/` → interface
- `lib/` → application
- `utils/` → application
- `public/` → infrastructure
- `api/` → interface

Notes:
- `pages/api/` and `app/api/` are server-side API routes; treat as interface even though they contain server logic.
- `components/` is interface because it directly renders UI; move to application only if it contains pure business logic.
- `middleware.ts` at the root is interface (request interceptor), not infrastructure.
