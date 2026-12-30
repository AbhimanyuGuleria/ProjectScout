import type { Metadata } from "next";
import Link from "next/link";
import {
  ArrowRight,
  Check,
  CircleCheck,
  Database,
  Gauge,
  Radar,
  Route,
  ShieldCheck,
  Sparkles,
  Telescope,
} from "lucide-react";

import { LandingActions } from "@/components/landing-actions";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { SystemStatus } from "@/components/system-status";
import { TaxonomyOrbit } from "@/components/taxonomy-orbit";
import { buttonClasses } from "@/components/ui/button";

export const metadata: Metadata = {
  title: "ProjectScout — Find the project that fits where you're headed",
  description:
    "ProjectScout helps students choose academic projects with a precise profile, verified sources, explainable matches, and evidence-grounded roadmaps.",
};

const LIVE_NOW = [
  "Account security with cookie sessions",
  "Academic profile builder",
  "Verified source connectors",
  "Ranked project search",
];

const PRINCIPLES = [
  {
    index: "01",
    kicker: "Provenance",
    title: "Every source stays real.",
    body: "Projects will trace back to retrieved records from GitHub, arXiv, and Hugging Face—with attribution, source URLs, and retrieved_at preserved. If it was not retrieved, it will not be shown.",
    icon: ShieldCheck,
    tone: "mint",
    tag: "Non-negotiable",
  },
  {
    index: "02",
    kicker: "Explainability",
    title: "Every match explains itself.",
    body: "Rankings combine transparent weighted signals—semantic similarity, academic fit, constraints, freshness—into deterministic reasons you can inspect, not a black-box guess.",
    icon: Gauge,
    tone: "signal",
    tag: "Deterministic",
  },
  {
    index: "03",
    kicker: "Grounded AI",
    title: "AI points to evidence, never invented links.",
    body: "Generated summaries and roadmaps will validate against strict schemas and cite stored evidence IDs only. Links are resolved from the database—never written by a model.",
    icon: Sparkles,
    tone: "ember",
    tag: "Evidence-linked",
  },
] as const;

const JOURNEY = [
  {
    step: "01",
    status: "Live now",
    live: true,
    title: "Map your academic profile",
    body: "Branch, specialization, skills, interest domains, goals, and real constraints like time, difficulty, and hardware. This becomes the reference point for every ranked match.",
    phase: "Phase 3",
    icon: Radar,
    cta: { href: "/register", label: "Create your profile" },
  },
  {
    step: "02",
    status: "Live now",
    live: true,
    title: "Turn on verified sources",
    body: "Connectors for GitHub, arXiv, and Hugging Face ingest real projects, papers, and datasets with caching, provenance, and deduplication.",
    phase: "Phase 4",
    icon: Database,
    cta: { href: "/workspace", label: "Open workspace" },
  },
  {
    step: "03",
    status: "Live now",
    live: true,
    title: "Search and explain matches",
    body: "Hybrid semantic and keyword retrieval finds candidates, transparent weighted scoring explains each fit, and comparison matrices weigh shortlisted options side by side.",
    phase: "Phases 5-6",
    icon: Telescope,
    cta: { href: "/workspace/search", label: "Search projects" },
  },
  {
    step: "04",
    status: "Live now",
    live: true,
    title: "Plan the build",
    body: "See the gap between where you are and what a project needs, then generate an evidence-grounded learning roadmap you can actually follow.",
    phase: "Phases 7-8",
    icon: Route,
    cta: { href: "/workspace/roadmaps", label: "Open roadmaps" },
  },
] as const;

const TONE_STYLES = {
  mint: {
    icon: "border-mint-400/25 bg-mint-400/[0.08] text-mint-300",
    glow: "bg-mint-400/10",
    chip: "border-mint-400/25 bg-mint-400/[0.07] text-mint-300",
  },
  signal: {
    icon: "border-signal-300/25 bg-signal-300/[0.08] text-signal-200",
    glow: "bg-signal-400/10",
    chip: "border-signal-300/25 bg-signal-300/[0.07] text-signal-200",
  },
  ember: {
    icon: "border-ember-300/25 bg-ember-300/[0.08] text-ember-200",
    glow: "bg-ember-400/10",
    chip: "border-ember-300/25 bg-ember-300/[0.07] text-ember-200",
  },
} as const;

function HeroBackdrop() {
  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0 -z-10 overflow-hidden">
      <div className="bg-grid absolute inset-0 opacity-70 [mask-image:radial-gradient(75%_65%_at_50%_25%,black,transparent)]" />
      <div className="absolute -top-48 left-[8%] size-[34rem] rounded-full bg-signal-400/[0.1] blur-[110px]" />
      <div className="absolute -top-32 right-[4%] size-[30rem] rounded-full bg-orbit-500/[0.13] blur-[110px]" />
      <div className="absolute top-[32rem] left-1/2 h-72 w-[46rem] -translate-x-1/2 rounded-full bg-mint-400/[0.045] blur-[100px]" />
      <svg
        viewBox="0 0 1440 900"
        fill="none"
        preserveAspectRatio="xMidYMin slice"
        className="absolute inset-x-0 top-0 h-[900px] w-full opacity-50"
      >
        <circle cx="1120" cy="330" r="430" stroke="white" strokeOpacity="0.045" />
        <circle
          cx="1120"
          cy="330"
          r="560"
          stroke="white"
          strokeOpacity="0.035"
          strokeDasharray="3 12"
        />
        <circle cx="140" cy="210" r="310" stroke="#75e8f7" strokeOpacity="0.05" />
        <path d="M0 760C330 680 600 840 960 700s480-160 480-160" stroke="#75e8f7" strokeOpacity="0.06" />
      </svg>
    </div>
  );
}

export default function HomePage() {
  return (
    <div className="relative isolate">
      <a
        href="#main"
        className="sr-only z-[100] rounded-full bg-signal-300 px-4 py-2 text-sm font-semibold text-ink-950 focus:not-sr-only focus:fixed focus:top-4 focus:left-4"
      >
        Skip to content
      </a>
      <SiteHeader />

      <main id="main">
        {/* Hero */}
        <section className="relative overflow-hidden">
          <HeroBackdrop />
          <div className="mx-auto grid w-full max-w-7xl items-center gap-12 px-5 pt-12 pb-16 sm:px-8 lg:grid-cols-[1.02fr_0.98fr] lg:gap-14 lg:pt-20 lg:pb-24 xl:gap-16">
            <div className="relative z-10">
              <div className="inline-flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-full border border-white/10 bg-white/[0.035] py-1.5 pr-3.5 pl-2 font-mono text-[10px] tracking-[0.13em] text-slate-300 uppercase shadow-[inset_0_1px_0_rgba(255,255,255,0.06)] backdrop-blur-md sm:text-[11px]">
                <span className="inline-flex items-center gap-1.5 rounded-full border border-mint-400/25 bg-mint-400/[0.09] px-2 py-0.5 text-mint-300">
                  <span className="relative flex size-1.5">
                    <span className="absolute inline-flex size-full animate-ping rounded-full bg-mint-400 opacity-70" />
                    <span className="relative inline-flex size-1.5 rounded-full bg-mint-400" />
                  </span>
                  Workspace live
                </span>
                <span>Phase 11 of 11</span>
              </div>

              <h1 className="balance mt-7 text-[2.65rem] leading-[1.02] font-semibold tracking-[-0.045em] text-white sm:text-6xl xl:text-[4.4rem]">
                Find the project that fits{" "}
                <span className="text-gradient">where you&apos;re headed.</span>
              </h1>

              <p className="pretty mt-6 max-w-xl text-base leading-7 text-slate-300 sm:text-[17px] sm:leading-8">
                ProjectScout turns scattered academic ideas into a clear next
                step—starting with a precise profile, then verified sources and
                explainable ranked search, toward evidence-grounded roadmaps.
              </p>

              <div className="mt-8">
                <LandingActions />
              </div>

              <ul className="mt-8 flex flex-wrap gap-x-5 gap-y-2.5 text-[13px] text-slate-400">
                {LIVE_NOW.map((item) => (
                  <li key={item} className="flex items-center gap-2">
                    <span className="grid size-4 place-items-center rounded-full border border-mint-400/25 bg-mint-400/10 text-mint-300">
                      <Check aria-hidden="true" className="size-2.5" />
                    </span>
                    {item}
                  </li>
                ))}
              </ul>
            </div>

            <div className="relative z-10">
              <div
                aria-hidden="true"
                className="absolute -inset-6 -z-10 rounded-[2.75rem] bg-gradient-to-br from-signal-400/10 via-transparent to-orbit-500/10 blur-2xl"
              />
              <TaxonomyOrbit />
            </div>
          </div>
        </section>

        {/* Provenance rule */}
        <section
          aria-label="Separation of data types"
          className="border-y border-white/[0.065] bg-ink-950/45"
        >
          <div className="mx-auto flex w-full max-w-7xl flex-col gap-4 px-5 py-5 sm:px-8 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex items-start gap-3 lg:items-center">
              <p className="eyebrow shrink-0 pt-0.5 text-signal-300 lg:pt-0">
                One rule above all
              </p>
              <p className="max-w-xl text-[13px] leading-5 text-slate-400">
                Source facts, heuristic scores, and AI guidance stay separate—so
                you always know what came from where.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              {[
                { label: "Source facts", dot: "bg-mint-400" },
                { label: "Deterministic scores", dot: "bg-signal-300" },
                { label: "AI guidance", dot: "bg-ember-300" },
              ].map((item) => (
                <span
                  key={item.label}
                  className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.03] px-3 py-1.5 text-xs text-slate-300"
                >
                  <span
                    aria-hidden="true"
                    className={`size-1.5 rounded-full ${item.dot}`}
                  />
                  {item.label}
                </span>
              ))}
            </div>
          </div>
        </section>

        {/* Principles */}
        <section id="principles" className="relative scroll-mt-24 py-20 sm:py-28">
          <div className="mx-auto w-full max-w-7xl px-5 sm:px-8">
            <div className="grid gap-6 lg:grid-cols-[0.9fr_1.1fr] lg:items-end">
              <div>
                <p className="eyebrow text-signal-300">Why ProjectScout</p>
                <h2 className="balance mt-4 text-3xl font-semibold tracking-[-0.035em] text-white sm:text-4xl lg:text-[2.75rem] lg:leading-[1.08]">
                  Built so you can{" "}
                  <span className="text-gradient-mint">trust the signal.</span>
                </h2>
              </div>
              <p className="pretty max-w-xl text-[15px] leading-7 text-slate-400 lg:justify-self-end">
                Generic search gives you tabs. A generic chatbot gives you
                confident guesses. ProjectScout is designed around a stricter
                contract: real provenance, visible reasoning, and zero invented
                sources.
              </p>
            </div>

            <div className="mt-12 grid gap-5 lg:grid-cols-3">
              {PRINCIPLES.map((principle) => {
                const tone = TONE_STYLES[principle.tone];
                const Icon = principle.icon;
                return (
                  <article
                    key={principle.index}
                    className="glass-panel group relative overflow-hidden rounded-[1.75rem] p-6 transition-all duration-300 hover:-translate-y-1 hover:border-white/15 sm:p-7"
                  >
                    <div
                      aria-hidden="true"
                      className={`pointer-events-none absolute -top-20 -right-16 size-48 rounded-full ${tone.glow} blur-3xl transition-opacity duration-300 group-hover:opacity-100`}
                    />
                    <div className="relative flex items-start justify-between">
                      <span
                        className={`grid size-11 place-items-center rounded-2xl border ${tone.icon}`}
                      >
                        <Icon aria-hidden="true" className="size-5" />
                      </span>
                      <span className="font-mono text-[11px] tracking-[0.16em] text-slate-500">
                        {principle.index} / {principle.kicker.toUpperCase()}
                      </span>
                    </div>
                    <h3 className="relative mt-7 text-xl font-semibold tracking-[-0.025em] text-white">
                      {principle.title}
                    </h3>
                    <p className="relative mt-3 text-sm leading-6.5 text-slate-400">
                      {principle.body}
                    </p>
                    <div className="relative mt-6 pt-5">
                      <div className="hairline absolute inset-x-0 top-0 opacity-50" />
                      <span
                        className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono text-[10px] tracking-[0.1em] uppercase ${tone.chip}`}
                      >
                        <CircleCheck aria-hidden="true" className="size-3" />
                        {principle.tag}
                      </span>
                    </div>
                  </article>
                );
              })}
            </div>
          </div>
        </section>

        {/* Journey */}
        <section id="journey" className="relative scroll-mt-24 pb-20 sm:pb-28">
          <div className="mx-auto w-full max-w-7xl px-5 sm:px-8">
            <div className="glass-panel relative overflow-hidden rounded-[2.25rem] p-6 sm:p-10 lg:p-12">
              <div
                aria-hidden="true"
                className="bg-dots pointer-events-none absolute inset-0 opacity-40 [mask-image:linear-gradient(to_bottom_right,black,transparent_60%)]"
              />
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -top-36 -left-24 size-96 rounded-full bg-signal-400/[0.09] blur-[100px]"
              />
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -right-24 -bottom-36 size-96 rounded-full bg-orbit-500/[0.1] blur-[100px]"
              />

              <div className="relative grid gap-10 lg:grid-cols-[0.82fr_1.18fr] lg:gap-14">
                <div className="lg:sticky lg:top-28 lg:self-start">
                  <p className="eyebrow text-signal-300">The journey</p>
                  <h2 className="balance mt-4 text-3xl font-semibold tracking-[-0.035em] text-white sm:text-4xl lg:leading-[1.1]">
                    From scattered ideas to a project you can defend.
                  </h2>
                  <p className="pretty mt-5 max-w-md text-[15px] leading-7 text-slate-400">
                    Each phase unlocks a real capability—no placeholder results,
                    no mock projects. Here is exactly where the product stands
                    today and what comes next.
                  </p>

                  <div className="mt-8 rounded-2xl border border-white/[0.08] bg-ink-950/50 p-4">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium text-slate-200">Delivery roadmap</span>
                      <span className="font-mono text-[11px] text-signal-300">5 / 11 shipped</span>
                    </div>
                    <div
                      className="mt-3 grid grid-cols-11 gap-1.5"
                      role="img"
                      aria-label="5 of 11 phases shipped"
                    >
                      {Array.from({ length: 11 }, (_, index) => (
                        <span
                          key={index}
                          className={
                            index < 5
                              ? "h-1.5 rounded-full bg-gradient-to-r from-signal-300 to-mint-300 shadow-[0_0_12px_rgba(56,212,238,0.45)]"
                              : "h-1.5 rounded-full bg-white/10"
                          }
                        />
                      ))}
                    </div>
                    <div className="mt-4 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-slate-500">
                      <span>01 Foundation</span>
                      <span>02 Backend</span>
                      <span>03 Workspace</span>
                      <span>04 Ingestion</span>
                      <span className="text-signal-300">05 Ranked search</span>
                      <span>06–11 Ahead</span>
                    </div>
                  </div>

                  <div className="mt-7">
                    <LandingActions compact />
                  </div>
                </div>

                <ol className="relative space-y-4">
                  <div
                    aria-hidden="true"
                    className="absolute top-10 bottom-10 left-[2.15rem] hidden w-px bg-gradient-to-b from-mint-400/50 via-white/10 to-transparent sm:block"
                  />
                  {JOURNEY.map((item) => {
                    const Icon = item.icon;
                    return (
                      <li
                        key={item.step}
                        className={`relative rounded-[1.4rem] border p-5 transition-colors sm:pl-6 ${
                          item.live
                            ? "border-signal-300/25 bg-gradient-to-br from-signal-300/[0.09] via-white/[0.025] to-transparent shadow-[0_20px_60px_-32px_rgba(56,212,238,0.5)]"
                            : "border-white/[0.07] bg-ink-950/35"
                        }`}
                      >
                        <div className="flex flex-col gap-4 sm:flex-row sm:items-start">
                          <span
                            className={`grid size-12 shrink-0 place-items-center rounded-2xl border ${
                              item.live
                                ? "border-signal-300/35 bg-signal-300/15 text-signal-100"
                                : "border-white/10 bg-white/[0.03] text-slate-400"
                            }`}
                          >
                            <Icon aria-hidden="true" className="size-5" />
                          </span>
                          <div className="min-w-0 flex-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-mono text-[10px] tracking-[0.16em] text-slate-500">
                                STEP {item.step}
                              </span>
                              <span
                                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-medium tracking-[0.1em] uppercase ${
                                  item.live
                                    ? "border-mint-400/30 bg-mint-400/10 text-mint-300"
                                    : "border-white/10 bg-white/[0.03] text-slate-400"
                                }`}
                              >
                                {item.live ? (
                                  <span className="relative flex size-1.5">
                                    <span className="absolute inline-flex size-full animate-ping rounded-full bg-mint-400 opacity-70" />
                                    <span className="relative inline-flex size-1.5 rounded-full bg-mint-400" />
                                  </span>
                                ) : null}
                                {item.status} · {item.phase}
                              </span>
                            </div>
                            <h3
                              className={`mt-2.5 text-lg font-semibold tracking-[-0.02em] ${
                                item.live ? "text-white" : "text-slate-200"
                              }`}
                            >
                              {item.title}
                            </h3>
                            <p className="mt-2 text-sm leading-6 text-slate-400">
                              {item.body}
                            </p>
                            {item.live && item.cta ? (
                              <Link
                                href={item.cta.href}
                                className="mt-4 inline-flex items-center gap-1.5 text-[13px] font-medium text-signal-200 transition hover:text-white"
                              >
                                {item.cta.label}
                                <ArrowRight aria-hidden="true" className="size-3.5" />
                              </Link>
                            ) : (
                              <p className="mt-3 font-mono text-[10px] tracking-[0.1em] text-slate-600 uppercase">
                                Planned · not available yet
                              </p>
                            )}
                          </div>
                        </div>
                      </li>
                    );
                  })}
                </ol>
              </div>
            </div>
          </div>
        </section>

        {/* Live status */}
        <section id="status" className="relative scroll-mt-24 pb-20 sm:pb-28">
          <div className="mx-auto grid w-full max-w-7xl gap-8 px-5 sm:px-8 lg:grid-cols-[0.8fr_1.2fr] lg:gap-12">
            <div>
              <p className="eyebrow text-signal-300">No black boxes</p>
              <h2 className="balance mt-4 text-3xl font-semibold tracking-[-0.035em] text-white sm:text-4xl">
                Even the status panel is live.
              </h2>
              <p className="pretty mt-5 max-w-md text-[15px] leading-7 text-slate-400">
                This page calls the same-origin API proxy in real time. You can
                watch the web app, FastAPI process, and PostgreSQL + pgvector
                readiness for yourself.
              </p>
              <div className="mt-7 flex flex-wrap gap-2.5">
                <Link
                  href="/register"
                  className={buttonClasses({ variant: "secondary", size: "md" })}
                >
                  Create your profile
                  <ArrowRight aria-hidden="true" className="size-4" />
                </Link>
              </div>
            </div>
            <SystemStatus />
          </div>
        </section>

        {/* Final CTA */}
        <section className="relative pb-24 sm:pb-32">
          <div className="mx-auto w-full max-w-7xl px-5 sm:px-8">
            <div className="glass-panel relative overflow-hidden rounded-[2.5rem] px-6 py-12 text-center sm:px-12 sm:py-16">
              <div
                aria-hidden="true"
                className="bg-grid pointer-events-none absolute inset-0 opacity-50 [mask-image:radial-gradient(60%_70%_at_50%_50%,black,transparent)]"
              />
              <div
                aria-hidden="true"
                className="pointer-events-none absolute top-1/2 left-1/2 size-[36rem] -translate-x-1/2 -translate-y-1/2 rounded-full bg-signal-400/[0.1] blur-[100px]"
              />
              <svg
                aria-hidden="true"
                viewBox="0 0 600 300"
                fill="none"
                className="pointer-events-none absolute top-1/2 left-1/2 h-[300px] w-[600px] max-w-none -translate-x-1/2 -translate-y-1/2 opacity-50"
              >
                <circle cx="300" cy="150" r="94" stroke="#75e8f7" strokeOpacity="0.14" />
                <circle
                  cx="300"
                  cy="150"
                  r="140"
                  stroke="white"
                  strokeOpacity="0.08"
                  strokeDasharray="2 8"
                />
                <circle cx="300" cy="150" r="190" stroke="#b4bdfc" strokeOpacity="0.08" />
              </svg>

              <div className="relative mx-auto max-w-2xl">
                <p className="eyebrow text-signal-300">Start with a clearer signal</p>
                <h2 className="balance mt-4 text-3xl font-semibold tracking-[-0.04em] text-white sm:text-5xl sm:leading-[1.06]">
                  Your next project deserves{" "}
                  <span className="text-gradient">a better starting point.</span>
                </h2>
                <p className="pretty mx-auto mt-5 max-w-xl text-[15px] leading-7 text-slate-300">
                  Create your account, map your academic profile, and be ready
                  the moment verified project discovery switches on.
                </p>
                <div className="mt-8 flex justify-center">
                  <LandingActions />
                </div>
                <p className="mt-5 text-xs text-slate-500">
                  Every profile field stays editable. No credit card required.
                </p>
              </div>
            </div>
          </div>
        </section>
      </main>

      <SiteFooter />
    </div>
  );
}
