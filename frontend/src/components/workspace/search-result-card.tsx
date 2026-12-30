"use client";

import { useState } from "react";
import Link from "next/link";
import {
  Bookmark,
  BookmarkCheck,
  ChevronDown,
  Database,
  ExternalLink,
  Gauge,
  Layers,
  Sparkles,
  Tag,
} from "lucide-react";

import { useToast } from "@/components/providers/toast-provider";
import { Button, buttonClasses } from "@/components/ui/button";
import { api, describeError } from "@/lib/api";

import {
  COMPONENT_STATUS_LABELS,
  DIFFICULTY_LABELS,
  DURATION_LABELS,
  formatDateTime,
  HARDWARE_LABELS,
  SOURCE_LABELS,
} from "@/lib/labels";
import {
  attributionEntries,
  componentRows,
  contributionPercent,
  formatContribution,
  formatPercent,
  formatScore,
  humanizeToken,
  safeExternalUrl,
} from "@/lib/search";
import type {
  SearchProject,
  SearchResult,
  SearchSource,
  SearchTag,
  SourceName,
} from "@/lib/types";
import { cn } from "@/lib/utils";

function sourceLabel(source: SourceName | string): string {
  return SOURCE_LABELS[source as SourceName] ?? humanizeToken(source);
}

function Metric({
  label,
  value,
}: {
  label: string;
  value: string;
}) {
  return (
    <div className="glass-inset rounded-xl px-3 py-2.5">
      <dt className="font-mono text-[10px] tracking-[0.12em] text-slate-500 uppercase">
        {label}
      </dt>
      <dd className="mt-1 text-[13px] font-medium text-slate-100">{value}</dd>
    </div>
  );
}

function formatCount(value: number | null): string | null {
  if (value === null || !Number.isFinite(value)) {
    return null;
  }
  return new Intl.NumberFormat().format(value);
}

function TagChip({ tag }: { tag: SearchTag }) {
  const detail = [
    humanizeToken(tag.derivation_method),
    tag.confidence !== null ? `${formatPercent(tag.confidence)} confidence` : null,
  ]
    .filter(Boolean)
    .join(" · ");
  return (
    <li
      title={detail}
      className="rounded-full border border-orbit-300/20 bg-orbit-300/[0.07] px-2.5 py-1 text-[11px] font-medium text-orbit-300"
    >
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
      <p className="font-mono text-[10px] tracking-[0.12em] text-slate-500 uppercase">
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

function SourceRecord({ source }: { source: SearchSource }) {
  const safeUrl = safeExternalUrl(source.source_url);
  const attribution = attributionEntries(source.attribution);
  return (
    <li className="glass-inset rounded-xl p-3.5">
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <div className="flex min-w-0 items-center gap-2">
          <Database
            aria-hidden="true"
            className="size-3.5 shrink-0 text-signal-300"
          />
          <span className="text-[13px] font-medium text-slate-100">
            {sourceLabel(source.source)}
          </span>
          <span
            className="truncate font-mono text-[10px] text-slate-500"
            title={source.external_id}
          >
            {source.external_id}
          </span>
        </div>
        <span className="font-mono text-[10px] text-slate-500">
          Retrieved {formatDateTime(source.retrieved_at)}
        </span>
      </div>

      <div className="mt-2 text-xs leading-5">
        {safeUrl ? (
          <a
            href={safeUrl}
            target="_blank"
            rel="noopener noreferrer nofollow"
            className="inline-flex max-w-full items-center gap-1.5 break-all text-signal-300 transition hover:text-signal-100"
          >
            <span className="min-w-0 break-all">{source.source_url}</span>
            <ExternalLink aria-hidden="true" className="size-3 shrink-0" />
            <span className="sr-only">(opens in a new tab)</span>
          </a>
        ) : (
          <span className="break-all text-slate-400">
            {source.source_url}
          </span>
        )}
      </div>

      <p className="mt-1 text-[11px] text-slate-500">
        {source.source_updated_at
          ? `Source updated ${formatDateTime(source.source_updated_at)}`
          : "No source update timestamp reported"}
      </p>

      {attribution.length > 0 ? (
        <div className="mt-2.5 border-t border-white/[0.06] pt-2.5">
          <p className="font-mono text-[9px] tracking-[0.12em] text-slate-600 uppercase">
            Attribution metadata
          </p>
          <dl className="mt-1.5 space-y-1 text-[11px] leading-5">
            {attribution.map((entry) => (
              <div key={entry.key} className="flex gap-1.5">
                <dt className="shrink-0 text-slate-500">{entry.label}:</dt>
                <dd className="min-w-0 break-words text-slate-300">
                  {entry.value}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      ) : null}
    </li>
  );
}

function EnrichmentPanel({ project }: { project: SearchProject }) {
  const enrichment = project.enrichment;
  const items = [
    {
      label: "Difficulty",
      value: enrichment.difficulty_level
        ? DIFFICULTY_LABELS[enrichment.difficulty_level]
        : null,
      confidence: enrichment.difficulty_confidence,
    },
    {
      label: "Duration",
      value: enrichment.estimated_duration
        ? DURATION_LABELS[enrichment.estimated_duration]
        : null,
      confidence: enrichment.duration_confidence,
    },
    {
      label: "Hardware",
      value: enrichment.hardware_level
        ? HARDWARE_LABELS[enrichment.hardware_level]
        : null,
      confidence: enrichment.hardware_confidence,
    },
  ];
  const hasAny = items.some((item) => item.value !== null);

  return (
    <section className="glass-inset rounded-2xl p-4">
      <div className="flex items-center gap-2">
        <Sparkles aria-hidden="true" className="size-3.5 text-ember-300" />
        <h4 className="text-[13px] font-semibold text-slate-100">
          Heuristic enrichment
        </h4>
      </div>
      <p className="mt-1 text-[11px] leading-5 text-slate-500">
        Estimates derived from project text and rules — not source facts.
      </p>

      {hasAny ? (
        <>
          <dl className="mt-3 space-y-2">
            {items.map((item) => (
              <div
                key={item.label}
                className="flex items-center justify-between gap-3 rounded-xl border border-white/[0.06] bg-ink-950/40 px-3 py-2"
              >
                <dt className="text-[11px] text-slate-500">{item.label}</dt>
                <dd className="text-right">
                  <span className="block text-[12px] font-medium text-slate-200">
                    {item.value ?? "Not estimated"}
                  </span>
                  {item.value && item.confidence !== null ? (
                    <span className="font-mono text-[10px] text-slate-500">
                      {formatPercent(item.confidence)} confidence
                    </span>
                  ) : null}
                </dd>
              </div>
            ))}
          </dl>
          <p className="mt-2.5 text-[11px] leading-5 text-slate-500">
            {enrichment.enrichment_method
              ? `Method: ${humanizeToken(enrichment.enrichment_method)}`
              : "No enrichment method recorded"}
            {enrichment.enriched_at
              ? ` · ${formatDateTime(enrichment.enriched_at)}`
              : ""}
          </p>
        </>
      ) : (
        <p className="mt-3 text-xs leading-5 text-slate-500">
          No heuristic estimates are stored for this project yet.
        </p>
      )}
    </section>
  );
}

function ScoreBreakdown({
  result,
}: {
  result: SearchResult;
}) {
  const breakdown = result.score_contributions;
  const rows = componentRows(breakdown);
  return (
    <details className="group glass-inset rounded-2xl">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 rounded-2xl px-4 py-3.5 transition hover:bg-white/[0.025] [&::-webkit-details-marker]:hidden">
        <span className="flex min-w-0 items-center gap-2.5">
          <span className="grid size-8 shrink-0 place-items-center rounded-xl border border-signal-300/20 bg-signal-300/[0.08] text-signal-200">
            <Gauge aria-hidden="true" className="size-4" />
          </span>
          <span className="min-w-0">
            <span className="block text-[13px] font-medium text-slate-100">
              Score breakdown
            </span>
            <span className="block truncate text-[11px] text-slate-500">
              Ten weighted components · active weight{" "}
              {formatScore(breakdown.active_weight_total)}
            </span>
          </span>
        </span>
        <span className="flex shrink-0 items-center gap-2 text-[11px] text-slate-400">
          <span className="hidden sm:inline">Show details</span>
          <ChevronDown
            aria-hidden="true"
            className="size-4 transition-transform duration-200 group-open:rotate-180"
          />
        </span>
      </summary>

      <div className="border-t border-white/[0.07] px-4 pt-4 pb-4">
        <p className="text-[11px] leading-5 text-slate-500">
          Contribution is the component score multiplied by its active weight.
          Weights are renormalized only over components marked scored, so the
          final score is the sum of contributions shown below.
        </p>

        <ul className="mt-4 space-y-3">
          {rows.map(({ key, label, component }) => (
            <li key={key}>
              <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
                <span className="text-[13px] font-medium text-slate-200">
                  {label}
                </span>
                <span className="flex items-center gap-2 font-mono text-[11px]">
                  {component.status === "scored" ? (
                    <span className="text-slate-400">
                      score {formatPercent(component.score)}
                    </span>
                  ) : (
                    <span
                      className={cn(
                        "rounded-full border px-2 py-0.5 text-[10px]",
                        component.status === "missing_evidence"
                          ? "border-ember-300/25 bg-ember-300/[0.07] text-ember-200"
                          : "border-white/10 bg-white/[0.04] text-slate-400",
                      )}
                    >
                      {COMPONENT_STATUS_LABELS[component.status]}
                    </span>
                  )}
                  <span className="text-slate-200">
                    {formatContribution(component.contribution)}
                  </span>
                </span>
              </div>
              <div className="mt-1.5 flex items-center gap-3">
                <div
                  aria-hidden="true"
                  className="h-1.5 min-w-0 flex-1 overflow-hidden rounded-full bg-white/[0.06]"
                >
                  <div
                    className={cn(
                      "h-full rounded-full",
                      component.status === "scored"
                        ? "bg-gradient-to-r from-orbit-400 via-signal-300 to-mint-300"
                        : "bg-white/10",
                    )}
                    style={{ width: `${contributionPercent(component)}%` }}
                  />
                </div>
                <span
                  className="shrink-0 font-mono text-[10px] text-slate-500"
                  title="Configured weight and active weight after renormalization"
                >
                  w {formatScore(component.weight, 2)} · active{" "}
                  {formatScore(component.active_weight, 2)}
                </span>
              </div>
            </li>
          ))}
        </ul>

        <div className="mt-4 grid gap-3 border-t border-white/[0.07] pt-4 sm:grid-cols-2">
          <div>
            <p className="font-mono text-[10px] tracking-[0.12em] text-slate-500 uppercase">
              Query terms
            </p>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {breakdown.keyword.query_terms.length === 0 ? (
                <span className="text-xs text-slate-500">
                  No query terms extracted.
                </span>
              ) : (
                breakdown.keyword.query_terms.map((term) => (
                  <span
                    key={term}
                    className="rounded-md border border-white/10 bg-white/[0.04] px-2 py-0.5 font-mono text-[10px] text-slate-300"
                  >
                    {term}
                  </span>
                ))
              )}
            </div>
          </div>
          <div>
            <p className="font-mono text-[10px] tracking-[0.12em] text-slate-500 uppercase">
              Matched terms
            </p>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {breakdown.keyword.matched_terms.length === 0 ? (
                <span className="text-xs text-slate-500">
                  No keyword terms matched the project text.
                </span>
              ) : (
                breakdown.keyword.matched_terms.map((term) => (
                  <span
                    key={term}
                    className="rounded-md border border-mint-400/20 bg-mint-400/[0.07] px-2 py-0.5 font-mono text-[10px] text-mint-200"
                  >
                    {term}
                  </span>
                ))
              )}
            </div>
          </div>
        </div>

        <dl className="mt-4 grid grid-cols-2 gap-2 border-t border-white/[0.07] pt-4 sm:grid-cols-4">
          <div className="glass-inset rounded-xl px-3 py-2">
            <dt className="font-mono text-[9px] tracking-[0.1em] text-slate-500 uppercase">
              Sources
            </dt>
            <dd className="mt-1 text-[12px] font-medium text-slate-200">
              {breakdown.source_facts.source_count}
              {breakdown.source_facts.sources.length > 0
                ? ` · ${breakdown.source_facts.sources.map(sourceLabel).join(", ")}`
                : ""}
            </dd>
          </div>
          <div className="glass-inset rounded-xl px-3 py-2">
            <dt className="font-mono text-[9px] tracking-[0.1em] text-slate-500 uppercase">
              Completeness
            </dt>
            <dd className="mt-1 text-[12px] font-medium text-slate-200">
              {formatPercent(breakdown.source_facts.completeness)}
            </dd>
          </div>
          <div className="glass-inset rounded-xl px-3 py-2">
            <dt className="font-mono text-[9px] tracking-[0.1em] text-slate-500 uppercase">
              Reliability
            </dt>
            <dd className="mt-1 text-[12px] font-medium text-slate-200">
              {formatPercent(breakdown.source_facts.reliability)}
            </dd>
          </div>
          <div className="glass-inset rounded-xl px-3 py-2">
            <dt className="font-mono text-[9px] tracking-[0.1em] text-slate-500 uppercase">
              Recency
            </dt>
            <dd className="mt-1 text-[12px] font-medium text-slate-200">
              {formatPercent(breakdown.source_facts.recency)}
              {breakdown.source_facts.age_days !== null
                ? ` · ${breakdown.source_facts.age_days}d old`
                : ""}
            </dd>
          </div>
        </dl>
      </div>
    </details>
  );
}

export function SearchResultCard({ result }: { result: SearchResult }) {
  const project = result.project;
  const titleId = `search-result-title-${result.id}`;
  const sourceNames = Array.from(
    new Set(project.sources.map((source) => source.source)),
  );
  const stars = formatCount(project.stars_count);
  const forks = formatCount(project.forks_count);
  const facts: { label: string; value: string }[] = [];
  if (project.primary_language) {
    facts.push({ label: "Language", value: project.primary_language });
  }
  if (project.license) {
    facts.push({ label: "License", value: project.license });
  }
  if (stars !== null) {
    facts.push({ label: "Stars", value: stars });
  }
  if (forks !== null) {
    facts.push({ label: "Forks", value: forks });
  }
  if (project.source_updated_at) {
    facts.push({
      label: "Source updated",
      value: formatDateTime(project.source_updated_at),
    });
  }
  if (project.published_at) {
    facts.push({
      label: "Published",
      value: formatDateTime(project.published_at),
    });
  }
  if (project.source_created_at) {
    facts.push({
      label: "Source created",
      value: formatDateTime(project.source_created_at),
    });
  }
  const hasTagGroups =
    project.domains.length > 0 ||
    project.technologies.length > 0 ||
    project.categories.length > 0;
  const showDescription =
    project.description !== null &&
    project.description.trim().length > 0 &&
    project.description.trim() !== (project.summary ?? "").trim();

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
        title: "Could not update saved state",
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

      <div className="relative flex flex-col gap-5 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center rounded-full border border-signal-300/25 bg-signal-300/[0.09] px-2.5 py-0.5 font-mono text-[10px] font-medium tracking-[0.08em] text-signal-200 uppercase">
              Rank #{result.rank_position}
            </span>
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
          <div className="mt-3 flex flex-wrap items-center gap-2">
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
          </div>
          {project.summary ? (
            <p className="pretty mt-2 text-sm leading-6 text-slate-300">
              {project.summary}
            </p>
          ) : (
            <p className="mt-2 text-sm leading-6 text-slate-500">
              No summary was provided by the source.
            </p>
          )}
        </div>

        <div className="flex shrink-0 items-center justify-between gap-4 rounded-2xl border border-signal-300/20 bg-signal-300/[0.06] px-4 py-3 lg:flex-col lg:items-end lg:justify-center">
          <div>
            <p className="font-mono text-[10px] tracking-[0.14em] text-signal-300 uppercase">
              Final score
            </p>
            <p className="mt-0.5 text-2xl font-semibold tabular-nums text-white">
              {formatScore(result.final_score)}
            </p>
          </div>
          <p className="text-[11px] text-slate-500">Deterministic rank</p>
        </div>
      </div>

      {showDescription ? (
        <details className="group relative mt-4">
          <summary className="inline-flex cursor-pointer list-none items-center gap-1.5 rounded-full border border-white/10 bg-white/[0.03] px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:border-signal-300/35 hover:text-slate-100 [&::-webkit-details-marker]:hidden">
            <ChevronDown
              aria-hidden="true"
              className="size-3.5 transition-transform group-open:rotate-180"
            />
            Source description
          </summary>
          <p className="pretty mt-3 rounded-2xl border border-white/[0.07] bg-ink-950/45 p-4 text-[13px] leading-6 whitespace-pre-line text-slate-300">
            {project.description}
          </p>
        </details>
      ) : null}

      {result.explanation ? (
        <div className="relative mt-4 flex items-start gap-3 rounded-2xl border border-signal-300/15 bg-signal-300/[0.045] p-4">
          <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-lg border border-signal-300/25 bg-signal-300/[0.09] text-signal-200">
            <Sparkles aria-hidden="true" className="size-3.5" />
          </span>
          <div className="min-w-0">
            <p className="font-mono text-[10px] tracking-[0.14em] text-signal-300 uppercase">
              Deterministic explanation
            </p>
            <p className="pretty mt-1 text-[13px] leading-6 text-slate-200">
              {result.explanation}
            </p>
          </div>
        </div>
      ) : (
        <p className="relative mt-4 text-xs text-slate-500">
          No deterministic explanation was stored for this result.
        </p>
      )}

      <div className="relative mt-4 space-y-4">
        <ScoreBreakdown result={result} />

        <div className="grid items-start gap-4 lg:grid-cols-[1.2fr_0.8fr]">
          <section className="glass-inset rounded-2xl p-4">
            <div className="flex items-center gap-2">
              <Database
                aria-hidden="true"
                className="size-3.5 text-signal-300"
              />
              <h4 className="text-[13px] font-semibold text-slate-100">
                Source facts &amp; provenance
              </h4>
            </div>
            <p className="mt-1 text-[11px] leading-5 text-slate-500">
              Raw fields reported by the source, with retrieval timestamps
              preserved.
            </p>

            {facts.length > 0 ? (
              <dl className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                {facts.map((fact) => (
                  <Metric
                    key={fact.label}
                    label={fact.label}
                    value={fact.value}
                  />
                ))}
              </dl>
            ) : (
              <p className="mt-3 text-xs text-slate-500">
                The source did not provide repository metrics for this project.
              </p>
            )}

            {project.sources.length > 0 ? (
              <ul className="mt-3 space-y-2.5">
                {project.sources.map((source) => (
                  <SourceRecord key={source.id} source={source} />
                ))}
              </ul>
            ) : (
              <p className="mt-3 text-xs text-slate-500">
                No source records are stored for this project.
              </p>
            )}
          </section>

          <div className="space-y-4">
            <section className="glass-inset rounded-2xl p-4">
              <div className="flex items-center gap-2">
                <Layers
                  aria-hidden="true"
                  className="size-3.5 text-orbit-300"
                />
                <h4 className="text-[13px] font-semibold text-slate-100">
                  Derived tags
                </h4>
              </div>
              <p className="mt-1 text-[11px] leading-5 text-slate-500">
                Derived signals, not source facts. Hover a tag to see its
                derivation method and confidence.
              </p>
              {hasTagGroups ? (
                <div className="mt-3 space-y-3">
                  <TagGroup label="Domains" tags={project.domains} />
                  <TagGroup
                    label="Technologies"
                    tags={project.technologies}
                  />
                  <TagGroup label="Categories" tags={project.categories} />
                </div>
              ) : (
                <p className="mt-3 flex items-center gap-2 text-xs text-slate-500">
                  <Tag aria-hidden="true" className="size-3.5" />
                  No derived tags are stored for this project yet.
                </p>
              )}
            </section>

            <EnrichmentPanel project={project} />
          </div>
        </div>
      </div>
    </article>
  );
}
