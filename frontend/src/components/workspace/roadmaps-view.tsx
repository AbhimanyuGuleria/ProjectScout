"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  CircleCheck,
  CircleDashed,
  CircleSlash,
  ClipboardList,
  ExternalLink,
  Route,
  Trash2,
} from "lucide-react";

import { useToast } from "@/components/providers/toast-provider";
import { Button, buttonClasses } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/spinner";
import { EmptyPanel, ErrorPanel } from "@/components/ui/state-panel";
import { api, describeError } from "@/lib/api";
import { formatDateTime } from "@/lib/labels";
import { safeExternalUrl } from "@/lib/search";
import type {
  AnalysisReport,
  AnalysisReportListItem,
  Roadmap,
  RoadmapListItem,
} from "@/lib/types";
import { cn } from "@/lib/utils";

export function RoadmapsView() {
  const searchParams = useSearchParams();
  const initialTab = searchParams.get("tab") === "reports" ? "reports" : "roadmaps";
  const initialId = searchParams.get("id");
  const { toast } = useToast();

  const [tab, setTab] = useState<"roadmaps" | "reports">(initialTab);
  const [roadmaps, setRoadmaps] = useState<RoadmapListItem[]>([]);
  const [reports, setReports] = useState<AnalysisReportListItem[]>([]);
  const [selectedRoadmapId, setSelectedRoadmapId] = useState<string | null>(
    initialTab === "roadmaps" ? initialId : null,
  );
  const [selectedReportId, setSelectedReportId] = useState<string | null>(
    initialTab === "reports" ? initialId : null,
  );
  const [roadmapDetail, setRoadmapDetail] = useState<Roadmap | null>(null);
  const [reportDetail, setReportDetail] = useState<AnalysisReport | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  async function handleDeleteRoadmap(id: string) {
    setDeletingId(id);
    try {
      await api.roadmaps.remove(id);
      const remaining = roadmaps.filter((item) => item.id !== id);
      setRoadmaps(remaining);
      if (selectedRoadmapId === id) {
        setSelectedRoadmapId(remaining[0]?.id ?? null);
        if (remaining.length === 0) {
          setRoadmapDetail(null);
        }
      }
      toast({ tone: "success", title: "Roadmap deleted" });
    } catch (caught) {
      toast({
        tone: "error",
        title: "Could not delete roadmap",
        description: describeError(caught),
      });
    } finally {
      setDeletingId(null);
    }
  }

  async function handleDeleteReport(id: string) {
    setDeletingId(id);
    try {
      await api.analysisReports.remove(id);
      const remaining = reports.filter((item) => item.id !== id);
      setReports(remaining);
      if (selectedReportId === id) {
        setSelectedReportId(remaining[0]?.id ?? null);
        if (remaining.length === 0) {
          setReportDetail(null);
        }
      }
      toast({ tone: "success", title: "Learning gap report removed" });
    } catch (caught) {
      toast({
        tone: "error",
        title: "Could not remove the learning gap report",
        description: describeError(caught),
      });
    } finally {
      setDeletingId(null);
    }
  }

  function retryList() {
    setLoadingList(true);
    setError(null);
    setReloadKey((k) => k + 1);
  }

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      api.roadmaps.list(controller.signal),
      api.analysisReports.list(controller.signal),
    ])
      .then(([roadRes, repRes]) => {
        if (controller.signal.aborted) {
          return;
        }
        setRoadmaps(roadRes.items);
        setReports(repRes.items);
        setSelectedRoadmapId((prev) =>
          prev && roadRes.items.some((r) => r.id === prev)
            ? prev
            : (roadRes.items[0]?.id ?? null),
        );
        setSelectedReportId((prev) =>
          prev && repRes.items.some((r) => r.id === prev)
            ? prev
            : (repRes.items[0]?.id ?? null),
        );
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
  }, [reloadKey]);

  useEffect(() => {
    if (tab !== "roadmaps" || !selectedRoadmapId) {
      return;
    }
    const controller = new AbortController();
    api.roadmaps
      .get(selectedRoadmapId, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) {
          setRoadmapDetail(res);
        }
      })
      .catch((caught) => {
        if (!controller.signal.aborted) {
          toast({
            tone: "error",
            title: "Could not load roadmap",
            description: describeError(caught),
          });
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoadingDetail(false);
        }
      });
    return () => controller.abort();
  }, [tab, selectedRoadmapId, toast]);

  useEffect(() => {
    if (tab !== "reports" || !selectedReportId) {
      return;
    }
    const controller = new AbortController();
    api.analysisReports
      .get(selectedReportId, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) {
          setReportDetail(res);
        }
      })
      .catch((caught) => {
        if (!controller.signal.aborted) {
          toast({
            tone: "error",
            title: "Could not load analysis report",
            description: describeError(caught),
          });
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoadingDetail(false);
        }
      });
    return () => controller.abort();
  }, [tab, selectedReportId, toast]);

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="eyebrow text-signal-300">Plan what to learn</p>
          <h1 className="mt-1.5 text-2xl font-semibold tracking-[-0.03em] text-white sm:text-3xl">
            What to learn &amp; roadmaps
          </h1>
          <p className="mt-1.5 max-w-2xl text-sm text-slate-400">
            See what you already have, what you still need to learn for a
            project, and a step-by-step plan to get there. Time ranges are
            estimates based on your weekly hours.
          </p>
        </div>
        <div className="flex items-center gap-2 rounded-2xl border border-white/10 bg-white/[0.03] p-1">
          <Button
            variant={tab === "roadmaps" ? "primary" : "ghost"}
            size="sm"
            onClick={() => {
              if (tab !== "roadmaps") {
                setLoadingDetail(Boolean(selectedRoadmapId));
                setTab("roadmaps");
              }
            }}
          >
            <Route aria-hidden="true" className="size-4" />
            Roadmaps ({roadmaps.length})
          </Button>
          <Button
            variant={tab === "reports" ? "primary" : "ghost"}
            size="sm"
            onClick={() => {
              if (tab !== "reports") {
                setLoadingDetail(Boolean(selectedReportId));
                setTab("reports");
              }
            }}
          >
            <ClipboardList aria-hidden="true" className="size-4" />
            Learning gaps ({reports.length})
          </Button>
        </div>
      </header>

      {loadingList ? (
        <Skeleton className="h-56 w-full rounded-3xl" />
      ) : error ? (
        <ErrorPanel
          title="Could not load your learning plans"
          message={error}
          onRetry={retryList}
        />
      ) : tab === "roadmaps" ? (
        roadmaps.length === 0 ? (
          <EmptyPanel
            icon={<Route aria-hidden="true" className="size-5" />}
            title="No learning roadmaps yet"
            description="Open any project and choose Build learning roadmap to get step-by-step milestones based on your profile."
            action={
              <Link
                href="/workspace/search"
                className={buttonClasses({ variant: "primary" })}
              >
                Browse projects
              </Link>
            }
          />
        ) : (
          <div className="grid items-start gap-5 lg:grid-cols-[260px_minmax(0,1fr)]">
            <aside className="space-y-2">
              {roadmaps.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => {
                    if (item.id !== selectedRoadmapId) {
                      setLoadingDetail(true);
                      setSelectedRoadmapId(item.id);
                    }
                  }}
                  className={cn(
                    "glass-panel w-full rounded-2xl p-3.5 text-left transition-colors",
                    item.id === selectedRoadmapId &&
                      "border-signal-300/35 bg-signal-300/[0.07]",
                  )}
                >
                  <p className="truncate text-sm font-semibold text-white">
                    {item.project_title}
                  </p>
                  <p className="mt-1 text-[11px] text-slate-400">
                    {item.milestone_count} milestones
                    {item.total_estimated_hours
                      ? ` · ~${item.total_estimated_hours}h`
                      : ""}
                  </p>
                  <p className="mt-2 font-mono text-[10px] text-slate-500 uppercase">
                    {formatDateTime(item.created_at)}
                  </p>
                </button>
              ))}
            </aside>
            <div className="min-w-0 space-y-4">
              {loadingDetail || !roadmapDetail || !roadmapDetail.content ? (
                <Skeleton className="h-72 w-full rounded-3xl" />
              ) : (
                <section className="glass-panel rounded-3xl p-6">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <p className="eyebrow text-signal-300">
                        Your learning roadmap
                      </p>
                      <h2 className="mt-1 text-xl font-semibold text-white">
                        <Link
                          href={`/workspace/projects/${roadmapDetail.project_id}`}
                          className="hover:text-signal-200"
                        >
                          {roadmapDetail.project_title}
                        </Link>
                      </h2>
                      <p className="mt-1.5 text-sm text-slate-300">
                        {roadmapDetail.content.summary}
                      </p>
                    </div>
                    <span className="rounded-full border border-ember-300/25 bg-ember-300/[0.08] px-3 py-1 text-[10px] font-medium tracking-[0.08em] text-ember-300 uppercase">
                      Time estimates
                    </span>
                    <Button
                      variant="ghost"
                      size="sm"
                      loading={deletingId === roadmapDetail.id}
                      onClick={() => void handleDeleteRoadmap(roadmapDetail.id)}
                      aria-label="Delete roadmap"
                    >
                      <Trash2 aria-hidden="true" className="size-4 text-rose-300" />
                    </Button>
                  </div>

                  <p className="mt-3 rounded-xl border border-white/[0.07] bg-white/[0.025] px-3.5 py-2.5 text-xs text-slate-400">
                    {roadmapDetail.content.estimation_note}
                  </p>

                  <ol className="mt-5 space-y-3.5">
                    {roadmapDetail.content.milestones.map((m) => (
                      <li key={m.order} className="glass-inset rounded-2xl p-4">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <h3 className="text-sm font-semibold text-white">
                            {m.order}. {m.title}
                          </h3>
                          <span className="font-mono text-[11px] text-signal-200">
                            ~{m.estimated_hours}h · {m.estimated_weeks}
                          </span>
                        </div>
                        <ul className="mt-2 list-disc space-y-1 pl-5 text-xs leading-5 text-slate-300">
                          {m.goals.map((g) => (
                            <li key={g}>{g}</li>
                          ))}
                        </ul>
                        <p className="mt-2.5 text-xs text-mint-300">
                          Checkpoint: {m.checkpoint}
                        </p>
                      </li>
                    ))}
                  </ol>

                  {roadmapDetail.evidence.some((ev) =>
                    safeExternalUrl(ev.source_url ?? ""),
                  ) ? (
                    <div className="mt-5 border-t border-white/[0.07] pt-4">
                      <p className="text-[11px] font-medium tracking-wide text-slate-500 uppercase">
                        Where this came from
                      </p>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {roadmapDetail.evidence.map((ev) => {
                          const url = ev.source_url
                            ? safeExternalUrl(ev.source_url)
                            : null;
                          return url ? (
                            <a
                              key={ev.id}
                              href={url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1 rounded-full border border-signal-300/25 bg-signal-300/[0.07] px-2.5 py-1 text-[10px] text-signal-200 hover:bg-signal-300/[0.14]"
                            >
                              {ev.label}
                              <ExternalLink
                                aria-hidden="true"
                                className="size-3"
                              />
                            </a>
                          ) : null;
                        })}
                      </div>
                    </div>
                  ) : null}
                </section>
              )}
            </div>
          </div>
        )
      ) : reports.length === 0 ? (
        <EmptyPanel
          icon={<ClipboardList aria-hidden="true" className="size-5" />}
          title="No learning gap reports yet"
          description="Open any project and choose What do I need to learn? to compare its skills and tools with your profile."
          action={
            <Link
              href="/workspace/search"
              className={buttonClasses({ variant: "primary" })}
            >
              Browse projects
            </Link>
          }
        />
      ) : (
        <div className="grid items-start gap-5 lg:grid-cols-[260px_minmax(0,1fr)]">
          <aside className="space-y-2">
            {reports.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  if (item.id !== selectedReportId) {
                    setLoadingDetail(true);
                    setSelectedReportId(item.id);
                  }
                }}
                className={cn(
                  "glass-panel w-full rounded-2xl p-3.5 text-left transition-colors",
                  item.id === selectedReportId &&
                    "border-signal-300/35 bg-signal-300/[0.07]",
                )}
              >
                <p className="truncate text-sm font-semibold text-white">
                  {item.project_title}
                </p>
                <p className="mt-1 text-[11px] text-slate-400">
                  {item.matched_count} you have · {item.missing_count} to learn
                  {item.uncertain_count > 0
                    ? ` · ${item.uncertain_count} unsure`
                    : ""}
                </p>
                <p className="mt-2 font-mono text-[10px] text-slate-500 uppercase">
                  {formatDateTime(item.created_at)}
                </p>
              </button>
            ))}
          </aside>
          <div className="min-w-0 space-y-4">
            {loadingDetail || !reportDetail || !reportDetail.content ? (
              <Skeleton className="h-72 w-full rounded-3xl" />
            ) : (
              <section className="glass-panel rounded-3xl p-6">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="eyebrow text-signal-300">
                      What you need to learn
                    </p>
                    <h2 className="mt-1 text-xl font-semibold text-white">
                      <Link
                        href={`/workspace/projects/${reportDetail.project_id}`}
                        className="hover:text-signal-200"
                      >
                        {reportDetail.project_title}
                      </Link>
                    </h2>
                  </div>
                  <Button
                    variant="ghost"
                    size="sm"
                    loading={deletingId === reportDetail.id}
                    onClick={() => void handleDeleteReport(reportDetail.id)}
                    aria-label="Delete learning gap report"
                  >
                    <Trash2 aria-hidden="true" className="size-4 text-rose-300" />
                  </Button>
                </div>
                <p className="mt-1.5 text-sm text-slate-300">
                  {reportDetail.content.summary}
                </p>

                <ul className="mt-5 space-y-2.5">
                  {reportDetail.content.gaps.map((gap, idx) => (
                    <li
                      key={`${gap.kind}-${gap.name}-${idx}`}
                      className="glass-inset flex items-start gap-3 rounded-2xl p-4"
                    >
                      {gap.status === "matched" ? (
                        <CircleCheck
                          aria-hidden="true"
                          className="mt-0.5 size-4 shrink-0 text-mint-300"
                        />
                      ) : gap.status === "missing" ? (
                        <CircleSlash
                          aria-hidden="true"
                          className="mt-0.5 size-4 shrink-0 text-rose-300"
                        />
                      ) : (
                        <CircleDashed
                          aria-hidden="true"
                          className="mt-0.5 size-4 shrink-0 text-ember-300"
                        />
                      )}
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-medium text-white">
                            {gap.name}
                          </span>
                          <span className="rounded-full border border-white/10 bg-white/[0.04] px-2 py-0.5 text-[9px] font-medium text-slate-400">
                            {gap.kind === "skill"
                              ? "Skill"
                              : gap.kind === "domain"
                                ? "Topic"
                                : "Requirement"}
                          </span>
                          <span className="text-[10px] font-medium text-slate-400">
                            {gap.status === "matched"
                              ? "You already have this"
                              : gap.status === "missing"
                                ? "You need to learn this"
                                : "Not sure yet"}
                          </span>
                        </div>
                        <p className="mt-1 text-xs leading-5 text-slate-400">
                          {gap.rationale}
                        </p>
                      </div>
                    </li>
                  ))}
                </ul>

                {reportDetail.content.evidence_gaps.length > 0 ? (
                  <div className="mt-5 rounded-2xl border border-ember-300/20 bg-ember-300/[0.06] p-4">
                    <p className="text-[11px] font-medium tracking-wide text-ember-300 uppercase">
                      Missing information
                    </p>
                    <p className="mt-1 text-xs leading-5 text-ember-100/80">
                      We couldn&apos;t confirm these details from the stored
                      project information.
                    </p>
                    <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-ember-100/80">
                      {reportDetail.content.evidence_gaps.map((note) => (
                        <li key={note}>{note}</li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </section>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
