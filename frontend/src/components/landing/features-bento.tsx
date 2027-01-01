"use client";

import Link from "next/link";
import {
  ArrowUpRight,
  Columns2,
  Compass,
  Globe,
  ListChecks,
  Rocket,
  Route,
  Sparkles,
} from "lucide-react";

import {
  FadeIn,
  GlowCard,
  StaggerGrid,
  StaggerItem,
} from "@/components/ui/motion";

const FEATURES = [
  {
    title: "Live discovery that skips the junk",
    description:
      "Searches GitHub, arXiv, and Hugging Face in seconds — automatically separating real buildable projects from roadmaps, courses, and reading lists.",
    icon: Globe,
    href: "/workspace/search",
    cta: "Start searching",
    span: "md:col-span-2",
    badge: "GitHub · arXiv · Hugging Face",
  },
  {
    title: "Build your own blueprint",
    description:
      "See what an existing project lacks, concrete ways to make yours stronger, step-by-step build phases, and spin-off ideas in related fields.",
    icon: Rocket,
    href: "/workspace/search",
    cta: "Explore blueprints",
    span: "md:col-span-1",
    badge: "Improve this project",
  },
  {
    title: "Clear match explanations",
    description:
      "Every ranked result lists plain-language reasons explaining why it fits your skills, topic, time, and hardware — no black-box scores.",
    icon: Sparkles,
    href: "/workspace/search",
    cta: "See ranked matches",
    span: "md:col-span-1",
    badge: "Transparent ranking",
  },
  {
    title: "Side-by-side compare",
    description:
      "Shortlist 2 to 4 projects and compare technologies, estimated effort, difficulty, hardware needs, and verified source facts in one clean table.",
    icon: Columns2,
    href: "/workspace/comparisons",
    cta: "Compare projects",
    span: "md:col-span-2",
    badge: "Shortlist faster",
  },
  {
    title: "Skill gap analysis",
    description:
      "Check which tools a project uses against the skills already on your profile so you know what you can build now and what needs practice.",
    icon: ListChecks,
    href: "/workspace/roadmaps",
    cta: "Check skill gaps",
    span: "md:col-span-1",
    badge: "Matched to your profile",
  },
  {
    title: "Personal learning roadmap",
    description:
      "Turn any project into an ordered learning plan with realistic time estimates based on the hours you actually have each week.",
    icon: Route,
    href: "/workspace/roadmaps",
    cta: "Build a roadmap",
    span: "md:col-span-2",
    badge: "Week-by-week plan",
  },
] as const;

export function FeaturesBento() {
  return (
    <section
      id="principles"
      className="relative scroll-mt-24 py-20 sm:py-28"
    >
      <div className="mx-auto w-full max-w-7xl px-5 sm:px-8">
        <FadeIn className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
          <div className="max-w-2xl">
            <p className="font-mono text-[11px] font-medium tracking-[0.2em] text-violet-300 uppercase">
              Everything you need to choose &amp; build
            </p>
            <h2 className="balance mt-3 text-3xl font-semibold tracking-[-0.035em] text-white sm:text-4xl lg:text-[2.75rem] lg:leading-[1.08]">
              Not just a list of links.{" "}
              <span className="text-gradient">A full project starting point.</span>
            </h2>
          </div>
          <p className="pretty max-w-md text-sm leading-6 text-slate-400 sm:text-[15px]">
            Real source facts, transparent match reasons, and optional AI build
            ideas always stay clearly separated so you can trust every detail.
          </p>
        </FadeIn>

        <StaggerGrid className="mt-12 grid gap-4 md:grid-cols-3">
          {FEATURES.map((feature) => {
            const Icon = feature.icon;
            return (
              <StaggerItem key={feature.title} className={feature.span}>
                <GlowCard className="flex h-full flex-col justify-between p-6 sm:p-7">
                  <div className="relative">
                    <div className="flex items-start justify-between gap-3">
                      <span className="grid size-11 shrink-0 place-items-center rounded-xl border border-violet-400/25 bg-violet-500/12 text-violet-300 transition-colors group-hover:border-violet-400/45 group-hover:bg-violet-500/20">
                        <Icon aria-hidden="true" className="size-5" />
                      </span>
                      <span className="rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-1 text-[10px] font-medium tracking-wide text-slate-400 uppercase">
                        {feature.badge}
                      </span>
                    </div>

                    <h3 className="mt-6 text-xl font-semibold tracking-[-0.02em] text-white">
                      {feature.title}
                    </h3>
                    <p className="mt-2.5 max-w-xl text-sm leading-6 text-slate-400">
                      {feature.description}
                    </p>
                  </div>

                  <div className="relative mt-6 pt-4">
                    <div className="h-px w-full bg-white/[0.07]" />
                    <Link
                      href={feature.href}
                      className="mt-4 inline-flex items-center gap-1.5 text-sm font-medium text-violet-300 transition-colors hover:text-white"
                    >
                      {feature.cta}
                      <ArrowUpRight
                        aria-hidden="true"
                        className="size-4 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5"
                      />
                    </Link>
                  </div>
                </GlowCard>
              </StaggerItem>
            );
          })}
        </StaggerGrid>

        <FadeIn delay={0.12} className="mt-6 flex items-center justify-center gap-2 text-xs text-slate-500">
          <Compass aria-hidden="true" className="size-3.5 text-violet-400" />
          Every link opens the real original page on GitHub, arXiv, or Hugging Face.
        </FadeIn>
      </div>
    </section>
  );
}
