"use client";

import { useEffect } from "react";
import Link from "next/link";

import "./globals.css";

export default function GlobalError({
  error,
  retry,
}: {
  error: unknown;
  retry: () => void;
}) {
  useEffect(() => {
    console.error("ProjectScout root error:", error);
  }, [error]);

  return (
    <html lang="en">
      <body className="flex min-h-screen items-center justify-center bg-ink-950 px-5 py-12 font-sans text-slate-100 antialiased">
        <title>Something went wrong · ProjectScout</title>
        <main className="glass-panel w-full max-w-lg rounded-[2rem] p-7 sm:p-9">
          <p className="eyebrow text-rose-300">ProjectScout</p>
          <h1 className="mt-3 text-2xl font-semibold tracking-[-0.03em] text-white">
            The application hit an unexpected error.
          </h1>
          <p className="mt-3 text-sm leading-6.5 text-slate-400">
            The root layout could not render. Reload the application to try
            again. If you were saving a profile, verify the saved state once the
            workspace loads.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <button
              type="button"
              onClick={() => retry()}
              className="inline-flex h-10 items-center justify-center rounded-full border border-signal-200/60 bg-gradient-to-b from-signal-200 via-signal-300 to-mint-300 px-4 text-sm font-medium text-ink-950"
            >
              Try again
            </button>
            <Link
              href="/"
              className="inline-flex h-10 items-center justify-center rounded-full border border-white/12 bg-white/[0.055] px-4 text-sm font-medium text-white"
            >
              Reload ProjectScout
            </Link>
          </div>
        </main>
      </body>
    </html>
  );
}
