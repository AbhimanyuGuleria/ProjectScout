import { api } from "@/lib/api";
import type { SourceName } from "@/lib/types";

export const DISCOVERY_PROGRESS_LABEL =
  "Searching GitHub, arXiv and Hugging Face…";

export const DISCOVERY_SAVED_ONLY_MESSAGE =
  "We couldn't search GitHub, arXiv, or Hugging Face just now, so these results come from projects we already have.";

export const DISCOVERY_TIMEOUT_MESSAGE =
  "Live search is taking longer than usual. Showing projects we already have — try again in a moment for fresh matches.";

const SOURCE_DISPLAY_NAMES: Record<SourceName, string> = {
  github: "GitHub",
  arxiv: "arXiv",
  huggingface: "Hugging Face",
};

const TERMINAL_STATUSES = new Set(["succeeded", "failed", "cancelled"]);

export interface DiscoveryOutcome {
  /** False when the search could not be started or all sources failed. */
  ok: boolean;
  failedSources: SourceName[];
  timedOut: boolean;
  /** Friendly message to show above the results, or null when all went well. */
  message: string | null;
}

export interface DiscoverProjectsOptions {
  limit?: number;
  signal?: AbortSignal;
  pollIntervalMs?: number;
  timeoutMs?: number;
  onProgress?: (label: string) => void;
}

function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException("Aborted", "AbortError"));
      return;
    }
    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    function onAbort() {
      clearTimeout(timer);
      reject(new DOMException("Aborted", "AbortError"));
    }
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

function sourceNames(sources: SourceName[]): string {
  const names = sources.map((source) => SOURCE_DISPLAY_NAMES[source] ?? source);
  if (names.length === 1) {
    return names[0] ?? "One source";
  }
  if (names.length === 2) {
    return `${names[0]} and ${names[1]}`;
  }
  return `${names.slice(0, -1).join(", ")}, and ${names[names.length - 1]}`;
}

export function discoveryFailureMessage(
  failedSources: SourceName[],
  totalSources: number,
): string | null {
  if (failedSources.length === 0) {
    return null;
  }
  const unique = Array.from(new Set(failedSources));
  if (totalSources > 0 && unique.length >= totalSources) {
    return DISCOVERY_SAVED_ONLY_MESSAGE;
  }
  const names = sourceNames(unique);
  return `We couldn't reach ${names} just now, so some projects from ${names} may be missing.`;
}

/**
 * Starts a live search for the query, then waits for the background source
 * jobs to finish (or times out) before the caller requests ranked results.
 * Never throws for source failures; it returns a friendly message instead.
 */
export async function discoverProjects(
  query: string,
  options: DiscoverProjectsOptions = {},
): Promise<DiscoveryOutcome> {
  const {
    limit = 20,
    signal,
    pollIntervalMs = 1500,
    timeoutMs = 90_000,
    onProgress,
  } = options;

  onProgress?.(DISCOVERY_PROGRESS_LABEL);

  let discovery;
  try {
    discovery = await api.search.discover({ query, limit }, signal);
  } catch (caught) {
    if (
      signal?.aborted ||
      (caught instanceof DOMException && caught.name === "AbortError")
    ) {
      throw caught;
    }
    return {
      ok: false,
      failedSources: [],
      timedOut: false,
      message: DISCOVERY_SAVED_ONLY_MESSAGE,
    };
  }

  const totalSources = discovery.jobs.length;
  const pending = new Map<string, SourceName>();
  const failedSources: SourceName[] = [];

  for (const job of discovery.jobs) {
    if (job.status === "failed") {
      failedSources.push(job.source);
    } else if (!TERMINAL_STATUSES.has(job.status)) {
      pending.set(job.id, job.source);
    }
  }

  if (pending.size === 0) {
    const message = discoveryFailureMessage(failedSources, totalSources);
    return { ok: failedSources.length < totalSources, failedSources, timedOut: false, message };
  }

  const deadline = Date.now() + timeoutMs;
  let timedOut = false;

  while (pending.size > 0) {
    if (Date.now() >= deadline) {
      timedOut = true;
      break;
    }
    await sleep(pollIntervalMs, signal);
    onProgress?.(DISCOVERY_PROGRESS_LABEL);

    const entries = Array.from(pending.entries());
    const updates = await Promise.allSettled(
      entries.map(([jobId]) => api.jobs.get(jobId, signal)),
    );

    updates.forEach((result, index) => {
      const entry = entries[index];
      if (!entry) {
        return;
      }
      const [jobId, source] = entry;
      if (result.status !== "fulfilled") {
        if (
          signal?.aborted ||
          (result.reason instanceof DOMException &&
            result.reason.name === "AbortError")
        ) {
          throw result.reason;
        }
        // Transient polling error: keep waiting until timeout.
        return;
      }
      const job = result.value;
      if (job.status === "failed") {
        failedSources.push(source);
        pending.delete(jobId);
      } else if (TERMINAL_STATUSES.has(job.status)) {
        pending.delete(jobId);
      }
    });
  }

  if (timedOut) {
    const partialMessage = discoveryFailureMessage(failedSources, totalSources);
    return {
      ok: true,
      failedSources,
      timedOut: true,
      message: partialMessage ?? DISCOVERY_TIMEOUT_MESSAGE,
    };
  }

  const message = discoveryFailureMessage(failedSources, totalSources);
  return {
    ok: failedSources.length < totalSources,
    failedSources,
    timedOut: false,
    message,
  };
}
