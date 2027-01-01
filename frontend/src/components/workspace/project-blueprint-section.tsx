"use client";

import {
  AlertTriangle,
  Compass,
  Hammer,
  Lightbulb,
  RefreshCw,
  Rocket,
  Sparkles,
  TrendingUp,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import type { ProjectImprovement } from "@/lib/types";
import { AI_OFFLINE_MESSAGE, type AiStatusState } from "@/lib/use-ai-status";

function splitLabeledPoint(text: string): { label: string | null; body: string } {
  const colonIdx = text.indexOf(":");
  if (colonIdx > 2 && colonIdx <= 42 && colonIdx < text.length - 4) {
    return {
      label: text.slice(0, colonIdx).trim(),
      body: text.slice(colonIdx + 1).trim(),
    };
  }
  return { label: null, body: text };
}

function BlueprintPreviewCard({
  icon,
  title,
  description,
}: {
  icon: React.ReactNode;
  title: string;
  description: string;
}) {
  return (
    <div className="glass-inset rounded-2xl p-4">
      <span className="grid size-8 place-items-center rounded-lg border border-white/10 bg-white/[0.04] text-signal-300">
        {icon}
      </span>
      <h3 className="mt-3 text-[13px] font-semibold text-white">{title}</h3>
      <p className="mt-1 text-xs leading-5 text-slate-400">{description}</p>
    </div>
  );
}

export function ProjectBlueprintSection({
  aiStatus,
  improvement,
  improving,
  improveError,
  onGenerate,
}: {
  aiStatus: AiStatusState;
  improvement: ProjectImprovement | null;
  improving: boolean;
  improveError: string | null;
  onGenerate: (refresh: boolean) => void;
}) {
  const content = improvement?.content ?? null;
  const gaps = content?.what_it_lacks ?? [];
  const steps = content?.build_your_own ?? [];
  const related = content?.related_project_ideas ?? [];
  const standoutTip = content?.standout_tip?.trim() ?? "";

  return (
    <section
      aria-labelledby="build-blueprint-title"
      className="glass-panel relative overflow-hidden rounded-[1.75rem] border border-signal-300/20 p-6 sm:p-7"
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-28 -right-20 size-72 rounded-full bg-signal-400/[0.11] blur-3xl"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -bottom-28 -left-16 size-64 rounded-full bg-orbit-400/[0.09] blur-3xl"
      />

      <div className="relative flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-start gap-3.5">
          <span className="grid size-10 shrink-0 place-items-center rounded-2xl border border-signal-300/30 bg-signal-300/[0.12] text-signal-200">
            <Rocket aria-hidden="true" className="size-5" />
          </span>
          <div>
            <p className="eyebrow text-signal-300">Main product blueprint</p>
            <h2
              id="build-blueprint-title"
              className="mt-1 text-xl font-semibold tracking-[-0.025em] text-white sm:text-2xl"
            >
              Build your own better version
            </h2>
            <p className="mt-1 max-w-2xl text-[13px] leading-5 text-slate-300">
              See what this project lacks, how to beat the baseline, a
              step-by-step plan to build your own, and similar fields you can
              pivot into.
            </p>
          </div>
        </div>

        {aiStatus.loading ? (
          <span className="text-xs text-slate-500">Checking AI…</span>
        ) : aiStatus.available ? (
          <div className="flex items-center gap-2">
            {improvement ? (
              <Button
                variant="secondary"
                size="sm"
                loading={improving}
                loadingLabel="Rebuilding…"
                onClick={() => onGenerate(true)}
              >
                <RefreshCw aria-hidden="true" className="size-3.5" />
                Regenerate
              </Button>
            ) : (
              <Button
                variant="primary"
                size="md"
                loading={improving}
                loadingLabel="Building blueprint…"
                onClick={() => onGenerate(false)}
              >
                <Sparkles aria-hidden="true" className="size-4" />
                Generate build blueprint
              </Button>
            )}
          </div>
        ) : null}
      </div>

      <div className="relative mt-5">
        {aiStatus.loading ? (
          <p className="text-sm text-slate-400">
            Checking whether AI blueprints are ready…
          </p>
        ) : !aiStatus.available ? (
          <p className="rounded-2xl border border-white/[0.07] bg-white/[0.02] p-4 text-sm leading-6 text-slate-400">
            {aiStatus.message ?? AI_OFFLINE_MESSAGE}
          </p>
        ) : improveError ? (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-ember-300/25 bg-ember-300/[0.07] p-4 text-sm leading-6 text-ember-100"
          >
            <span>{improveError}</span>
            <Button
              variant="secondary"
              size="sm"
              loading={improving}
              onClick={() => onGenerate(true)}
            >
              Try again
            </Button>
          </div>
        ) : content ? (
          <div className="space-y-6">
            <div className="rounded-2xl border border-white/[0.08] bg-ink-950/45 p-4 sm:p-5">
              <p className="pretty text-[15px] leading-6 text-slate-100">
                {content.overview}
              </p>
              {standoutTip ? (
                <div className="mt-3.5 flex items-start gap-2.5 rounded-xl border border-signal-300/25 bg-signal-300/[0.07] px-3.5 py-2.5">
                  <Lightbulb
                    aria-hidden="true"
                    className="mt-0.5 size-4 shrink-0 text-signal-200"
                  />
                  <p className="text-[13px] leading-5 text-signal-100">
                    <span className="font-semibold text-signal-200">
                      Standout angle:{" "}
                    </span>
                    {standoutTip}
                  </p>
                </div>
              ) : null}
            </div>

            <div className="grid gap-5 lg:grid-cols-2">
              {gaps.length > 0 ? (
                <div className="space-y-3">
                  <div className="flex items-center gap-2">
                    <AlertTriangle
                      aria-hidden="true"
                      className="size-4 text-ember-300"
                    />
                    <h3 className="text-sm font-semibold text-white">
                      What this project lacks
                    </h3>
                  </div>
                  <ul className="space-y-2.5">
                    {gaps.map((gap) => (
                      <li
                        key={`${gap.title}-${gap.detail}`}
                        className="rounded-2xl border border-ember-300/15 bg-ember-300/[0.045] p-3.5"
                      >
                        <p className="text-[13px] font-semibold text-ember-200">
                          {gap.title}
                        </p>
                        <p className="mt-1 text-[13px] leading-5 text-slate-300">
                          {gap.detail}
                        </p>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}

              <div className="space-y-3">
                <div className="flex items-center gap-2">
                  <TrendingUp
                    aria-hidden="true"
                    className="size-4 text-signal-300"
                  />
                  <h3 className="text-sm font-semibold text-white">
                    How to make yours better
                  </h3>
                </div>
                <ul className="space-y-2.5">
                  {content.improvements.map((item) => {
                    const { label, body } = splitLabeledPoint(item);
                    return (
                      <li
                        key={item}
                        className="rounded-2xl border border-signal-300/15 bg-signal-300/[0.04] p-3.5 text-[13px] leading-5 text-slate-300"
                      >
                        {label ? (
                          <>
                            <span className="font-semibold text-signal-200">
                              {label}:{" "}
                            </span>
                            {body}
                          </>
                        ) : (
                          body
                        )}
                      </li>
                    );
                  })}
                </ul>
              </div>
            </div>

            {steps.length > 0 ? (
              <div className="border-t border-white/[0.07] pt-6">
                <div className="flex items-center gap-2">
                  <Hammer
                    aria-hidden="true"
                    className="size-4 text-mint-300"
                  />
                  <h3 className="text-sm font-semibold text-white">
                    Step-by-step: build your own version
                  </h3>
                </div>
                <ol className="mt-3.5 grid gap-3 md:grid-cols-2">
                  {steps.map((phase, index) => (
                    <li
                      key={`${phase.step}-${index}`}
                      className="glass-inset flex gap-3.5 rounded-2xl p-4"
                    >
                      <span className="grid size-8 shrink-0 place-items-center rounded-xl border border-mint-300/25 bg-mint-300/[0.09] font-mono text-xs font-semibold text-mint-200">
                        {String(index + 1).padStart(2, "0")}
                      </span>
                      <div className="min-w-0">
                        <p className="text-[13px] font-semibold text-white">
                          {phase.step}
                        </p>
                        <p className="mt-1 text-[13px] leading-5 text-slate-300">
                          {phase.deliverable}
                        </p>
                        {phase.tip ? (
                          <p className="mt-1.5 text-xs leading-5 text-slate-400">
                            <span className="font-medium text-mint-300">
                              Tip:{" "}
                            </span>
                            {phase.tip}
                          </p>
                        ) : null}
                      </div>
                    </li>
                  ))}
                </ol>
              </div>
            ) : null}

            {related.length > 0 ? (
              <div className="border-t border-white/[0.07] pt-6">
                <div className="flex items-center gap-2">
                  <Compass
                    aria-hidden="true"
                    className="size-4 text-orbit-300"
                  />
                  <h3 className="text-sm font-semibold text-white">
                    Similar fields you can build this into
                  </h3>
                </div>
                <p className="mt-1 text-xs leading-5 text-slate-400">
                  Original spin-off project concepts using the same core
                  architecture in adjacent domains.
                </p>
                <div className="mt-3.5 grid gap-3 md:grid-cols-2">
                  {related.map((idea) => (
                    <article
                      key={`${idea.field}-${idea.title}`}
                      className="rounded-2xl border border-orbit-300/20 bg-orbit-300/[0.05] p-4"
                    >
                      <span className="inline-flex rounded-full border border-orbit-300/25 bg-orbit-300/[0.1] px-2.5 py-0.5 text-[10px] font-semibold tracking-wide text-orbit-200 uppercase">
                        {idea.field}
                      </span>
                      <h4 className="mt-2.5 text-sm font-semibold text-white">
                        {idea.title}
                      </h4>
                      <p className="mt-1 text-[13px] leading-5 text-slate-300">
                        {idea.pitch}
                      </p>
                      <p className="mt-2 border-t border-white/[0.06] pt-2 text-xs leading-5 text-slate-400">
                        <span className="font-medium text-orbit-200">
                          What changes:{" "}
                        </span>
                        {idea.twist}
                      </p>
                    </article>
                  ))}
                </div>
              </div>
            ) : null}

            <div className="grid gap-5 border-t border-white/[0.07] pt-5 md:grid-cols-[1.2fr_0.8fr]">
              {content.suggested_features.length > 0 ? (
                <div>
                  <h3 className="text-sm font-semibold text-white">
                    Standout features to add
                  </h3>
                  <ul className="mt-2.5 space-y-2 text-[13px] leading-5 text-slate-300">
                    {content.suggested_features.map((item) => {
                      const { label, body } = splitLabeledPoint(item);
                      return (
                        <li key={item} className="flex gap-2">
                          <span
                            aria-hidden="true"
                            className="mt-2 size-1.5 shrink-0 rounded-full bg-signal-300"
                          />
                          <span>
                            {label ? (
                              <>
                                <span className="font-semibold text-slate-100">
                                  {label}:{" "}
                                </span>
                                {body}
                              </>
                            ) : (
                              body
                            )}
                          </span>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              ) : null}

              {content.suggested_technologies.length > 0 ? (
                <div>
                  <h3 className="text-sm font-semibold text-white">
                    Recommended stack
                  </h3>
                  <ul className="mt-2.5 flex flex-wrap gap-1.5">
                    {content.suggested_technologies.map((tech) => (
                      <li
                        key={tech}
                        className="rounded-full border border-orbit-300/25 bg-orbit-300/[0.08] px-2.5 py-1 text-[11px] font-medium text-orbit-200"
                      >
                        {tech}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>

            <p className="text-[11px] leading-5 text-slate-500">
              AI-generated build blueprint grounded in the stored listing
              {improvement?.model ? ` (${improvement.model})` : ""} and your
              saved profile when filled in. Verify original source details
              below before starting.
            </p>
          </div>
        ) : (
          <div className="grid gap-3 md:grid-cols-3">
            <BlueprintPreviewCard
              icon={<AlertTriangle aria-hidden="true" className="size-4 text-ember-300" />}
              title="What it lacks & upgrades"
              description="Spot weak spots in the baseline listing and concrete ways to engineer a sharper version."
            />
            <BlueprintPreviewCard
              icon={<Hammer aria-hidden="true" className="size-4 text-mint-300" />}
              title="Step-by-step build plan"
              description="Get an ordered blueprint tailored to your skills, time, and hardware so you can actually ship it."
            />
            <BlueprintPreviewCard
              icon={<Compass aria-hidden="true" className="size-4 text-orbit-300" />}
              title="Similar fields & spin-offs"
              description="Turn this architecture into original project ideas in adjacent domains like EdTech, FinTech, or Health."
            />
          </div>
        )}
      </div>
    </section>
  );
}
