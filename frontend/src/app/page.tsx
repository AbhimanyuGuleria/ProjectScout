import type { Metadata } from "next";
import Link from "next/link";
import { ArrowRight, Check, Sparkles } from "lucide-react";

import { AnimatedSearchMockup } from "@/components/landing/animated-search-mockup";
import { FeaturesBento } from "@/components/landing/features-bento";
import { HowItWorksSection } from "@/components/landing/how-it-works";
import { SourceMarquee } from "@/components/landing/source-marquee";
import { LandingActions } from "@/components/landing-actions";
import { NlSearchBox } from "@/components/nl-search-box";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { TaxonomyOrbit } from "@/components/taxonomy-orbit";
import { buttonClasses } from "@/components/ui/button";
import { FadeIn } from "@/components/ui/motion";

export const metadata: Metadata = {
  title: "ProjectScout — Find your perfect project in plain words",
  description:
    "Describe the project you want in plain words. ProjectScout searches GitHub, arXiv, and Hugging Face live, explains every match, and shows how to build your own version.",
};

const HERO_TRUST = [
  "Real projects only",
  "Original source links",
  "Step-by-step build blueprint",
] as const;

function HeroBackdrop() {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 -z-10 overflow-hidden"
    >
      <div className="bg-grid absolute inset-0 opacity-65 [mask-image:radial-gradient(70%_62%_at_50%_22%,black,transparent)]" />
      <div className="animate-gradient-shift absolute -top-44 left-1/2 h-[34rem] w-[58rem] -translate-x-1/2 rounded-full bg-gradient-to-r from-violet-600/28 via-indigo-500/22 to-violet-500/24 blur-[110px]" />
      <div className="absolute top-32 -left-24 size-[24rem] rounded-full bg-indigo-500/12 blur-[100px]" />
      <div className="absolute top-24 -right-24 size-[24rem] rounded-full bg-violet-500/14 blur-[100px]" />
    </div>
  );
}

export default function HomePage() {
  return (
    <div className="relative isolate min-h-screen overflow-x-clip">
      <a
        href="#main"
        className="sr-only z-[100] rounded-full bg-violet-500 px-4 py-2 text-sm font-semibold text-white focus:not-sr-only focus:fixed focus:top-4 focus:left-4"
      >
        Skip to content
      </a>
      <SiteHeader />

      <main id="main">
        {/* Hero */}
        <section className="relative overflow-hidden pt-12 pb-16 sm:pt-20 sm:pb-24">
          <HeroBackdrop />
          <div className="mx-auto w-full max-w-7xl px-5 sm:px-8">
            <div className="mx-auto max-w-3xl text-center">
              <div className="inline-flex items-center gap-2 rounded-full border border-violet-400/25 bg-violet-500/10 px-3.5 py-1.5 text-xs font-medium text-violet-200 shadow-[inset_0_1px_0_rgba(255,255,255,0.08)] backdrop-blur-md">
                <Sparkles aria-hidden="true" className="size-3.5" />
                Built for students looking for real projects
              </div>

              <h1 className="balance mt-6 text-4xl leading-[1.05] font-bold tracking-[-0.04em] text-white sm:text-6xl lg:text-[4.25rem]">
                Find your perfect project{" "}
                <span className="text-gradient">in plain words</span>
              </h1>

              <p className="pretty mx-auto mt-6 max-w-2xl text-base leading-7 text-slate-300 sm:text-[18px] sm:leading-8">
                Tell us what you study, what you know, and how much time you
                have. ProjectScout searches GitHub, arXiv, and Hugging Face
                live, explains why each match fits, and shows you how to build
                your own stronger version.
              </p>

              <div className="mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row">
                <Link
                  href="/workspace/search"
                  className={buttonClasses({
                    variant: "primary",
                    size: "lg",
                    className: "w-full sm:w-auto",
                  })}
                >
                  Find my project
                  <ArrowRight aria-hidden="true" className="size-4" />
                </Link>
                <a
                  href="#how-it-works"
                  className={buttonClasses({
                    variant: "secondary",
                    size: "lg",
                    className: "w-full sm:w-auto",
                  })}
                >
                  See how it works
                </a>
              </div>

              <ul className="mt-6 flex flex-wrap items-center justify-center gap-x-5 gap-y-2 text-xs text-slate-400 sm:text-[13px]">
                {HERO_TRUST.map((item) => (
                  <li key={item} className="inline-flex items-center gap-1.5">
                    <Check
                      aria-hidden="true"
                      className="size-3.5 text-violet-400"
                    />
                    {item}
                  </li>
                ))}
              </ul>
            </div>

            <div className="mt-12 sm:mt-14">
              <AnimatedSearchMockup />
            </div>

            <div className="mx-auto mt-8 max-w-2xl">
              <NlSearchBox />
            </div>
          </div>
        </section>

        {/* Source marquee */}
        <SourceMarquee />

        {/* Aceternity-style features bento grid */}
        <FeaturesBento />

        {/* 3-step How It Works */}
        <HowItWorksSection />

        {/* Branches & topics explorer (preserves /#taxonomy anchor & TaxonomyOrbit) */}
        <section id="taxonomy" className="relative scroll-mt-24 py-20 sm:py-28">
          <div className="mx-auto w-full max-w-7xl px-5 sm:px-8">
            <div className="grid gap-10 lg:grid-cols-[0.82fr_1.18fr] lg:items-center lg:gap-14">
              <FadeIn>
                <p className="font-mono text-[11px] font-medium tracking-[0.2em] text-violet-300 uppercase">
                  Branches &amp; topics
                </p>
                <h2 className="balance mt-3 text-3xl font-semibold tracking-[-0.035em] text-white sm:text-4xl lg:leading-[1.1]">
                  Explore projects across your branch and interests
                </h2>
                <p className="pretty mt-4 max-w-md text-sm leading-6 text-slate-400 sm:text-[15px]">
                  Pick a branch to see the specialisations and topics it
                  connects to. Your profile keeps every match tailored to you.
                </p>
                <div className="mt-7">
                  <LandingActions compact />
                </div>
              </FadeIn>
              <FadeIn delay={0.1}>
                <TaxonomyOrbit />
              </FadeIn>
            </div>
          </div>
        </section>

        {/* Final CTA */}
        <section className="relative pb-24 sm:pb-28">
          <div className="mx-auto w-full max-w-7xl px-5 sm:px-8">
            <FadeIn className="relative overflow-hidden rounded-3xl border border-white/10 bg-[#0c0c14]/85 px-6 py-12 text-center shadow-[0_32px_90px_-42px_rgba(124,58,237,0.55)] backdrop-blur-xl sm:px-12 sm:py-16">
              <div
                aria-hidden="true"
                className="bg-grid pointer-events-none absolute inset-0 opacity-45 [mask-image:radial-gradient(65%_70%_at_50%_50%,black,transparent)]"
              />
              <div
                aria-hidden="true"
                className="pointer-events-none absolute top-1/2 left-1/2 h-64 w-[36rem] -translate-x-1/2 -translate-y-1/2 rounded-full bg-violet-500/20 blur-[100px]"
              />
              <div className="relative mx-auto max-w-2xl">
                <h2 className="balance text-3xl font-semibold tracking-[-0.035em] text-white sm:text-5xl">
                  Ready to build something{" "}
                  <span className="text-gradient">worth showing off?</span>
                </h2>
                <p className="pretty mx-auto mt-4 max-w-xl text-sm leading-6 text-slate-300 sm:text-base sm:leading-7">
                  Describe what you want in plain words and start with real
                  projects, honest links, and a step-by-step blueprint.
                </p>
                <div className="mt-8 flex justify-center">
                  <LandingActions />
                </div>
              </div>
            </FadeIn>
          </div>
        </section>
      </main>

      <SiteFooter />
    </div>
  );
}
