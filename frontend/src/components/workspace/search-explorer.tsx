"use client";

import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import {
  AlertCircle,
  ArrowRight,
  LoaderCircle,
  RotateCcw,
  Search,
  Telescope,
  X,
} from "lucide-react";

import { Button, buttonClasses } from "@/components/ui/button";
import { EmptyPanel, ErrorPanel } from "@/components/ui/state-panel";
import { ProjectIdeasColumn } from "@/components/workspace/project-ideas-column";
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
  DISCOVERY_PROGRESS_LABEL,
  discoverProjects,
} from "@/lib/discovery";
import { formatDateTime } from "@/lib/labels";
import {
  EXAMPLE_SEARCH_SENTENCE,
  parseNaturalLanguageSearch,
} from "@/lib/nl-search";
import {
  activeFilterChips,
  buildSearchRequest,
  emptySearchFilterDraft,
  SEARCH_DEFAULT_LIMIT,
  SEARCH_LIMIT_OPTIONS,
  SEARCH_QUERY_MAX_LENGTH,
  validateSearchQuery,
  type SearchFilterDraft,
} from "@/lib/search";
import type { SearchResponse } from "@/lib/types";
import { useTaxonomy } from "@/lib/use-taxonomy";

const DISCOVERY_LIMIT = 20;

interface SearchErrorState {
  message: string;
  retryable: boolean;
}

function SearchProgress({ label }: { label: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="glass-panel relative overflow-hidden rounded-3xl p-6"
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-24 -right-20 size-64 rounded-full bg-signal-400/[0.08] blur-3xl"
      />
      <div className="relative flex items-start gap-4">
        <span className="grid size-11 shrink-0 place-items-center rounded-2xl border border-signal-300/25 bg-signal-300/[0.09] text-signal-200">
          <LoaderCircle
            aria-hidden="true"
            className="size-5 animate-spin"
          />
        </span>
        <div>
          <p className="text-[15px] font-medium text-white">{label}</p>
          <p className="mt-1.5 text-sm leading-6 text-slate-400">
            Looking for real projects and checking how well they fit your
            description. This usually takes a few seconds.
          </p>
        </div>
      </div>
      <div className="relative mt-5 space-y-3 border-t border-white/[0.07] pt-5">
        {Array.from({ length: 2 }, (_, index) => (
          <div
            key={index}
            className="glass-inset space-y-3 rounded-2xl p-5"
          >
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
  const initialQueryParam = searchParams.get("q") ?? "";
  const taxonomy = useTaxonomy();
  const [query, setQuery] = useState(initialQueryParam);
  const [limit, setLimit] = useState<number>(SEARCH_DEFAULT_LIMIT);
  const [filters, setFilters] = useState<SearchFilterDraft>(
    emptySearchFilterDraft,
  );
  const [response, setResponse] = useState<SearchResponse | null>(null);
  const [searching, setSearching] = useState(false);
  const [stageLabel, setStageLabel] = useState(DISCOVERY_PROGRESS_LABEL);
  const [discoveryNotice, setDiscoveryNotice] = useState<string | null>(null);
  const [searchedLabel, setSearchedLabel] = useState("");
  const [queryError, setQueryError] = useState<string | null>(null);
  const [searchError, setSearchError] = useState<SearchErrorState | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const requestIdRef = useRef(0);
  const inFlightRef = useRef(false);
  const replayedQueryIdRef = useRef<string | null>(null);
  const parsedForRef = useRef<string | null>(null);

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
          setSearchedLabel(res.query);
          setResponse(res);
          setSearchError(null);
        }
      })
      .catch(() => {
        // Ignore stale or unknown query replay IDs quietly.
      });
    return () => controller.abort();
  }, [initialQueryId]);

  // Turn the sentence into editable chips whenever the text changes.
  useEffect(() => {
    const trimmed = query.trim();
    if (trimmed.length < 2) {
      parsedForRef.current = null;
      return;
    }
    if (taxonomy.status === "loading") {
      return;
    }
    const key = `${trimmed}::${taxonomy.status}`;
    if (parsedForRef.current === key) {
      return;
    }
    parsedForRef.current = key;
    const intent = parseNaturalLanguageSearch(trimmed, taxonomy.data);
    setFilters((current) => ({
      ...emptySearchFilterDraft(),
      category_id: current.category_id,
      branch_id: intent.branchId ?? "",
      domain_ids: intent.domainIds,
      technology_ids: intent.skillIds,
      difficulty: intent.difficulty ?? "",
      duration: intent.duration ?? "",
      hardware: intent.hardware ?? "",
    }));
  }, [query, taxonomy.status, taxonomy.data]);

  function resetFilters() {
    setFilters(emptySearchFilterDraft());
    setQueryError(null);
  }

  function removeChip(key: string) {
    setFilters((current) => {
      if (key === "branch") {
        return { ...current, branch_id: "" };
      }
      if (key === "category") {
        return { ...current, category_id: "" };
      }
      if (key === "difficulty") {
        return { ...current, difficulty: "" };
      }
      if (key === "duration") {
        return { ...current, duration: "" };
      }
      if (key === "hardware") {
        return { ...current, hardware: "" };
      }
      if (key.startsWith("domain-")) {
        const id = key.slice("domain-".length);
        return {
          ...current,
          domain_ids: current.domain_ids.filter((item) => item !== id),
        };
      }
      if (key.startsWith("technology-")) {
        const id = key.slice("technology-".length);
        return {
          ...current,
          technology_ids: current.technology_ids.filter(
            (item) => item !== id,
          ),
        };
      }
      return current;
    });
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

    const intent = parseNaturalLanguageSearch(query.trim(), taxonomy.data);
    const effectiveQuery =
      validateSearchQuery(intent.query) === null
        ? intent.query.trim()
        : query.trim();

    setQueryError(null);
    setSearchError(null);
    setDiscoveryNotice(null);
    setResponse(null);
    inFlightRef.current = true;
    setSearching(true);
    setStageLabel(DISCOVERY_PROGRESS_LABEL);
    setSearchedLabel(query.trim());

    const requestId = requestIdRef.current + 1;
    requestIdRef.current = requestId;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const payload = buildSearchRequest(effectiveQuery, limit, filters);

    try {
      const outcome = await discoverProjects(effectiveQuery, {
        limit: DISCOVERY_LIMIT,
        signal: controller.signal,
        onProgress: (label) => {
          if (requestIdRef.current === requestId) {
            setStageLabel(label);
          }
        },
      });
      if (controller.signal.aborted || requestIdRef.current !== requestId) {
        return;
      }
      setDiscoveryNotice(outcome.message);
      setStageLabel("Matching projects to your description…");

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
  const draftChips = activeFilterChips(
    {
      branch_id: filters.branch_id || null,
      category_id: filters.category_id || null,
      domain_ids: filters.domain_ids,
      technology_ids: filters.technology_ids,
      difficulty: filters.difficulty || null,
      duration: filters.duration || null,
      hardware: filters.hardware || null,
    },
    taxonomy.data,
  );
  const hasTypedQuery = query.trim().length >= 2;

  return (
    <div className="space-y-6">
      {/* Page header */}
      <div className="flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="eyebrow text-signal-300">Workspace · Search</p>
          <h1 className="balance mt-3 text-3xl font-semibold tracking-[-0.035em] text-white sm:text-[2.15rem]">
            Find your next project
          </h1>
          <p className="pretty mt-2 max-w-3xl text-sm leading-6 text-slate-400">
            Describe what you want to build in your own words. We search
            GitHub, arXiv, and Hugging Face for real projects, then match them
            to your description and profile.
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
          Edit my profile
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
            What kind of project are you looking for?
          </label>
          <p
            id="search-query-hint"
            className="mt-1 text-xs leading-5 text-slate-500"
          >
            Mention your course, skills, topic, difficulty, time, or hardware.
            Plain words work best.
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
                  type="text"
                  value={query}
                  maxLength={SEARCH_QUERY_MAX_LENGTH}
                  onChange={(event) => {
                    const nextQuery = event.target.value;
                    setQuery(nextQuery);
                    if (queryError) {
                      setQueryError(null);
                    }
                    if (nextQuery.trim().length < 2) {
                      setFilters((current) => ({
                        ...emptySearchFilterDraft(),
                        category_id: current.category_id,
                      }));
                    }
                  }}
                  placeholder={EXAMPLE_SEARCH_SENTENCE}
                  autoComplete="off"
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
                      setFilters(emptySearchFilterDraft());
                    }}
                    aria-label="Clear search"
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
                aria-label="Number of results to show"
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
                Find projects
              </Button>
            </div>
          </div>

          {/* Parsed chips */}
          <div className="mt-4 rounded-2xl border border-white/[0.07] bg-white/[0.02] p-3.5">
            {draftChips.length > 0 ? (
              <>
                <p className="text-[11px] font-medium tracking-wide text-slate-400 uppercase">
                  We understood
                </p>
                <ul
                  aria-label="Details from your description"
                  className="mt-2 flex flex-wrap gap-2"
                >
                  {draftChips.map((chip) => (
                    <li key={chip.key}>
                      <span className="inline-flex items-center gap-1.5 rounded-full border border-signal-300/25 bg-signal-300/[0.08] py-1 pr-1 pl-2.5 text-[11px]">
                        <span className="text-slate-400">{chip.label}</span>
                        <span className="font-medium text-signal-100">
                          {chip.value}
                        </span>
                        <button
                          type="button"
                          onClick={() => removeChip(chip.key)}
                          disabled={searching}
                          aria-label={`Remove ${chip.label}: ${chip.value}`}
                          className="grid size-4 place-items-center rounded-full text-slate-400 transition hover:bg-rose-400/15 hover:text-rose-200 disabled:opacity-50"
                        >
                          <X aria-hidden="true" className="size-3" />
                        </button>
                      </span>
                    </li>
                  ))}
                </ul>
                <p className="mt-2 text-[11px] leading-5 text-slate-500">
                  Remove anything that doesn&apos;t look right, or change the
                  details in Refine filters below.
                </p>
              </>
            ) : (
              <p className="text-xs leading-5 text-slate-500">
                {hasTypedQuery
                  ? "No branch, skills, topic, difficulty, or time found yet. You can add them in Refine filters below."
                  : "As you type, we'll pick out your branch, skills, topic, difficulty, and time here. You can edit or remove them before searching."}
              </p>
            )}
          </div>
        </div>
      </form>

      <SearchFilterPanel
        taxonomy={taxonomy.data}
        taxonomyStatus={taxonomy.status}
        onRetryTaxonomy={taxonomy.retry}
        draft={filters}
        onChange={setFilters}
        onReset={resetFilters}
        disabled={searching}
      />

      {/* Results area */}
      {searching ? (
        <SearchProgress label={stageLabel} />
      ) : searchError ? (
        <div className="glass-panel rounded-3xl p-6">
          <ErrorPanel
            title={
              searchError.retryable
                ? "Search didn't finish"
                : "Search needs a small fix"
            }
            message={searchError.message}
            onRetry={
              searchError.retryable ? () => void runSearch() : undefined
            }
            retryLabel="Try searching again"
          />
        </div>
      ) : response ? (
        <section aria-label="Search results" className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_22rem]">
          <div className="min-w-0 space-y-4">
          {discoveryNotice ? (
            <div
              role="status"
              className="flex items-start gap-3 rounded-2xl border border-ember-300/20 bg-ember-300/[0.055] p-4"
            >
              <AlertCircle
                aria-hidden="true"
                className="mt-0.5 size-4 shrink-0 text-ember-300"
              />
              <p className="text-xs leading-5 text-ember-100/90">
                {discoveryNotice}
              </p>
            </div>
          ) : null}

          <div className="glass-panel relative overflow-hidden rounded-3xl p-5 sm:p-6">
            <div
              aria-hidden="true"
              className="pointer-events-none absolute -right-20 -bottom-24 size-64 rounded-full bg-orbit-500/[0.08] blur-3xl"
            />
            <div className="relative">
              <h2
                aria-live="polite"
                className="balance text-xl font-semibold tracking-[-0.025em] text-white"
              >
                {response.results.length === 0
                  ? "No matching projects"
                  : response.has_exact_projects === false
                    ? `No exact projects found · ${response.results.length} related ${
                        response.results.length === 1 ? "resource" : "resources"
                      }`
                    : (() => {
                        const projectCount = response.results.filter(
                          (item) => item.result_kind !== "related",
                        ).length;
                        const relatedCount =
                          response.results.length - projectCount;
                        if (relatedCount === 0) {
                          return `${projectCount} ${
                            projectCount === 1
                              ? "project matches"
                              : "projects match"
                          } your search`;
                        }
                        return `${projectCount} ${
                          projectCount === 1 ? "project" : "projects"
                        } + ${relatedCount} related ${
                          relatedCount === 1 ? "resource" : "resources"
                        }`;
                      })()}
              </h2>
              <p className="mt-1.5 text-xs leading-5 text-slate-500">
                Results for &ldquo;{searchedLabel || response.query}&rdquo; ·{" "}
                {formatDateTime(response.created_at)}
              </p>

              <div className="relative mt-4 border-t border-white/[0.07] pt-4">
                {chips.length > 0 ? (
                  <>
                    <p className="text-[11px] font-medium tracking-wide text-slate-500 uppercase">
                      Must-have filters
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
                    No must-have filters — matches came from your description
                    and profile.
                  </p>
                )}
              </div>
            </div>
          </div>

          {response.results.length > 0 &&
          response.has_exact_projects === false ? (
            <div
              role="status"
              className="flex items-start gap-3 rounded-2xl border border-ember-300/25 bg-ember-300/[0.07] p-4"
            >
              <AlertCircle
                aria-hidden="true"
                className="mt-0.5 size-4 shrink-0 text-ember-300"
              />
              <div>
                <p className="text-sm font-semibold text-ember-100">
                  No buildable projects available for this search yet
                </p>
                <p className="mt-1 text-xs leading-5 text-ember-100/85">
                  {response.fallback_notice ??
                    "Here are some related research papers, models, and learning resources you can build a project from."}
                </p>
              </div>
            </div>
          ) : null}

          {response.results.length === 0 ? (
            <div className="glass-panel rounded-3xl p-6">
              <EmptyPanel
                icon={<Telescope aria-hidden="true" className="size-5" />}
                title="No matching projects yet"
                description={`We didn't find projects matching “${
                  searchedLabel || response.query
                }”${
                  chips.length > 0 ? " with those must-have filters" : ""
                }. Try describing it in a different way, remove a filter, or search again in a moment.`}
                action={
                  <div className="flex flex-wrap gap-2">
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => void runSearch()}
                    >
                      <RotateCcw aria-hidden="true" className="size-3.5" />
                      Search again
                    </Button>
                    {chips.length > 0 ? (
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={resetFilters}
                      >
                        Clear must-have filters
                      </Button>
                    ) : null}
                  </div>
                }
              />
            </div>
          ) : (
            (() => {
              const projectResults = response.results.filter(
                (item) => item.result_kind !== "related",
              );
              const relatedResults = response.results.filter(
                (item) => item.result_kind === "related",
              );
              return (
                <div className="space-y-7">
                  {projectResults.length > 0 ? (
                    <div className="space-y-4">
                      {relatedResults.length > 0 ? (
                        <div className="flex items-center justify-between gap-2 px-1">
                          <h3 className="text-xs font-semibold tracking-wide text-signal-300 uppercase">
                            Buildable projects ({projectResults.length})
                          </h3>
                        </div>
                      ) : null}
                      <ol aria-label="Buildable projects" className="space-y-5">
                        {projectResults.map((result) => (
                          <li key={result.id}>
                            <SearchResultCard result={result} />
                          </li>
                        ))}
                      </ol>
                    </div>
                  ) : null}

                  {relatedResults.length > 0 ? (
                    <div className="space-y-4">
                      {projectResults.length > 0 ? (
                        <div className="border-t border-white/[0.08] pt-6 px-1">
                          <h3 className="text-xs font-semibold tracking-wide text-ember-300 uppercase">
                            Related research papers &amp; resources (
                            {relatedResults.length})
                          </h3>
                          <p className="mt-1 text-xs leading-5 text-slate-400">
                            Not standalone runnable projects, but useful
                            inspiration, models, or references you can turn into
                            one.
                          </p>
                        </div>
                      ) : null}
                      <ol
                        aria-label="Related research papers and resources"
                        className="space-y-5"
                      >
                        {relatedResults.map((result) => (
                          <li key={result.id}>
                            <SearchResultCard result={result} />
                          </li>
                        ))}
                      </ol>
                    </div>
                  ) : null}
                </div>
              );
            })()
          )}
          </div>

          <ProjectIdeasColumn
            key={searchedLabel || response.query}
            query={searchedLabel || response.query}
            onSearchIdea={(ideaText) => {
              setQuery(ideaText);
              window.scrollTo({ top: 0, behavior: "smooth" });
            }}
          />
        </section>
      ) : (
        <section className="glass-panel rounded-3xl p-6">
          <EmptyPanel
            icon={<Telescope aria-hidden="true" className="size-5" />}
            title="Describe the project you want"
            description="Type a sentence above — what you study, what you know, and the kind of project you want. We'll search live across GitHub, arXiv, and Hugging Face and show real projects with links."
            action={
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setQuery(EXAMPLE_SEARCH_SENTENCE)}
              >
                Try an example
              </Button>
            }
          />
        </section>
      )}
    </div>
  );
}
