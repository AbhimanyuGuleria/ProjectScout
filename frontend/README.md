# ProjectScout Frontend

Next.js 16 (App Router, Turbopack build) + React 19 + TypeScript + Tailwind CSS 4
frontend for ProjectScout, styled as a “deep-space observatory” (obsidian/navy
surfaces, cyan/teal signal accents, indigo and amber highlights, glass panels,
fine grids, restrained motion, Geist Sans/Mono).

The browser only calls same-origin `/api/v1/*`; Next.js rewrites those requests
to the FastAPI backend configured by the server-only `BACKEND_URL` variable.
Session and CSRF cookies stay first-party on the frontend origin.

## What is implemented (Phases 3 and 5)

| Route | Purpose |
| --- | --- |
| `/` | Landing page with interactive taxonomy orbit (live `GET /api/v1/taxonomies`), provenance rules, phase journey reflecting Phases 1–5 live, live system status (`/health`, `/ready`), and labelled roadmap cards. |
| `/login`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email` | Real account flows against the Phase 2 auth API, with inline validation, password-strength feedback, rate-limit messaging, generic anti-enumeration responses, and safe `next` redirects. |
| `/workspace` | Authenticated overview: 11-signal completeness ring, next best step, session/security details, academic snapshot, learning goals, saved skills/domains, search call-to-action, and live-vs-planned horizon. |
| `/workspace/profile` | Three independently saved sections: academic basics and goals (`PUT /me/profile`), skills (`PUT /me/skills`), and interest domains (`PUT /me/domains`), each with dirty tracking, Reset, and backend field-error mapping. |
| `/workspace/search` | Authenticated search explorer (`POST /api/v1/search`): query form, full hard-filter panel (branch, category, domains, technologies, difficulty, duration, hardware), loading skeleton, validation/empty/error/degraded states, and result cards with deterministic explanations, full score-contribution breakdown, stored source links (validated `http(s)` only, safe `rel`), derived tags, and heuristic enrichment visually separated from source facts. |
| fallbacks | Custom 404, route error boundary, and global error boundary. |

Not implemented yet (shown only as labelled, non-interactive “planned” items):
public connector/catalog screens, project detail pages, saved projects,
comparisons, AI summaries, gap analysis, roadmaps, and job polling/operations.

## Architecture notes

- `src/lib/api.ts` — typed API client. Sends `credentials: "include"`, reads the
  JS-readable `projectscout_csrf` cookie and attaches `X-CSRF-Token` on
  mutations, parses the backend error envelope into `ApiError`, maps Pydantic
  field errors, and dispatches `projectscout:session-expired` on 401 for
  authenticated endpoints. Session tokens are never stored in web storage.
- `src/components/providers/auth-provider.tsx` — client-side session bootstrap
  from `GET /api/v1/auth/session`. Workspace route guards are UX-only; the
  backend remains the final authority for every request.
- `src/app/globals.css` — Tailwind CSS 4 theme tokens, glass/grid/orbit
  utilities, focus-visible rings, skeleton shimmer, and reduced-motion rules.
- `src/lib/profile.ts` — profile draft/dirty/completeness pure logic with unit
  tests.
- `src/lib/search.ts` — Phase 5 search types/labels/helpers with unit tests:
  filter draft building and validation, chip labels/fallbacks for unknown
  taxonomy values, component ordering and contribution normalization, retrieval
  mode/degraded descriptions, attribution entries, and safe `http(s)` source
  link parsing.
- `src/components/workspace/search-explorer.tsx`,
  `search-filter-panel.tsx`, and `search-result-card.tsx` — client search
  experience; the route's server `page.tsx` owns metadata.
- `error.tsx` uses the Next 16.5 `{ error, retry }` props contract;
  `global-error.tsx` renders its own `<html>/<body>`. Components using
  `useSearchParams`/`usePathname` are wrapped in `<Suspense>`.

## Local commands

```powershell
Copy-Item .env.example .env.local   # BACKEND_URL=http://localhost:8000
npm ci
npm run dev
```

Open `http://localhost:3000`. Run `npm run build` before `npm run start` for a
production build. `BACKEND_URL` is compiled into rewrites at build time, so set
it before `npm run build` and rebuild whenever it changes.

## Checks

```powershell
npm run lint
npm run typecheck   # next typegen && tsc --noEmit
npm run test        # Vitest: 64 tests across 4 files (API client, validation, profile logic, search helpers)
npm run build       # requires server-only BACKEND_URL at build time
```

`npm run test` uses Vitest (`vitest.config.mts`, node environment with
lightweight DOM stubs). Browser QA (desktop + mobile Chrome with axe-core
accessibility scans) was performed externally against the production build and
local backend for the Phase 3 screens; the Phase 5 `/workspace/search` page was
verified by lint, typecheck, unit tests, and production build but browser QA was
not rerun for it. It is not yet committed as an in-repo E2E suite. See
[../docs/progress.md](../docs/progress.md) for results and limitations.

See the repository root `README.md` for full-stack setup and `docs/` for the
approved architecture and roadmap.
