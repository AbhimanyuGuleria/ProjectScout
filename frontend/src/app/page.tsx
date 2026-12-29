import { SystemStatus } from "@/components/system-status";

const AVAILABLE_NOW = [
  "Live API and dependency health checks",
  "PostgreSQL + pgvector readiness verification",
  "Same-origin Next.js to FastAPI API proxy",
];

const PLANNED_NEXT = [
  "Verified GitHub, arXiv, and Hugging Face sources",
  "Hybrid semantic and keyword project search",
  "Explainable rankings, comparisons, and roadmaps",
];

function BrandMark() {
  return (
    <div
      aria-hidden="true"
      className="flex h-11 w-11 items-center justify-center rounded-2xl border border-cyan-300/25 bg-cyan-300/10 text-cyan-200 shadow-lg shadow-cyan-500/10"
    >
      <svg
        viewBox="0 0 40 40"
        fill="none"
        className="h-7 w-7"
        stroke="currentColor"
        strokeWidth="1.6"
      >
        <circle cx="20" cy="20" r="13" strokeOpacity="0.35" />
        <circle cx="20" cy="20" r="7.5" strokeOpacity="0.55" />
        <path
          d="M20 4v7M20 29v7M4 20h7M29 20h7"
          strokeLinecap="round"
          strokeOpacity="0.55"
        />
        <path
          d="m26.5 13.5-4.2 9.3-9.3 4.2 4.2-9.3z"
          fill="currentColor"
          stroke="none"
        />
      </svg>
    </div>
  );
}

export default function Home() {
  return (
    <main className="relative isolate overflow-hidden">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 -z-10 bg-[linear-gradient(to_right,rgba(148,163,184,0.055)_1px,transparent_1px),linear-gradient(to_bottom,rgba(148,163,184,0.055)_1px,transparent_1px)] bg-[size:56px_56px] [mask-image:linear-gradient(to_bottom,black,transparent_88%)]"
      />

      <div className="mx-auto flex min-h-screen w-full max-w-6xl flex-col px-6 py-8 sm:px-8 lg:px-10">
        <header className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <BrandMark />
            <div>
              <p className="text-base font-semibold tracking-tight text-white">
                ProjectScout
              </p>
              <p className="text-xs text-slate-400">
                Academic project discovery
              </p>
            </div>
          </div>
          <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1 text-xs font-medium text-slate-300">
            Phase 1 · Foundation
          </span>
        </header>

        <section className="grid flex-1 items-center gap-12 py-14 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)] lg:gap-16 lg:py-20">
          <div>
            <p className="text-xs font-semibold tracking-[0.24em] text-cyan-300 uppercase sm:text-sm">
              Evidence-first project discovery
            </p>
            <h1 className="mt-5 text-4xl font-semibold tracking-tight text-balance text-white sm:text-5xl xl:text-[3.5rem] xl:leading-[1.08]">
              Find the right academic project.{" "}
              <span className="bg-gradient-to-r from-cyan-300 via-sky-300 to-indigo-300 bg-clip-text text-transparent">
                Know why it fits.
              </span>
            </h1>
            <p className="mt-6 max-w-xl text-pretty text-base leading-7 text-slate-300 sm:text-lg">
              ProjectScout will bring verified project sources, explainable
              recommendations, side-by-side comparisons, and personalized
              learning roadmaps into one workspace.
            </p>
            <p className="mt-4 max-w-xl text-sm leading-6 text-slate-400">
              This deployment is in Phase 1: the application foundation,
              database readiness, and API proxy are live. Search and
              recommendations are not available yet.
            </p>

            <div className="mt-8 grid gap-4 sm:grid-cols-2">
              <div className="rounded-2xl border border-cyan-300/15 bg-cyan-300/[0.04] p-4">
                <p className="text-xs font-semibold tracking-[0.18em] text-cyan-300 uppercase">
                  Available now
                </p>
                <ul className="mt-3 space-y-2.5 text-sm leading-5 text-slate-300">
                  {AVAILABLE_NOW.map((item) => (
                    <li key={item} className="flex gap-2.5">
                      <span
                        aria-hidden="true"
                        className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-cyan-300"
                      />
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="rounded-2xl border border-white/10 bg-white/[0.03] p-4">
                <p className="text-xs font-semibold tracking-[0.18em] text-slate-400 uppercase">
                  Planned next
                </p>
                <ul className="mt-3 space-y-2.5 text-sm leading-5 text-slate-400">
                  {PLANNED_NEXT.map((item) => (
                    <li key={item} className="flex gap-2.5">
                      <span
                        aria-hidden="true"
                        className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-slate-600"
                      />
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>

          <div className="space-y-5">
            <SystemStatus />

            <div className="rounded-2xl border border-white/10 bg-white/[0.03] p-5">
              <h2 className="text-sm font-semibold text-white">
                How this page checks readiness
              </h2>
              <p className="mt-2 text-sm leading-6 text-slate-400">
                Your browser calls{" "}
                <code className="rounded bg-white/5 px-1.5 py-0.5 font-mono text-xs text-slate-300">
                  /api/v1/health
                </code>{" "}
                and{" "}
                <code className="rounded bg-white/5 px-1.5 py-0.5 font-mono text-xs text-slate-300">
                  /api/v1/ready
                </code>{" "}
                on this same origin. Next.js forwards those requests to FastAPI
                so backend service URLs and credentials never reach the browser.
              </p>
            </div>
          </div>
        </section>

        <footer className="flex flex-col gap-2 border-t border-white/10 py-6 text-xs leading-5 text-slate-500 sm:flex-row sm:items-center sm:justify-between">
          <p>ProjectScout · Phase 1 of 11</p>
          <p>
            Source facts, deterministic scoring, and AI-generated guidance are
            kept distinct by design.
          </p>
        </footer>
      </div>
    </main>
  );
}
