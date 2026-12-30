"use client";

import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  RotateCcw,
  Search,
  ShieldCheck,
  Sparkles,
  Telescope,
  X,
} from "lucide-react";

import { Button, buttonClasses } from "@/components/ui/button";
import { EmptyPanel, ErrorPanel } from "@/components/ui/state-panel";
import { SearchFilterPanel } from "@/components/workspace/search-filter-panel";
import { SearchResultCard } from "@/components/workspace/search-result-card";
import {
  api,
  describeError,
  fieldError,
  isApiError,
  validationIssues,
} from "@/lib/api";
import {
  COMPONENT_LABELS,
  formatDateTime,
  RANKING_COMPONENT_ORDER,
} from "@/lib/labels";
import {
  activeFilterChips,
  buildSearchRequest,
  emptySearchFilterDraft,
  retrievalModeDescription,
  SEARCH_DEFAULT_LIMIT,
  SEARCH_LIMIT_OPTIONS,
  SEARCH_QUERY_MAX_LENGTH,
  SEARCH_QUERY_MIN_LENGTH,
  validateSearchQuery,
  type SearchFilterDraft,
} from "@/lib/search";
import type { SearchResponse } from "@/lib/types";
import { useTaxonomy } from "@/lib/use-taxonomy";
import { cn } from "@/lib/utils";

interface SearchErrorState {
  message: string;
  retryable: boolean;
}

function SearchSkeleton() {
  return (
    <div
      role="status"
      aria-label="Searching projects"
      className="glass-panel space-y-4 rounded-3xl p-5 sm:p-6"
    >
      <div className="skeleton h-4 w-40" />
      <div className="skeleton h-8 w-2/3" />
      <div className="skeleton h-4 w-full" />
      <div className="grid gap-4 border-t border-white/[0.07] pt-5 sm:grid-cols-3">
        <div className="skeleton h-16 rounded-2xl" />
        <div className="skeleton h-16 rounded-2xl" />
        <div className="skeleton h-16 rounded-2xl" />
      </div>
      <div className="space-y-4 border-t border-white/[0.07] pt-5">
        {Array.from({ length: 2 }, (_, index) => (
          <div key={index} className="glass-inset space-y-3 rounded-2xl p-5">
            <div className="skeleton h-4 w-24" />
            <div className="skeleton h-6 w-1/2" />
            <div className="skeleton h-4 w-full" />
            <div className="skeleton h-4 w-4/5" />
          </div>
        ))}
      </div>
    </div>
  );
}

export function SearchExplorer() {
  const searchParams = useSearchParams();
  const initialQueryId = searchParams.get("queryId");
  const taxonomy = useTaxonomy();
  const [query, setQuery] = useState("");
  const [limit, setLimit] = useState<number>(SEARCH_DEFAULT_LIMIT);
  const [filters, setFilters] = useState<SearchFilterDraft>(
    emptySearchFilterDraft,
  );
  const [response, setResponse] = useState<SearchResponse | null>(null);
  const [searching, setSearching] = useState(false);
  const [queryError, setQueryError] = useState<string | null>(null);
  const [searchError, setSearchError] = useState<SearchErrorState | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const requestIdRef = useRef(0);
  const inFlightRef = useRef(false);
  const replayedQueryIdRef = useRef<string | null>(null);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    if (!initialQueryId || replayedQueryIdRef.current === initialQueryId) {
      return;
    }
    replayedQueryIdRef.current = initialQueryId;
    const controller = new AbortController();
    api.search
      .get(initialQueryId, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) {
          setQuery(res.query);
          setResponse(res);
          setSearchError(null);
        }
      })
      .catch(() => {
        // Ignore stale or unknown query replay IDs quietly.
      });
    return () => controller.abort();
  }, [initialQueryId]);

  function resetFilters() {
    setFilters(emptySearchFilterDraft());
    setQueryError(null);
    setSearchError((current) =>
      current && !current.retryable ? null : current,
    );
  }

  async function runSearch() {
    if (inFlightRef.current) {
      return;
    }
    const validation = validateSearchQuery(query);
    if (validation) {
      setQueryError(validation);
      return;
    }

    setQueryError(null);
    setSearchError(null);
    setResponse(null);
    inFlightRef.current = true;
    setSearching(true);

    const requestId = requestIdRef.current + 1;
    requestIdRef.current = requestId;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const payload = buildSearchRequest(query, limit, filters);

    try {
      const result = await api.search.run(payload, controller.signal);
      if (requestIdRef.current === requestId && !controller.signal.aborted) {
        setResponse(result);
      }
    } catch (caught) {
      if (controller.signal.aborted || requestIdRef.current !== requestId) {
        return;
      }
      if (caught instanceof DOMException && caught.name === "AbortError") {
        return;
      }
      if (isApiError(caught) && caught.status === 422) {
        const nextQueryError = fieldError(caught, "query");
        if (nextQueryError) {
          setQueryError(nextQueryError);
        }
        const otherIssues = validationIssues(caught)
          .filter((issue) => !issue.location.includes("query"))
          .map((issue) => issue.message);
        if (otherIssues.length > 0 || !nextQueryError) {
          setSearchError({
            message:
              otherIssues.length > 0
                ? otherIssues.join(" ")
                : describeError(caught),
            retryable: false,
          });
        }
      } else {
        setSearchError({
          message: describeError(caught),
          retryable: true,
        });
      }
    } finally {
      if (!controller.signal.aborted && requestIdRef.current === requestId) {
        inFlightRef.current = false;
        setSearching(false);
      }
    }
  }

  const chips = response
    ? activeFilterChips(response.filters, taxonomy.data)
    : [];
  const degraded = response?.retrieval.mode === "keyword_only";

  return (
    <div className="space-y-6">
      {/* Page header */}
      <div className="flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="eyebrow text-signal-300">
            Workspace · Retrieval &amp; ranking
          </p>
          <h1 className="balance mt-3 text-3xl font-semibold tracking-[-0.035em] text-white sm:text-[2.15rem]">
            Search real projects
          </h1>
          <p className="pretty mt-2 max-w-3xl text-sm leading-6 text-slate-400">
            Hybrid retrieval combines local semantic embeddings with PostgreSQL
            full-text search, then ranks candidates with a deterministic
            ten-component formula. Your saved profile shapes soft preferences;
            hard filters exclude anything that does not match.
          </p>
        </div>
        <Link
          href="/workspace/profile"
          className={buttonClasses({
            variant: "secondary",
            size: "md",
            className: "self-start sm:self-auto",
          })}
        >
          Tune profile signals
          <ArrowRight aria-hidden="true" className="size-4" />
        </Link>
      </div>

      {/* Search form */}
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void runSearch();
        }}
        noValidate
        className="glass-panel relative overflow-hidden rounded-3xl p-5 sm:p-6"
      >
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-24 -right-20 size-64 rounded-full bg-signal-400/[0.08] blur-3xl"
        />
        <div className="relative">
          <label
            htmlFor="search-query"
            className="text-sm font-medium text-slate-100"
          >
            Search query
          </label>
          <p
            id="search-query-hint"
            className="mt-1 text-xs leading-5 text-slate-500"
          >
            Describe the project topic, methods, or tools you want. Between{" "}
            {SEARCH_QUERY_MIN_LENGTH} and {SEARCH_QUERY_MAX_LENGTH} characters.
          </p>
          <div className="mt-3 flex flex-col gap-3 lg:flex-row lg:items-start">
            <div className="min-w-0 flex-1">
              <div className="relative">
                <Search
                  aria-hidden="true"
                  className="pointer-events-none absolute top-1/2 left-4 size-4 -translate-y-1/2 text-slate-500"
                />
                <input
                  id="search-query"
                  type="search"
                  value={query}
                  onChange={(event) => {
                    setQuery(event.target.value);
                    if (queryError) {
                      setQueryError(null);
                    }
                  }}
                  placeholder="e.g. vision transformer image classification"
                  autoComplete="off"
                  spellCheck={false}
                  aria-invalid={queryError ? true : undefined}
                  aria-describedby={
                    queryError ? "search-query-error" : "search-query-hint"
                  }
                  className="field py-3 pr-11 pl-11 text-[15px]"
                />
                {query ? (
                  <button
                    type="button"
                    onClick={() => {
                      setQuery("");
                      setQueryError(null);
                    }}
                    aria-label="Clear search query"
                    className="absolute top-1/2 right-3 grid size-7 -translate-y-1/2 place-items-center rounded-lg text-slate-400 transition hover:bg-white/[0.06] hover:text-white"
                  >
                    <X aria-hidden="true" className="size-3.5" />
                  </button>
                ) : null}
              </div>
              {queryError ? (
                <p
                  id="search-query-error"
                  role="alert"
                  className="mt-2 text-xs leading-5 text-rose-300"
                >
                  {queryError}
                </p>
              ) : null}
            </div>
            <div className="flex items-start gap-2.5">
              <select
                value={limit}
                onChange={(event) => setLimit(Number(event.target.value))}
                disabled={searching}
                aria-label="Maximum number of results"
                className="field h-12 w-32 py-0 text-sm"
              >
                {SEARCH_LIMIT_OPTIONS.map((option) => (
                  <option key={option} value={option}>
                    {option} results
                  </option>
                ))}
              </select>
              <Button
                type="submit"
                size="lg"
                loading={searching}
                loadingLabel="Searching…"
                className="shrink-0"
              >
                <Search aria-hidden="true" className="size-4" />
                Search
              </Button>
            </div>
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 text-[11px] text-slate-500">
            <span className="inline-flex items-center gap-1.5">
              <ShieldCheck
                aria-hidden="true"
                className="size-3.5 text-mint-400/80"
              />
              Hard filters exclude before ranking
            </span>
            <span className="inline-flex items-center gap-1.5">
              <Sparkles
                aria-hidden="true"
                className="size-3.5 text-signal-300"
              />
              Deterministic scores and explanations — no generated commentary
            </span>
          </div>
        </div>
      </form>

      <SearchFilterPanel
        taxonomy={taxonomy.data}
        taxonomyStatus={taxonomy.status}
        taxonomyError={taxonomy.error}
        onRetryTaxonomy={taxonomy.retry}
        draft={filters}
        onChange={setFilters}
        onReset={resetFilters}
        disabled={searching}
      />

      {/* Results area */}
      {searching ? (
        <SearchSkeleton />
      ) : searchError ? (
        <div className="glass-panel rounded-3xl p-6">
          <ErrorPanel
            title={
              searchError.retryable
                ? "Search failed"
                : "Search request needs attention"
            }
            message={searchError.message}
            onRetry={
              searchError.retryable ? () => void runSearch() : undefined
            }
            retryLabel="Retry search"
          />
        </div>
      ) : response ? (
        <section aria-label="Search results" className="space-y-4">
          <div className="glass-panel relative overflow-hidden rounded-3xl p-5 sm:p-6">
            <div
              aria-hidden="true"
              className="pointer-events-none absolute -right-20 -bottom-24 size-64 rounded-full bg-orbit-500/[0.08] blur-3xl"
            />
            <div className="relative">
              <div className="flex flex-wrap items-center gap-2">
                <span
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium",
                    degraded
                      ? "border-ember-300/25 bg-ember-300/[0.08] text-ember-200"
                      : "border-mint-400/25 bg-mint-400/[0.08] text-mint-300",
                  )}
                >
                  {degraded ? (
                    <AlertTriangle
                      aria-hidden="true"
                      className="size-3.5"
                    />
                  ) : (
                    <Sparkles aria-hidden="true" className="size-3.5" />
                  )}
                  {retrievalModeDescription(response.retrieval)}
                </span>
                {response.embedding_model ? (
                  <span
                    className="rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-1 font-mono text-[10px] text-slate-400"
                    title="Embedding model used for this search"
                  >
                    {response.embedding_model}
                  </span>
                ) : null}
              </div>

              <h2
                aria-live="polite"
                className="balance mt-3 text-xl font-semibold tracking-[-0.025em] text-white"
              >
                {response.results.length === 0
                  ? "No matches"
                  : `${response.results.length} ${
                      response.results.length === 1 ? "match" : "matches"
                    } for “${response.query}”`}
              </h2>
              <p className="mt-1.5 text-xs leading-5 text-slate-500">
                Ranked by deterministic weighted contributions ·{" "}
                {formatDateTime(response.created_at)} · Query ID{" "}
                <span
                  className="font-mono text-slate-400"
                  title={response.query_id}
                >
                  {response.query_id.slice(0, 8)}…
                </span>
              </p>

              <div className="relative mt-4 border-t border-white/[0.07] pt-4">
                {chips.length > 0 ? (
                  <>
                    <p className="font-mono text-[10px] tracking-[0.12em] text-slate-500 uppercase">
                      Hard filters applied
                    </p>
                    <ul className="mt-2 flex flex-wrap gap-2">
                      {chips.map((chip) => (
                        <li
                          key={chip.key}
                          className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-1 text-[11px]"
                        >
                          <span className="text-slate-500">{chip.label}</span>
                          <span className="font-medium text-slate-200">
                            {chip.value}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </>
                ) : (
                  <p className="text-xs leading-5 text-slate-500">
                    No hard filters applied — ranking uses your query and saved
                    profile signals.
                  </p>
                )}
              </div>
            </div>
          </div>

          {degraded ? (
            <div
              role="status"
              className="flex items-start gap-3 rounded-2xl border border-ember-300/20 bg-ember-300/[0.055] p-4"
            >
              <AlertTriangle
                aria-hidden="true"
                className="mt-0.5 size-4 shrink-0 text-ember-300"
              />
              <div>
                <p className="text-[13px] font-medium text-ember-100">
                  Keyword-only fallback
                </p>
                <p className="mt-1 text-xs leading-5 text-ember-100/80">
                  Semantic query embeddings were unavailable
                  {response.retrieval.degraded_reason
                    ? ` (${response.retrieval.degraded_reason})`
                    : ""}
                  . Retrieval used PostgreSQL full-text search only, and the
                  semantic ranking component is marked missing evidence.
                </p>
              </div>
            </div>
          ) : null}

          {response.results.length === 0 ? (
            <div className="glass-panel rounded-3xl p-6">
              <EmptyPanel
                icon={<Telescope aria-hidden="true" className="size-5" />}
                title="No matching projects"
                description={`No stored projects matched “${response.query}”${
                  chips.length > 0 ? " with the selected hard filters" : ""
                }. Try broader search terms or fewer constraints, then search again. Only already-stored projects can be returned.`}
                action={
                  chips.length > 0 ? (
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={resetFilters}
                    >
                      <RotateCcw aria-hidden="true" className="size-3.5" />
                      Clear hard filters
                    </Button>
                  ) : undefined
                }
              />
            </div>
          ) : (
            <ol aria-label="Ranked search results" className="space-y-5">
              {response.results.map((result) => (
                <li key={result.id}>
                  <SearchResultCard result={result} />
                </li>
              ))}
            </ol>
          )}
        </section>
      ) : (
        <section className="glass-panel rounded-3xl p-6">
          <EmptyPanel
            icon={<Telescope aria-hidden="true" className="size-5" />}
            title="Search stored projects"
            description="Enter a query above to search projects fetched from GitHub, arXiv, and Hugging Face. Hard filters exclude non-matching projects; the ranker then blends semantic similarity, keyword match, profile fit, and source quality."
          />
          <div className="mt-6 border-t border-white/[0.07] pt-5">
            <p className="font-mono text-[10px] tracking-[0.14em] text-slate-500 uppercase">
              Signals blended deterministically
            </p>
            <ul className="mt-2.5 flex flex-wrap gap-2">
              {RANKING_COMPONENT_ORDER.map((key) => (
                <li
                  key={key}
                  className="rounded-full border border-white/10 bg-white/[0.035] px-2.5 py-1 text-[11px] text-slate-400"
                >
                  {COMPONENT_LABELS[key]}
                </li>
              ))}
            </ul>
            <p className="mt-3 text-[11px] leading-5 text-slate-500">
              Component weights are configured on the server. If semantic
              embeddings are unavailable for a query, the API falls back to
              keyword-only retrieval and says so on the results.
            </p>
          </div>
        </section>
      )}
    </div>
  );
}
