"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  Bookmark,
  BookmarkCheck,
  ClipboardList,
  Clock,
  Eye,
  Gauge,
  Info,
  Layers,
  MonitorSmartphone,
  Route,
  Sparkles,
} from "lucide-react";

import { useToast } from "@/components/providers/toast-provider";
import { Button, buttonClasses } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/spinner";
import { ErrorPanel } from "@/components/ui/state-panel";
import { ProjectSourceLinks } from "@/components/workspace/project-sources";
import { api, describeError, isApiError } from "@/lib/api";
import {
  DIFFICULTY_LABELS,
  DURATION_LABELS,
  HARDWARE_LABELS,
} from "@/lib/labels";
import type {
  ProjectDetail,
  ProjectImprovement,
  SearchTag,
} from "@/lib/types";
import { AI_OFFLINE_MESSAGE, useAiStatus } from "@/lib/use-ai-status";

function TagSection({ label, tags }: { label: string; tags: SearchTag[] }) {
  if (tags.length === 0) {
    return null;
  }
  return (
    <div>
      <p className="text-[11px] font-medium tracking-wide text-slate-500 uppercase">
        {label}
      </p>
      <ul className="mt-2 flex flex-wrap gap-1.5">
        {tags.map((tag) => (
          <li
            key={tag.id}
            className="rounded-full border border-orbit-300/20 bg-orbit-300/[0.07] px-2.5 py-1 text-[11px] font-medium text-orbit-300"
          >
            {tag.name}
          </li>
        ))}
      </ul>
    </div>
  );
}

function FactCard({
  icon,
  label,
  value,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
}) {
  return (
    <div className="glass-inset flex items-center gap-3 rounded-xl px-3 py-2.5">
      <span className="grid size-8 shrink-0 place-items-center rounded-lg border border-white/10 bg-white/[0.03] text-signal-300">
        {icon}
      </span>
      <div className="min-w-0">
        <p className="text-[10px] tracking-wide text-slate-500 uppercase">
          {label}
        </p>
        <p className="mt-0.5 truncate text-[13px] font-medium text-slate-100">
          {value}
        </p>
      </div>
    </div>
  );
}

function ImprovementList({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) {
    return null;
  }
  return (
    <div>
      <h3 className="text-sm font-semibold text-white">{title}</h3>
      <ul className="mt-2 space-y-1.5 text-[13px] leading-6 text-slate-300">
        {items.map((item) => (
          <li key={item} className="flex gap-2">
            <span
              aria-hidden="true"
              className="mt-2 size-1 shrink-0 rounded-full bg-signal-300"
            />
            <span>{item}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function ProjectDetailView({ projectId }: { projectId: string }) {
  const router = useRouter();
  const { toast } = useToast();
  const aiStatus = useAiStatus();
  const [detail, setDetail] = useState<ProjectDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [planning, setPlanning] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  const [improvement, setImprovement] = useState<ProjectImprovement | null>(
    null,
  );
  const [improving, setImproving] = useState(false);
  const [improveError, setImproveError] = useState<string | null>(null);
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
      toast({
        tone: "success",
        title: "Your learning gaps are ready",
        description: "Opened the report under What to learn & roadmaps.",
      });
      router.push(
        `/workspace/roadmaps?tab=reports&id=${encodeURIComponent(report.id)}`,
      );
    } catch (caught) {
      toast({
        tone: "error",
        title: "Could not check what you need to learn",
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
      toast({
        tone: "success",
        title: "Your learning roadmap is ready",
        description: "Opened the roadmap under What to learn & roadmaps.",
      });
      router.push(
        `/workspace/roadmaps?tab=roadmaps&id=${encodeURIComponent(roadmap.id)}`,
      );
    } catch (caught) {
      toast({
        tone: "error",
        title: "Could not build your learning roadmap",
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
          title: "Project saved",
          description: "You can find it anytime under Saved projects.",
        });
      }
    } catch (caught) {
      toast({
        tone: "error",
        title: "Could not update saved projects",
        description: describeError(caught),
      });
    } finally {
      setSaving(false);
    }
  }

  async function handleImprove() {
    if (improving) {
      return;
    }
    setImproving(true);
    setImproveError(null);
    try {
      const result = await api.projects.improve(projectId);
      setImprovement(result);
    } catch (caught) {
      if (isApiError(caught) && caught.code === "AI_DISABLED") {
        setImproveError(
          "AI suggestions are not switched on for this server yet. Everything else still works without them.",
        );
      } else if (isApiError(caught) && caught.code === "AI_INVALID_OUTPUT") {
        setImproveError(
          "The suggestions came back unclear or included links we could not check, so they were not shown. Please try again.",
        );
      } else {
        setImproveError(describeError(caught));
      }
    } finally {
      setImproving(false);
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
        title="Could not load this project"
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
  const showDescription =
    project.description !== null &&
    project.description.trim().length > 0 &&
    project.description.trim() !== (project.summary ?? "").trim();
  const difficulty = project.enrichment.difficulty_level
    ? DIFFICULTY_LABELS[project.enrichment.difficulty_level]
    : "Not estimated yet";
  const duration = project.enrichment.estimated_duration
    ? DURATION_LABELS[project.enrichment.estimated_duration]
    : "Not estimated yet";
  const hardware = project.enrichment.hardware_level
    ? HARDWARE_LABELS[project.enrichment.hardware_level]
    : "Not estimated yet";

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
          <span className="inline-flex items-center gap-1.5 rounded-full border border-white/[0.08] bg-white/[0.03] px-3 py-1 text-[11px] text-slate-400">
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
            What do I need to learn?
          </Button>
          <Button
            variant="secondary"
            size="sm"
            loading={planning}
            onClick={() => void handleBuildRoadmap()}
          >
            <Route aria-hidden="true" className="size-4" />
            Build learning roadmap
          </Button>
          <Button
            variant={detail.is_saved ? "secondary" : "primary"}
            size="sm"
            loading={saving}
            onClick={() => void handleToggleSave()}
          >
            {detail.is_saved ? (
              <BookmarkCheck
                aria-hidden="true"
                className="size-4 text-mint-300"
              />
            ) : (
              <Bookmark aria-hidden="true" className="size-4" />
            )}
            {detail.is_saved ? "Saved" : "Save project"}
          </Button>
        </div>
      </div>

      <header className="glass-panel rounded-[1.75rem] p-6 sm:p-8">
        <p className="eyebrow text-signal-300">Project details</p>
        <h1 className="mt-2 text-2xl font-semibold tracking-[-0.03em] text-white sm:text-3xl">
          {project.title}
        </h1>
        <p className="mt-4 text-[13px] leading-6 text-slate-300">
          {project.summary ??
            project.description ??
            "The original source did not include a description for this project yet. Open a source link below to read more."}
        </p>
        {project.summary && showDescription ? (
          <details className="mt-3">
            <summary className="inline-flex cursor-pointer text-xs font-medium text-signal-300 transition hover:text-signal-100">
              Read the full description
            </summary>
            <p className="pretty mt-3 max-w-3xl rounded-2xl border border-white/[0.07] bg-ink-950/45 p-4 text-sm leading-6 whitespace-pre-line text-slate-300">
              {project.description}
            </p>
          </details>
        ) : null}

        <dl className="mt-6 grid gap-2.5 border-t border-white/[0.07] pt-5 sm:grid-cols-3">
          <FactCard
            icon={<Gauge aria-hidden="true" className="size-4" />}
            label="Difficulty"
            value={difficulty}
          />
          <FactCard
            icon={<Clock aria-hidden="true" className="size-4" />}
            label="Estimated time"
            value={duration}
          />
          <FactCard
            icon={<MonitorSmartphone aria-hidden="true" className="size-4" />}
            label="Hardware"
            value={hardware}
          />
        </dl>
      </header>

      <div className="grid items-start gap-5 lg:grid-cols-[1.15fr_0.85fr]">
        <section className="glass-panel rounded-3xl p-6">
          <div className="flex items-center gap-2">
            <Info aria-hidden="true" className="size-4 text-signal-300" />
            <h2 className="text-base font-semibold text-white">
              Where this came from
            </h2>
          </div>
          <p className="mt-1 text-xs leading-5 text-slate-500">
            Links and facts saved from the original sources. Open any link to
            see the project, paper, or dataset yourself.
          </p>

          <div className="mt-4">
            <ProjectSourceLinks sources={project.sources} />
          </div>

          <dl className="mt-5 grid grid-cols-2 gap-2.5 border-t border-white/[0.07] pt-4 sm:grid-cols-4">
            <div className="glass-inset rounded-xl px-3 py-2.5">
              <dt className="text-[10px] tracking-wide text-slate-500 uppercase">
                Main language
              </dt>
              <dd className="mt-1 text-[13px] font-medium text-slate-100">
                {project.primary_language ?? "Not listed"}
              </dd>
            </div>
            <div className="glass-inset rounded-xl px-3 py-2.5">
              <dt className="text-[10px] tracking-wide text-slate-500 uppercase">
                License
              </dt>
              <dd className="mt-1 text-[13px] font-medium text-slate-100">
                {project.license ?? "Not listed"}
              </dd>
            </div>
            <div className="glass-inset rounded-xl px-3 py-2.5">
              <dt className="text-[10px] tracking-wide text-slate-500 uppercase">
                Stars
              </dt>
              <dd className="mt-1 text-[13px] font-medium text-slate-100">
                {project.stars_count !== null
                  ? new Intl.NumberFormat().format(project.stars_count)
                  : "Not listed"}
              </dd>
            </div>
            <div className="glass-inset rounded-xl px-3 py-2.5">
              <dt className="text-[10px] tracking-wide text-slate-500 uppercase">
                Forks
              </dt>
              <dd className="mt-1 text-[13px] font-medium text-slate-100">
                {project.forks_count !== null
                  ? new Intl.NumberFormat().format(project.forks_count)
                  : "Not listed"}
              </dd>
            </div>
          </dl>
        </section>

        <section className="glass-panel rounded-3xl p-6">
          <div className="flex items-center gap-2">
            <Layers aria-hidden="true" className="size-4 text-orbit-300" />
            <h2 className="text-base font-semibold text-white">
              Technologies &amp; topics
            </h2>
          </div>
          <p className="mt-1 text-xs leading-5 text-slate-500">
            Tools, topics, and project types linked to this project.
          </p>
          {hasTags ? (
            <div className="mt-4 space-y-3.5">
              <TagSection label="Technologies" tags={project.technologies} />
              <TagSection label="Topics" tags={project.domains} />
              <TagSection label="Project type" tags={project.categories} />
            </div>
          ) : (
            <p className="mt-4 text-xs leading-5 text-slate-500">
              No technologies or topics are listed for this project yet.
            </p>
          )}
        </section>
      </div>

      <section
        aria-labelledby="improve-project-title"
        className="glass-panel relative overflow-hidden rounded-3xl p-6"
      >
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-24 -right-16 size-56 rounded-full bg-ember-400/[0.08] blur-3xl"
        />
        <div className="relative flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <span className="grid size-9 shrink-0 place-items-center rounded-xl border border-ember-300/25 bg-ember-300/[0.08] text-ember-300">
              <Sparkles aria-hidden="true" className="size-4" />
            </span>
            <div>
              <h2
                id="improve-project-title"
                className="text-base font-semibold text-white"
              >
                Improve this project
              </h2>
              <p className="mt-1 max-w-xl text-xs leading-5 text-slate-400">
                Optional ideas for extending this project, based only on the
                details stored above.
              </p>
            </div>
          </div>
          {aiStatus.loading ? (
            <span className="text-xs text-slate-500">Checking…</span>
          ) : aiStatus.available ? (
            <Button
              variant="secondary"
              size="sm"
              loading={improving}
              loadingLabel="Thinking…"
              onClick={() => void handleImprove()}
            >
              <Sparkles aria-hidden="true" className="size-4 text-ember-300" />
              {improvement ? "Suggest again" : "Suggest improvements"}
            </Button>
          ) : null}
        </div>

        <div className="relative mt-4">
          {aiStatus.loading ? (
            <p className="text-sm text-slate-400">
              Checking whether AI suggestions are available…
            </p>
          ) : !aiStatus.available ? (
            <p className="rounded-2xl border border-white/[0.07] bg-white/[0.02] p-4 text-sm leading-6 text-slate-400">
              {aiStatus.message ?? AI_OFFLINE_MESSAGE}
            </p>
          ) : improveError ? (
            <div
              role="alert"
              className="rounded-2xl border border-ember-300/20 bg-ember-300/[0.06] p-4 text-sm leading-6 text-ember-100"
            >
              {improveError}
            </div>
          ) : improvement ? (
            <div className="space-y-5">
              <p className="text-sm leading-6 text-slate-200">
                {improvement.content.overview}
              </p>
              <div className="grid gap-5 border-t border-white/[0.07] pt-5 md:grid-cols-2">
                <ImprovementList
                  title="New features you could add"
                  items={improvement.content.suggested_features}
                />
                <ImprovementList
                  title="Ways to make it better"
                  items={improvement.content.improvements}
                />
              </div>
              {improvement.content.suggested_technologies.length > 0 ? (
                <div className="border-t border-white/[0.07] pt-5">
                  <h3 className="text-sm font-semibold text-white">
                    Technologies you could try
                  </h3>
                  <ul className="mt-2 flex flex-wrap gap-1.5">
                    {improvement.content.suggested_technologies.map((tech) => (
                      <li
                        key={tech}
                        className="rounded-full border border-orbit-300/20 bg-orbit-300/[0.07] px-2.5 py-1 text-[11px] font-medium text-orbit-300"
                      >
                        {tech}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
              <p className="text-[11px] leading-5 text-slate-500">
                These are ideas to explore, not part of the original project.
                Always check the source links above before relying on a detail.
              </p>
            </div>
          ) : (
            <p className="text-sm leading-6 text-slate-400">
              Ask for ideas on new features, improvements, and technologies you
              could try. Nothing is changed in the project details above.
            </p>
          )}
        </div>
      </section>
    </div>
  );
}
