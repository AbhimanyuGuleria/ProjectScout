import { afterEach, describe, expect, it, vi } from "vitest";

import {
  api,
  ApiError,
  apiRequest,
  CSRF_COOKIE,
  describeError,
  fieldError,
  fieldErrorAt,
  isApiError,
  readCookie,
  SESSION_EXPIRED_EVENT,
  validationIssues,
} from "@/lib/api";

type FetchArgs = [input: RequestInfo | URL, init?: RequestInit];

function mockFetch(handler: (...args: FetchArgs) => Promise<Response>) {
  const fetchMock = vi.fn(handler);
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function jsonResponse(body: unknown, status = 200, headers?: HeadersInit) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", ...headers },
  });
}

function stubDocumentCookie(cookie: string) {
  vi.stubGlobal("document", { cookie });
}

function stubWindow() {
  const target = new EventTarget();
  vi.stubGlobal("window", target);
  return target;
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("readCookie", () => {
  it("returns null when there is no document", () => {
    expect(readCookie("anything")).toBeNull();
  });

  it("finds and decodes a single cookie", () => {
    stubDocumentCookie(
      `theme=dark; ${CSRF_COOKIE}=abc%2F123%3D; other=value`,
    );
    expect(readCookie(CSRF_COOKIE)).toBe("abc/123=");
    expect(readCookie("missing")).toBeNull();
  });

  it("does not match cookies whose names only share a suffix", () => {
    stubDocumentCookie(`x${CSRF_COOKIE}=wrong; ${CSRF_COOKIE}=right`);
    expect(readCookie(CSRF_COOKIE)).toBe("right");
  });
});

describe("apiRequest transport", () => {
  it("sends same-origin GET requests without CSRF headers", async () => {
    stubDocumentCookie(`${CSRF_COOKIE}=should-not-be-sent`);
    const fetchMock = mockFetch(async () => jsonResponse({ ok: true }));

    const result = await apiRequest<{ ok: boolean }>("/taxonomies");

    expect(result).toEqual({ ok: true });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/api/v1/taxonomies");
    expect(init?.method).toBe("GET");
    expect(init?.credentials).toBe("same-origin");
    expect(init?.cache).toBe("no-store");
    expect(init?.body).toBeUndefined();
    const headers = init?.headers as Headers;
    expect(headers.get("Accept")).toBe("application/json");
    expect(headers.get("Content-Type")).toBeNull();
    expect(headers.get("X-CSRF-Token")).toBeNull();
  });

  it("attaches the CSRF cookie and JSON body for mutations", async () => {
    stubDocumentCookie(`${CSRF_COOKIE}=token%2Bwith%20space`);
    const fetchMock = mockFetch(async () => jsonResponse({ ok: true }));

    await api.auth.login({ email: "ada@example.com", password: "secret" });

    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/api/v1/auth/login");
    expect(init?.method).toBe("POST");
    const headers = init?.headers as Headers;
    expect(headers.get("X-CSRF-Token")).toBe("token+with space");
    expect(headers.get("Content-Type")).toBe("application/json");
    expect(init?.body).toBe(
      JSON.stringify({ email: "ada@example.com", password: "secret" }),
    );
  });

  it("omits the CSRF header when the cookie is absent", async () => {
    stubDocumentCookie("");
    const fetchMock = mockFetch(async () =>
      jsonResponse({ message: "ok" }, 202),
    );

    await api.auth.register({ email: "ada@example.com", password: "secret" });

    const [, init] = fetchMock.mock.calls[0]!;
    expect((init?.headers as Headers).get("X-CSRF-Token")).toBeNull();
  });

  it("supports DELETE and PUT through the low-level helper", async () => {
    stubDocumentCookie(`${CSRF_COOKIE}=csrf`);
    const fetchMock = mockFetch(async () => new Response(null, { status: 204 }));

    const result = await apiRequest<void>("/auth/logout", { method: "POST" });
    expect(result).toBeUndefined();

    await apiRequest("/me/profile", { method: "PUT", body: { weekly_hours: 5 } });
    expect(fetchMock.mock.calls[1]![1]?.method).toBe("PUT");
    expect(fetchMock.mock.calls[1]![1]?.body).toBe(
      JSON.stringify({ weekly_hours: 5 }),
    );
  });

  it("sends the session bootstrap without triggering expiry events", async () => {
    const windowTarget = stubWindow();
    const listener = vi.fn();
    windowTarget.addEventListener(SESSION_EXPIRED_EVENT, listener);
    mockFetch(async () =>
      jsonResponse(
        { error: { code: "UNAUTHENTICATED", message: "Sign in required." } },
        401,
      ),
    );

    await expect(api.auth.session()).rejects.toMatchObject({ status: 401 });
    expect(listener).not.toHaveBeenCalled();
  });

  it("maps network failures to a NETWORK_ERROR ApiError", async () => {
    mockFetch(async () => {
      throw new TypeError("fetch failed");
    });

    const error = await apiRequest("/taxonomies").catch((caught) => caught);

    expect(error).toBeInstanceOf(ApiError);
    expect(isApiError(error)).toBe(true);
    expect((error as ApiError).status).toBe(0);
    expect((error as ApiError).code).toBe("NETWORK_ERROR");
    expect((error as ApiError).message).toMatch(/could not reach the server/);
  });

  it("rethrows abort errors untouched", async () => {
    const abortError = new DOMException("The operation was aborted.", "AbortError");
    mockFetch(async () => {
      throw abortError;
    });

    await expect(
      apiRequest("/me/profile", { signal: new AbortController().signal }),
    ).rejects.toBe(abortError);
  });
});

describe("apiRequest error envelopes", () => {
  it("parses structured API errors with details and request id", async () => {
    mockFetch(async () =>
      jsonResponse(
        {
          error: {
            code: "VALIDATION_ERROR",
            message: "Request validation failed.",
            request_id: "req-123",
            details: [
              {
                location: ["body", "weekly_hours"],
                message: "Input should be less than or equal to 80",
                type: "less_than_equal",
              },
            ],
          },
        },
        422,
      ),
    );

    const error = (await apiRequest("/me/profile", { method: "PUT" }).catch(
      (caught) => caught,
    )) as ApiError;

    expect(error).toBeInstanceOf(ApiError);
    expect(error.name).toBe("ApiError");
    expect(error.status).toBe(422);
    expect(error.code).toBe("VALIDATION_ERROR");
    expect(error.message).toBe("Request validation failed.");
    expect(error.requestId).toBe("req-123");
    expect(error.retryAfterSeconds).toBeNull();
    expect(validationIssues(error)).toHaveLength(1);
    expect(fieldError(error, "weekly_hours")).toBe(
      "Input should be less than or equal to 80",
    );
  });

  it("falls back to HTTP status codes for non-JSON error bodies", async () => {
    mockFetch(async () => new Response("<html>boom</html>", { status: 500 }));

    const error = (await apiRequest("/taxonomies").catch(
      (caught) => caught,
    )) as ApiError;

    expect(error.status).toBe(500);
    expect(error.code).toBe("HTTP_500");
    expect(error.message).toMatch(/temporarily unavailable/);
  });

  it("uses a generic message for non-5xx errors without an envelope", async () => {
    mockFetch(async () => new Response("", { status: 404 }));

    const error = (await apiRequest("/taxonomies").catch(
      (caught) => caught,
    )) as ApiError;

    expect(error.code).toBe("HTTP_404");
    expect(error.message).toBe(
      "We could not complete that request. Please try again.",
    );
  });

  it("reads retry-after seconds from details first, then the header", async () => {
    mockFetch(async () =>
      jsonResponse(
        {
          error: {
            code: "RATE_LIMITED",
            message: "Too many attempts.",
            details: { retry_after_seconds: 120 },
          },
        },
        429,
        { "Retry-After": "45" },
      ),
    );
    const fromDetails = (await apiRequest("/auth/login", {
      method: "POST",
    }).catch((caught) => caught)) as ApiError;
    expect(fromDetails.retryAfterSeconds).toBe(120);

    mockFetch(async () =>
      jsonResponse(
        { error: { code: "RATE_LIMITED", message: "Slow down." } },
        429,
        { "Retry-After": "45" },
      ),
    );
    const fromHeader = (await apiRequest("/auth/login", {
      method: "POST",
    }).catch((caught) => caught)) as ApiError;
    expect(fromHeader.retryAfterSeconds).toBe(45);
  });
});

describe("session expiry signal", () => {
  it("dispatches on 401 for protected profile endpoints", async () => {
    const windowTarget = stubWindow();
    const listener = vi.fn();
    windowTarget.addEventListener(SESSION_EXPIRED_EVENT, listener);
    mockFetch(async () =>
      jsonResponse(
        { error: { code: "UNAUTHENTICATED", message: "Sign in required." } },
        401,
      ),
    );

    await expect(api.profile.get()).rejects.toMatchObject({ status: 401 });
    expect(listener).toHaveBeenCalledTimes(1);
  });

  it("dispatches on 401 for search endpoints", async () => {
    const windowTarget = stubWindow();
    const listener = vi.fn();
    windowTarget.addEventListener(SESSION_EXPIRED_EVENT, listener);
    mockFetch(async () =>
      jsonResponse(
        { error: { code: "UNAUTHENTICATED", message: "Sign in required." } },
        401,
      ),
    );

    await expect(
      api.search.run({
        query: "vision transformer",
        limit: 10,
        filters: {
          branch_id: null,
          category_id: null,
          domain_ids: [],
          technology_ids: [],
          difficulty: null,
          duration: null,
          hardware: null,
        },
      }),
    ).rejects.toMatchObject({ status: 401 });
    await expect(api.search.get("query-123")).rejects.toMatchObject({
      status: 401,
    });
    expect(listener).toHaveBeenCalledTimes(2);
  });

  it("dispatches on 401 for Phase 6 project, saved, and comparison endpoints", async () => {
    const windowTarget = stubWindow();
    const listener = vi.fn();
    windowTarget.addEventListener(SESSION_EXPIRED_EVENT, listener);
    mockFetch(async () =>
      jsonResponse(
        { error: { code: "UNAUTHENTICATED", message: "Sign in required." } },
        401,
      ),
    );

    await expect(api.projects.get("proj-1")).rejects.toMatchObject({
      status: 401,
    });
    await expect(api.savedProjects.list()).rejects.toMatchObject({
      status: 401,
    });
    await expect(api.comparisons.list()).rejects.toMatchObject({ status: 401 });
    await expect(
      api.comparisons.generateSummary("comp-1"),
    ).rejects.toMatchObject({ status: 401 });
    expect(listener).toHaveBeenCalledTimes(4);
  });

  it("dispatches on 401 for Phase 7 analysis report and roadmap endpoints", async () => {
    const windowTarget = stubWindow();
    const listener = vi.fn();
    windowTarget.addEventListener(SESSION_EXPIRED_EVENT, listener);
    mockFetch(async () =>
      jsonResponse(
        { error: { code: "UNAUTHENTICATED", message: "Sign in required." } },
        401,
      ),
    );

    await expect(api.analysisReports.list()).rejects.toMatchObject({
      status: 401,
    });
    await expect(api.roadmaps.list()).rejects.toMatchObject({ status: 401 });
    await expect(api.profile.dashboard()).rejects.toMatchObject({
      status: 401,
    });
    expect(listener).toHaveBeenCalledTimes(3);
  });

  it("dispatches on 401 for discovery, jobs, and AI endpoints", async () => {
    const windowTarget = stubWindow();
    const listener = vi.fn();
    windowTarget.addEventListener(SESSION_EXPIRED_EVENT, listener);
    mockFetch(async () =>
      jsonResponse(
        { error: { code: "UNAUTHENTICATED", message: "Sign in required." } },
        401,
      ),
    );

    await expect(
      api.search.discover({ query: "machine learning", limit: 8 }),
    ).rejects.toMatchObject({ status: 401 });
    await expect(api.jobs.get("job-1")).rejects.toMatchObject({ status: 401 });
    await expect(api.ai.status()).rejects.toMatchObject({ status: 401 });
    await expect(api.projects.improve("proj-1")).rejects.toMatchObject({
      status: 401,
    });
    expect(listener).toHaveBeenCalledTimes(4);
  });

  it("dispatches on 401 for logout", async () => {
    const windowTarget = stubWindow();
    const listener = vi.fn();
    windowTarget.addEventListener(SESSION_EXPIRED_EVENT, listener);
    mockFetch(async () =>
      jsonResponse(
        { error: { code: "UNAUTHENTICATED", message: "Sign in required." } },
        401,
      ),
    );

    await expect(api.auth.logout()).rejects.toMatchObject({ status: 401 });
    expect(listener).toHaveBeenCalledTimes(1);
  });

  it("does not dispatch for failed logins or other client errors", async () => {
    const windowTarget = stubWindow();
    const listener = vi.fn();
    windowTarget.addEventListener(SESSION_EXPIRED_EVENT, listener);
    mockFetch(async () =>
      jsonResponse(
        { error: { code: "INVALID_CREDENTIALS", message: "Wrong email or password." } },
        401,
      ),
    );

    await expect(
      api.auth.login({ email: "ada@example.com", password: "wrong-password" }),
    ).rejects.toMatchObject({ status: 401 });

    mockFetch(async () =>
      jsonResponse(
        { error: { code: "VALIDATION_ERROR", message: "Invalid." } },
        422,
      ),
    );
    await expect(apiRequest("/me/profile", { method: "PUT" })).rejects.toMatchObject(
      { status: 422 },
    );

    expect(listener).not.toHaveBeenCalled();
  });
});

describe("discovery, jobs, and AI endpoints", () => {
  it("posts discovery requests with CSRF and parses queued jobs", async () => {
    stubDocumentCookie(`${CSRF_COOKIE}=csrf`);
    const payload = {
      query: "machine learning",
      jobs: [
        {
          id: "job-1",
          source: "github",
          job_type: "github_search",
          status: "queued",
        },
      ],
    };
    const fetchMock = mockFetch(async () => jsonResponse(payload, 202));

    const result = await api.search.discover({
      query: "machine learning",
      limit: 8,
    });

    expect(result).toEqual(payload);
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/api/v1/search/discover");
    expect(init?.method).toBe("POST");
    expect(init?.body).toBe(
      JSON.stringify({ query: "machine learning", limit: 8 }),
    );
    expect((init?.headers as Headers).get("X-CSRF-Token")).toBe("csrf");
  });

  it("fetches a single job by encoded id", async () => {
    const fetchMock = mockFetch(async () =>
      jsonResponse({ id: "job/1", status: "running" }),
    );

    const result = await api.jobs.get("job/1");

    expect(result).toEqual({ id: "job/1", status: "running" });
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/api/v1/jobs/job%2F1");
    expect(init?.method).toBe("GET");
  });

  it("checks AI status with a plain GET", async () => {
    const fetchMock = mockFetch(async () =>
      jsonResponse({
        available: false,
        provider: "disabled",
        model: null,
        message: "AI features are turned off.",
      }),
    );

    const result = await api.ai.status();

    expect(result.available).toBe(false);
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/api/v1/ai/status");
    expect(init?.method).toBe("GET");
    expect(init?.body).toBeUndefined();
  });

  it("posts project improvement requests with CSRF", async () => {
    stubDocumentCookie(`${CSRF_COOKIE}=csrf`);
    const payload = {
      project_id: "proj-1",
      content: {
        overview: "Overview",
        suggested_features: ["Feature"],
        improvements: ["Improvement"],
        suggested_technologies: ["PyTorch"],
      },
      provider: "ollama",
      model: "llama3",
      generated_at: "2026-01-01T00:00:00Z",
    };
    const fetchMock = mockFetch(async () => jsonResponse(payload));

    const result = await api.projects.improve("proj/1");

    expect(result).toEqual(payload);
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/api/v1/projects/proj%2F1/improve");
    expect(init?.method).toBe("POST");
    expect((init?.headers as Headers).get("X-CSRF-Token")).toBe("csrf");
    expect(init?.body).toBeUndefined();
  });
});

describe("error helpers", () => {
  it("extracts validation issues only from validation-shaped details", () => {
    const withIssues = new ApiError({
      status: 422,
      code: "VALIDATION_ERROR",
      message: "Invalid",
      details: [
        { location: ["body", "skills", 0, "skill_id"], message: "Unknown skill", type: "enum" },
        { nope: true },
      ],
    });
    expect(validationIssues(withIssues)).toEqual([
      { location: ["body", "skills", 0, "skill_id"], message: "Unknown skill", type: "enum" },
    ]);
    expect(
      validationIssues(
        new ApiError({ status: 422, code: "X", message: "x", details: { a: 1 } }),
      ),
    ).toEqual([]);
    expect(validationIssues(new Error("plain"))).toEqual([]);
  });

  it("matches field paths from the end for fieldError and anywhere for fieldErrorAt", () => {
    const error = new ApiError({
      status: 422,
      code: "VALIDATION_ERROR",
      message: "Invalid",
      details: [
        { location: ["body", "skills", 0, "skill_id"], message: "Unknown skill id", type: "enum" },
        { location: ["body", "domain_ids", 1], message: "Unknown domain", type: "enum" },
        { location: ["body", "weekly_hours"], message: "Too high", type: "less_than_equal" },
      ],
    });
    expect(fieldError(error, "weekly_hours")).toBe("Too high");
    expect(fieldError(error, "skills")).toBeNull();
    expect(fieldErrorAt(error, "skills")).toBe("Unknown skill id");
    expect(fieldErrorAt(error, "domain_ids")).toBe("Unknown domain");
    expect(fieldError(error, "missing")).toBeNull();
    expect(fieldError(new Error("plain"), "weekly_hours")).toBeNull();
  });

  it("describes rate limits using retry-after seconds", () => {
    expect(
      describeError(
        new ApiError({
          status: 429,
          code: "RATE_LIMITED",
          message: "Too many attempts.",
          retryAfterSeconds: 90,
        }),
      ),
    ).toBe("Too many attempts. Try again in about 2 minutes.");
    expect(
      describeError(
        new ApiError({
          status: 429,
          code: "RATE_LIMITED",
          message: "Too many attempts.",
          retryAfterSeconds: 30,
        }),
      ),
    ).toBe("Too many attempts. Try again in about 1 minute.");
    expect(
      describeError(
        new ApiError({
          status: 429,
          code: "RATE_LIMITED",
          message: "Too many attempts.",
        }),
      ),
    ).toBe("Too many attempts.");
  });

  it("describes API, abort, and unknown errors safely", () => {
    expect(
      describeError(
        new ApiError({ status: 500, code: "INTERNAL", message: "Server error." }),
      ),
    ).toBe("Server error.");
    expect(
      describeError(new DOMException("Aborted", "AbortError")),
    ).toBe("The request was cancelled.");
    expect(describeError("boom")).toBe("Something went wrong. Please try again.");
  });
});

describe("api client surface", () => {
  it("calls the documented endpoints and payload shapes", async () => {
    const fetchMock = mockFetch(async (input) => {
      const url = String(input);
      if (url.endsWith("/me/skills")) {
        return jsonResponse({ skills: [] });
      }
      if (url.endsWith("/me/domains")) {
        return jsonResponse({ domains: [] });
      }
      if (url.endsWith("/auth/password-reset/confirm")) {
        return jsonResponse({ status: "password_reset" });
      }
      if (url.endsWith("/auth/password-reset/request")) {
        return jsonResponse({ message: "Check your inbox." }, 202);
      }
      if (url.endsWith("/auth/verify-email")) {
        return jsonResponse({ status: "verified", verified_at: "2026-01-01T00:00:00Z" });
      }
      return jsonResponse({});
    });

    await api.profile.replaceSkills([
      { skill_id: "skill-py", proficiency: "advanced" },
    ]);
    await api.profile.replaceDomains(["dom-ai"]);
    await api.auth.requestPasswordReset("ada@example.com");
    await api.auth.confirmPasswordReset({
      token: "reset-token-value-1234567890",
      newPassword: "A-very-long-password-9!",
    });
    await api.auth.verifyEmail("verify-token-value-1234567890");

    const calls = fetchMock.mock.calls.map(([url, init]) => ({
      url,
      method: init?.method,
      body: typeof init?.body === "string" ? JSON.parse(init.body) : undefined,
    }));
    expect(calls).toEqual([
      {
        url: "/api/v1/me/skills",
        method: "PUT",
        body: { skills: [{ skill_id: "skill-py", proficiency: "advanced" }] },
      },
      {
        url: "/api/v1/me/domains",
        method: "PUT",
        body: { domain_ids: ["dom-ai"] },
      },
      {
        url: "/api/v1/auth/password-reset/request",
        method: "POST",
        body: { email: "ada@example.com" },
      },
      {
        url: "/api/v1/auth/password-reset/confirm",
        method: "POST",
        body: {
          token: "reset-token-value-1234567890",
          new_password: "A-very-long-password-9!",
        },
      },
      {
        url: "/api/v1/auth/verify-email",
        method: "POST",
        body: { token: "verify-token-value-1234567890" },
      },
    ]);
  });

  it("calls the search endpoints with the documented request shape", async () => {
    const fetchMock = mockFetch(async (input) => {
      if (String(input).endsWith("/search")) {
        return jsonResponse({
          query_id: "query-1",
          query: "vision transformer",
          filters: {},
          embedding_model: null,
          retrieval: { mode: "hybrid", degraded_reason: null },
          results: [],
          created_at: "2026-01-01T00:00:00Z",
        });
      }
      return jsonResponse({
        query_id: "query-1",
        query: "vision transformer",
        filters: {},
        embedding_model: null,
        retrieval: { mode: "hybrid", degraded_reason: null },
        results: [],
        created_at: "2026-01-01T00:00:00Z",
      });
    });
    const payload = {
      query: "vision transformer",
      limit: 20,
      filters: {
        branch_id: "branch-cs",
        category_id: null,
        domain_ids: ["dom-ai"],
        technology_ids: ["skill-py"],
        difficulty: "advanced" as const,
        duration: null,
        hardware: null,
      },
    };

    await api.search.run(payload);
    await api.search.get("query/with space");

    const calls = fetchMock.mock.calls.map(([url, init]) => ({
      url,
      method: init?.method,
      body: typeof init?.body === "string" ? JSON.parse(init.body) : undefined,
    }));
    expect(calls).toEqual([
      {
        url: "/api/v1/search",
        method: "POST",
        body: payload,
      },
      {
        url: "/api/v1/search/query%2Fwith%20space",
        method: "GET",
        body: undefined,
      },
    ]);
  });
});
