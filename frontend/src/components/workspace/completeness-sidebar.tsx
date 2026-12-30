"use client";

import { ArrowRight, CircleCheck, Sparkles } from "lucide-react";

import { CompletenessRing } from "@/components/workspace/completeness-ring";
import { formatRelativeTime } from "@/lib/labels";
import type { ProfileCompleteness } from "@/lib/profile";
import { cn } from "@/lib/utils";

interface CompletenessSidebarProps {
  completeness: ProfileCompleteness;
  dirtySectionCount: number;
  updatedAt: string | null;
}

export function CompletenessSidebar({
  completeness,
  dirtySectionCount,
  updatedAt,
}: CompletenessSidebarProps) {
  const { items, completed, total, percent, nextItem } = completeness;

  return (
    <aside
      aria-label="Profile completeness"
      className="scroll-slim space-y-4 xl:sticky xl:top-8 xl:max-h-[calc(100vh-4rem)] xl:overflow-y-auto xl:pr-1"
    >
      {/* Ring summary */}
      <div className="glass-panel relative overflow-hidden rounded-3xl p-5">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-20 -right-16 size-48 rounded-full bg-signal-400/[0.1] blur-3xl"
        />
        <div className="relative flex items-center justify-between gap-2">
          <p className="eyebrow text-signal-300">Profile depth</p>
          <span className="inline-flex items-center gap-1.5 font-mono text-[9px] tracking-[0.1em] text-slate-500 uppercase">
            <span aria-hidden="true" className="size-1.5 rounded-full bg-mint-400" />
            Saved data
          </span>
        </div>

        <div className="relative mt-5 flex justify-center">
          <CompletenessRing
            percent={percent}
            completed={completed}
            total={total}
            size="md"
          />
        </div>

        <p className="relative mt-4 text-center text-[13px] leading-5 text-slate-400">
          {completed === total
            ? "Every profile signal is saved. Your compass is fully calibrated."
            : `${total - completed} ${total - completed === 1 ? "signal is" : "signals are"} still open. Completeness reflects saved data only.`}
        </p>

        {nextItem ? (
          <a
            href={`#section-${nextItem.section}`}
            className="glass-inset group relative mt-4 flex items-start gap-3 rounded-2xl p-3.5 transition-all duration-200 hover:border-signal-300/35 hover:bg-signal-300/[0.05]"
          >
            <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-lg border border-signal-300/25 bg-signal-300/[0.08] text-signal-200">
              <Sparkles aria-hidden="true" className="size-3.5" />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block font-mono text-[9px] tracking-[0.14em] text-signal-300 uppercase">
                Next best step
              </span>
              <span className="mt-1 block text-[13px] font-medium text-white">
                {nextItem.label}
              </span>
              <span className="mt-0.5 block text-xs leading-5 text-slate-400">
                {nextItem.hint}
              </span>
            </span>
            <ArrowRight
              aria-hidden="true"
              className="mt-1 size-3.5 shrink-0 text-slate-500 transition group-hover:translate-x-0.5 group-hover:text-signal-200"
            />
          </a>
        ) : (
          <div className="glass-inset relative mt-4 flex items-start gap-3 rounded-2xl border-mint-400/20 bg-mint-400/[0.05] p-3.5">
            <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-lg border border-mint-400/30 bg-mint-400/10 text-mint-300">
              <CircleCheck aria-hidden="true" className="size-4" />
            </span>
            <p className="text-xs leading-5 text-slate-300">
              All 11 signals are set. Your profile now powers search ranking,
              gap analysis, and learning roadmaps.
            </p>
          </div>
        )}
      </div>

      {/* Checklist */}
      <nav aria-label="Profile signal checklist" className="glass-panel rounded-3xl p-5">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-white">Signal checklist</h2>
          <span className="font-mono text-[10px] text-slate-500">
            {completed} / {total}
          </span>
        </div>
        <ul className="mt-3.5 space-y-0.5">
          {items.map((item) => (
            <li key={item.key}>
              <a
                href={`#section-${item.section}`}
                className="group flex items-center gap-2.5 rounded-lg px-2 py-1.5 text-[13px] transition-colors hover:bg-white/[0.04]"
              >
                {item.done ? (
                  <CircleCheck
                    aria-hidden="true"
                    className="size-4 shrink-0 text-mint-300"
                  />
                ) : (
                  <span
                    aria-hidden="true"
                    className="ml-0.5 size-3 shrink-0 rounded-full border border-white/20"
                  />
                )}
                <span
                  className={cn(
                    "min-w-0 flex-1 truncate transition-colors",
                    item.done
                      ? "text-slate-300"
                      : "text-slate-500 group-hover:text-slate-300",
                  )}
                >
                  {item.label}
                </span>
                <span className="sr-only">
                  {item.done ? "saved" : "not set"}
                </span>
              </a>
            </li>
          ))}
        </ul>
        <p className="mt-3.5 border-t border-white/[0.07] pt-3.5 text-[11px] leading-5 text-slate-500">
          Select an item to jump to its section. Each section saves
          independently.
        </p>
      </nav>

      {/* Save status */}
      <div
        className={cn(
          "rounded-3xl border p-4",
          dirtySectionCount > 0
            ? "border-ember-300/25 bg-ember-300/[0.06]"
            : "border-white/[0.07] bg-white/[0.02]",
        )}
      >
        <div className="flex items-start gap-2.5">
          <span
            aria-hidden="true"
            className={cn(
              "mt-1.5 size-2 shrink-0 rounded-full",
              dirtySectionCount > 0
                ? "bg-ember-300 shadow-[0_0_10px_rgba(251,212,109,0.7)]"
                : "bg-mint-400 shadow-[0_0_10px_rgba(61,217,164,0.6)]",
            )}
          />
          <div className="min-w-0">
            <p className="text-[13px] font-medium text-slate-100">
              {dirtySectionCount > 0
                ? `${dirtySectionCount} ${dirtySectionCount === 1 ? "section has" : "sections have"} unsaved edits`
                : "Everything is saved"}
            </p>
            <p className="mt-1 text-xs leading-5 text-slate-400">
              {dirtySectionCount > 0
                ? "Use Save changes in each edited section. Unsaved edits stay on this page only."
                : updatedAt
                  ? `Profile basics last saved ${formatRelativeTime(updatedAt)}.`
                  : "Save any section to start tracking your profile."}
            </p>
          </div>
        </div>
      </div>
    </aside>
  );
}
