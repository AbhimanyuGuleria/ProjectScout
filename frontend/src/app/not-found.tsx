import Link from "next/link";
import { ArrowLeft, Compass, LayoutDashboard } from "lucide-react";

import { BrandLockup } from "@/components/brand";
import { buttonClasses } from "@/components/ui/button";

export default function NotFound() {
  return (
    <div className="relative flex min-h-screen flex-col overflow-hidden">
      <div
        aria-hidden="true"
        className="bg-grid pointer-events-none absolute inset-0 opacity-50 [mask-image:radial-gradient(60%_60%_at_50%_40%,black,transparent)]"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute top-1/3 left-1/2 size-[34rem] -translate-x-1/2 -translate-y-1/2 rounded-full bg-signal-400/[0.09] blur-[110px]"
      />

      <header className="relative mx-auto flex w-full max-w-7xl items-center justify-between px-5 py-6 sm:px-8">
        <Link
          href="/"
          className="min-w-0 rounded-2xl transition-opacity hover:opacity-90"
        >
          <BrandLockup markClassName="size-9 rounded-xl" />
        </Link>
        <Link
          href="/"
          className={buttonClasses({ variant: "ghost", size: "sm" })}
        >
          <ArrowLeft aria-hidden="true" className="size-3.5" />
          Back to home
        </Link>
      </header>

      <main className="relative flex flex-1 items-center justify-center px-5 py-12 sm:px-8">
        <div className="glass-panel relative w-full max-w-xl overflow-hidden rounded-[2rem] px-6 py-10 text-center sm:px-10 sm:py-12">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute top-1/2 left-1/2 size-[26rem] -translate-x-1/2 -translate-y-1/2 rounded-full bg-orbit-500/[0.1] blur-[90px]"
          />

          <div
            aria-hidden="true"
            className="relative mx-auto grid size-40 place-items-center"
          >
            <div className="absolute inset-0 rounded-full border border-white/[0.08]" />
            <div className="absolute inset-[14%] rounded-full border border-dashed border-signal-300/25" />
            <div className="absolute inset-[28%] rounded-full border border-orbit-300/20" />
            <svg
              viewBox="0 0 160 160"
              fill="none"
              className="absolute inset-0 size-full animate-orbit-slow"
            >
              <circle
                cx="80"
                cy="4"
                r="3.5"
                fill="#75e8f7"
                style={{ filter: "drop-shadow(0 0 8px rgba(117,232,247,0.9))" }}
              />
            </svg>
            <span className="relative font-mono text-4xl font-semibold tracking-tight text-white">
              404
            </span>
          </div>

          <p className="relative eyebrow mt-8 text-signal-300">
            Signal lost · off the map
          </p>
          <h1 className="balance relative mt-3 text-3xl font-semibold tracking-[-0.035em] text-white sm:text-4xl">
            This page isn&apos;t in our orbit.
          </h1>
          <p className="pretty relative mx-auto mt-3 max-w-md text-sm leading-6.5 text-slate-400">
            The address may be mistyped, or the page hasn&apos;t shipped yet.
            ProjectScout only links to capabilities that actually exist.
          </p>

          <div className="relative mt-8 flex flex-col justify-center gap-3 sm:flex-row">
            <Link href="/" className={buttonClasses({ size: "md" })}>
              <Compass aria-hidden="true" className="size-4" />
              Explore the home page
            </Link>
            <Link
              href="/workspace"
              className={buttonClasses({ variant: "secondary", size: "md" })}
            >
              <LayoutDashboard aria-hidden="true" className="size-4" />
              Open workspace
            </Link>
          </div>

          <p className="relative mt-6 font-mono text-[10px] tracking-[0.14em] text-slate-600 uppercase">
            Error code · route not found
          </p>
        </div>
      </main>
    </div>
  );
}
