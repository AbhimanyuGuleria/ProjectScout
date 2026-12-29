# ProjectScout Frontend

Next.js (App Router) + React + TypeScript + Tailwind CSS frontend for ProjectScout.

Phase 1 serves a live foundation-readiness page. The browser calls same-origin
`/api/v1/health` and `/api/v1/ready`; Next.js rewrites `/api/v1/*` to the FastAPI
backend configured by the server-only `BACKEND_URL` variable.

## Local commands

```powershell
Copy-Item .env.example .env.local
npm run dev
```

Open `http://localhost:3000`. Run `npm run build` before `npm run start` for a
production build. `BACKEND_URL` is compiled into rewrites at build time.

## Checks

```powershell
npm run lint
npm run typecheck   # next typegen && tsc --noEmit
npm run build
```

See the repository root `README.md` for full-stack setup and `docs/` for the
approved architecture and roadmap.
