"use client";

import { MessageSquareText, Rocket, SearchCheck } from "lucide-react";

import {
  FadeIn,
  StaggerGrid,
  StaggerItem,
} from "@/components/ui/motion";

const STEPS = [
  {
    number: "01",
    title: "Describe what you want",
    description:
      "Write a plain sentence about your course, skills, topic, and how much time you have. No filter syntax or technical guesswork needed.",
    icon: MessageSquareText,
  },
  {
    number: "02",
    title: "Compare real matches",
    description:
      "ProjectScout searches GitHub, arXiv, and Hugging Face live, explains why each match fits you, and lets you shortlist and compare your top picks.",
    icon: SearchCheck,
  },
  {
    number: "03",
    title: "Build your own version",
    description:
      "Open the project blueprint to see what it lacks, how to improve it, a step-by-step build plan, and a learning roadmap tailored to your schedule.",
    icon: Rocket,
  },
] as const;

export function HowItWorksSection() {
  return (
    <section
      id="how-it-works"
      className="relative scroll-mt-24 border-y border-white/10 bg-[#08080f]/60 py-20 sm:py-28"
    >
      <div
        id="journey"
        aria-hidden="true"
        className="pointer-events-none absolute -top-24"
      />
      <div className="mx-auto w-full max-w-7xl px-5 sm:px-8">
        <FadeIn className="mx-auto max-w-2xl text-center">
          <p className="font-mono text-[11px] font-medium tracking-[0.2em] text-violet-300 uppercase">
            How it works
          </p>
          <h2 className="balance mt-3 text-3xl font-semibold tracking-[-0.035em] text-white sm:text-4xl">
            From a rough idea to a project plan in 3 steps
          </h2>
          <p className="pretty mt-4 text-sm leading-6 text-slate-400 sm:text-[15px]">
            No digging through dozens of tabs or roadmaps disguised as projects.
          </p>
        </FadeIn>

        <StaggerGrid className="relative mt-12 grid gap-5 md:grid-cols-3">
          {STEPS.map((step) => {
            const Icon = step.icon;
            return (
              <StaggerItem key={step.number}>
                <article className="relative h-full rounded-2xl border border-white/10 bg-[#0c0c14]/85 p-6 shadow-[inset_0_1px_0_rgba(255,255,255,0.05)] backdrop-blur-xl sm:p-7">
                  <div className="flex items-center justify-between">
                    <span className="grid size-11 place-items-center rounded-xl border border-violet-400/25 bg-violet-500/12 text-violet-300">
                      <Icon aria-hidden="true" className="size-5" />
                    </span>
                    <span className="font-mono text-xs font-semibold text-slate-500">
                      {step.number}
                    </span>
                  </div>
                  <h3 className="mt-6 text-lg font-semibold tracking-[-0.02em] text-white">
                    {step.title}
                  </h3>
                  <p className="mt-2.5 text-sm leading-6 text-slate-400">
                    {step.description}
                  </p>
                </article>
              </StaggerItem>
            );
          })}
        </StaggerGrid>
      </div>
    </section>
  );
}
