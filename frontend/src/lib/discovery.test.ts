import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { api, ApiError } from "@/lib/api";
import {
  DISCOVERY_PROGRESS_LABEL,
  DISCOVERY_SAVED_ONLY_MESSAGE,
  DISCOVERY_TIMEOUT_MESSAGE,
  discoverProjects,
  discoveryFailureMessage,
} from "@/lib/discovery";
import type { DiscoveryResponse, JobRead } from "@/lib/types";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    api: {
      search: { discover: vi.fn() },
      jobs: { get: vi.fn() },
    },
  };
});

const discoverMock = vi.mocked(api.search.discover);
const jobMock = vi.mocked(api.jobs.get);

function discoveryResponse(
  jobs: { id: string; source: "github" | "arxiv" | "huggingface"; status: string }[],
): DiscoveryResponse {
  return {
    query: "machine learning",
    jobs: jobs.map((job) => ({
      id: job.id,
      source: job.source,
      job_type: "github_search",
      status: job.status,
    })),
  };
}

function job(id: string, status: JobRead["status"]): JobRead {
  return {
    id,
    job_type: "github_search",
    status,
    payload: null,
    priority: 10,
    attempts: 1,
    max_attempts: 3,
    idempotency_key: null,
    run_at: null,
    locked_at: null,
    locked_by: null,
    lease_expires_at: null,
    result: null,
    error_code: null,
    error_message: null,
    finished_at: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  };
}

beforeEach(() => {
  discoverMock.mockReset();
  jobMock.mockReset();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("discoveryFailureMessage", () => {
  it("returns null when nothing failed", () => {
    expect(discoveryFailureMessage([], 3)).toBeNull();
  });

  it("names partially failed sources", () => {
    expect(discoveryFailureMessage(["github"], 3)).toBe(
      "We couldn't reach GitHub just now, so some projects from GitHub may be missing.",
    );
    expect(discoveryFailureMessage(["github", "arxiv"], 3)).toBe(
      "We couldn't reach GitHub and arXiv just now, so some projects from GitHub and arXiv may be missing.",
    );
  });

  it("uses the saved-only message when every source failed", () => {
    expect(
      discoveryFailureMessage(["github", "arxiv", "huggingface"], 3),
    ).toBe(DISCOVERY_SAVED_ONLY_MESSAGE);
  });
});

describe("discoverProjects", () => {
  it("returns immediately when all source jobs already succeeded", async () => {
    discoverMock.mockResolvedValue(
      discoveryResponse([
        { id: "job-1", source: "github", status: "succeeded" },
        { id: "job-2", source: "arxiv", status: "succeeded" },
        { id: "job-3", source: "huggingface", status: "succeeded" },
      ]),
    );
    const onProgress = vi.fn();

    const outcome = await discoverProjects("machine learning", { onProgress });

    expect(outcome).toEqual({
      ok: true,
      failedSources: [],
      timedOut: false,
      message: null,
    });
    expect(onProgress).toHaveBeenCalledWith(DISCOVERY_PROGRESS_LABEL);
    expect(jobMock).not.toHaveBeenCalled();
  });

  it("polls pending jobs until they finish", async () => {
    discoverMock.mockResolvedValue(
      discoveryResponse([
        { id: "job-1", source: "github", status: "queued" },
        { id: "job-2", source: "arxiv", status: "running" },
      ]),
    );
    jobMock
      .mockResolvedValueOnce(job("job-1", "running"))
      .mockResolvedValueOnce(job("job-2", "succeeded"))
      .mockResolvedValueOnce(job("job-1", "succeeded"));

    const outcome = await discoverProjects("machine learning", {
      pollIntervalMs: 1,
      timeoutMs: 2000,
    });

    expect(outcome).toEqual({
      ok: true,
      failedSources: [],
      timedOut: false,
      message: null,
    });
    expect(jobMock).toHaveBeenCalledTimes(3);
  });

  it("reports a partial source failure while keeping results usable", async () => {
    discoverMock.mockResolvedValue(
      discoveryResponse([
        { id: "job-1", source: "github", status: "queued" },
        { id: "job-2", source: "arxiv", status: "succeeded" },
        { id: "job-3", source: "huggingface", status: "queued" },
      ]),
    );
    jobMock.mockImplementation(async (jobId) =>
      job(jobId, jobId === "job-1" ? "failed" : "succeeded"),
    );

    const outcome = await discoverProjects("machine learning", {
      pollIntervalMs: 1,
      timeoutMs: 2000,
    });

    expect(outcome.ok).toBe(true);
    expect(outcome.failedSources).toEqual(["github"]);
    expect(outcome.timedOut).toBe(false);
    expect(outcome.message).toContain("GitHub");
    expect(outcome.message).not.toBe(DISCOVERY_SAVED_ONLY_MESSAGE);
  });

  it("marks discovery as not ok when every source fails", async () => {
    discoverMock.mockResolvedValue(
      discoveryResponse([
        { id: "job-1", source: "github", status: "failed" },
        { id: "job-2", source: "arxiv", status: "failed" },
        { id: "job-3", source: "huggingface", status: "failed" },
      ]),
    );

    const outcome = await discoverProjects("machine learning");

    expect(outcome).toEqual({
      ok: false,
      failedSources: ["github", "arxiv", "huggingface"],
      timedOut: false,
      message: DISCOVERY_SAVED_ONLY_MESSAGE,
    });
  });

  it("returns a friendly saved-only outcome when the start call fails", async () => {
    discoverMock.mockRejectedValue(
      new ApiError({ status: 503, code: "SERVICE", message: "down" }),
    );

    const outcome = await discoverProjects("machine learning");

    expect(outcome).toEqual({
      ok: false,
      failedSources: [],
      timedOut: false,
      message: DISCOVERY_SAVED_ONLY_MESSAGE,
    });
  });

  it("returns a timeout message when jobs never finish", async () => {
    discoverMock.mockResolvedValue(
      discoveryResponse([{ id: "job-1", source: "github", status: "running" }]),
    );
    jobMock.mockResolvedValue(job("job-1", "running"));

    const outcome = await discoverProjects("machine learning", {
      pollIntervalMs: 1,
      timeoutMs: 5,
    });

    expect(outcome.ok).toBe(true);
    expect(outcome.timedOut).toBe(true);
    expect(outcome.message).toBe(DISCOVERY_TIMEOUT_MESSAGE);
  });

  it("rethrows abort errors", async () => {
    const abortError = new DOMException("Aborted", "AbortError");
    discoverMock.mockRejectedValue(abortError);
    const controller = new AbortController();
    controller.abort();

    await expect(
      discoverProjects("machine learning", { signal: controller.signal }),
    ).rejects.toBe(abortError);
  });
});
