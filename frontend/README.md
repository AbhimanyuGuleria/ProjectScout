# ProjectScout Frontend

Next.js 16 (App Router, Turbopack build) + React 19 + TypeScript + Tailwind CSS 4
frontend for ProjectScout.

The browser only calls same-origin `/api/v1/*`; Next.js rewrites those requests
to the FastAPI backend configured by the server-only `BACKEND_URL` variable.
Session and CSRF cookies stay first-party on the frontend origin.

## Routes

| Route | Purpose |
| --- | --- |
| `/` | Landing page with a natural-language search box (routes to `/workspace/search?q=...`), the interactive branches/topics orbit (live `GET /api/v1/taxonomies`), how matching works, and clear links into the workspace. |
| `/login`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email` | Account flows with inline validation, password-strength feedback, rate-limit messaging, anti-enumeration responses, clear next steps, and safe `next` redirects. |
| `/workspace` | Dashboard with profile completeness, recent searches, recently viewed projects, saved items, and shortcut links to search and learning plans. |
| `/workspace/profile` | Three independently saved sections: academic basics and goals, skills, and topics of interest, with dirty tracking, Reset, and backend field-error mapping. |
| `/workspace/search` | Natural-language search box with editable parsed chips, collapsible optional refine filters, live discovery with friendly progress (`POST /api/v1/search/discover`, polls `GET /api/v1/jobs/{job_id}`, then `POST /api/v1/search`), replay via `GET /api/v1/search/{query_id}`, match score with plain-language "why this matches you", project cards, Save/View actions, and a clear notice with stored results if a source fails or times out. |
| `/workspace/projects/[projectId]` | Project detail view showing what the project does, technologies, estimated difficulty/time, grouped links to papers/datasets/project pages from stored sources, "why this matches you", Save toggle, view tracking, Analyze gaps, Build roadmap, and an optional grounded "Improve this project" section (hidden when AI is not configured). |
| `/workspace/saved` | Saved shortlist with remove action and 2–4 project multi-select comparison launcher. |
| `/workspace/comparisons` | Side-by-side comparison matrix grouped by source facts / suggested tags / estimates, delete action, stored source links, and optional grounded AI summary (hidden when AI is not configured). |
| `/workspace/roadmaps` | Tabbed "What to learn" reports and learning plan viewer with matched/missing/uncertain explanations, sources to fill gaps, estimated timelines, checkpoints, and delete actions. |
| fallbacks | Plain-language 404, route error, and global error pages. |

Student-facing text avoids internal jargon (no phase numbers, status panels,
query IDs, embedding model names, or retrieval-mode labels). AI buttons are
shown only when `GET /api/v1/ai/status` reports a configured provider.

## Local Commands & Checks

```powershell
Copy-Item .env.example .env.local   # BACKEND_URL=http://localhost:8000
npm ci
npm run dev
npm run lint
npm run typecheck   # next typegen && tsc --noEmit
npm run test        # Vitest unit tests (88 tests across 6 files)
npm run build       # requires server-only BACKEND_URL at build time
```

For live discovery to complete, the backend worker must be running (Compose
starts it automatically; see the root [README.md](../README.md)). Without the
optional embeddings runtime, search still returns keyword-ranked results.

Container deployment uses `frontend/Dockerfile` (pass `--build-arg BACKEND_URL=...`
because Next.js compiles rewrites at build time). See [../docs/progress.md](../docs/progress.md)
and [../docs/case-study.md](../docs/case-study.md) for verification details and caveats.
