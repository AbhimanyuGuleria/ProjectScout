"use client";

import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  AlertCircle,
  Bookmark,
  CircleCheck,
  Layers,
  LayoutDashboard,
  LoaderCircle,
  LogOut,
  Orbit,
  RefreshCw,
  Route,
  Search,
  ShieldCheck,
  UserRound,
} from "lucide-react";

import { BrandLockup, BrandMark } from "@/components/brand";
import { useAuth } from "@/components/providers/auth-provider";
import { useToast } from "@/components/providers/toast-provider";
import { Button, buttonClasses } from "@/components/ui/button";
import { describeError } from "@/lib/api";
import { loginHref } from "@/lib/validation";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  {
    href: "/workspace",
    label: "Overview",
    mobileLabel: "Overview",
    icon: LayoutDashboard,
    exact: true,
  },
  {
    href: "/workspace/profile",
    label: "Academic profile",
    mobileLabel: "Profile",
    icon: UserRound,
    exact: false,
  },
  {
    href: "/workspace/search",
    label: "Search projects",
    mobileLabel: "Search",
    icon: Search,
    exact: false,
  },
  {
    href: "/workspace/saved",
    label: "Saved projects",
    mobileLabel: "Saved",
    icon: Bookmark,
    exact: false,
  },
  {
    href: "/workspace/comparisons",
    label: "Comparisons",
    mobileLabel: "Compare",
    icon: Layers,
    exact: false,
  },
  {
    href: "/workspace/roadmaps",
    label: "Gap & roadmaps",
    mobileLabel: "Roadmaps",
    icon: Route,
    exact: false,
  },
] as const;

const UPCOMING: ReadonlyArray<{
  label: string;
  phase: string;
  icon: typeof LayoutDashboard;
}> = [];

function isActivePath(pathname: string, href: string, exact: boolean): boolean {
  if (exact) {
    return pathname === href;
  }
  return pathname === href || pathname.startsWith(`${href}/`);
}

function BootOrbit() {
  return (
    <div
      aria-hidden="true"
      className="relative grid size-24 place-items-center sm:size-28"
    >
      <div className="absolute inset-0 rounded-full border border-white/[0.07]" />
      <div className="absolute inset-[14%] rounded-full border border-dashed border-signal-300/25" />
      <div className="absolute inset-[30%] rounded-full border border-orbit-300/25 bg-ink-900/80 shadow-[0_0_50px_-10px_rgba(56,212,238,0.5)]" />
      <svg
        viewBox="0 0 100 100"
        fill="none"
        className="absolute inset-0 size-full animate-spin [animation-duration:2.8s]"
      >
        <circle
          cx="50"
          cy="9"
          r="3"
          fill="#75e8f7"
          style={{ filter: "drop-shadow(0 0 6px rgba(117,232,247,0.9))" }}
        />
      </svg>
      <Orbit className="relative size-7 text-signal-200" />
    </div>
  );
}

export function WorkspaceBootScreen({
  message = "Verifying your session…",
  hint = "Checking your secure workspace cookie.",
}: {
  message?: string;
  hint?: string;
}) {
  return (
    <div className="relative flex min-h-screen flex-col items-center justify-center px-5 py-12">
      <div
        aria-hidden="true"
        className="bg-grid pointer-events-none absolute inset-0 opacity-40 [mask-image:radial-gradient(55%_50%_at_50%_50%,black,transparent)]"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute top-1/2 left-1/2 size-[28rem] -translate-x-1/2 -translate-y-1/2 rounded-full bg-signal-400/[0.08] blur-[100px]"
      />
      <div className="relative flex flex-col items-center text-center">
        <BrandLockup markClassName="size-9 rounded-xl" />
        <div className="mt-10">
          <BootOrbit />
        </div>
        <p role="status" className="mt-8 text-sm font-medium text-slate-100">
          {message}
        </p>
        <p className="mt-1.5 text-xs text-slate-500">{hint}</p>
      </div>
    </div>
  );
}

export function WorkspaceShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { status, session, error, refresh, signOut } = useAuth();
  const { toast } = useToast();
  const [signingOut, setSigningOut] = useState(false);

  useEffect(() => {
    if (status === "anonymous" && !signingOut) {
      router.replace(loginHref(pathname === "/workspace" ? undefined : pathname));
    }
  }, [status, signingOut, pathname, router]);

  async function handleSignOut() {
    if (signingOut) {
      return;
    }
    setSigningOut(true);
    try {
      await signOut();
      toast({
        tone: "success",
        title: "Signed out",
        description: "Your session was revoked on the server.",
      });
      router.replace("/");
    } catch (caught) {
      toast({
        tone: "error",
        title: "Could not sign out",
        description: describeError(caught),
      });
      setSigningOut(false);
    }
  }

  if (status === "loading") {
    return <WorkspaceBootScreen />;
  }

  if (status === "anonymous") {
    return signingOut ? (
      <WorkspaceBootScreen
        message="Signing you out…"
        hint="Closing your secure session."
      />
    ) : (
      <WorkspaceBootScreen
        message="Redirecting to sign in…"
        hint="Your session ended or you are not signed in yet."
      />
    );
  }

  if (status === "unavailable" || !session) {
    return (
      <div className="relative flex min-h-screen items-center justify-center px-5 py-12">
        <div className="glass-panel w-full max-w-md rounded-[1.75rem] p-6 sm:p-8">
          <BrandMark />
          <div className="mt-6 flex items-start gap-3">
            <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-xl border border-rose-300/25 bg-rose-400/10 text-rose-200">
              <AlertCircle aria-hidden="true" className="size-4" />
            </span>
            <div>
              <h1 className="text-lg font-semibold tracking-[-0.02em] text-white">
                Workspace temporarily unavailable
              </h1>
              <p className="mt-1.5 text-sm leading-6 text-slate-400">
                {error ??
                  "ProjectScout could not verify your session. The API may be starting up."}
              </p>
            </div>
          </div>
          <div className="mt-6 flex flex-col gap-2.5 sm:flex-row">
            <Button
              variant="primary"
              onClick={() => void refresh()}
              className="flex-1"
            >
              <RefreshCw aria-hidden="true" className="size-4" />
              Try again
            </Button>
            <Link
              href="/login"
              className={buttonClasses({ variant: "secondary", className: "flex-1" })}
            >
              Go to sign in
            </Link>
          </div>
          <p className="mt-5 text-xs leading-5 text-slate-500">
            If the backend is not running, start the API and retry. Nothing you
            saved was lost.
          </p>
        </div>
      </div>
    );
  }

  const { user, session: sessionInfo } = session;
  const initials = user.email.slice(0, 2).toUpperCase();
  const verified = Boolean(user.email_verified_at);

  return (
    <div className="relative min-h-screen lg:grid lg:grid-cols-[272px_minmax(0,1fr)]">
      {/* Desktop sidebar */}
      <aside className="relative hidden border-r border-white/[0.07] bg-ink-950/60 lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col lg:overflow-hidden">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(22rem_18rem_at_0%_0%,rgba(56,212,238,0.11),transparent_65%)]"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-24 -left-20 size-72 rounded-full bg-orbit-500/[0.11] blur-[90px]"
        />
        <div
          aria-hidden="true"
          className="bg-grid pointer-events-none absolute inset-0 opacity-30 [mask-image:linear-gradient(to_bottom,black,transparent_70%)]"
        />

        <div className="relative flex items-center justify-between gap-3 px-5 pt-6 pb-5">
          <Link
            href="/"
            className="min-w-0 rounded-2xl transition-opacity hover:opacity-90"
          >
            <BrandLockup markClassName="size-9 rounded-xl" compact />
          </Link>
          <span className="shrink-0 rounded-full border border-mint-400/25 bg-mint-400/[0.08] px-2 py-0.5 font-mono text-[9px] font-medium tracking-[0.12em] text-mint-300 uppercase">
            Phase 11
          </span>
        </div>

        <div className="scroll-slim relative flex-1 overflow-y-auto px-3.5 pb-4">
          <nav aria-label="Workspace">
            <p className="eyebrow px-2.5 pt-3 text-slate-500">Workspace</p>
            <ul className="mt-2.5 space-y-1">
              {NAV_ITEMS.map((item) => {
                const active = isActivePath(pathname, item.href, item.exact);
                const Icon = item.icon;
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      aria-current={active ? "page" : undefined}
                      className={cn(
                        "group relative flex items-center gap-3 rounded-xl border px-3 py-2.5 text-sm font-medium transition-all duration-200",
                        active
                          ? "border-signal-300/25 bg-signal-300/[0.09] text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.06)]"
                          : "border-transparent text-slate-400 hover:bg-white/[0.045] hover:text-slate-100",
                      )}
                    >
                      {active ? (
                        <span
                          aria-hidden="true"
                          className="absolute top-1/2 left-0 h-5 w-[3px] -translate-y-1/2 rounded-full bg-signal-300 shadow-[0_0_12px_rgba(117,232,247,0.9)]"
                        />
                      ) : null}
                      <Icon
                        aria-hidden="true"
                        className={cn(
                          "size-4.5 shrink-0 transition-colors",
                          active
                            ? "text-signal-200"
                            : "text-slate-500 group-hover:text-slate-300",
                        )}
                      />
                      {item.label}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </nav>

          {UPCOMING.length > 0 ? (
            <div className="mt-7">
              <p className="eyebrow px-2.5 text-slate-500">
                Coming online later
              </p>
              <ul className="mt-2.5 space-y-1">
                {UPCOMING.map((item) => {
                  const Icon = item.icon;
                  return (
                    <li
                      key={item.label}
                      className="flex items-center gap-3 rounded-xl border border-transparent px-3 py-2.5 text-sm text-slate-500"
                    >
                      <Icon
                        aria-hidden="true"
                        className="size-4.5 shrink-0 text-slate-600"
                      />
                      <span className="min-w-0 flex-1 truncate">
                        {item.label}
                        <span className="sr-only"> (not available yet)</span>
                      </span>
                      <span className="shrink-0 rounded-md border border-white/[0.07] bg-white/[0.025] px-1.5 py-0.5 font-mono text-[9px] tracking-[0.08em] text-slate-500 uppercase">
                        {item.phase}
                      </span>
                    </li>
                  );
                })}
              </ul>
            </div>
          ) : null}
        </div>

        <div className="relative border-t border-white/[0.07] p-3.5">
          <div className="glass-inset rounded-2xl p-3">
            <div className="flex items-center gap-2.5">
              <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-signal-300 to-orbit-400 font-mono text-xs font-bold text-ink-950 shadow-[0_8px_20px_-8px_rgba(56,212,238,0.7)]">
                {initials}
              </span>
              <div className="min-w-0 flex-1">
                <p
                  className="truncate text-[13px] font-medium text-slate-100"
                  title={user.email}
                >
                  {user.email}
                </p>
                <p className="mt-0.5 flex items-center gap-1.5 text-[11px] text-slate-500">
                  <ShieldCheck
                    aria-hidden="true"
                    className={cn(
                      "size-3",
                      verified ? "text-mint-300" : "text-slate-500",
                    )}
                  />
                  {verified ? "Email verified" : "Email not verified"}
                </p>
              </div>
            </div>
            <Button
              variant="secondary"
              size="sm"
              className="mt-3 w-full"
              onClick={() => void handleSignOut()}
              loading={signingOut}
              loadingLabel="Signing out…"
            >
              <LogOut aria-hidden="true" className="size-3.5" />
              Sign out
            </Button>
          </div>
          <p className="mt-2.5 px-1 text-center font-mono text-[9px] tracking-[0.12em] text-slate-600 uppercase">
            Idle session valid until{" "}
            {new Intl.DateTimeFormat(undefined, {
              month: "short",
              day: "numeric",
            }).format(new Date(sessionInfo.expires_at))}
          </p>
        </div>
      </aside>

      {/* Main column */}
      <div className="relative flex min-h-screen min-w-0 flex-col">
        {/* Mobile header */}
        <header className="sticky top-0 z-40 flex h-16 items-center justify-between gap-3 border-b border-white/[0.07] bg-ink-950/80 px-4 backdrop-blur-2xl sm:px-6 lg:hidden">
          <Link
            href="/"
            className="min-w-0 rounded-2xl transition-opacity hover:opacity-90"
          >
            <BrandLockup markClassName="size-8 rounded-xl" compact />
          </Link>
          <div className="flex items-center gap-2">
            <span
              className="grid size-8 place-items-center rounded-full bg-gradient-to-br from-signal-300 to-orbit-400 font-mono text-[11px] font-bold text-ink-950"
              aria-hidden="true"
            >
              {initials}
            </span>
          </div>
        </header>

        <main className="relative flex-1 px-4 pt-6 pb-28 sm:px-6 lg:px-10 lg:pt-8 lg:pb-12 xl:px-12">
          <div className="mx-auto w-full max-w-6xl">{children}</div>
        </main>

        <footer className="relative hidden border-t border-white/[0.06] px-10 py-4 lg:block">
          <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-2 text-[11px] text-slate-600">
            <span className="inline-flex items-center gap-1.5">
              <CircleCheck aria-hidden="true" className="size-3 text-mint-400/70" />
              Signed in as {user.email}
            </span>
            <span className="font-mono tracking-wide">
              Source facts · deterministic scores · AI guidance stay separate
            </span>
          </div>
        </footer>

        {/* Mobile bottom nav */}
        <nav
          aria-label="Workspace mobile"
          className="fixed inset-x-0 bottom-0 z-50 border-t border-white/[0.08] bg-ink-950/90 pb-[env(safe-area-inset-bottom)] backdrop-blur-2xl lg:hidden"
        >
          <ul className="mx-auto flex max-w-lg items-center justify-between overflow-x-auto px-1 py-1.5">
            {NAV_ITEMS.map((item) => {
              const active = isActivePath(pathname, item.href, item.exact);
              const Icon = item.icon;
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "flex flex-col items-center gap-1 rounded-xl px-2 py-2 text-[11px] font-medium transition-colors",
                      active
                        ? "text-signal-200"
                        : "text-slate-500 hover:text-slate-200",
                    )}
                  >
                    <Icon
                      aria-hidden="true"
                      className={cn(
                        "size-5",
                        active &&
                          "drop-shadow-[0_0_10px_rgba(117,232,247,0.6)]",
                      )}
                    />
                    {item.mobileLabel}
                  </Link>
                </li>
              );
            })}
            <li>
              <button
                type="button"
                onClick={() => void handleSignOut()}
                disabled={signingOut}
                className="flex w-full flex-col items-center gap-1 rounded-xl px-2 py-2 text-[11px] font-medium text-slate-500 transition-colors hover:text-rose-200 disabled:opacity-60"
              >
                {signingOut ? (
                  <LoaderCircle
                    aria-hidden="true"
                    className="size-5 animate-spin"
                  />
                ) : (
                  <LogOut aria-hidden="true" className="size-5" />
                )}
                {signingOut ? "Signing out" : "Sign out"}
              </button>
            </li>
          </ul>
        </nav>
      </div>
    </div>
  );
}
