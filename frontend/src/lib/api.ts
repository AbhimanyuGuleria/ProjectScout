import type {
  AiStatus,
  AuthProviders,
  AnalysisReport,
  UsernameAvailability,
  AnalysisReportListResponse,
  ComparisonDetail,
  ComparisonListResponse,
  DashboardResponse,
  DiscoveryRequest,
  DiscoveryResponse,
  DurationBucket,
  ErrorEnvelope,
  JobRead,
  MessageResponse,
  PasswordResetResponse,
  ProfileOverview,
  ProfileUpdate,
  ProjectDetail,
  ProjectIdeasResponse,
  ProjectImprovement,
  ProjectView,
  Roadmap,
  RoadmapListResponse,
  SavedProject,
  SavedProjectsResponse,
  SearchRequest,
  SearchResponse,
  SessionResponse,
  SkillSelection,
  TaxonomyResponse,
  UserSkill,
  TaxonomyTerm,
  ValidationIssue,
  VerifyEmailResponse,
} from "@/lib/types";

const API_BASE = "/api/v1";
export const CSRF_COOKIE = "projectscout_csrf";
export const SESSION_COOKIE = "projectscout_session";
export const SESSION_EXPIRED_EVENT = "projectscout:session-expired";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;
  readonly requestId: string | null;
  readonly retryAfterSeconds: number | null;

  constructor(options: {
    status: number;
    code: string;
    message: string;
    details?: unknown;
    requestId?: string | null;
    retryAfterSeconds?: number | null;
  }) {
    super(options.message);
    this.name = "ApiError";
    this.status = options.status;
    this.code = options.code;
    this.details = options.details;
    this.requestId = options.requestId ?? null;
    this.retryAfterSeconds = options.retryAfterSeconds ?? null;
  }
}

export function isApiError(error: unknown): error is ApiError {
  return error instanceof ApiError;
}

export function readCookie(name: string): string | null {
  if (typeof document === "undefined") {
    return null;
  }
  const prefix = `${name}=`;
  for (const part of document.cookie.split(";")) {
    const entry = part.trim();
    if (entry.startsWith(prefix)) {
      try {
        return decodeURIComponent(entry.slice(prefix.length));
      } catch {
        return entry.slice(prefix.length);
      }
    }
  }
  return null;
}

function isErrorEnvelope(value: unknown): value is ErrorEnvelope {
  if (!value || typeof value !== "object" || !("error" in value)) {
    return false;
  }
  const error = (value as { error?: unknown }).error;
  return (
    Boolean(error) &&
    typeof error === "object" &&
    typeof (error as { code?: unknown }).code === "string" &&
    typeof (error as { message?: unknown }).message === "string"
  );
}

function readRetryAfter(
  envelope: ErrorEnvelope | null,
  response: Response,
): number | null {
  const details = envelope?.error.details;
  if (
    details &&
    typeof details === "object" &&
    "retry_after_seconds" in details &&
    typeof (details as { retry_after_seconds?: unknown }).retry_after_seconds ===
      "number"
  ) {
    return (details as { retry_after_seconds: number }).retry_after_seconds;
  }
  const header = response.headers.get("Retry-After");
  if (header) {
    const parsed = Number.parseInt(header, 10);
    if (Number.isFinite(parsed)) {
      return parsed;
    }
  }
  return null;
}

export interface ApiRequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  signal?: AbortSignal;
  /** Suppress the global session-expired signal (used by session bootstrap). */
  skipSessionEvent?: boolean;
}

export async function apiRequest<T>(
  path: string,
  options: ApiRequestOptions = {},
): Promise<T> {
  const method = options.method ?? "GET";
  const headers = new Headers({ Accept: "application/json" });
  const hasBody = options.body !== undefined;

  if (hasBody) {
    headers.set("Content-Type", "application/json");
  }
  if (method !== "GET") {
    const csrfToken = readCookie(CSRF_COOKIE);
    if (csrfToken) {
      headers.set("X-CSRF-Token", csrfToken);
    }
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body: hasBody ? JSON.stringify(options.body) : undefined,
      credentials: "same-origin",
      cache: "no-store",
      signal: options.signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new ApiError({
      status: 0,
      code: "NETWORK_ERROR",
      message:
        "ProjectScout could not reach the server. Check your connection and try again.",
    });
  }

  if (response.status === 204) {
    return undefined as T;
  }

  let payload: unknown = null;
  const text = await response.text();
  if (text) {
    try {
      payload = JSON.parse(text) as unknown;
    } catch {
      payload = null;
    }
  }

  if (!response.ok) {
    const envelope = isErrorEnvelope(payload) ? payload : null;
    const error = new ApiError({
      status: response.status,
      code: envelope?.error.code ?? `HTTP_${response.status}`,
      message:
        envelope?.error.message ??
        (response.status >= 500
          ? "The service is temporarily unavailable. Please try again shortly."
          : "We could not complete that request. Please try again."),
      details: envelope?.error.details,
      requestId: envelope?.error.request_id ?? null,
      retryAfterSeconds: readRetryAfter(envelope, response),
    });

    const isProtectedResource =
      path.startsWith("/me/") ||
      path === "/auth/logout" ||
      path === "/search" ||
      path.startsWith("/search/") ||
      path.startsWith("/projects/") ||
      path === "/saved-projects" ||
      path.startsWith("/saved-projects/") ||
      path === "/comparisons" ||
      path.startsWith("/comparisons/") ||
      path === "/analysis-reports" ||
      path.startsWith("/analysis-reports/") ||
      path === "/roadmaps" ||
      path.startsWith("/roadmaps/") ||
      path === "/jobs" ||
      path.startsWith("/jobs/") ||
      path.startsWith("/ai/");
    if (
      response.status === 401 &&
      isProtectedResource &&
      !options.skipSessionEvent &&
      typeof window !== "undefined"
    ) {
      window.dispatchEvent(new CustomEvent(SESSION_EXPIRED_EVENT));
    }
    throw error;
  }

  return payload as T;
}

export function validationIssues(error: unknown): ValidationIssue[] {
  if (!isApiError(error) || !Array.isArray(error.details)) {
    return [];
  }
  return error.details.filter(
    (item): item is ValidationIssue =>
      Boolean(item) &&
      typeof item === "object" &&
      "message" in item &&
      "location" in item,
  );
}

/** Returns the first validation message for a given request field name. */
export function fieldError(error: unknown, field: string): string | null {
  const issue = validationIssues(error).find(
    (item) => item.location[item.location.length - 1] === field,
  );
  return issue?.message ?? null;
}

/** Like fieldError, but matches a field anywhere in the validation location path. */
export function fieldErrorAt(error: unknown, field: string): string | null {
  const issue = validationIssues(error).find((item) =>
    item.location.includes(field),
  );
  return issue?.message ?? null;
}

export function describeError(error: unknown): string {
  if (isApiError(error)) {
    if (error.status === 429 && error.retryAfterSeconds) {
      const minutes = Math.ceil(error.retryAfterSeconds / 60);
      return `${error.message} Try again in about ${minutes} ${
        minutes === 1 ? "minute" : "minutes"
      }.`;
    }
    return error.message;
  }
  if (error instanceof DOMException && error.name === "AbortError") {
    return "The request was cancelled.";
  }
  return "Something went wrong. Please try again.";
}

export const api = {
  auth: {
    providers: (signal?: AbortSignal) =>
      apiRequest<AuthProviders>("/auth/providers", {
        signal,
        skipSessionEvent: true,
      }),
    register: (input: {
      email: string;
      username?: string;
      password: string;
    }) =>
      apiRequest<MessageResponse>("/auth/register", {
        method: "POST",
        body: input,
      }),
    login: (input: { identifier?: string; email?: string; password: string }) =>
      apiRequest<SessionResponse>("/auth/login", {
        method: "POST",
        body: input,
      }),
    checkUsername: (username: string, signal?: AbortSignal) =>
      apiRequest<UsernameAvailability>(
        `/auth/username-availability?username=${encodeURIComponent(username)}`,
        { signal, skipSessionEvent: true },
      ),
    updateUsername: (username: string) =>
      apiRequest<SessionResponse["user"]>("/auth/username", {
        method: "PATCH",
        body: { username },
      }),
    session: (signal?: AbortSignal) =>
      apiRequest<SessionResponse>("/auth/session", {
        signal,
        skipSessionEvent: true,
      }),
    logout: () =>
      apiRequest<void>("/auth/logout", { method: "POST" }),
    verifyEmail: (token: string) =>
      apiRequest<VerifyEmailResponse>("/auth/verify-email", {
        method: "POST",
        body: { token },
      }),
    requestPasswordReset: (email: string) =>
      apiRequest<MessageResponse>("/auth/password-reset/request", {
        method: "POST",
        body: { email },
      }),
    confirmPasswordReset: (input: { token: string; newPassword: string }) =>
      apiRequest<PasswordResetResponse>("/auth/password-reset/confirm", {
        method: "POST",
        body: { token: input.token, new_password: input.newPassword },
      }),
  },
  taxonomy: {
    get: (signal?: AbortSignal) =>
      apiRequest<TaxonomyResponse>("/taxonomies", { signal }),
  },
  profile: {
    get: (signal?: AbortSignal) =>
      apiRequest<ProfileOverview>("/me/profile", { signal }),
    update: (payload: ProfileUpdate) =>
      apiRequest<ProfileOverview>("/me/profile", {
        method: "PUT",
        body: payload,
      }),
    replaceSkills: (skills: SkillSelection[]) =>
      apiRequest<{ skills: UserSkill[] }>("/me/skills", {
        method: "PUT",
        body: { skills },
      }),
    replaceDomains: (domainIds: string[]) =>
      apiRequest<{ domains: TaxonomyTerm[] }>("/me/domains", {
        method: "PUT",
        body: { domain_ids: domainIds },
      }),
    dashboard: (signal?: AbortSignal) =>
      apiRequest<DashboardResponse>("/me/dashboard", { signal }),
  },
  search: {
    run: (payload: SearchRequest, signal?: AbortSignal) =>
      apiRequest<SearchResponse>("/search", {
        method: "POST",
        body: payload,
        signal,
      }),
    discover: (payload: DiscoveryRequest, signal?: AbortSignal) =>
      apiRequest<DiscoveryResponse>("/search/discover", {
        method: "POST",
        body: payload,
        signal,
      }),
    ideas: (
      input: { query: string; count?: number },
      options?: { refresh?: boolean; signal?: AbortSignal },
    ) => {
      const suffix = options?.refresh ? "?refresh=true" : "";
      return apiRequest<ProjectIdeasResponse>(`/search/ideas${suffix}`, {
        method: "POST",
        body: input,
        signal: options?.signal,
      });
    },
    get: (queryId: string, signal?: AbortSignal) =>
      apiRequest<SearchResponse>(`/search/${encodeURIComponent(queryId)}`, {
        signal,
      }),
  },
  jobs: {
    get: (jobId: string, signal?: AbortSignal) =>
      apiRequest<JobRead>(`/jobs/${encodeURIComponent(jobId)}`, { signal }),
  },
  ai: {
    status: (signal?: AbortSignal) =>
      apiRequest<AiStatus>("/ai/status", { signal }),
  },
  projects: {
    get: (projectId: string, signal?: AbortSignal) =>
      apiRequest<ProjectDetail>(`/projects/${encodeURIComponent(projectId)}`, {
        signal,
      }),
    recordView: (projectId: string) =>
      apiRequest<ProjectView>(
        `/projects/${encodeURIComponent(projectId)}/views`,
        { method: "POST" },
      ),
    improve: (projectId: string, options?: { refresh?: boolean }) => {
      const suffix = options?.refresh ? "?refresh=true" : "";
      return apiRequest<ProjectImprovement>(
        `/projects/${encodeURIComponent(projectId)}/improve${suffix}`,
        { method: "POST" },
      );
    },
  },
  savedProjects: {
    list: (signal?: AbortSignal) =>
      apiRequest<SavedProjectsResponse>("/saved-projects", { signal }),
    save: (projectId: string) =>
      apiRequest<SavedProject>("/saved-projects", {
        method: "POST",
        body: { project_id: projectId },
      }),
    remove: (projectId: string) =>
      apiRequest<void>(`/saved-projects/${encodeURIComponent(projectId)}`, {
        method: "DELETE",
      }),
  },
  comparisons: {
    list: (signal?: AbortSignal) =>
      apiRequest<ComparisonListResponse>("/comparisons", { signal }),
    create: (input: { project_ids: string[]; title?: string | null }) =>
      apiRequest<ComparisonDetail>("/comparisons", {
        method: "POST",
        body: input,
      }),
    get: (comparisonId: string, signal?: AbortSignal) =>
      apiRequest<ComparisonDetail>(
        `/comparisons/${encodeURIComponent(comparisonId)}`,
        { signal },
      ),
    remove: (comparisonId: string) =>
      apiRequest<void>(`/comparisons/${encodeURIComponent(comparisonId)}`, {
        method: "DELETE",
      }),
    generateSummary: (comparisonId: string) =>
      apiRequest<ComparisonDetail>(
        `/comparisons/${encodeURIComponent(comparisonId)}/summary`,
        { method: "POST" },
      ),
  },
  analysisReports: {
    list: (signal?: AbortSignal) =>
      apiRequest<AnalysisReportListResponse>("/analysis-reports", { signal }),
    create: (input: {
      project_id: string;
      report_type?: "fit" | "gap" | "combined";
      include_ai_narrative?: boolean;
    }) =>
      apiRequest<AnalysisReport>("/analysis-reports", {
        method: "POST",
        body: input,
      }),
    get: (reportId: string, signal?: AbortSignal) =>
      apiRequest<AnalysisReport>(
        `/analysis-reports/${encodeURIComponent(reportId)}`,
        { signal },
      ),
    remove: (reportId: string) =>
      apiRequest<void>(`/analysis-reports/${encodeURIComponent(reportId)}`, {
        method: "DELETE",
      }),
  },
  roadmaps: {
    list: (signal?: AbortSignal) =>
      apiRequest<RoadmapListResponse>("/roadmaps", { signal }),
    create: (input: {
      project_id: string;
      weekly_hours?: number | null;
      target_duration?: DurationBucket | null;
      include_ai_narrative?: boolean;
    }) =>
      apiRequest<Roadmap>("/roadmaps", {
        method: "POST",
        body: input,
      }),
    get: (roadmapId: string, signal?: AbortSignal) =>
      apiRequest<Roadmap>(`/roadmaps/${encodeURIComponent(roadmapId)}`, {
        signal,
      }),
    remove: (roadmapId: string) =>
      apiRequest<void>(`/roadmaps/${encodeURIComponent(roadmapId)}`, {
        method: "DELETE",
      }),
  },
};
