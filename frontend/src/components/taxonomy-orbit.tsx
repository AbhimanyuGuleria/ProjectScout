"use client";

import { useState } from "react";
import { Orbit } from "lucide-react";

import { ErrorPanel } from "@/components/ui/state-panel";
import { branchShortLabel } from "@/lib/labels";
import { useTaxonomy } from "@/lib/use-taxonomy";
import { cn } from "@/lib/utils";

const NODE_ACCENTS = [
  "bg-signal-300",
  "bg-orbit-300",
  "bg-mint-300",
  "bg-ember-300",
  "bg-signal-200",
  "bg-orbit-300",
  "bg-mint-300",
  "bg-ember-300",
];

function OrbitSkeleton() {
  return (
    <div className="glass-panel relative overflow-hidden rounded-[2rem] p-5 sm:p-6">
      <div className="flex items-center justify-between gap-4">
        <div className="space-y-2">
          <div className="skeleton h-3 w-32" />
          <div className="skeleton h-3 w-44" />
        </div>
        <div className="skeleton h-7 w-24 rounded-full" />
      </div>
      <div className="mx-auto mt-7 grid aspect-square w-full max-w-[400px] place-items-center">
        <div className="relative grid size-[78%] place-items-center rounded-full border border-dashed border-white/10">
          <div className="grid size-[62%] place-items-center rounded-full border border-white/[0.07]">
            <div className="skeleton size-24 rounded-full" />
          </div>
        </div>
      </div>
      <div className="mt-6 space-y-3">
        <div className="skeleton h-4 w-2/3" />
        <div className="skeleton h-3 w-full" />
        <div className="skeleton h-3 w-5/6" />
      </div>
      <div className="mt-6 grid grid-cols-4 gap-3 border-t border-white/[0.07] pt-5">
        {[0, 1, 2, 3].map((item) => (
          <div key={item} className="space-y-2">
            <div className="skeleton h-5 w-10" />
            <div className="skeleton h-2.5 w-14" />
          </div>
        ))}
      </div>
      <span className="sr-only" role="status">
        Loading live taxonomy
      </span>
    </div>
  );
}

export function TaxonomyOrbit() {
  const taxonomy = useTaxonomy();
  const [selectedId, setSelectedId] = useState<string | null>(null);

  if (taxonomy.status === "idle" || taxonomy.status === "loading") {
    return <OrbitSkeleton />;
  }

  if (taxonomy.status === "error") {
    return (
      <div className="glass-panel rounded-[2rem] p-6">
        <div className="flex items-center gap-2.5 text-slate-300">
          <span className="grid size-8 place-items-center rounded-xl border border-white/10 bg-white/[0.04]">
            <Orbit aria-hidden="true" className="size-4 text-signal-300" />
          </span>
          <div>
            <p className="text-sm font-semibold text-white">Live taxonomy orbit</p>
            <p className="font-mono text-[10px] tracking-[0.12em] text-slate-500 uppercase">
              GET /api/v1/taxonomies
            </p>
          </div>
        </div>
        <ErrorPanel
          className="mt-6"
          title="Taxonomy unavailable"
          message={taxonomy.error}
          onRetry={taxonomy.retry}
        />
      </div>
    );
  }

  const { branches, domains, skills, categories } = taxonomy.data;
  const selected = branches.find((branch) => branch.id === selectedId) ?? branches[0];

  if (!selected) {
    return (
      <div className="glass-panel rounded-[2rem] p-6">
        <ErrorPanel
          title="Taxonomy has no branches yet"
          message="Run the taxonomy seed against the backend database, then refresh this panel."
          onRetry={taxonomy.retry}
        />
      </div>
    );
  }

  const nodeCount = branches.length;
  const totalSpecializations = branches.reduce(
    (sum, branch) => sum + branch.specializations.length,
    0,
  );
  const selectedIndex = branches.findIndex((branch) => branch.id === selected.id);
  const selectedAngle =
    ((-90 + (selectedIndex * 360) / Math.max(nodeCount, 1)) * Math.PI) / 180;
  const radiusPercent = 39;
  const selectedX = 50 + Math.cos(selectedAngle) * radiusPercent;
  const selectedY = 50 + Math.sin(selectedAngle) * radiusPercent;

  return (
    <div className="glass-panel relative overflow-hidden rounded-[2rem] p-5 sm:p-6">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-28 -right-20 size-72 rounded-full bg-signal-400/10 blur-3xl"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -bottom-24 -left-16 size-64 rounded-full bg-orbit-500/10 blur-3xl"
      />

      <div className="relative flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <span className="grid size-8 place-items-center rounded-xl border border-signal-300/20 bg-signal-300/[0.08] text-signal-200">
            <Orbit aria-hidden="true" className="size-4" />
          </span>
          <div>
            <p className="text-sm font-semibold text-white">Live taxonomy orbit</p>
            <p className="font-mono text-[10px] tracking-[0.12em] text-slate-500 uppercase">
              /api/v1/taxonomies · SELECT A BRANCH
            </p>
          </div>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-mint-400/25 bg-mint-400/[0.08] px-2.5 py-1 font-mono text-[10px] font-medium tracking-[0.12em] text-mint-300 uppercase">
          <span className="relative flex size-1.5">
            <span className="absolute inline-flex size-full animate-ping rounded-full bg-mint-400 opacity-70" />
            <span className="relative inline-flex size-1.5 rounded-full bg-mint-400" />
          </span>
          Live data
        </span>
      </div>

      <div className="relative mx-auto mt-4 aspect-square w-full max-w-[400px]">
        <svg
          viewBox="0 0 400 400"
          fill="none"
          aria-hidden="true"
          className="absolute inset-0 size-full"
        >
          <defs>
            <radialGradient id="orbit-core-glow" cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#38d4ee" stopOpacity="0.3" />
              <stop offset="55%" stopColor="#38d4ee" stopOpacity="0.08" />
              <stop offset="100%" stopColor="#38d4ee" stopOpacity="0" />
            </radialGradient>
            <linearGradient id="orbit-beam" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor="#75e8f7" stopOpacity="0.08" />
              <stop offset="100%" stopColor="#75e8f7" stopOpacity="0.75" />
            </linearGradient>
          </defs>

          <circle cx="200" cy="200" r="190" stroke="white" strokeOpacity="0.05" />
          <circle
            cx="200"
            cy="200"
            r="174"
            stroke="white"
            strokeOpacity="0.07"
            strokeDasharray="2 9"
          />
          <circle
            cx="200"
            cy="200"
            r="156"
            stroke="#75e8f7"
            strokeOpacity="0.17"
            strokeDasharray="1 6"
          />
          <circle cx="200" cy="200" r="116" stroke="white" strokeOpacity="0.07" />
          <circle
            cx="200"
            cy="200"
            r="78"
            stroke="#b4bdfc"
            strokeOpacity="0.13"
            strokeDasharray="3 7"
          />
          <circle cx="200" cy="200" r="148" fill="url(#orbit-core-glow)" />

          <g
            style={{ transformOrigin: "200px 200px" }}
            className="animate-orbit-slow"
          >
            <circle cx="200" cy="26" r="3" fill="#75e8f7" />
            <circle cx="200" cy="26" r="6" stroke="#75e8f7" strokeOpacity="0.3" />
          </g>
          <g
            style={{ transformOrigin: "200px 200px" }}
            className="animate-orbit-reverse"
          >
            <circle cx="200" cy="84" r="2.2" fill="#b4bdfc" />
            <circle cx="122" cy="200" r="1.6" fill="#7af0c7" opacity="0.8" />
          </g>

          <line
            x1="200"
            y1="200"
            x2={selectedX * 4}
            y2={selectedY * 4}
            stroke="url(#orbit-beam)"
            strokeWidth="1.4"
            strokeDasharray="3 4"
          />
        </svg>

        {/* Center core */}
        <div className="pointer-events-none absolute inset-[28%] grid place-items-center">
          <div className="absolute inset-0 rounded-full border border-signal-300/20 bg-ink-950/80 shadow-[inset_0_1px_0_rgba(255,255,255,0.08),0_0_60px_-10px_rgba(56,212,238,0.45)] backdrop-blur-md" />
          <div className="absolute inset-0 animate-pulse-ring rounded-full border border-signal-300/30" />
          <div className="relative flex flex-col items-center text-center">
            <span className="font-mono text-[9px] tracking-[0.2em] text-signal-300/80 uppercase">
              Focus
            </span>
            <span className="mt-0.5 font-mono text-[2.35rem] leading-none font-semibold tracking-tight text-white sm:text-[2.75rem]">
              {branchShortLabel(selected.slug, selected.name)}
            </span>
            <span className="mt-1.5 max-w-24 text-[10px] leading-3.5 text-slate-400">
              {selected.specializations.length} tracks · {selected.domains.length}{" "}
              domains
            </span>
          </div>
        </div>

        {/* Branch nodes */}
        {branches.map((branch, index) => {
          const angle = ((-90 + (index * 360) / Math.max(nodeCount, 1)) * Math.PI) / 180;
          const x = 50 + Math.cos(angle) * radiusPercent;
          const y = 50 + Math.sin(angle) * radiusPercent;
          const isSelected = branch.id === selected.id;
          const shortLabel = branchShortLabel(branch.slug, branch.name);
          return (
            <button
              key={branch.id}
              type="button"
              aria-pressed={isSelected}
              aria-label={`Explore ${shortLabel} — ${branch.name}`}
              onClick={() => setSelectedId(branch.id)}
              style={{ left: `${x}%`, top: `${y}%` }}
              className={cn(
                "absolute z-10 inline-flex -translate-x-1/2 -translate-y-1/2 items-center gap-1.5 rounded-full border px-2.5 py-1.5 font-mono text-[10px] font-semibold tracking-[0.06em] uppercase transition-all duration-300 sm:text-[11px]",
                isSelected
                  ? "scale-110 border-signal-100/70 bg-signal-300 text-ink-950 shadow-[0_0_0_4px_rgba(56,212,238,0.12),0_0_34px_rgba(56,212,238,0.55)]"
                  : "border-white/12 bg-ink-900/90 text-slate-300 shadow-[0_10px_24px_-12px_rgba(0,0,0,0.9)] backdrop-blur-md hover:scale-105 hover:border-signal-300/40 hover:text-white",
              )}
            >
              <span
                aria-hidden="true"
                className={cn(
                  "size-1.5 rounded-full",
                  isSelected ? "bg-ink-950" : NODE_ACCENTS[index % NODE_ACCENTS.length],
                )}
              />
              {shortLabel}
            </button>
          );
        })}
      </div>

      {/* Selected branch detail */}
      <div key={selected.id} className="relative mt-3 animate-fade-up">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="max-w-lg">
            <h3 className="text-lg font-semibold tracking-[-0.02em] text-white">
              {selected.name}
            </h3>
            <p className="mt-1.5 text-sm leading-6 text-slate-400">
              {selected.description ??
                "Canonical branch in the ProjectScout taxonomy."}
            </p>
          </div>
          <span className="rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-1 font-mono text-[10px] tracking-[0.1em] text-slate-300 uppercase">
            {String(selectedIndex + 1).padStart(2, "0")} /{" "}
            {String(nodeCount).padStart(2, "0")}
          </span>
        </div>

        <div className="mt-4 grid gap-4 sm:grid-cols-[1.15fr_1fr]">
          <div className="rounded-2xl border border-white/[0.07] bg-ink-950/45 p-3.5">
            <p className="eyebrow text-slate-500">
              Specializations · {selected.specializations.length}
            </p>
            <div className="mt-2.5 flex flex-wrap gap-1.5">
              {selected.specializations.map((item) => (
                <span
                  key={item.id}
                  className="rounded-lg border border-signal-300/15 bg-signal-300/[0.055] px-2 py-1 text-[11px] leading-4 font-medium text-signal-50"
                >
                  {item.name}
                </span>
              ))}
            </div>
          </div>
          <div className="rounded-2xl border border-white/[0.07] bg-ink-950/45 p-3.5">
            <p className="eyebrow text-slate-500">
              Related domains · {selected.domains.length}
            </p>
            <div
              role="group"
              aria-label={`Related domains for ${selected.name}`}
              tabIndex={0}
              className="scroll-slim mt-2.5 flex max-h-[6.25rem] flex-wrap gap-1.5 overflow-y-auto rounded-md pr-1 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal-300"
            >
              {selected.domains.map((item) => (
                <span
                  key={item.id}
                  className="rounded-lg border border-white/[0.08] bg-white/[0.035] px-2 py-1 text-[11px] leading-4 text-slate-300"
                >
                  {item.name}
                </span>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Live totals */}
      <div className="relative mt-5 grid grid-cols-4 gap-2 border-t border-white/[0.07] pt-4">
        {[
          { value: branches.length, label: "Branches" },
          { value: totalSpecializations, label: "Tracks" },
          { value: domains.length, label: "Domains" },
          { value: skills.length, label: "Skills" },
        ].map((metric) => (
          <div key={metric.label}>
            <p className="font-mono text-xl font-semibold tracking-tight text-white">
              {metric.value}
            </p>
            <p className="mt-0.5 font-mono text-[9px] tracking-[0.14em] text-slate-500 uppercase sm:text-[10px]">
              {metric.label}
            </p>
          </div>
        ))}
      </div>
      <p className="relative mt-3 text-[11px] text-slate-500">
        {categories.length} project categories are also seeded in the canonical
        taxonomy. Counts are read live, never hard-coded.
      </p>
    </div>
  );
}
