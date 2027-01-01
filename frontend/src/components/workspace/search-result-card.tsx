"use client";

import { useState } from "react";
import Link from "next/link";
import {
  Bookmark,
  BookmarkCheck,
  ChevronDown,
  Clock,
  Gauge,
  Layers,
  MonitorSmartphone,
  Sparkles,
} from "lucide-react";

import { useToast } from "@/components/providers/toast-provider";
import { Button, buttonClasses } from "@/components/ui/button";
import { ProjectSourceLinks } from "@/components/workspace/project-sources";
import { api, describeError } from "@/lib/api";
import {
  DIFFICULTY_LABELS,
  DURATION_LABELS,
  HARDWARE_LABELS,
  SOURCE_LABELS,
} from "@/lib/labels";
import { briefProjectDescription, humanizeToken } from "@/lib/search";
import type { SearchResult, SearchTag, SourceName } from "@/lib/types";

function sourceLabel(source: SourceName | string): string {
  return SOURCE_LABELS[source as SourceName] ?? humanizeToken(source);
}

function TagChip({ tag }: { tag: SearchTag }) {
  return (
    <li className="rounded-full border border-orbit-300/20 bg-orbit-300/[0.07] px-2.5 py-1 text-[11px] font-medium text-orbit-300">
      {tag.name}
    </li>
  );
}

function TagGroup({ label, tags }: { label: string; tags: SearchTag[] }) {
  if (tags.length === 0) {
    return null;
  }
  return (
    <div>
      <p className="text-[11px] font-medium tracking-wide text-slate-500 uppercase">
        {label}
      </p>
      <ul className="mt-1.5 flex flex-wrap gap-1.5">
        {tags.map((tag) => (
          <TagChip key={tag.id} tag={tag} />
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

export function SearchResultCard({ result }: { result: SearchResult }) {
  const project = result.project;
  const titleId = `search-result-title-${result.id}`;
  const sourceNames = Array.from(
    new Set(project.sources.map((source) => source.source)),
  );
  const enrichment = project.enrichment;
  const difficulty = enrichment.difficulty_level
    ? DIFFICULTY_LABELS[enrichment.difficulty_level]
    : null;
  const duration = enrichment.estimated_duration
    ? DURATION_LABELS[enrichment.estimated_duration]
    : null;
  const hardware = enrichment.hardware_level
    ? HARDWARE_LABELS[enrichment.hardware_level]
    : null;
  const hasTagGroups =
    project.domains.length > 0 ||
    project.technologies.length > 0 ||
    project.categories.length > 0;
  const brief = briefProjectDescription(project);
  const matchPercent = Number.isFinite(result.final_score)
    ? Math.max(0, Math.min(100, Math.round(result.final_score * 100)))
    : null;
  const reasons =
    result.match_reasons && result.match_reasons.length > 0
      ? result.match_reasons
      : ["Matches your search and saved profile"];

  const { toast } = useToast();
  const [saved, setSaved] = useState(false);
  const [saving, setSaving] = useState(false);

  async function toggleSave() {
    if (saving) {
      return;
    }
    setSaving(true);
    try {
      if (saved) {
        await api.savedProjects.remove(project.id);
        setSaved(false);
        toast({ tone: "success", title: "Removed from saved projects" });
      } else {
        await api.savedProjects.save(project.id);
        setSaved(true);
        toast({
          tone: "success",
          title: "Saved project",
          description: "View it anytime under Saved projects.",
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

  return (
    <article
      aria-labelledby={titleId}
      className="glass-panel relative overflow-hidden rounded-3xl p-5 sm:p-6"
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-24 -right-20 size-56 rounded-full bg-signal-400/[0.07] blur-3xl"
      />

      <div className="relative">
        <div className="flex flex-wrap items-center gap-2">
          {matchPercent !== null ? (
            <span className="inline-flex items-center rounded-full border border-signal-300/25 bg-signal-300/[0.09] px-2.5 py-0.5 text-[11px] font-medium text-signal-200">
              {matchPercent}% match
            </span>
          ) : null}
          {result.result_kind === "related" && result.related_label ? (
            <span className="inline-flex items-center rounded-full border border-ember-300/25 bg-ember-300/[0.08] px-2.5 py-0.5 text-[11px] font-medium text-ember-200">
              {result.related_label}
            </span>
          ) : null}
          {sourceNames.map((name) => (
            <span
              key={name}
              className="rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-0.5 text-[11px] font-medium text-slate-300"
            >
              {sourceLabel(name)}
            </span>
          ))}
        </div>

        <h3
          id={titleId}
          className="balance mt-3 text-xl font-semibold tracking-[-0.025em] text-white sm:text-[1.35rem]"
        >
          <Link
            href={`/workspace/projects/${project.id}`}
            className="transition-colors hover:text-signal-200"
          >
            {project.title}
          </Link>
        </h3>

        <div className="mt-2">
          <p
            className={
              brief.isFallback
                ? "pretty text-sm leading-6 text-slate-400"
                : "pretty text-sm leading-6 text-slate-300"
            }
          >
            {brief.text}
          </p>
          {brief.fullText ? (
            <details className="group mt-2">
              <summary className="inline-flex cursor-pointer list-none items-center gap-1.5 rounded-full border border-white/10 bg-white/[0.03] px-3 py-1 text-xs font-medium text-slate-300 transition hover:border-signal-300/35 hover:text-slate-100 [&::-webkit-details-marker]:hidden">
                <ChevronDown
                  aria-hidden="true"
                  className="size-3.5 transition-transform group-open:rotate-180"
                />
                Read the full description
              </summary>
              <p className="pretty mt-2.5 rounded-2xl border border-white/[0.07] bg-ink-950/45 p-4 text-[13px] leading-6 whitespace-pre-line text-slate-300">
                {brief.fullText}
              </p>
            </details>
          ) : null}
        </div>

        <div className="mt-3.5 flex flex-wrap items-center gap-2">
          <Link
            href={`/workspace/projects/${project.id}`}
            className={buttonClasses({ variant: "secondary", size: "sm" })}
          >
            View details
          </Link>
          <Button
            variant={saved ? "primary" : "ghost"}
            size="sm"
            loading={saving}
            onClick={() => void toggleSave()}
          >
            {saved ? (
              <BookmarkCheck aria-hidden="true" className="size-3.5" />
            ) : (
              <Bookmark aria-hidden="true" className="size-3.5" />
            )}
            {saved ? "Saved" : "Save"}
          </Button>
          <span className="text-xs text-slate-500">
            Open details for build blueprint &amp; spin-off ideas
          </span>
        </div>

        <div className="mt-4 flex items-start gap-3 rounded-2xl border border-signal-300/15 bg-signal-300/[0.045] p-4">
          <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-lg border border-signal-300/25 bg-signal-300/[0.09] text-signal-200">
            <Sparkles aria-hidden="true" className="size-3.5" />
          </span>
          <div className="min-w-0">
            <p className="text-[11px] font-medium tracking-wide text-signal-300 uppercase">
              Why this matches you
            </p>
            <ul className="mt-1.5 space-y-1 text-[13px] leading-6 text-slate-200">
              {reasons.map((reason) => (
                <li key={reason} className="flex gap-2">
                  <span
                    aria-hidden="true"
                    className="mt-2 size-1 shrink-0 rounded-full bg-signal-300"
                  />
                  <span>{reason}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>

        <dl className="mt-4 grid gap-2.5 sm:grid-cols-3">
          <FactCard
            icon={<Gauge aria-hidden="true" className="size-4" />}
            label="Difficulty"
            value={difficulty ?? "Not estimated yet"}
          />
          <FactCard
            icon={<Clock aria-hidden="true" className="size-4" />}
            label="Estimated time"
            value={duration ?? "Not estimated yet"}
          />
          <FactCard
            icon={<MonitorSmartphone aria-hidden="true" className="size-4" />}
            label="Hardware"
            value={hardware ?? "Not estimated yet"}
          />
        </dl>

        <div className="mt-4 grid items-start gap-4 lg:grid-cols-[1.1fr_0.9fr]">
          <section className="glass-inset rounded-2xl p-4">
            <div className="flex items-center gap-2">
              <Layers aria-hidden="true" className="size-3.5 text-orbit-300" />
              <h4 className="text-[13px] font-semibold text-slate-100">
                Technologies &amp; topics
              </h4>
            </div>
            {hasTagGroups ? (
              <div className="mt-3 space-y-3">
                <TagGroup label="Technologies" tags={project.technologies} />
                <TagGroup label="Topics" tags={project.domains} />
                <TagGroup label="Project type" tags={project.categories} />
              </div>
            ) : (
              <p className="mt-2.5 text-xs leading-5 text-slate-500">
                No technologies or topics are listed for this project yet.
              </p>
            )}
          </section>

          <section className="glass-inset rounded-2xl p-4">
            <h4 className="text-[13px] font-semibold text-slate-100">
              Links &amp; sources
            </h4>
            <p className="mt-1 text-[11px] leading-5 text-slate-500">
              Links stored from the original project, papers, and datasets.
            </p>
            <div className="mt-3">
              <ProjectSourceLinks sources={project.sources} />
            </div>
          </section>
        </div>
      </div>
    </article>
  );
}
