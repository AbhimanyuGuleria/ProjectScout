import type { ReactNode } from "react";
import Link from "next/link";
import { ArrowLeft, CircleCheck, ShieldCheck } from "lucide-react";

import { BrandLockup } from "@/components/brand";

/** Evaluated once at build time so prerendering stays deterministic. */
const COPYRIGHT_YEAR = new Date().getFullYear();

const ASIDE_POINTS = [
  {
    title: "Profile, grounded in your reality",
    body: "Branch, skills, interests, and constraints become the reference for every future match.",
  },
  {
    title: "Sessions built for security",
    body: "HttpOnly session cookies, CSRF-protected mutations, and hashed single-use tokens.",
  },
  {
    title: "No invented data, ever",
    body: "Source facts, deterministic scores, and AI guidance stay visibly separate.",
  },
];

function AsideOrbit() {
  return (
    <div aria-hidden="true" className="relative mx-auto my-8 aspect-square w-full max-w-[22rem]">
      <div className="absolute inset-0 rounded-full bg-[radial-gradient(circle_at_center,rgba(56,212,238,0.16),transparent_62%)]" />
      <svg viewBox="0 0 360 360" fill="none" className="absolute inset-0 size-full">
        <defs>
          <linearGradient id="auth-beam" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#75e8f7" stopOpacity="0.5" />
            <stop offset="100%" stopColor="#b4bdfc" stopOpacity="0.05" />
          </linearGradient>
        </defs>
        <circle cx="180" cy="180" r="162" stroke="white" strokeOpacity="0.08" />
        <circle
          cx="180"
          cy="180"
          r="132"
          stroke="#75e8f7"
          strokeOpacity="0.18"
          strokeDasharray="2 8"
        />
        <circle cx="180" cy="180" r="98" stroke="white" strokeOpacity="0.09" />
        <circle cx="180" cy="180" r="62" stroke="#b4bdfc" strokeOpacity="0.2" />
        <circle cx="180" cy="180" r="42" fill="#07101d" stroke="#75e8f7" strokeOpacity="0.4" />
        <path d="M180 20v58M180 282v58M20 180h58M282 180h58" stroke="white" strokeOpacity="0.13" />
        <path d="M180 180 288 104" stroke="url(#auth-beam)" strokeWidth="1.5" strokeDasharray="3 4" />
        <circle cx="288" cy="104" r="7" fill="#75e8f7" />
        <circle cx="288" cy="104" r="15" stroke="#75e8f7" strokeOpacity="0.35" />
        <circle cx="84" cy="240" r="5" fill="#b4bdfc" />
        <circle cx="84" cy="240" r="12" stroke="#b4bdfc" strokeOpacity="0.3" />
        <circle cx="112" cy="94" r="3.5" fill="#7af0c7" />
        <circle cx="262" cy="266" r="4" fill="#fbd46d" />
        <g
          style={{ transformOrigin: "180px 180px" }}
          className="animate-orbit-slow"
        >
          <circle cx="180" cy="18" r="2.5" fill="#75e8f7" />
        </g>
      </svg>
      <div className="absolute inset-[38%] grid place-items-center rounded-full border border-signal-300/25 bg-ink-950/70 text-center shadow-[0_0_50px_-12px_rgba(56,212,238,0.55)] backdrop-blur">
        <div>
          <p className="font-mono text-[9px] tracking-[0.2em] text-signal-300 uppercase">You</p>
          <p className="mt-1 text-xs font-semibold text-white">at the center</p>
        </div>
      </div>
      {[
        { label: "Profile", className: "top-[18%] left-[2%]" },
        { label: "Sources", className: "top-[21%] right-[0%]" },
        { label: "Matches", className: "bottom-[18%] right-[3%]" },
        { label: "Roadmap", className: "bottom-[14%] left-[0%]" },
      ].map((item) => (
        <span
          key={item.label}
          className={`absolute rounded-full border border-white/10 bg-ink-900/85 px-2.5 py-1 font-mono text-[9px] tracking-[0.14em] text-slate-300 uppercase backdrop-blur ${item.className}`}
        >
          {item.label}
        </span>
      ))}
    </div>
  );
}

export function AuthShell({ children }: { children: ReactNode }) {
  return (
    <div className="relative min-h-screen lg:grid lg:grid-cols-[minmax(0,1fr)_minmax(0,0.88fr)]">
      <div className="relative flex min-h-screen flex-col px-5 py-6 sm:px-8 lg:px-12">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 -z-10 bg-[radial-gradient(42rem_24rem_at_18%_0%,rgba(56,212,238,0.09),transparent_65%)]"
        />
        <header className="flex items-center justify-between gap-4">
          <Link
            href="/"
            className="min-w-0 rounded-2xl transition-opacity hover:opacity-90"
          >
            <BrandLockup markClassName="size-9 rounded-xl" />
          </Link>
          <Link
            href="/"
            className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-white/10 bg-white/[0.03] px-3 py-1.5 text-xs font-medium whitespace-nowrap text-slate-300 transition hover:border-white/20 hover:text-white"
          >
            <ArrowLeft aria-hidden="true" className="size-3.5" />
            Back to home
          </Link>
        </header>

        <main className="flex flex-1 items-center py-10">
          <div className="mx-auto w-full max-w-[27rem]">{children}</div>
        </main>

        <footer className="flex flex-col gap-1.5 text-[11px] leading-5 text-slate-500 sm:flex-row sm:items-center sm:justify-between">
          <span>© {COPYRIGHT_YEAR} ProjectScout · Phase 3 workspace</span>
          <span className="font-mono">Protected by HttpOnly session + CSRF tokens</span>
        </footer>
      </div>

      <aside className="relative hidden overflow-hidden border-l border-white/[0.07] bg-ink-950/55 lg:flex lg:flex-col lg:justify-between lg:p-12 xl:p-14">
        <div
          aria-hidden="true"
          className="bg-grid pointer-events-none absolute inset-0 opacity-60 [mask-image:linear-gradient(to_bottom,black,transparent_85%)]"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-24 -right-20 size-96 rounded-full bg-orbit-500/[0.14] blur-[100px]"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-24 -left-16 size-96 rounded-full bg-signal-400/[0.1] blur-[100px]"
        />

        <div className="relative flex items-center gap-2">
          <span className="inline-flex items-center gap-2 rounded-full border border-signal-300/20 bg-signal-300/[0.06] px-3 py-1.5 font-mono text-[10px] tracking-[0.16em] text-signal-200 uppercase">
            <ShieldCheck aria-hidden="true" className="size-3.5" />
            Workspace access
          </span>
          <span className="font-mono text-[10px] tracking-[0.16em] text-slate-500 uppercase">
            Phase 3 · Live
          </span>
        </div>

        <div className="relative">
          <AsideOrbit />
          <h2 className="balance mt-4 text-[2rem] leading-[1.12] font-semibold tracking-[-0.035em] text-white xl:text-[2.35rem]">
            A workspace that starts with{" "}
            <span className="text-gradient">your academic compass.</span>
          </h2>
          <p className="pretty mt-4 max-w-md text-sm leading-6.5 text-slate-400">
            Your profile is the reference point for every verified match,
            comparison, and roadmap that follows. Set it once, refine it anytime.
          </p>
        </div>

        <ul className="relative space-y-4 border-t border-white/[0.07] pt-7">
          {ASIDE_POINTS.map((point) => (
            <li key={point.title} className="flex items-start gap-3">
              <span className="mt-0.5 grid size-5 shrink-0 place-items-center rounded-full border border-mint-400/25 bg-mint-400/10 text-mint-300">
                <CircleCheck aria-hidden="true" className="size-3" />
              </span>
              <div>
                <p className="text-[13px] font-medium text-slate-100">{point.title}</p>
                <p className="mt-0.5 text-xs leading-5 text-slate-500">{point.body}</p>
              </div>
            </li>
          ))}
        </ul>
      </aside>
    </div>
  );
}

export function AuthFormSkeleton() {
  return (
    <div className="space-y-5" aria-hidden="true">
      <div className="skeleton h-3 w-24" />
      <div className="skeleton h-9 w-3/4" />
      <div className="skeleton h-4 w-full" />
      <div className="space-y-2 pt-3">
        <div className="skeleton h-3.5 w-16" />
        <div className="skeleton h-11 w-full rounded-xl" />
      </div>
      <div className="space-y-2">
        <div className="skeleton h-3.5 w-20" />
        <div className="skeleton h-11 w-full rounded-xl" />
      </div>
      <div className="skeleton h-12 w-full rounded-full" />
    </div>
  );
}

export function AuthHeading({
  kicker,
  title,
  description,
}: {
  kicker: string;
  title: string;
  description: string;
}) {
  return (
    <div className="mb-7">
      <p className="eyebrow text-signal-300">{kicker}</p>
      <h1 className="balance mt-3 text-[1.85rem] leading-[1.15] font-semibold tracking-[-0.035em] text-white sm:text-[2.1rem]">
        {title}
      </h1>
      <p className="pretty mt-3 text-sm leading-6.5 text-slate-400">{description}</p>
    </div>
  );
}
