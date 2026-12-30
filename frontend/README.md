# ProjectScout Frontend

Next.js 16 (App Router, Turbopack build) + React 19 + TypeScript + Tailwind CSS 4
frontend for ProjectScout, styled as a "deep-space observatory."

The browser only calls same-origin `/api/v1/*`; Next.js rewrites those requests
to the FastAPI backend configured by the server-only `BACKEND_URL` variable.
Session and CSRF cookies stay first-party on the frontend origin.

## Implemented Routes (Phases 1–11 Complete)

| Route | Purpose |
| --- | --- |
| `/` | Landing page with interactive taxonomy orbit (live `GET /api/v1/taxonomies`), provenance rules, phase journey reflecting Phases 1–11 live, and live system status (`/health`, `/ready`). |
| `/login`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email` | Real account flows against the auth API with inline validation, password-strength feedback, rate-limit messaging, anti-enumeration responses, and safe `next` redirects. |
| `/workspace` | Authenticated dashboard: 11-signal completeness ring, live Activity & Planning Hub (`GET /api/v1/me/dashboard` — counts, clickable recent searches, recently viewed projects), session details, academic snapshot, and delivery horizon. |
| `/workspace/profile` | Three independently saved sections: academic basics/goals, skills, and interest domains with dirty tracking, Reset, and backend field-error mapping. |
| `/workspace/search` | Hybrid pgvector + full-text search explorer (`POST /api/v1/search`, replay via `GET /api/v1/search/{query_id}`), full hard-filter panel, deterministic explanations, 10-component breakdown, source links, derived tags, heuristic estimates, Save/View actions, and honest keyword-only degradation. |
| `/workspace/projects/[projectId]` | Project detail view keeping source facts, provenance (`retrieved_at`, evidence IDs), derived tags, and heuristic estimates strictly separated; Save toggle, view tracking, Analyze gaps, and Build roadmap actions. |
| `/workspace/saved` | Saved shortlist with remove action and 2–4 project multi-select comparison launcher. |
| `/workspace/comparisons` | Deterministic side-by-side comparison matrices grouped by Source fact / Derived tag / Estimated, delete action, DB-resolved evidence links, and optional grounded AI narrative generation (HTTP `503` when AI is disabled). |
| `/workspace/roadmaps` | Tabbed Gap reports and Learning roadmaps viewer with matched/missing/uncertain rationales, evidence gaps, heuristic milestone timelines, validation checkpoints, and delete actions. |
| fallbacks | Custom 404, route error boundary, and global error boundary. |

## Local Commands & Checks

```powershell
Copy-Item .env.example .env.local   # BACKEND_URL=http://localhost:8000
npm ci
npm run dev
npm run lint
npm run typecheck   # next typegen && tsc --noEmit
npm run test        # Vitest unit tests (66 tests across 4 files)
npm run build       # requires server-only BACKEND_URL at build time
```

Container deployment uses `frontend/Dockerfile` (pass `--build-arg BACKEND_URL=...`
because Next.js compiles rewrites at build time). See [../docs/progress.md](../docs/progress.md)
and [../docs/case-study.md](../docs/case-study.md) for verification details and caveats.
