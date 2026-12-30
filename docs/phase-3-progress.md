# Phase 3 Progress and Verification (Archived)

**Date:** 2026-12-29
**Phase:** 3 — Frontend foundation
**Status:** Complete for code, checks, browser QA, and documentation. Docker
runtime/image build, email delivery, remote CI execution, and retention cleanup
remain documented environment/scope limits.

> Archived record. Phase 4 (source connectors) is implemented and verified in
> [progress.md](progress.md). Phase 2 is archived in
> [phase-2-progress.md](phase-2-progress.md) and Phase 1 in
> [phase-1-progress.md](phase-1-progress.md).

Phase 1 is archived in [phase-1-progress.md](phase-1-progress.md) (commit
`a05f53c`) and Phase 2 in [phase-2-progress.md](phase-2-progress.md) (commit
`eecabde`). No backend source changed in Phase 3.

## 1. Deliverables Checklist

- [x] **Design system and theme:** Tailwind CSS 4 theme tokens and utilities in
      `src/app/globals.css` for a “deep-space observatory” identity —
      obsidian/navy surfaces, cyan/teal signal accents, indigo/orbit and
      amber/ember highlights, fine grid and radial backdrops, glass panels,
      Geist Sans/Mono typography, custom scrollbars, focus-visible rings,
      skeleton shimmer, and restrained keyframe motion. All motion respects
      `prefers-reduced-motion`.
- [x] **Shared UI primitives:** `Button`/`buttonClasses` (six variants, four
      sizes, loading state), `PasswordField` (visibility toggle), `Spinner`/
      `Skeleton`, `StatePanel` (empty/error with retry), and `SegmentedControl`
      (accessible radio group with roving tabindex and arrow-key navigation).
- [x] **Typed API client:** `src/lib/api.ts` calls only same-origin
      `/api/v1/*` with `credentials: "include"`, reads the JS-readable
      `projectscout_csrf` cookie and attaches `X-CSRF-Token` on mutations, parses
      the backend error envelope into `ApiError` (status, code, message,
      request id, details, `Retry-After`), maps Pydantic field errors with
      `fieldError`/`fieldErrorAt`, supports `AbortSignal`, and dispatches
      `projectscout:session-expired` on 401 for authenticated endpoints.
- [x] **Auth state and guards:** `AuthProvider` bootstraps from
      `GET /api/v1/auth/session`, exposes login/register/logout/refresh, keeps
      the session cookie server-only (`HttpOnly`), and clears state on
      session-expired events. Workspace route guards are UX-only; the backend
      remains the final authority for every request.
- [x] **Live landing page:** new observatory hero, live taxonomy orbit (all
      seeded branches plotted as interactive nodes with specializations,
      related domains, and live counts from `GET /api/v1/taxonomies`), dark
      “three information types” provenance rule, phase journey, live system
      status panel (`GET /api/v1/health` + `/api/v1/ready`), and honest roadmap
      cards marked planned vs live.
- [x] **Real auth screens:** `/login`, `/register`, `/forgot-password`,
      `/reset-password`, `/verify-email` with shared `AuthShell`, accessible
      labels, inline validation, password-strength meter, rate-limit and
      field-error messaging, generic anti-enumeration accepted panels, safe
      `next` redirect sanitization, token prefill from query strings, and
      single-use token error handling.
- [x] **Workspace shell:** `/workspace` and `/workspace/profile` with desktop
      sidebar, mobile header, mobile bottom navigation (Overview, Profile,
      Sign out), user card with real email/verification/session-expiry data,
      active-route highlighting, and Phase 4–7 roadmap items rendered as
      non-interactive “not available yet” placeholders with screen-reader text.
- [x] **Profile overview:** `/workspace` reads `GET /api/v1/me/profile` plus
      taxonomy and renders the 11-signal completeness ring, next best step,
      session and security details, academic snapshot, learning goals, saved
      skills/domains, and live-vs-planned delivery horizon.
- [x] **Profile builder:** `/workspace/profile` with three independently saved
      sections — academic foundation and goals (`PUT /me/profile`), skills
      (`PUT /me/skills`, search, proficiency, 50 limit), and interest domains
      (`PUT /me/domains`, search, branch-related filter, 30 limit). Each section
      tracks its own dirty state and saved snapshot, supports Reset, maps
      backend field errors to inputs, warns on unload when dirty, and scrolls to
      hash-targeted sections.
- [x] **Honest states and fallbacks:** loading skeletons, empty states,
      retryable error panels, inline toast notifications (`role="status"` /
      `role="alert"`), custom 404, route error boundary, and global error
      boundary. Planned features are labelled and non-interactive; no invented
      projects, papers, datasets, URLs, or simulated results are shown.
- [x] **Accessibility:** semantic landmarks and heading order, accessible names
      that include visible text, WAI-ARIA radio-group keyboard support, labelled
      form fields and error associations, keyboard-focusable scroll regions,
      valid definition lists, visible focus rings, and reduced-motion support.
      Automated axe-core scans report **0 violations** across 12 page states.
- [x] **Unit tests:** Vitest configuration (`vitest.config.mts`, node
      environment with lightweight DOM stubs) and 50 tests across
      `validation.test.ts`, `profile.test.ts`, and `api.test.ts`; `npm run test`
      added to `package.json` and the CI frontend job.
- [x] **Documentation:** `README.md`, `frontend/README.md`,
      [api.md](api.md), [security.md](security.md),
      [architecture.md](architecture.md), [deployment.md](deployment.md),
      [evaluation.md](evaluation.md), and [phase-0-plan.md](phase-0-plan.md)
      updated; Phase 2 record archived as
      [phase-2-progress.md](phase-2-progress.md).
- [ ] **Compose runtime and image build** on a Docker-capable host — not
      verified locally because Docker CLI/daemon is absent (carried over from
      Phase 2; see [Section 4](#4-environment-limitations-and-remaining-limits)).
- [ ] **Email delivery provider** — out of scope; verification and reset tokens
      are only available through the dev-only logger in local development.
- [ ] **Remote GitHub Actions run** — no remote/push in this environment; CI
      YAML was syntax-checked and updated with the frontend unit test step.

## 2. Environment Used

| Item | Value |
| --- | --- |
| OS / shell | Windows, PowerShell |
| Repo | `C:\Users\DELL\Documents\ProjectScout` (git) |
| Frontend | Next.js **16.5.3** (App Router, Turbopack build), React **19.3.1**, TypeScript, Tailwind CSS **4.3.3**, lucide-react, Geist; Node **v26.3.1**, npm **11.16.0** |
| Backend | `.venv` Python **3.12.16**, FastAPI/Uvicorn unchanged from Phase 2 |
| Local database | `pgserver` PostgreSQL **16.2** + pgvector **0.6.2**; data/logs under `D:\Temp` to conserve C: space |
| Browser QA | System Chrome driven by `playwright-core` + `axe-core` installed under `D:\Temp\qa` (not added to the repository) |
| Docker | **Not installed** (Compose runtime/image build still unverified locally) |

## 3. Verification Results

### Static checks and unit tests

| Check | Result |
| --- | --- |
| `npm run lint` | PASS — ESLint (Next.js Core Web Vitals + TypeScript + React Hooks rules). |
| `npm run typecheck` | PASS — `next typegen` + `tsc --noEmit`. |
| `npm run test` | PASS — **50 passed** in 3 files (API client, validation, profile draft/dirty/completeness logic) in ~2.3 s. |
| `npm run build` (with `BACKEND_URL=http://127.0.0.1:8000`) | PASS — 11 static routes generated: `/`, `/_not-found`, `/forgot-password`, `/icon.svg`, `/login`, `/register`, `/reset-password`, `/verify-email`, `/workspace`, `/workspace/profile`. |
| Backend checks | Unchanged from [phase-2-progress.md](phase-2-progress.md) (64 unit + 38 integration tests, Ruff, mypy); no backend source was modified. |

### Local stack and live browser QA

The production build was served with `next start` and proxied to a local
Uvicorn instance (`APP_ENV=development`, `COOKIE_SECURE=false`,
`AUTH_DEV_LOG_TOKENS=true`) backed by the migrated and seeded pgserver database.

| Check | Result |
| --- | --- |
| Local database provisioning | `alembic upgrade head` → `0001_initial_schema (head)`; `python -m app.cli check-db` OK (pgvector `0.6.2`); `seed-taxonomy` → 8 branches, 34 specializations, 29 domains, 8 categories, 60 skills, 53 branch-domain and 96 specialization-domain mappings. |
| Same-origin proxy | `GET /api/v1/health` 200, `GET /api/v1/ready` 200 (`database: ok`, `pgvector: ok`), `GET /api/v1/auth/session` 401 anonymously, `GET /api/v1/taxonomies` 200 through `http://localhost:3000`. |
| Desktop browser QA (1440×1000) | **15/15 steps passed**: landing with interactive orbit and 3 live service checks; anonymous `/workspace` and nested `/workspace/profile` guards; registration generic accepted panel; login cookies (`HttpOnly` session, JS-readable CSRF) and empty overview; profile builder full save across basics, skills, domains; independent dirty/saved states; Reset; reload persistence 11/11; overview reflects all saved data; email verification with dev token; sign out revocation; password reset with dev token, single-use replay rejection, old-password rejection, new-password login; 404; remaining auth pages. |
| Mobile browser QA (390×844, touch, DPR 2) | **8/8 steps passed**: landing, login, workspace bottom navigation, signed-in landing header, profile builder sections, domain filter + skill add/reset interactions, 404, sign-out from bottom navigation; no horizontal overflow or unclipped elements outside the viewport. |
| Accessibility (axe-core, WCAG 2.0/2.1 A/AA tags) | **0 violations** across 12 scans: landing (desktop + mobile + signed-in mobile), login (desktop + mobile), workspace empty/complete (desktop) and mobile, profile builder empty (desktop) and mobile, reset password, 404 mobile. |
| Console/network health | 0 page errors. Only expected console notices: the intentional 400 on the single-use reset-token replay and the 404 route response. The desktop run also logs 4 benign `net::ERR_ABORTED` entries where client-side navigation canceled in-flight `/api/v1/health`, `/api/v1/ready`, and `icon.svg` requests; the mobile run logs none. |
| Visual review | Screenshots reviewed for all desktop states and mobile landing/login/workspace/profile/404. Fixed a clipped sidebar “Phase 3” pill, a wrapping “Back to home” button on mobile auth pages, and clarified the hero phase badge. |

QA scripts and screenshots live outside the repository under `D:\Temp\qa\`
(`qa-desktop.mjs`, `qa-mobile.mjs`, `qa-desktop-report.json`,
`qa-mobile-report.json`, `shots/`); no QA credentials, tokens, or artifacts are
committed. Test accounts were created only in the temporary local database.

## 4. Environment Limitations and Remaining Limits

- **Docker runtime and image build (carried from Phase 2).** Docker CLI/daemon
  is absent on this machine, so `docker compose up --build`, container
  migrations, health checks, and the backend image remain unverified locally.
  Frontend changes do not alter Compose (no frontend service is containerized
  yet). *Fix:* run `docker compose up --build` on a Docker-capable host or CI
  runner, then smoke-test `/api/v1/ready`, login, and profile saves; add a CI
  image-build job so this is checked on every push.
- **Email delivery adapter (carried from Phase 2).** `NoopTokenDelivery` is the
  production default and `AUTH_DEV_LOG_TOKENS=true` is local-only, so real users
  cannot receive verification or reset links yet. *Fix:* implement an
  email-provider adapter (SMTP or a transactional API such as Resend/Postmark)
  behind the existing token-delivery seam, wire the URL templates to
  `/verify-email?token=…` and `/reset-password?token=…`, keep the logging
  adapter restricted to non-production, and test with a capturing fake. The
  frontend pages already accept these links and prefill tokens.
- **Remote CI execution.** GitHub Actions has not run because no remote/push is
  configured. CI now includes backend checks, frontend lint/typecheck/tests/
  build, and Compose config validation. *Fix:* push to GitHub, confirm the
  workflow passes, and protect `main` with required checks.
- **No browser E2E suite in the repository.** Phase 3 QA used an ad-hoc
  Playwright + axe script against system Chrome under `D:\Temp\qa`. *Fix:* add
  `@playwright/test` + `@axe-core/playwright` as dev dependencies, commit the
  script as `frontend/e2e/` tests, and run them in CI against Compose or
  service containers once Docker is available.
- **No retention cleanup.** Expired sessions, tokens, and old rate-limit
  counters remain in the database (expiry is enforced on use). *Fix:* add a
  worker job or CLI maintenance command that deletes expired rows in bounded
  batches and schedule it; cover it with an integration test.
- **Frontend tests are unit-level plus external browser QA.** Vitest covers API
  error/cookie handling, validation, and profile draft/completeness logic in a
  node environment; React component tests with Testing Library are not set up.
  *Fix:* add a DOM test environment for form/section components if the team
  wants mutation-level UI regression tests; browser QA remains the end-to-end
  gate.
- **`BACKEND_URL` is compiled at build time.** Next.js rewrites bake the backend
  origin into the build output; changing `BACKEND_URL` requires a rebuild (and
  restart of `next start`). This is documented in the README and
  `frontend/README.md`.
- **Deferred by roadmap:** source connectors, project catalog, verified sources
  UI, search/ranking, saved projects, comparisons, AI providers, gap analysis,
  roadmaps, and job handlers are **not** implemented. They appear in the UI only
  as labelled, non-interactive “planned” items with no simulated results.

## 5. Bugs and Adjustments Made During Verification

- **Toast live region:** the notifications container used `aria-label` on a
  generic `div`, which is a prohibited ARIA attribute pattern; added
  `role="region"` and kept `role="status"`/`role="alert"` on individual toasts.
- **Brand links:** `aria-label="ProjectScout home"` omitted the visible
  tagline/subtitle, tripping `label-content-name-mismatch`; removed the
  redundant `aria-label` so visible text provides the accessible name.
- **Orbit node buttons:** labels read “Explore {full name}” while the visible
  node text is the short code (for example `CSE`); labels now include both
  (“Explore CSE — Computer Science & Engineering”).
- **Skill and domain toggle cards:** `aria-label` replaced the visible
  description/badge text; removed the override and added screen-reader action
  prefixes (“Add skill:”, “Remove skill:”, “Select domain:”, “Unselect domain:”),
  so visible text remains part of each accessible name while `aria-pressed`
  conveys state.
- **Session definition list:** `<dt>`/`<dd>` were nested inside layout wrappers
  and grouped rows contained icons/links; restructured each row so the group
  `div` contains only `<dt>` and `<dd>`, with icons inside `<dt>` and actions
  inside `<dd>`.
- **Scrollable related-domains region:** the overflow list on the landing orbit
  was not keyboard-focusable; added `tabIndex`, `role="group"`, an accessible
  label, and a focus-visible ring. Overview skill/domain lists received the same
  keyboard-scroll treatment.
- **Sidebar brand pill clipping:** the “Phase 3” badge was pushed outside the
  272 px sidebar by the brand lockup; added `min-w-0`/`shrink-0` so the subtitle
  truncates and the badge stays visible.
- **Mobile auth header:** “Back to home” wrapped to two lines at 390 px; pinned
  it with `shrink-0 whitespace-nowrap` and allowed the brand subtitle to
  truncate.
- **Hero phase badge:** clarified “Phase 3 · 3 of 11” to “Phase 3 of 11”.
- **QA environment notes (not app defects):** headless Chrome took 8–10 s on
  its first cold navigation (subsequent loads ~0.7 s), so the QA scripts used
  `--no-proxy-server` and a longer first-navigation timeout; PowerShell
  redirection writes UTF-16LE logs, so the token reader decodes `utf16le`;
  browser full-page screenshots paint fixed nav/toast elements at viewport
  offsets, which the visual review accounted for.

## 6. Phase 4 Entry Gate

Phase 4 (source connectors: GitHub, arXiv, and Hugging Face connectors with
caching, rate limits, provenance, deduplication, worker jobs, and fixtures)
**must not start until the user approves it**. The approved scope and exit
criteria are in [phase-0-plan.md](phase-0-plan.md); product rules (no invented
sources, preserved `retrieved_at`, separation of source facts, estimates, and AI
content) continue to apply.
