"use client";

import { useEffect } from "react";
import Link from "next/link";
import { ArrowLeft, RefreshCw, TriangleAlert } from "lucide-react";

import { BrandLockup } from "@/components/brand";
import { Button, buttonClasses } from "@/components/ui/button";

export default function ErrorBoundary({
  error,
  retry,
}: {
  error: unknown;
  retry: () => void;
}) {
  useEffect(() => {
    console.error("ProjectScout route error:", error);
  }, [error]);

  const digest =
    error &&
    typeof error === "object" &&
    "digest" in error &&
    typeof (error as { digest?: unknown }).digest === "string"
      ? (error as { digest: string }).digest
      : null;

  return (
    <div className="relative flex min-h-screen flex-col overflow-hidden">
      <div
        aria-hidden="true"
        className="bg-grid pointer-events-none absolute inset-0 opacity-40 [mask-image:radial-gradient(55%_55%_at_50%_40%,black,transparent)]"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute top-1/3 left-1/2 size-[30rem] -translate-x-1/2 -translate-y-1/2 rounded-full bg-rose-400/[0.07] blur-[110px]"
      />

      <header className="relative mx-auto flex w-full max-w-7xl items-center px-5 py-6 sm:px-8">
        <Link
          href="/"
          className="rounded-2xl transition-opacity hover:opacity-90"
        >
          <BrandLockup markClassName="size-9 rounded-xl" />
        </Link>
      </header>

      <main className="relative flex flex-1 items-center justify-center px-5 py-12 sm:px-8">
        <div
          role="alert"
          className="glass-panel relative w-full max-w-lg overflow-hidden rounded-[2rem] p-6 sm:p-9"
        >
          <span className="grid size-12 place-items-center rounded-2xl border border-rose-400/30 bg-rose-400/10 text-rose-200">
            <TriangleAlert aria-hidden="true" className="size-5" />
          </span>
          <p className="eyebrow mt-6 text-rose-300">Unexpected turbulence</p>
          <h1 className="balance mt-3 text-2xl font-semibold tracking-[-0.03em] text-white sm:text-3xl">
            Something went off course.
          </h1>
          <p className="pretty mt-3 text-sm leading-6.5 text-slate-400">
            This part of the interface hit an unexpected error. Your saved
            profile data is safe on the server. Try rendering the view again,
            or head back home if the problem persists.
          </p>

          {digest ? (
            <p className="mt-4 rounded-xl border border-white/[0.08] bg-ink-950/50 px-3.5 py-2.5 font-mono text-[11px] text-slate-500">
              Reference ID: <span className="text-slate-300">{digest}</span>
            </p>
          ) : null}

          <div className="mt-7 flex flex-col gap-3 sm:flex-row">
            <Button size="md" onClick={() => retry()}>
              <RefreshCw aria-hidden="true" className="size-4" />
              Try again
            </Button>
            <Link
              href="/"
              className={buttonClasses({ variant: "secondary", size: "md" })}
            >
              <ArrowLeft aria-hidden="true" className="size-4" />
              Back to home
            </Link>
          </div>
        </div>
      </main>
    </div>
  );
}
