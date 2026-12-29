"use client";

import { useEffect, useState } from "react";

type HealthPayload = {
  status: "ok";
  service: string;
  version: string;
  environment: string;
};

type ReadyPayload = {
  status: "ready" | "not_ready";
  checks: {
    database: "ok" | "unavailable";
    pgvector: "ok" | "unavailable";
  };
  pgvector_version: string | null;
  detail: string | null;
};

type HttpResult<T> = { status: number; body: T | null } | null;

type ServiceState =
  | "operational"
  | "degraded"
  | "unavailable"
  | "unknown"
  | "checking";

type ServiceRow = {
  id: string;
  label: string;
  endpoint: string;
  state: ServiceState;
  summary: string;
  meta: string;
};

type Snapshot = {
  checkedAt: string;
  api: ServiceRow;
  data: ServiceRow;
};

const STATE_STYLES: Record<
  ServiceState,
  { label: string; dot: string; badge: string }
> = {
  operational: {
    label: "Operational",
    dot: "bg-emerald-400",
    badge: "border-emerald-400/30 bg-emerald-400/10 text-emerald-200",
  },
  degraded: {
    label: "Degraded",
    dot: "bg-amber-400",
    badge: "border-amber-400/30 bg-amber-400/10 text-amber-200",
  },
  unavailable: {
    label: "Unavailable",
    dot: "bg-rose-400",
    badge: "border-rose-400/30 bg-rose-400/10 text-rose-200",
  },
  unknown: {
    label: "Unknown",
    dot: "bg-slate-400",
    badge: "border-slate-400/30 bg-slate-400/10 text-slate-300",
  },
  checking: {
    label: "Checking",
    dot: "bg-cyan-300",
    badge: "border-cyan-300/30 bg-cyan-300/10 text-cyan-200",
  },
};

const WEB_ROW: ServiceRow = {
  id: "web",
  label: "Web application",
  endpoint: "GET /",
  state: "operational",
  summary: "Next.js is serving this page from the frontend deployment.",
  meta: "Phase 1",
};

async function readJson<T>(
  settled: PromiseSettledResult<Response>,
): Promise<HttpResult<T>> {
  if (settled.status === "rejected") {
    return null;
  }

  const response = settled.value;
  try {
    return { status: response.status, body: (await response.json()) as T };
  } catch {
    return { status: response.status, body: null };
  }
}

function buildApiRow(health: HttpResult<HealthPayload>): ServiceRow {
  if (health?.body?.status === "ok") {
    return {
      id: "api",
      label: "API service",
      endpoint: "GET /api/v1/health",
      state: "operational",
      summary: `${health.body.service} is responding.`,
      meta: `v${health.body.version} · ${health.body.environment}`,
    };
  }

  return {
    id: "api",
    label: "API service",
    endpoint: "GET /api/v1/health",
    state: "unavailable",
    summary: "The API did not return a healthy response.",
    meta: health ? `HTTP ${health.status}` : "No response",
  };
}

function buildDataRow(
  health: HttpResult<HealthPayload>,
  ready: HttpResult<ReadyPayload>,
): ServiceRow {
  const payload = ready?.body;

  if (
    payload?.status === "ready" &&
    payload.checks?.database === "ok" &&
    payload.checks?.pgvector === "ok"
  ) {
    return {
      id: "data",
      label: "PostgreSQL + pgvector",
      endpoint: "GET /api/v1/ready",
      state: "operational",
      summary: "Database connectivity and vector search support are verified.",
      meta: payload.pgvector_version
        ? `pgvector ${payload.pgvector_version}`
        : "pgvector detected",
    };
  }

  if (payload?.status === "not_ready") {
    let summary = "A required database dependency is not ready.";
    if (payload.checks?.database !== "ok") {
      summary = "PostgreSQL is unreachable from the API.";
    } else if (payload.checks?.pgvector !== "ok") {
      summary = "PostgreSQL is reachable, but the pgvector extension is missing.";
    }

    return {
      id: "data",
      label: "PostgreSQL + pgvector",
      endpoint: "GET /api/v1/ready",
      state: "degraded",
      summary,
      meta: `HTTP ${ready?.status ?? 503}${payload.detail ? ` · ${payload.detail}` : ""}`,
    };
  }

  if (health?.body?.status !== "ok") {
    return {
      id: "data",
      label: "PostgreSQL + pgvector",
      endpoint: "GET /api/v1/ready",
      state: "unknown",
      summary: "The API must be reachable before the database check can run.",
      meta: "Waiting on API",
    };
  }

  return {
    id: "data",
    label: "PostgreSQL + pgvector",
    endpoint: "GET /api/v1/ready",
    state: "degraded",
    summary: "The readiness endpoint returned an unexpected response.",
    meta: ready ? `HTTP ${ready.status}` : "No response",
  };
}

function formatCheckedAt(): string {
  return new Intl.DateTimeFormat(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).format(new Date());
}

async function fetchSnapshot(signal: AbortSignal): Promise<Snapshot> {
  const requestInit: RequestInit = {
    cache: "no-store",
    headers: { Accept: "application/json" },
    signal,
  };

  const [healthSettled, readySettled] = await Promise.allSettled([
    fetch("/api/v1/health", requestInit),
    fetch("/api/v1/ready", requestInit),
  ]);

  const [health, ready] = await Promise.all([
    readJson<HealthPayload>(healthSettled),
    readJson<ReadyPayload>(readySettled),
  ]);

  return {
    checkedAt: formatCheckedAt(),
    api: buildApiRow(health),
    data: buildDataRow(health, ready),
  };
}

function checkingRow(
  id: string,
  label: string,
  endpoint: string,
): ServiceRow {
  return {
    id,
    label,
    endpoint,
    state: "checking",
    summary: "Waiting for a live response from the service.",
    meta: "Pending",
  };
}

function RefreshIcon({ spinning }: { spinning: boolean }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={`h-4 w-4 ${spinning ? "animate-spin" : ""}`}
    >
      <path d="M16.2 10a6.2 6.2 0 1 1-1.82-4.38" />
      <path d="M16.2 3.8v3.6h-3.6" />
    </svg>
  );
}

export function SystemStatus() {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    void fetchSnapshot(controller.signal)
      .then((next) => {
        if (!controller.signal.aborted) {
          setSnapshot(next);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setSnapshot({
            checkedAt: formatCheckedAt(),
            api: buildApiRow(null),
            data: buildDataRow(null, null),
          });
        }
      });

    return () => controller.abort();
  }, [refreshKey]);

  const isLoading = snapshot === null;
  const rows: ServiceRow[] = [
    WEB_ROW,
    snapshot?.api ??
      checkingRow("api", "API service", "GET /api/v1/health"),
    snapshot?.data ??
      checkingRow("data", "PostgreSQL + pgvector", "GET /api/v1/ready"),
  ];

  function handleRefresh() {
    if (isLoading) {
      return;
    }
    setSnapshot(null);
    setRefreshKey((value) => value + 1);
  }

  return (
    <section
      aria-labelledby="status-heading"
      className="rounded-3xl border border-white/10 bg-slate-900/70 p-6 shadow-2xl shadow-black/30 backdrop-blur-sm sm:p-7"
    >
      <div className="flex flex-col gap-5 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <p className="flex items-center gap-2 text-xs font-semibold tracking-[0.2em] text-cyan-300 uppercase">
            <span className="relative flex h-2 w-2" aria-hidden="true">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-cyan-300 opacity-60" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-cyan-300" />
            </span>
            Live system status
          </p>
          <h2
            id="status-heading"
            className="mt-3 text-xl font-semibold tracking-tight text-white"
          >
            Foundation readiness
          </h2>
          <p className="mt-1.5 max-w-md text-sm leading-6 text-slate-400">
            Live checks against this deployment, routed through the same-origin
            API proxy.
          </p>
        </div>

        <button
          type="button"
          onClick={handleRefresh}
          disabled={isLoading}
          className="inline-flex shrink-0 items-center justify-center gap-2 rounded-full border border-white/15 bg-white/5 px-4 py-2 text-sm font-medium text-slate-100 transition hover:border-cyan-300/50 hover:bg-cyan-300/10 hover:text-white disabled:cursor-not-allowed disabled:opacity-60"
        >
          <RefreshIcon spinning={isLoading} />
          {isLoading ? "Checking…" : "Refresh status"}
        </button>
      </div>

      <ul
        className="mt-6 divide-y divide-white/10 border-y border-white/10"
        aria-label="Service checks"
      >
        {rows.map((row) => {
          const style = STATE_STYLES[row.state];
          return (
            <li
              key={row.id}
              className="flex flex-col gap-3 py-4 sm:flex-row sm:items-center sm:justify-between sm:gap-6"
            >
              <div className="flex items-start gap-3">
                <span
                  aria-hidden="true"
                  className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${style.dot} ${
                    row.state === "checking" ? "animate-pulse" : ""
                  }`}
                />
                <div>
                  <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
                    <p className="font-medium text-slate-50">{row.label}</p>
                    <code className="rounded-md border border-white/10 bg-white/5 px-1.5 py-0.5 font-mono text-[11px] text-slate-400">
                      {row.endpoint}
                    </code>
                  </div>
                  <p className="mt-1 text-sm leading-6 text-slate-400">
                    {row.summary}
                  </p>
                </div>
              </div>

              <div className="flex shrink-0 items-center gap-3 pl-5 sm:flex-col sm:items-end sm:gap-1.5 sm:pl-0">
                <span
                  className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${style.badge}`}
                >
                  {style.label}
                </span>
                <span className="text-xs text-slate-500">{row.meta}</span>
              </div>
            </li>
          );
        })}
      </ul>

      <div className="mt-4 flex flex-col gap-1.5 text-xs text-slate-500 sm:flex-row sm:items-center sm:justify-between">
        <span aria-live="polite">
          {snapshot
            ? `Last checked at ${snapshot.checkedAt}`
            : "Running live checks…"}
        </span>
        <span className="font-mono">same-origin /api/v1/* → FastAPI</span>
      </div>
    </section>
  );
}
