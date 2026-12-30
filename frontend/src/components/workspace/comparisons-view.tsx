"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  AlertCircle,
  ExternalLink,
  Layers,
  Sparkles,
  Trash2,
} from "lucide-react";

import { useToast } from "@/components/providers/toast-provider";
import { Button, buttonClasses } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/spinner";
import { EmptyPanel, ErrorPanel } from "@/components/ui/state-panel";
import { api, describeError, isApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/labels";
import { formatPercent, safeExternalUrl } from "@/lib/search";
import type {
  ComparisonCategory,
  ComparisonDetail,
  ComparisonListItem,
} from "@/lib/types";
import { cn } from "@/lib/utils";

const CATEGORY_META: Record<
  ComparisonCategory,
  { label: string; badgeClass: string }
> = {
  source_fact: {
    label: "Source fact",
    badgeClass: "border-signal-300/25 bg-signal-300/[0.08] text-signal-200",
  },
  derived_tag: {
    label: "Derived tag",
    badgeClass: "border-orbit-300/25 bg-orbit-300/[0.08] text-orbit-300",
  },
  heuristic_estimate: {
    label: "Estimated",
    badgeClass: "border-ember-300/25 bg-ember-300/[0.08] text-ember-300",
  },
};

export function ComparisonsView() {
  const searchParams = useSearchParams();
  const initialId = searchParams.get("id");
  const { toast } = useToast();

  const [list, setList] = useState<ComparisonListItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(initialId);
  const [detail, setDetail] = useState<ComparisonDetail | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [summaryBusy, setSummaryBusy] = useState(false);
  const [summaryNotice, setSummaryNotice] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  function loadList() {
    setLoadingList(true);
    setError(null);
    setReloadKey((k) => k + 1);
  }

  useEffect(() => {
    const controller = new AbortController();
    api.comparisons
      .list(controller.signal)
      .then((res) => {
        if (controller.signal.aborted) {
          return;
        }
        setList(res.items);
        setSelectedId((prev) => {
          if (prev && res.items.some((item) => item.id === prev)) {
            return prev;
          }
          if (initialId && res.items.some((item) => item.id === initialId)) {
            return initialId;
          }
          return res.items[0]?.id ?? null;
        });
        setError(null);
      })
      .catch((caught) => {
        if (!controller.signal.aborted) {
          setError(describeError(caught));
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoadingList(false);
        }
      });
    return () => controller.abort();
  }, [initialId, reloadKey]);

  useEffect(() => {
    if (!selectedId) {
      return;
    }
    const controller = new AbortController();
    api.comparisons
      .get(selectedId, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) {
          setDetail(res);
          setSummaryNotice(null);
        }
      })
      .catch((caught) => {
        if (controller.signal.aborted) {
          return;
        }
        toast({
          tone: "error",
          title: "Could not load comparison",
          description: describeError(caught),
        });
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoadingDetail(false);
        }
      });
    return () => controller.abort();
  }, [selectedId, toast]);

  const evidenceById = useMemo(() => {
    const map = new Map<string, ComparisonDetail["evidence"][number]>();
    for (const item of detail?.evidence ?? []) {
      map.set(item.id, item);
    }
    return map;
  }, [detail]);

  async function handleGenerateSummary() {
    if (!detail || summaryBusy) {
      return;
    }
    setSummaryBusy(true);
    setSummaryNotice(null);
    try {
      const updated = await api.comparisons.generateSummary(detail.id);
      setDetail(updated);
      setList((prev) =>
        prev.map((item) =>
          item.id === updated.id
            ? { ...item, summary_status: updated.summary.status }
            : item,
        ),
      );
      toast({
        tone: "success",
        title: "Grounded AI summary generated",
      });
    } catch (caught) {
      if (isApiError(caught) && caught.status === 503) {
        setSummaryNotice(caught.message);
      } else {
        setSummaryNotice(describeError(caught));
        toast({
          tone: "error",
          title: "Could not generate AI summary",
          description: describeError(caught),
        });
      }
    } finally {
      setSummaryBusy(false);
    }
  }

  async function handleDelete(comparisonId: string) {
    setDeletingId(comparisonId);
    try {
      await api.comparisons.remove(comparisonId);
      const remaining = list.filter((item) => item.id !== comparisonId);
      setList(remaining);
      if (selectedId === comparisonId) {
        setSelectedId(remaining[0]?.id ?? null);
        if (remaining.length === 0) {
          setDetail(null);
        }
      }
      toast({ tone: "success", title: "Comparison deleted" });
    } catch (caught) {
      toast({
        tone: "error",
        title: "Could not delete comparison",
        description: describeError(caught),
      });
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="eyebrow text-signal-300">Decision matrix</p>
          <h1 className="mt-1.5 text-2xl font-semibold tracking-[-0.03em] text-white sm:text-3xl">
            Project comparisons
          </h1>
          <p className="mt-1.5 max-w-2xl text-sm text-slate-400">
            Deterministic side-by-side matrix built from stored records. AI
            narrative summaries are optional, strictly validated, and cite
            stored evidence IDs only.
          </p>
        </div>
        <Link
          href="/workspace/saved"
          className={buttonClasses({ variant: "secondary" })}
        >
          Pick from saved projects
        </Link>
      </header>

      {loadingList ? (
        <Skeleton className="h-48 w-full rounded-3xl" />
      ) : error ? (
        <ErrorPanel
          title="Could not load comparisons"
          message={error}
          onRetry={() => loadList()}
        />
      ) : list.length === 0 ? (
        <EmptyPanel
          icon={<Layers aria-hidden="true" className="size-5" />}
          title="No comparisons yet"
          description="Save 2 to 4 projects and select Compare to generate your first side-by-side matrix."
          action={
            <Link
              href="/workspace/saved"
              className={buttonClasses({ variant: "primary" })}
            >
              Go to saved projects
            </Link>
          }
        />
      ) : (
        <div className="grid items-start gap-5 lg:grid-cols-[260px_minmax(0,1fr)]">
          <aside className="space-y-2">
            {list.map((item) => {
              const active = item.id === selectedId;
              return (
                <div
                  key={item.id}
                  className={cn(
                    "glass-panel rounded-2xl p-3.5 transition-colors",
                    active && "border-signal-300/35 bg-signal-300/[0.07]",
                  )}
                >
                  <button
                    type="button"
                    onClick={() => {
                      if (item.id !== selectedId) {
                        setLoadingDetail(true);
                        setSummaryNotice(null);
                        setSelectedId(item.id);
                      }
                    }}
                    className="w-full text-left"
                  >
                    <p className="truncate text-sm font-semibold text-white">
                      {item.title ??
                        `${item.project_titles.length}-project comparison`}
                    </p>
                    <p className="mt-1 line-clamp-2 text-[11px] text-slate-400">
                      {item.project_titles.join(" · ")}
                    </p>
                    <p className="mt-2 font-mono text-[10px] text-slate-500 uppercase">
                      {formatDateTime(item.created_at)}
                    </p>
                  </button>
                  <div className="mt-2 flex justify-end">
                    <Button
                      variant="ghost"
                      size="sm"
                      loading={deletingId === item.id}
                      onClick={() => void handleDelete(item.id)}
                      aria-label="Delete comparison"
                    >
                      <Trash2 aria-hidden="true" className="size-3.5 text-rose-300" />
                    </Button>
                  </div>
                </div>
              );
            })}
          </aside>

          <div className="min-w-0 space-y-5">
            {loadingDetail || !detail ? (
              <Skeleton className="h-72 w-full rounded-3xl" />
            ) : (
              <>
                <section className="glass-panel overflow-hidden rounded-3xl">
                  <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.07] px-6 py-4">
                    <div>
                      <h2 className="text-lg font-semibold text-white">
                        {detail.title ?? "Comparison matrix"}
                      </h2>
                      <p className="text-xs text-slate-500">
                        Source facts, derived tags, and heuristic estimates are
                        labelled separately.
                      </p>
                    </div>
                    <Button
                      variant="secondary"
                      size="sm"
                      loading={summaryBusy}
                      onClick={() => void handleGenerateSummary()}
                    >
                      <Sparkles aria-hidden="true" className="size-4 text-ember-300" />
                      {detail.summary.status === "completed"
                        ? "Regenerate AI summary"
                        : "Generate AI summary"}
                    </Button>
                  </div>

                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[640px] border-collapse text-left text-sm">
                      <thead>
                        <tr className="border-b border-white/[0.07] bg-white/[0.02]">
                          <th className="w-52 px-5 py-3 font-mono text-[10px] tracking-[0.12em] text-slate-500 uppercase">
                            Attribute
                          </th>
                          {detail.projects.map((project) => (
                            <th key={project.id} className="px-5 py-3">
                              <Link
                                href={`/workspace/projects/${project.id}`}
                                className="text-sm font-semibold text-white transition-colors hover:text-signal-200"
                              >
                                {project.title}
                              </Link>
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {detail.matrix.map((row) => {
                          const meta = CATEGORY_META[row.category];
                          return (
                            <tr
                              key={row.key}
                              className="border-b border-white/[0.05] align-top last:border-b-0"
                            >
                              <td className="px-5 py-3.5">
                                <p className="text-[13px] font-medium text-slate-200">
                                  {row.label}
                                </p>
                                <span
                                  className={cn(
                                    "mt-1 inline-block rounded-full border px-2 py-0.5 font-mono text-[9px] tracking-[0.08em] uppercase",
                                    meta.badgeClass,
                                  )}
                                >
                                  {meta.label}
                                </span>
                              </td>
                              {row.values.map((cell) => (
                                <td
                                  key={`${row.key}-${cell.project_id}`}
                                  className={cn(
                                    "px-5 py-3.5 text-[13px]",
                                    cell.missing
                                      ? "text-slate-500 italic"
                                      : "text-slate-200",
                                  )}
                                >
                                  <span>{cell.display}</span>
                                  {cell.confidence !== null ? (
                                    <span className="mt-1 block font-mono text-[10px] text-slate-500">
                                      Confidence{" "}
                                      {formatPercent(cell.confidence)}
                                    </span>
                                  ) : null}
                                </td>
                              ))}
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </section>

                <section className="glass-panel rounded-3xl p-6">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Sparkles
                        aria-hidden="true"
                        className="size-4 text-ember-300"
                      />
                      <h3 className="text-base font-semibold text-white">
                        Optional AI narrative
                      </h3>
                    </div>
                    {detail.summary.provider ? (
                      <span className="font-mono text-[10px] text-slate-500 uppercase">
                        {detail.summary.provider}
                        {detail.summary.model
                          ? ` · ${detail.summary.model}`
                          : ""}
                      </span>
                    ) : null}
                  </div>

                  {summaryNotice ? (
                    <div
                      role="status"
                      className="mt-3 flex items-start gap-2.5 rounded-2xl border border-ember-300/25 bg-ember-300/[0.08] p-4 text-sm text-ember-100"
                    >
                      <AlertCircle
                        aria-hidden="true"
                        className="mt-0.5 size-4 shrink-0 text-ember-300"
                      />
                      <p>{summaryNotice}</p>
                    </div>
                  ) : null}

                  {detail.summary.status === "completed" &&
                  detail.summary.content ? (
                    <div className="mt-4 space-y-4 text-sm text-slate-200">
                      <p className="leading-6">
                        {detail.summary.content.overview}
                      </p>
                      <p className="font-mono text-[10px] text-slate-500 uppercase">
                        AI-generated content · validated against stored evidence
                        IDs (no AI-generated URLs)
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {detail.summary.evidence_refs.map((ref) => {
                          const ev = evidenceById.get(ref);
                          const url = ev?.source_url
                            ? safeExternalUrl(ev.source_url)
                            : null;
                          return url ? (
                            <a
                              key={ref}
                              href={url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1 rounded-full border border-signal-300/25 bg-signal-300/[0.07] px-2.5 py-1 font-mono text-[10px] text-signal-200 hover:bg-signal-300/[0.14]"
                            >
                              {ev?.label ?? ref}
                              <ExternalLink aria-hidden="true" className="size-3" />
                            </a>
                          ) : (
                            <span
                              key={ref}
                              className="rounded-full border border-white/[0.1] bg-white/[0.03] px-2.5 py-1 font-mono text-[10px] text-slate-400"
                            >
                              {ev?.label ?? ref}
                            </span>
                          );
                        })}
                      </div>
                    </div>
                  ) : detail.summary.status === "failed" ? (
                    <p className="mt-3 text-sm text-rose-300">
                      Last summary attempt failed:{" "}
                      {detail.summary.error_message ??
                        detail.summary.error_code ??
                        "Unknown error."}
                    </p>
                  ) : (
                    <p className="mt-3 text-sm text-slate-400">
                      No AI narrative has been generated yet. The deterministic
                      matrix above works even when AI is disabled.
                    </p>
                  )}
                </section>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
