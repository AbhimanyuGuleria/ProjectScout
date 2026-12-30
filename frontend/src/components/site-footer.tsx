import Link from "next/link";

import { BrandLockup } from "@/components/brand";

/** Evaluated once at build time so prerendering stays deterministic. */
const COPYRIGHT_YEAR = new Date().getFullYear();

export function SiteFooter() {
  return (
    <footer className="relative border-t border-white/[0.07] bg-ink-950/55">
      <div className="mx-auto w-full max-w-7xl px-5 py-12 sm:px-8">
        <div className="flex flex-col gap-10 lg:flex-row lg:items-start lg:justify-between">
          <div className="max-w-sm">
            <BrandLockup />
            <p className="mt-4 text-sm leading-6 text-slate-400">
              Academic project discovery built on verified sources, explainable
              matching, and evidence-grounded planning.
            </p>
            <div className="mt-5 flex flex-wrap gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-mint-400/25 bg-mint-400/[0.08] px-2.5 py-1 font-mono text-[10px] font-medium tracking-[0.12em] text-mint-300 uppercase">
                <span className="size-1.5 rounded-full bg-mint-400" />
                Phases 1-11 live
              </span>
              <span className="rounded-full border border-white/10 bg-white/[0.03] px-2.5 py-1 font-mono text-[10px] tracking-[0.12em] text-slate-400 uppercase">
                11 of 11 phases
              </span>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-x-10 gap-y-8 sm:grid-cols-3">
            <div>
              <p className="eyebrow text-slate-500">Product</p>
              <ul className="mt-4 space-y-2.5 text-sm text-slate-300">
                <li>
                  <Link href="/#taxonomy" className="transition hover:text-white">
                    Live taxonomy
                  </Link>
                </li>
                <li>
                  <Link href="/#journey" className="transition hover:text-white">
                    Delivery journey
                  </Link>
                </li>
                <li>
                  <Link href="/#status" className="transition hover:text-white">
                    System status
                  </Link>
                </li>
              </ul>
            </div>
            <div>
              <p className="eyebrow text-slate-500">Account</p>
              <ul className="mt-4 space-y-2.5 text-sm text-slate-300">
                <li>
                  <Link href="/register" className="transition hover:text-white">
                    Create account
                  </Link>
                </li>
                <li>
                  <Link href="/login" className="transition hover:text-white">
                    Sign in
                  </Link>
                </li>
                <li>
                  <Link
                    href="/forgot-password"
                    className="transition hover:text-white"
                  >
                    Reset password
                  </Link>
                </li>
              </ul>
            </div>
            <div>
              <p className="eyebrow text-slate-500">Data & trust</p>
              <ul className="mt-4 space-y-2.5 text-sm text-slate-400">
                <li>No invented sources</li>
                <li>Deterministic rankings</li>
                <li>Evidence-only AI</li>
              </ul>
            </div>
          </div>
        </div>

        <div className="mt-10 flex flex-col gap-2 border-t border-white/[0.07] pt-6 text-xs leading-5 text-slate-500 sm:flex-row sm:items-center sm:justify-between">
          <p>© {COPYRIGHT_YEAR} ProjectScout. Built for clearer academic choices.</p>
          <p className="font-mono text-[11px] tracking-wide text-slate-500">
            Sources, scores & AI guidance stay visibly distinct.
          </p>
        </div>
      </div>
    </footer>
  );
}
