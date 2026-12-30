"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  Bookmark,
  BookmarkCheck,
  ClipboardList,
  Database,
  ExternalLink,
  Eye,
  Layers,
  Route,
  Sparkles,
  Tag,
} from "lucide-react";

import { useToast } from "@/components/providers/toast-provider";
import { Button, buttonClasses } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/spinner";
import { ErrorPanel } from "@/components/ui/state-panel";
import { api, describeError } from "@/lib/api";
import {
  DIFFICULTY_LABELS,
  DURATION_LABELS,
  formatDateTime,
  HARDWARE_LABELS,
  SOURCE_LABELS,
} from "@/lib/labels";
import {
  attributionEntries,
  formatPercent,
  humanizeToken,
  safeExternalUrl,
} from "@/lib/search";
import type { ProjectDetail, SearchTag, SourceName } from "@/lib/types";

function sourceLabel(source: SourceName | string): string {
  return SOURCE_LABELS[source as SourceName] ?? humanizeToken(source);
}

function TagSection({ label, tags }: { label: string; tags: SearchTag[] }) {
  if (tags.length === 0) {
    return null;
  }
  return (
    <div>
      <p className="font-mono text-[10px] tracking-[0.12em] text-slate-500 uppercase">
        {label}
      </p>
      <ul className="mt-2 flex flex-wrap gap-1.5">
        {tags.map((tag) => {
          const hint = [
            humanizeToken(tag.derivation_method),
            tag.confidence !== null
              ? `${formatPercent(tag.confidence)} confidence`
              : null,
          ]
            .filter(Boolean)
            .join(" · ");
          return (
            <li
              key={tag.id}
              title={hint}
              className="rounded-full border border-orbit-300/20 bg-orbit-300/[0.07] px-2.5 py-1 text-[11px] font-medium text-orbit-300"
            >
              {tag.name}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function ProjectDetailView({ projectId }: { projectId: string }) {
  const router = useRouter();
  const { toast } = useToast();
  const [detail, setDetail] = useState<ProjectDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [planning, setPlanning] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  const viewRecordedRef = useRef<string | null>(null);

  function load() {
    setLoading(true);
    setError(null);
    setReloadKey((k) => k + 1);
  }

  useEffect(() => {
    const controller = new AbortController();
    api.projects
      .get(projectId, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) {
          setDetail(data);
          setError(null);
        }
      })
      .catch((caught) => {
        if (!controller.signal.aborted) {
          setError(describeError(caught));
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [projectId, reloadKey]);

  useEffect(() => {
    if (!detail || viewRecordedRef.current === projectId) {
      return;
    }
    viewRecordedRef.current = projectId;
    api.projects
      .recordView(projectId)
      .then((view) => {
        setDetail((current) =>
          current
            ? {
                ...current,
                view_count: current.view_count + 1,
                last_viewed_at: view.viewed_at,
              }
            : current,
        );
      })
      .catch(() => {
        // View logging is best-effort and never blocks reading the project.
      });
  }, [detail, projectId]);

  async function handleAnalyzeGaps() {
    if (analyzing) {
      return;
    }
    setAnalyzing(true);
    try {
      const report = await api.analysisReports.create({
        project_id: projectId,
      });
      toast({ tone: "success", title: "Gap analysis report created" });
      router.push(
        `/workspace/roadmaps?tab=reports&id=${encodeURIComponent(report.id)}`,
      );
    } catch (caught) {
      toast({
        tone: "error",
        title: "Could not create gap report",
        description: describeError(caught),
      });
    } finally {
      setAnalyzing(false);
    }
  }

  async function handleBuildRoadmap() {
    if (planning) {
      return;
    }
    setPlanning(true);
    try {
      const roadmap = await api.roadmaps.create({ project_id: projectId });
      toast({ tone: "success", title: "Learning roadmap created" });
      router.push(
        `/workspace/roadmaps?tab=roadmaps&id=${encodeURIComponent(roadmap.id)}`,
      );
    } catch (caught) {
      toast({
        tone: "error",
        title: "Could not build roadmap",
        description: describeError(caught),
      });
    } finally {
      setPlanning(false);
    }
  }

  async function handleToggleSave() {
    if (!detail || saving) {
      return;
    }
    setSaving(true);
    try {
      if (detail.is_saved) {
        await api.savedProjects.remove(projectId);
        setDetail({ ...detail, is_saved: false, saved_at: null });
        toast({
          tone: "success",
          title: "Removed from saved projects",
        });
      } else {
        const saved = await api.savedProjects.save(projectId);
        setDetail({ ...detail, is_saved: true, saved_at: saved.created_at });
        toast({
          tone: "success",
          title: "Saved project",
          description: "Available in your Saved Projects shortlist.",
        });
      }
    } catch (caught) {
      toast({
        tone: "error",
        title: "Could not update saved state",
        description: describeError(caught),
      });
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-5">
        <Skeleton className="h-8 w-40 rounded-xl" />
        <Skeleton className="h-44 w-full rounded-3xl" />
        <div className="grid gap-4 lg:grid-cols-2">
          <Skeleton className="h-64 w-full rounded-3xl" />
          <Skeleton className="h-64 w-full rounded-3xl" />
        </div>
      </div>
    );
  }

  if (error || !detail) {
    return (
      <ErrorPanel
        title="Could not load project"
        message={error ?? "This project could not be found."}
        onRetry={() => load()}
      >
        <Link
          href="/workspace/search"
          className={buttonClasses({ variant: "ghost", size: "sm" })}
        >
          Back to search
        </Link>
      </ErrorPanel>
    );
  }

  const { project } = detail;
  const hasTags =
    project.domains.length > 0 ||
    project.technologies.length > 0 ||
    project.categories.length > 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          href="/workspace/search"
          className={buttonClasses({ variant: "ghost", size: "sm" })}
        >
          <ArrowLeft aria-hidden="true" className="size-4" />
          Back to search
        </Link>
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-white/[0.08] bg-white/[0.03] px-3 py-1 font-mono text-[11px] text-slate-400">
            <Eye aria-hidden="true" className="size-3.5 text-signal-300" />
            {detail.view_count} {detail.view_count === 1 ? "view" : "views"}
          </span>
          <Button
            variant="secondary"
            size="sm"
            loading={analyzing}
            onClick={() => void handleAnalyzeGaps()}
          >
            <ClipboardList aria-hidden="true" className="size-4" />
            Analyze gaps
          </Button>
          <Button
            variant="secondary"
            size="sm"
            loading={planning}
            onClick={() => void handleBuildRoadmap()}
          >
            <Route aria-hidden="true" className="size-4" />
            Build roadmap
          </Button>
          <Button
            variant={detail.is_saved ? "secondary" : "primary"}
            size="sm"
            loading={saving}
            onClick={() => void handleToggleSave()}
          >
            {detail.is_saved ? (
              <BookmarkCheck aria-hidden="true" className="size-4 text-mint-300" />
            ) : (
              <Bookmark aria-hidden="true" className="size-4" />
            )}
            {detail.is_saved ? "Saved" : "Save project"}
          </Button>
        </div>
      </div>

      <header className="glass-panel rounded-[1.75rem] p-6 sm:p-8">
        <p className="eyebrow text-signal-300">Project detail</p>
        <h1 className="mt-2 text-2xl font-semibold tracking-[-0.03em] text-white sm:text-3xl">
          {project.title}
        </h1>
        {project.summary ? (
          <p className="mt-3 max-w-3xl text-sm leading-6 text-slate-300">
            {project.summary}
          </p>
        ) : null}
        {project.description && project.description !== project.summary ? (
          <p className="mt-3 max-w-3xl whitespace-pre-line text-sm leading-6 text-slate-400">
            {project.description}
          </p>
        ) : null}
      </header>

      <div className="grid items-start gap-5 lg:grid-cols-[1.2fr_0.8fr]">
        <section className="glass-panel rounded-3xl p-6">
          <div className="flex items-center gap-2">
            <Database aria-hidden="true" className="size-4 text-signal-300" />
            <h2 className="text-base font-semibold text-white">
              Source facts &amp; provenance
            </h2>
          </div>
          <p className="mt-1 text-xs leading-5 text-slate-500">
            Directly from verified source responses. Retrieval timestamps are
            preserved.
          </p>

          <dl className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
            <div className="glass-inset rounded-xl px-3 py-2.5">
              <dt className="font-mono text-[10px] tracking-[0.12em] text-slate-500 uppercase">
                Language
              </dt>
              <dd className="mt-1 text-[13px] font-medium text-slate-100">
                {project.primary_language ?? "Not reported"}
              </dd>
            </div>
            <div className="glass-inset rounded-xl px-3 py-2.5">
              <dt className="font-mono text-[10px] tracking-[0.12em] text-slate-500 uppercase">
                License
              </dt>
              <dd className="mt-1 text-[13px] font-medium text-slate-100">
                {project.license ?? "Not reported"}
              </dd>
            </div>
            <div className="glass-inset rounded-xl px-3 py-2.5">
              <dt className="font-mono text-[10px] tracking-[0.12em] text-slate-500 uppercase">
                Stars
              </dt>
              <dd className="mt-1 text-[13px] font-medium text-slate-100">
                {project.stars_count !== null
                  ? new Intl.NumberFormat().format(project.stars_count)
                  : "Not reported"}
              </dd>
            </div>
            <div className="glass-inset rounded-xl px-3 py-2.5">
              <dt className="font-mono text-[10px] tracking-[0.12em] text-slate-500 uppercase">
                Forks
              </dt>
              <dd className="mt-1 text-[13px] font-medium text-slate-100">
                {project.forks_count !== null
                  ? new Intl.NumberFormat().format(project.forks_count)
                  : "Not reported"}
              </dd>
            </div>
          </dl>

          {project.sources.length > 0 ? (
            <ul className="mt-4 space-y-3">
              {project.sources.map((source) => {
                const safeUrl = safeExternalUrl(source.source_url);
                const attribution = attributionEntries(source.attribution);
                return (
                  <li key={source.id} className="glass-inset rounded-2xl p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="text-sm font-medium text-white">
                          {sourceLabel(source.source)}
                        </p>
                        <p className="font-mono text-[11px] text-slate-500">
                          {source.external_id}
                        </p>
                      </div>
                      {safeUrl ? (
                        <a
                          href={safeUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          className={buttonClasses({
                            variant: "secondary",
                            size: "sm",
                          })}
                        >
                          Open source
                          <ExternalLink aria-hidden="true" className="size-3.5" />
                        </a>
                      ) : null}
                    </div>
                    <p className="mt-2 font-mono text-[10px] text-slate-500">
                      Retrieved {formatDateTime(source.retrieved_at)} · Evidence
                      ID {source.id}
                    </p>
                    {attribution.length > 0 ? (
                      <dl className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-400">
                        {attribution.map((entry) => (
                          <div key={entry.label} className="flex gap-1.5">
                            <dt className="text-slate-500">{entry.label}:</dt>
                            <dd className="text-slate-300">{entry.value}</dd>
                          </div>
                        ))}
                      </dl>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="mt-4 text-xs text-slate-500">
              No verified source records are stored for this project yet.
            </p>
          )}
        </section>

        <div className="space-y-5">
          <section className="glass-panel rounded-3xl p-6">
            <div className="flex items-center gap-2">
              <Layers aria-hidden="true" className="size-4 text-orbit-300" />
              <h2 className="text-base font-semibold text-white">
                Derived tags
              </h2>
            </div>
            <p className="mt-1 text-xs leading-5 text-slate-500">
              Derived taxonomy classifications stored separately from source
              facts.
            </p>
            {hasTags ? (
              <div className="mt-4 space-y-3.5">
                <TagSection label="Domains" tags={project.domains} />
                <TagSection label="Technologies" tags={project.technologies} />
                <TagSection label="Categories" tags={project.categories} />
              </div>
            ) : (
              <p className="mt-4 flex items-center gap-2 text-xs text-slate-500">
                <Tag aria-hidden="true" className="size-3.5" />
                No derived tags are stored for this project yet.
              </p>
            )}
          </section>

          <section className="glass-panel rounded-3xl p-6">
            <div className="flex items-center gap-2">
              <Sparkles aria-hidden="true" className="size-4 text-ember-300" />
              <h2 className="text-base font-semibold text-white">
                Heuristic estimates
              </h2>
            </div>
            <p className="mt-1 text-xs leading-5 text-slate-500">
              Estimates are non-factual and separate from raw source records.
            </p>
            <dl className="mt-4 space-y-2.5 text-sm">
              <div className="glass-inset flex items-center justify-between rounded-xl px-3.5 py-2.5">
                <dt className="text-slate-400">Estimated difficulty</dt>
                <dd className="font-medium text-slate-100">
                  {project.enrichment.difficulty_level
                    ? DIFFICULTY_LABELS[project.enrichment.difficulty_level]
                    : "Not estimated"}
                </dd>
              </div>
              <div className="glass-inset flex items-center justify-between rounded-xl px-3.5 py-2.5">
                <dt className="text-slate-400">Estimated duration</dt>
                <dd className="font-medium text-slate-100">
                  {project.enrichment.estimated_duration
                    ? DURATION_LABELS[project.enrichment.estimated_duration]
                    : "Not estimated"}
                </dd>
              </div>
              <div className="glass-inset flex items-center justify-between rounded-xl px-3.5 py-2.5">
                <dt className="text-slate-400">Estimated hardware</dt>
                <dd className="font-medium text-slate-100">
                  {project.enrichment.hardware_level
                    ? HARDWARE_LABELS[project.enrichment.hardware_level]
                    : "Not estimated"}
                </dd>
              </div>
            </dl>
          </section>
        </div>
      </div>
    </div>
  );
}
