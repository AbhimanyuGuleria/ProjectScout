"use client";

import { useEffect, useState, type ReactNode } from "react";
import { Activity, Database, Globe, RefreshCw } from "lucide-react";

import { cn } from "@/lib/utils";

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
  icon: ReactNode;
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
    dot: "bg-mint-400",
    badge: "border-mint-400/25 bg-mint-400/[0.08] text-mint-300",
  },
  degraded: {
    label: "Degraded",
    dot: "bg-ember-300",
    badge: "border-ember-300/25 bg-ember-300/[0.08] text-ember-200",
  },
  unavailable: {
    label: "Unavailable",
    dot: "bg-rose-400",
    badge: "border-rose-400/25 bg-rose-400/[0.08] text-rose-200",
  },
  unknown: {
    label: "Unknown",
    dot: "bg-slate-400",
    badge: "border-white/10 bg-white/[0.04] text-slate-300",
  },
  checking: {
    label: "Checking",
    dot: "bg-signal-300",
    badge: "border-signal-300/25 bg-signal-300/[0.08] text-signal-200",
  },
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

function buildWebRow(): ServiceRow {
  return {
    id: "web",
    label: "Web application",
    endpoint: "GET /",
    state: "operational",
    summary: "Next.js is serving this interface through its same-origin proxy.",
    meta: "Phase 11",
    icon: <Globe aria-hidden="true" className="size-4" />,
  };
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
      icon: <Activity aria-hidden="true" className="size-4" />,
    };
  }
  return {
    id: "api",
    label: "API service",
    endpoint: "GET /api/v1/health",
    state: "unavailable",
    summary: "The API did not return a healthy response.",
    meta: health ? `HTTP ${health.status}` : "No response",
    icon: <Activity aria-hidden="true" className="size-4" />,
  };
}

function buildDataRow(
  health: HttpResult<HealthPayload>,
  ready: HttpResult<ReadyPayload>,
): ServiceRow {
  const base = {
    id: "data",
    label: "PostgreSQL + pgvector",
    endpoint: "GET /api/v1/ready",
    icon: <Database aria-hidden="true" className="size-4" />,
  };
  const payload = ready?.body;

  if (
    payload?.status === "ready" &&
    payload.checks?.database === "ok" &&
    payload.checks?.pgvector === "ok"
  ) {
    return {
      ...base,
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
      ...base,
      state: "degraded",
      summary,
      meta: `HTTP ${ready?.status ?? 503}${payload.detail ? ` · ${payload.detail}` : ""}`,
    };
  }

  if (health?.body?.status !== "ok") {
    return {
      ...base,
      state: "unknown",
      summary: "The API must be reachable before the database check can run.",
      meta: "Waiting on API",
    };
  }

  return {
    ...base,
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

function checkingRow(id: "api" | "data"): ServiceRow {
  const common = {
    state: "checking" as const,
    summary: "Waiting for a live response from the service.",
    meta: "Pending",
  };
  if (id === "api") {
    return {
      ...common,
      id,
      label: "API service",
      endpoint: "GET /api/v1/health",
      icon: <Activity aria-hidden="true" className="size-4" />,
    };
  }
  return {
    ...common,
    id,
    label: "PostgreSQL + pgvector",
    endpoint: "GET /api/v1/ready",
    icon: <Database aria-hidden="true" className="size-4" />,
  };
}

export function SystemStatus({ className }: { className?: string }) {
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
    buildWebRow(),
    snapshot?.api ?? checkingRow("api"),
    snapshot?.data ?? checkingRow("data"),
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
      className={cn("glass-panel rounded-3xl p-5 sm:p-6", className)}
    >
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <p className="eyebrow flex items-center gap-2 text-signal-300">
            <span className="relative flex size-2" aria-hidden="true">
              <span className="absolute inline-flex size-full animate-ping rounded-full bg-signal-300 opacity-60" />
              <span className="relative inline-flex size-2 rounded-full bg-signal-300" />
            </span>
            Live system pulse
          </p>
          <h2
            id="status-heading"
            className="mt-2.5 text-xl font-semibold tracking-[-0.025em] text-white"
          >
            Checks you can verify right now
          </h2>
          <p className="mt-1.5 max-w-md text-sm leading-6 text-slate-400">
            Read live from this deployment through the same-origin proxy. No
            cached or simulated status.
          </p>
        </div>
        <button
          type="button"
          onClick={handleRefresh}
          disabled={isLoading}
          className="inline-flex h-9 shrink-0 items-center justify-center gap-2 self-start rounded-full border border-white/12 bg-white/[0.045] px-3.5 text-[13px] font-medium text-slate-100 transition hover:border-signal-300/40 hover:bg-signal-300/[0.08] disabled:cursor-not-allowed disabled:opacity-60"
        >
          <RefreshCw
            aria-hidden="true"
            className={cn("size-3.5", isLoading && "animate-spin")}
          />
          {isLoading ? "Checking…" : "Refresh"}
        </button>
      </div>

      <ul
        className="mt-5 divide-y divide-white/[0.07] border-y border-white/[0.07]"
        aria-label="Service checks"
      >
        {rows.map((row) => {
          const style = STATE_STYLES[row.state];
          return (
            <li
              key={row.id}
              className="flex flex-col gap-2.5 py-4 sm:flex-row sm:items-center sm:justify-between sm:gap-6"
            >
              <div className="flex items-start gap-3">
                <span
                  aria-hidden="true"
                  className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-xl border border-white/10 bg-white/[0.035] text-slate-300"
                >
                  {row.icon}
                </span>
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
                    <p className="text-sm font-medium text-slate-50">{row.label}</p>
                    <code className="rounded-md border border-white/[0.08] bg-ink-950/50 px-1.5 py-0.5 font-mono text-[10px] text-slate-500">
                      {row.endpoint}
                    </code>
                  </div>
                  <p className="mt-1 text-[13px] leading-5 text-slate-400">
                    {row.summary}
                  </p>
                </div>
              </div>
              <div className="flex shrink-0 items-center gap-2.5 pl-11 sm:flex-col sm:items-end sm:gap-1 sm:pl-0">
                <span
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium",
                    style.badge,
                  )}
                >
                  <span
                    aria-hidden="true"
                    className={cn(
                      "size-1.5 rounded-full",
                      style.dot,
                      row.state === "checking" && "animate-pulse",
                    )}
                  />
                  {style.label}
                </span>
                <span className="font-mono text-[10px] text-slate-500">{row.meta}</span>
              </div>
            </li>
          );
        })}
      </ul>

      <div className="mt-4 flex flex-col gap-1.5 text-[11px] text-slate-500 sm:flex-row sm:items-center sm:justify-between">
        <span aria-live="polite">
          {snapshot
            ? `Last checked at ${snapshot.checkedAt}`
            : "Running live checks…"}
        </span>
        <span className="font-mono tracking-wide">same-origin /api/v1/* → FastAPI</span>
      </div>
    </section>
  );
}
