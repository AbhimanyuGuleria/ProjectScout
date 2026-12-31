import type { Metadata } from "next";
import Link from "next/link";
import {
  ArrowRight,
  Check,
  CircleCheck,
  Clock,
  Code,
  Compass,
  Layers,
  Route,
  Search,
  ShieldCheck,
  Sparkles,
} from "lucide-react";

import { LandingActions } from "@/components/landing-actions";
import { NlSearchBox } from "@/components/nl-search-box";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { TaxonomyOrbit } from "@/components/taxonomy-orbit";
import { EXAMPLE_SEARCH_SENTENCE } from "@/lib/nl-search";

export const metadata: Metadata = {
  title: "ProjectScout — Find the project that fits where you're headed",
  description:
    "Describe the project you want in your own words. ProjectScout searches GitHub, arXiv, and Hugging Face, matches real projects to your skills and goals, and explains why each one fits.",
};

const HERO_POINTS = [
  "Real projects from GitHub, arXiv, and Hugging Face",
  "Matched to your course, skills, time, and goals",
  "Every result explains why it fits you",
];

const PRINCIPLES = [
  {
    index: "01",
    kicker: "Real sources",
    title: "Every project links back to where it came from.",
    body: "We show projects, papers, and datasets pulled from GitHub, arXiv, and Hugging Face. Every link opens the original page. Nothing is made up.",
    icon: ShieldCheck,
    tone: "mint",
    tag: "Original links",
  },
  {
    index: "02",
    kicker: "Clear matches",
    title: "Every result tells you why it fits.",
    body: "Matches are based on your skills, topic, time, and goals. Each result lists the reasons in plain words so you can judge the fit yourself.",
    icon: Compass,
    tone: "signal",
    tag: "Simple reasons",
  },
  {
    index: "03",
    kicker: "Optional AI",
    title: "AI ideas are optional and checked.",
    body: "When AI is switched on, it suggests improvements based only on the project details we already have. Links always come from the original sources.",
    icon: Sparkles,
    tone: "ember",
    tag: "Based on stored details",
  },
] as const;

const JOURNEY = [
  {
    step: "01",
    title: "Describe what you want",
    body: "Type a sentence like “I’m a CSE student. I know Python and want an intermediate AI project related to healthcare, software-only.”",
    icon: Search,
    cta: { href: "/workspace/search", label: "Try a search" },
  },
  {
    step: "02",
    title: "We search live sources",
    body: "ProjectScout searches GitHub, arXiv, and Hugging Face, then shows ranked projects with a short explanation of why each one matches you.",
    icon: Layers,
    cta: { href: "/workspace/search", label: "Find projects" },
  },
  {
    step: "03",
    title: "Compare and save your shortlist",
    body: "Open any project to see what it does, the technologies used, the estimated difficulty and time, and links to related papers or datasets. Save the ones you like and compare them side by side.",
    icon: CircleCheck,
    cta: { href: "/workspace/saved", label: "Open saved projects" },
  },
  {
    step: "04",
    title: "Plan what to learn next",
    body: "See which skills you already have and which ones a project needs. Get a step-by-step learning roadmap with estimated time based on your weekly hours.",
    icon: Route,
    cta: { href: "/workspace/roadmaps", label: "Open learning plans" },
  },
] as const;

const EXAMPLE_CHIPS = [
  { label: "Branch", value: "CSE" },
  { label: "Skills", value: "Python" },
  { label: "Difficulty", value: "Intermediate" },
  { label: "Topic", value: "AI" },
  { label: "Topic", value: "Healthcare" },
  { label: "Hardware", value: "Software-only" },
];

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
    <div
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 -z-10 overflow-hidden"
    >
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
        <path
          d="M0 760C330 680 600 840 960 700s480-160 480-160"
          stroke="#75e8f7"
          strokeOpacity="0.06"
        />
      </svg>
    </div>
  );
}

function ExampleIntentCard() {
  return (
    <div className="glass-panel relative overflow-hidden rounded-[2rem] p-5 sm:p-6">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-24 -right-16 size-64 rounded-full bg-signal-400/[0.1] blur-3xl"
      />
      <div className="relative">
        <p className="eyebrow text-signal-300">Example</p>
        <p className="mt-3 text-sm leading-6 text-slate-200">
          “{EXAMPLE_SEARCH_SENTENCE}”
        </p>
        <div className="mt-5 border-t border-white/[0.07] pt-4">
          <p className="text-[11px] font-medium tracking-wide text-slate-400 uppercase">
            We pick out these details
          </p>
          <ul className="mt-3 flex flex-wrap gap-2">
            {EXAMPLE_CHIPS.map((chip) => (
              <li
                key={`${chip.label}-${chip.value}`}
                className="inline-flex items-center gap-1.5 rounded-full border border-signal-300/25 bg-signal-300/[0.08] py-1 pr-2.5 pl-2 text-[11px]"
              >
                <span className="text-slate-400">{chip.label}</span>
                <span className="font-medium text-signal-100">
                  {chip.value}
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs leading-5 text-slate-500">
            You can remove or change any of these before searching.
          </p>
        </div>
        <ul className="mt-5 grid gap-2.5 border-t border-white/[0.07] pt-4 text-[13px] text-slate-300 sm:grid-cols-2">
          <li className="flex items-center gap-2">
            <Code aria-hidden="true" className="size-3.5 text-signal-300" />
            Technologies listed
          </li>
          <li className="flex items-center gap-2">
            <Clock aria-hidden="true" className="size-3.5 text-orbit-300" />
            Difficulty and time estimate
          </li>
          <li className="flex items-center gap-2">
            <ShieldCheck
              aria-hidden="true"
              className="size-3.5 text-mint-300"
            />
            Links to sources and papers
          </li>
          <li className="flex items-center gap-2">
            <Sparkles aria-hidden="true" className="size-3.5 text-ember-300" />
            Optional ideas to improve it
          </li>
        </ul>
      </div>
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
              <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.035] px-3 py-1.5 text-[11px] font-medium text-slate-300 shadow-[inset_0_1px_0_rgba(255,255,255,0.06)] backdrop-blur-md">
                <span className="size-1.5 rounded-full bg-mint-300" />
                Real projects from GitHub, arXiv, and Hugging Face
              </span>

              <h1 className="balance mt-6 text-[2.65rem] leading-[1.02] font-semibold tracking-[-0.045em] text-white sm:text-6xl xl:text-[4.25rem]">
                Find the project that fits{" "}
                <span className="text-gradient">where you&apos;re headed.</span>
              </h1>

              <p className="pretty mt-6 max-w-xl text-base leading-7 text-slate-300 sm:text-[17px] sm:leading-8">
                Tell us what you study, what you know, and what kind of project
                you want. We search live sources, match real projects to your
                words, and explain why each one fits.
              </p>

              <div className="mt-7">
                <NlSearchBox />
              </div>

              <div className="mt-6">
                <LandingActions />
              </div>

              <ul className="mt-7 flex flex-wrap gap-x-5 gap-y-2.5 text-[13px] text-slate-400">
                {HERO_POINTS.map((item) => (
                  <li key={item} className="flex items-center gap-2">
                    <span className="grid size-4 shrink-0 place-items-center rounded-full border border-mint-400/25 bg-mint-400/10 text-mint-300">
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
              <ExampleIntentCard />
            </div>
          </div>
        </section>

        {/* Plain promise band */}
        <section
          aria-label="What you can expect"
          className="border-y border-white/[0.065] bg-ink-950/45"
        >
          <div className="mx-auto flex w-full max-w-7xl flex-col gap-4 px-5 py-5 sm:px-8 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex items-start gap-3 lg:items-center">
              <p className="eyebrow shrink-0 pt-0.5 text-signal-300 lg:pt-0">
                One simple rule
              </p>
              <p className="max-w-xl text-[13px] leading-5 text-slate-400">
                Real source details, our match reasons, and optional AI ideas
                are always shown separately, so you know what came from where.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              {[
                { label: "From the source", dot: "bg-mint-400" },
                { label: "Why it matches", dot: "bg-signal-300" },
                { label: "AI ideas", dot: "bg-ember-300" },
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

        {/* Branches & topics (real anchor target for /#taxonomy) */}
        <section
          id="taxonomy"
          className="relative scroll-mt-24 py-20 sm:py-28"
        >
          <div className="mx-auto w-full max-w-7xl px-5 sm:px-8">
            <div className="grid gap-8 lg:grid-cols-[0.85fr_1.15fr] lg:items-center lg:gap-14">
              <div>
                <p className="eyebrow text-signal-300">Branches &amp; topics</p>
                <h2 className="balance mt-4 text-3xl font-semibold tracking-[-0.035em] text-white sm:text-4xl lg:leading-[1.1]">
                  Explore by your branch and the topics you care about.
                </h2>
                <p className="pretty mt-5 max-w-md text-[15px] leading-7 text-slate-400">
                  ProjectScout covers many branches, specialisations, topics,
                  skills, and project types. Pick a branch to see the tracks and
                  topics it connects to.
                </p>
                <div className="mt-7">
                  <LandingActions compact />
                </div>
              </div>
              <div>
                <TaxonomyOrbit />
              </div>
            </div>
          </div>
        </section>

        {/* Principles */}
        <section
          id="principles"
          className="relative scroll-mt-24 border-t border-white/[0.065] py-20 sm:py-28"
        >
          <div className="mx-auto w-full max-w-7xl px-5 sm:px-8">
            <div className="grid gap-6 lg:grid-cols-[0.9fr_1.1fr] lg:items-end">
              <div>
                <p className="eyebrow text-signal-300">Why ProjectScout</p>
                <h2 className="balance mt-4 text-3xl font-semibold tracking-[-0.035em] text-white sm:text-4xl lg:text-[2.75rem] lg:leading-[1.08]">
                  Built so you can{" "}
                  <span className="text-gradient-mint">trust what you see.</span>
                </h2>
              </div>
              <p className="pretty max-w-xl text-[15px] leading-7 text-slate-400 lg:justify-self-end">
                Generic search gives you endless tabs. A chatbot gives you
                confident guesses. ProjectScout shows you real projects, explains
                each match in plain words, and never invents links or sources.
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
                      <span className="text-[11px] font-medium tracking-[0.12em] text-slate-500 uppercase">
                        {principle.index} · {principle.kicker}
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
                        className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[10px] font-medium tracking-[0.08em] uppercase ${tone.chip}`}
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

        {/* How it works */}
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
                  <p className="eyebrow text-signal-300">How it works</p>
                  <h2 className="balance mt-4 text-3xl font-semibold tracking-[-0.035em] text-white sm:text-4xl lg:leading-[1.1]">
                    From a vague idea to a project you can defend.
                  </h2>
                  <p className="pretty mt-5 max-w-md text-[15px] leading-7 text-slate-400">
                    Four simple steps, with real projects and clear reasons at
                    every stage.
                  </p>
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
                        className="relative rounded-[1.4rem] border border-signal-300/25 bg-gradient-to-br from-signal-300/[0.09] via-white/[0.025] to-transparent p-5 shadow-[0_20px_60px_-32px_rgba(56,212,238,0.5)] transition-colors sm:pl-6"
                      >
                        <div className="flex flex-col gap-4 sm:flex-row sm:items-start">
                          <span className="grid size-12 shrink-0 place-items-center rounded-2xl border border-signal-300/35 bg-signal-300/15 text-signal-100">
                            <Icon aria-hidden="true" className="size-5" />
                          </span>
                          <div className="min-w-0 flex-1">
                            <span className="text-[11px] font-medium tracking-[0.12em] text-slate-500 uppercase">
                              Step {item.step}
                            </span>
                            <h3 className="mt-1.5 text-lg font-semibold tracking-[-0.02em] text-white">
                              {item.title}
                            </h3>
                            <p className="mt-2 text-sm leading-6 text-slate-400">
                              {item.body}
                            </p>
                            <Link
                              href={item.cta.href}
                              className="mt-4 inline-flex items-center gap-1.5 text-[13px] font-medium text-signal-200 transition hover:text-white"
                            >
                              {item.cta.label}
                              <ArrowRight
                                aria-hidden="true"
                                className="size-3.5"
                              />
                            </Link>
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
                <circle
                  cx="300"
                  cy="150"
                  r="94"
                  stroke="#75e8f7"
                  strokeOpacity="0.14"
                />
                <circle
                  cx="300"
                  cy="150"
                  r="140"
                  stroke="white"
                  strokeOpacity="0.08"
                  strokeDasharray="2 8"
                />
                <circle
                  cx="300"
                  cy="150"
                  r="190"
                  stroke="#b4bdfc"
                  strokeOpacity="0.08"
                />
              </svg>

              <div className="relative mx-auto max-w-2xl">
                <p className="eyebrow text-signal-300">
                  Start with a clearer idea
                </p>
                <h2 className="balance mt-4 text-3xl font-semibold tracking-[-0.04em] text-white sm:text-5xl sm:leading-[1.06]">
                  Your next project deserves{" "}
                  <span className="text-gradient">a better starting point.</span>
                </h2>
                <p className="pretty mx-auto mt-5 max-w-xl text-[15px] leading-7 text-slate-300">
                  Create an account, describe what you want to build, and search
                  real projects from GitHub, arXiv, and Hugging Face in minutes.
                </p>
                <div className="mt-8 flex justify-center">
                  <LandingActions />
                </div>
                <p className="mt-5 text-xs text-slate-500">
                  Every profile detail stays editable. No credit card required.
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
