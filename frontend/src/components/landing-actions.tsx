"use client";

import Link from "next/link";
import { ArrowRight, ArrowUpRight, LayoutDashboard } from "lucide-react";

import { useAuth } from "@/components/providers/auth-provider";
import { buttonClasses } from "@/components/ui/button";

export function LandingActions({ compact = false }: { compact?: boolean }) {
  const { status, session } = useAuth();
  const size = compact ? "md" : "lg";

  if (status === "authenticated" && session) {
    return (
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <Link href="/workspace" className={buttonClasses({ size })}>
          <LayoutDashboard aria-hidden="true" className="size-4" />
          Open your workspace
          <ArrowRight aria-hidden="true" className="size-4" />
        </Link>
        <Link
          href="/workspace/profile"
          className={buttonClasses({ variant: "secondary", size })}
        >
          Refine your profile
        </Link>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
      <Link href="/register" className={buttonClasses({ size })}>
        Create your profile
        <ArrowRight aria-hidden="true" className="size-4" />
      </Link>
      <Link
        href="/login"
        className={buttonClasses({ variant: "secondary", size })}
      >
        Sign in
        <ArrowUpRight aria-hidden="true" className="size-4" />
      </Link>
    </div>
  );
}
