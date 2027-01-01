"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowUpRight, LayoutDashboard } from "lucide-react";

import { BrandLockup } from "@/components/brand";
import { useAuth } from "@/components/providers/auth-provider";
import { buttonClasses } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/spinner";
import { cn } from "@/lib/utils";

const NAV_LINKS = [
  { href: "/#principles", label: "Features" },
  { href: "/#how-it-works", label: "How it works" },
  { href: "/#taxonomy", label: "Topics" },
];

export function SiteHeader() {
  const { status, session } = useAuth();
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    function onScroll() {
      setScrolled(window.scrollY > 12);
    }
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const displayName =
    session?.user.username ?? session?.user.email.split("@")[0] ?? "";
  const initials = displayName.slice(0, 2).toUpperCase();

  return (
    <header
      className={cn(
        "sticky top-0 z-50 border-b transition-all duration-300",
        scrolled
          ? "border-white/[0.08] bg-ink-950/80 shadow-[0_18px_50px_-24px_rgba(0,0,0,0.9)] backdrop-blur-2xl"
          : "border-transparent bg-ink-950/35 backdrop-blur-md",
      )}
    >
      <div className="mx-auto flex h-[72px] w-full max-w-7xl items-center justify-between gap-4 px-5 sm:px-8">
        <Link
          href="/"
          className="rounded-2xl transition-opacity hover:opacity-90"
        >
          <BrandLockup markClassName="size-9 rounded-xl" />
        </Link>

        <nav aria-label="Primary" className="hidden items-center gap-1 lg:flex">
          {NAV_LINKS.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className="rounded-full px-3.5 py-2 text-[13px] font-medium text-slate-300 transition-colors hover:bg-white/[0.055] hover:text-white"
            >
              {item.label}
            </Link>
          ))}
        </nav>

        <div className="flex items-center gap-2">
          {status === "loading" ? (
            <>
              <Skeleton className="hidden h-9 w-20 rounded-full sm:block" />
              <Skeleton className="h-10 w-28 rounded-full sm:w-36" />
            </>
          ) : status === "authenticated" && session ? (
            <>
              <Link
                href="/workspace"
                className={buttonClasses({
                  variant: "primary",
                  size: "md",
                  className: "hidden sm:inline-flex",
                })}
              >
                <LayoutDashboard aria-hidden="true" className="size-4" />
                Open workspace
              </Link>
              <Link
                href="/workspace"
                aria-label={`Open workspace for ${session.user.email}`}
                className="group flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] p-1 pr-2.5 transition hover:border-signal-300/40 hover:bg-white/[0.07]"
              >
                <span className="grid size-8 place-items-center rounded-full bg-gradient-to-br from-signal-300 to-orbit-400 font-mono text-xs font-bold text-ink-950">
                  {initials}
                </span>
                <ArrowUpRight
                  aria-hidden="true"
                  className="size-3.5 text-slate-400 transition group-hover:text-signal-200 sm:hidden"
                />
                <span className="hidden max-w-32 truncate text-xs font-medium text-slate-200 lg:inline">
                  {displayName}
                </span>
              </Link>
            </>
          ) : (
            <>
              <Link
                href="/login"
                className={buttonClasses({
                  variant: "ghost",
                  size: "md",
                  className: "hidden sm:inline-flex",
                })}
              >
                Sign in
              </Link>
              <Link
                href="/register"
                className={buttonClasses({
                  variant: "primary",
                  size: "md",
                  className: "px-4",
                })}
              >
                Create account
              </Link>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
