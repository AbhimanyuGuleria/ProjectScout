"use client";

import { BookOpen, Database, GitBranch } from "lucide-react";

const SOURCES = [
  {
    name: "GitHub",
    note: "Real open-source projects",
    icon: GitBranch,
  },
  {
    name: "arXiv",
    note: "Peer-cited research papers",
    icon: BookOpen,
  },
  {
    name: "Hugging Face",
    note: "Models & open datasets",
    icon: Database,
  },
] as const;

export function SourceMarquee() {
  const repeated = [...SOURCES, ...SOURCES, ...SOURCES, ...SOURCES];

  return (
    <section
      aria-label="Live project sources"
      className="relative overflow-hidden border-y border-white/10 bg-[#08080f]/80 py-7"
    >
      <div className="mx-auto mb-4 max-w-7xl px-5 text-center sm:px-8">
        <p className="font-mono text-[11px] font-medium tracking-[0.2em] text-slate-400 uppercase">
          Live discovery across real student &amp; research sources
        </p>
      </div>

      <div className="relative overflow-hidden [mask-image:linear-gradient(to_right,transparent,black_12%,black_88%,transparent)]">
        <div className="flex w-max animate-marquee gap-4 hover:[animation-play-state:paused]">
          {repeated.map((source, index) => {
            const Icon = source.icon;
            return (
              <div
                key={`${source.name}-${index}`}
                className="flex shrink-0 items-center gap-3 rounded-2xl border border-white/10 bg-white/[0.03] px-5 py-3"
              >
                <span className="grid size-8 place-items-center rounded-xl border border-violet-400/25 bg-violet-500/10 text-violet-300">
                  <Icon aria-hidden="true" className="size-4" />
                </span>
                <div>
                  <p className="text-sm font-semibold text-white">
                    {source.name}
                  </p>
                  <p className="text-[11px] text-slate-400">{source.note}</p>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
