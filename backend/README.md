# ProjectScout Backend

FastAPI service for ProjectScout. Phase 1 provides the application foundation:

- `/health` and `/api/v1/health` — liveness
- `/ready` and `/api/v1/ready` — PostgreSQL + pgvector readiness
- `/docs` and `/openapi.json` — OpenAPI documentation
- `python -m app.cli check-db` — database/pgvector connectivity check
- `python -m app.worker` — worker skeleton (heartbeat only until Phase 2 adds jobs)

See the repository root `README.md` for setup commands.
