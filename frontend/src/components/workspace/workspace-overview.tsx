"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowRight,
  ArrowUpRight,
  CircleCheck,
  Clock,
  Code,
  Compass,
  Database,
  Gauge,
  GraduationCap,
  Layers,
  LockKeyhole,
  Mail,
  Route,
  ShieldCheck,
  Sparkles,
  SquarePen,
  Target,
  Telescope,
} from "lucide-react";

import { useAuth } from "@/components/providers/auth-provider";
import { Button, buttonClasses } from "@/components/ui/button";
import { EmptyPanel, ErrorPanel } from "@/components/ui/state-panel";
import { ActivityHub } from "@/components/workspace/activity-hub";
import { CompletenessRing } from "@/components/workspace/completeness-ring";
import { api, describeError } from "@/lib/api";
import {
  DIFFICULTY_LABELS,
  DURATION_LABELS,
  formatDateTime,
  formatRelativeTime,
  HARDWARE_LABELS,
  PROFICIENCY_LABELS,
  STUDY_LEVEL_LABELS,
} from "@/lib/labels";
import {
  profileCompleteness,
  resolveProfileSummary,
  type CompletenessItem,
} from "@/lib/profile";
import type { ProfileOverview, SkillProficiency } from "@/lib/types";
import { useTaxonomy, type TaxonomyState } from "@/lib/use-taxonomy";
import { cn } from "@/lib/utils";

const LABEL_PACK = {
  study: STUDY_LEVEL_LABELS,
  difficulty: DIFFICULTY_LABELS,
  duration: DURATION_LABELS,
  hardware: HARDWARE_LABELS,
};

const PROFICIENCY_STYLES: Record<SkillProficiency, string> = {
  beginner: "border-white/10 bg-white/[0.04] text-slate-300",
  intermediate: "border-signal-300/25 bg-signal-300/[0.08] text-signal-100",
  advanced: "border-mint-400/25 bg-mint-400/[0.08] text-mint-200",
};

const PROFICIENCY_DOTS: Record<SkillProficiency, string> = {
  beginner: "bg-slate-400",
  intermediate: "bg-signal-300",
  advanced: "bg-mint-400",
};

const UPCOMING_PHASES = [
  {
    phase: "Phase 3",
    status: "Live now",
    live: true,
    title: "Profile workspace",
    body: "Build and refine the academic compass every ranked match depends on.",
    icon: Compass,
  },
  {
    phase: "Phase 4",
    status: "Live now",
    live: true,
    title: "Verified sources",
    body: "GitHub, arXiv, and Hugging Face connectors store real projects with provenance and retrieved_at.",
    icon: Database,
  },
  {
    phase: "Phase 5",
    status: "Live now",
    live: true,
    title: "Ranked search",
    body: "Hybrid pgvector + full-text retrieval with a deterministic ten-component ranker and score breakdowns.",
    icon: Telescope,
  },
  {
    phase: "Phase 6",
    status: "Live now",
    live: true,
    title: "Compare & save",
    body: "Project detail pages, saved projects, deterministic comparison matrices, and optional grounded AI summaries.",
    icon: Layers,
  },
  {
    phase: "Phase 7",
    status: "Live now",
    live: true,
    title: "Evidence roadmaps",
    body: "Deterministic gap analysis and ordered heuristic learning roadmaps citing stored evidence only.",
    icon: Route,
  },
  {
    phase: "Phase 8",
    status: "Live now",
    live: true,
    title: "Dashboard & planning hub",
    body: "Live workspace counts, recent searches, and recently viewed projects connected across every screen.",
    icon: Sparkles,
  },
] as const;

function labelOrFallback(
  hasValue: boolean,
  resolved: string | null,
  taxonomyStatus: TaxonomyState["status"],
): string {
  if (!hasValue) {
    return "Not set";
  }
  if (resolved) {
    return resolved;
  }
  if (taxonomyStatus === "ready") {
    return "Not in current taxonomy";
  }
  if (taxonomyStatus === "error") {
    return "Name unavailable";
  }
  return "Resolving…";
}

function OverviewSkeleton() {
  return (
    <div className="space-y-5" role="status" aria-label="Loading workspace overview">
      <div className="grid gap-5 lg:grid-cols-[1.15fr_0.85fr]">
        <div className="glass-panel rounded-3xl p-6">
          <div className="flex flex-col items-start gap-6 sm:flex-row sm:items-center">
            <div className="skeleton size-40 rounded-full" />
            <div className="flex-1 space-y-3">
              <div className="skeleton h-3 w-28" />
              <div className="skeleton h-7 w-3/4" />
              <div className="skeleton h-4 w-full" />
              <div className="skeleton h-16 w-full rounded-2xl" />
            </div>
          </div>
        </div>
        <div className="glass-panel space-y-3 rounded-3xl p-6">
          <div className="skeleton h-4 w-40" />
          <div className="skeleton h-14 w-full rounded-xl" />
          <div className="skeleton h-14 w-full rounded-xl" />
          <div className="skeleton h-14 w-full rounded-xl" />
        </div>
      </div>
      <div className="grid gap-5 lg:grid-cols-[1.25fr_0.75fr]">
        <div className="glass-panel grid gap-3 rounded-3xl p-6 sm:grid-cols-2">
          {Array.from({ length: 8 }, (_, index) => (
            <div key={index} className="skeleton h-20 rounded-xl" />
          ))}
        </div>
        <div className="glass-panel space-y-3 rounded-3xl p-6">
          <div className="skeleton h-4 w-32" />
          <div className="skeleton h-4 w-full" />
          <div className="skeleton h-4 w-5/6" />
          <div className="skeleton h-4 w-2/3" />
        </div>
      </div>
    </div>
  );
}

function NextStepCard({ item }: { item: CompletenessItem | null }) {
  if (!item) {
    return (
      <Link
        href="/workspace/search"
        className="glass-inset group flex items-start gap-3 rounded-2xl border-mint-400/20 bg-mint-400/[0.05] p-4 transition-all duration-200 hover:border-mint-300/40 hover:bg-mint-400/[0.08]"
      >
        <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-lg border border-mint-400/30 bg-mint-400/10 text-mint-300">
          <CircleCheck aria-hidden="true" className="size-4" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-[13px] font-medium text-mint-100">
            All 11 signals are saved
          </span>
          <span className="mt-1 block text-xs leading-5 text-slate-400">
            Your profile is fully calibrated. Ranked project search can use
            every signal now.
          </span>
        </span>
        <ArrowRight
          aria-hidden="true"
          className="mt-1 size-4 shrink-0 text-slate-500 transition group-hover:translate-x-0.5 group-hover:text-mint-200"
        />
      </Link>
    );
  }

  return (
    <Link
      href={`/workspace/profile#section-${item.section}`}
      className="glass-inset group flex items-start gap-3 rounded-2xl p-4 transition-all duration-200 hover:border-signal-300/35 hover:bg-signal-300/[0.05]"
    >
      <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-lg border border-signal-300/25 bg-signal-300/[0.08] text-signal-200">
        <Sparkles aria-hidden="true" className="size-3.5" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block font-mono text-[10px] tracking-[0.14em] text-signal-300 uppercase">
          Next best step
        </span>
        <span className="mt-1 block text-[13px] font-medium text-white">
          {item.label}
        </span>
        <span className="mt-0.5 block text-xs leading-5 text-slate-400">
          {item.hint}
        </span>
      </span>
      <ArrowRight
        aria-hidden="true"
        className="mt-1 size-4 shrink-0 text-slate-500 transition group-hover:translate-x-0.5 group-hover:text-signal-200"
      />
    </Link>
  );
}

export function WorkspaceOverview() {
  const { session } = useAuth();
  const taxonomy = useTaxonomy();
  const [overview, setOverview] = useState<ProfileOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    api.profile
      .get(controller.signal)
      .then((next) => {
        if (!controller.signal.aborted) {
          setOverview(next);
          setLoading(false);
        }
      })
      .catch((caught: unknown) => {
        if (controller.signal.aborted) {
          return;
        }
        if (caught instanceof DOMException && caught.name === "AbortError") {
          return;
        }
        setError(describeError(caught));
        setLoading(false);
      });
    return () => controller.abort();
  }, [reloadKey]);

  if (!session) {
    return null;
  }

  const localPart = session.user.email.split("@")[0] ?? session.user.email;
  const user = session.user;
  const sessionInfo = session.session;
  const verified = Boolean(user.email_verified_at);

  const completeness = profileCompleteness(overview);
  const profile = overview?.profile ?? null;
  const skills = overview?.skills ?? [];
  const domains = overview?.domains ?? [];
  const summary = resolveProfileSummary(overview, taxonomy.data, LABEL_PACK);
  const taxonomyError = taxonomy.status === "error";
  const hasAnySavedData =
    profile !== null || skills.length > 0 || domains.length > 0;

  const snapshotFields = [
    {
      label: "Academic branch",
      value: labelOrFallback(
        Boolean(profile?.academic_branch_id),
        summary.branchName,
        taxonomy.status,
      ),
      set: Boolean(profile?.academic_branch_id),
    },
    {
      label: "Specialization",
      value: labelOrFallback(
        Boolean(profile?.specialization_id),
        summary.specializationName,
        taxonomy.status,
      ),
      set: Boolean(profile?.specialization_id),
    },
    {
      label: "Study level",
      value: summary.studyLevel ?? "Not set",
      set: Boolean(profile?.study_level),
    },
    {
      label: "Project category",
      value: labelOrFallback(
        Boolean(profile?.preferred_category_id),
        summary.categoryName,
        taxonomy.status,
      ),
      set: Boolean(profile?.preferred_category_id),
    },
    {
      label: "Difficulty target",
      value: summary.difficulty ?? "Not set",
      set: Boolean(profile?.preferred_difficulty),
    },
    {
      label: "Time available",
      value: summary.duration ?? "Not set",
      set: Boolean(profile?.available_duration),
    },
    {
      label: "Weekly hours",
      value:
        profile?.weekly_hours != null
          ? `${profile.weekly_hours} ${profile.weekly_hours === 1 ? "hour" : "hours"} / week`
          : "Not set",
      set: profile?.weekly_hours != null,
    },
    {
      label: "Hardware access",
      value: summary.hardware ?? "Not set",
      set: Boolean(profile?.available_hardware),
    },
  ];

  const heading =
    completeness.completed === completeness.total
      ? "Your compass is fully calibrated."
      : completeness.completed === 0
        ? "Let's calibrate your compass."
        : "Your compass is taking shape.";

  return (
    <div className="space-y-6">
      {/* Page header */}
      <div className="flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="eyebrow text-signal-300">
            Workspace · Signed in as {localPart}
          </p>
          <h1 className="balance mt-3 text-3xl font-semibold tracking-[-0.035em] text-white sm:text-[2.15rem]">
            Your academic compass
          </h1>
          <p className="pretty mt-2 max-w-2xl text-sm leading-6 text-slate-400">
            Everything ProjectScout knows about your goals, skills, and
            constraints — and how those signals feed ranked project search.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5 self-start sm:self-auto">
          <Link
            href="/workspace/search"
            className={buttonClasses({ variant: "secondary", size: "md" })}
          >
            <Telescope aria-hidden="true" className="size-4" />
            Search projects
          </Link>
          <Link
            href="/workspace/profile"
            className={buttonClasses({ size: "md" })}
          >
            <SquarePen aria-hidden="true" className="size-4" />
            {hasAnySavedData ? "Refine profile" : "Build your profile"}
          </Link>
        </div>
      </div>

      {taxonomyError ? (
        <div className="flex flex-col gap-3 rounded-2xl border border-ember-300/20 bg-ember-300/[0.05] p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-2.5">
            <AlertCircle
              aria-hidden="true"
              className="mt-0.5 size-4 shrink-0 text-ember-300"
            />
            <p className="text-[13px] leading-5 text-ember-100/90">
              The taxonomy service could not be reached, so some saved names
              cannot be resolved right now. {taxonomy.error}
            </p>
          </div>
          <Button variant="secondary" size="sm" onClick={taxonomy.retry}>
            Retry taxonomy
          </Button>
        </div>
      ) : null}

      {error ? (
        <div className="glass-panel rounded-3xl p-6">
          <ErrorPanel
            title="Could not load your profile"
            message={error}
            onRetry={() => {
              setLoading(true);
              setError(null);
              setReloadKey((value) => value + 1);
            }}
          />
        </div>
      ) : loading ? (
        <OverviewSkeleton />
      ) : (
        <>
          <ActivityHub />

          {/* Row 1: completeness + session */}
          <div className="grid gap-5 lg:grid-cols-[1.15fr_0.85fr]">
            <section className="glass-panel relative overflow-hidden rounded-3xl p-6">
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -top-24 -right-20 size-64 rounded-full bg-signal-400/[0.1] blur-3xl"
              />
              <div className="relative flex flex-col items-start gap-6 sm:flex-row sm:items-center">
                <CompletenessRing
                  percent={completeness.percent}
                  completed={completeness.completed}
                  total={completeness.total}
                  size="lg"
                />
                <div className="min-w-0 flex-1">
                  <p className="eyebrow text-signal-300">Profile depth</p>
                  <h2 className="balance mt-2 text-2xl font-semibold tracking-[-0.03em] text-white">
                    {heading}
                  </h2>
                  <p className="pretty mt-2 text-sm leading-6 text-slate-400">
                    {completeness.completed} of {completeness.total} profile
                    signals are saved. Each one makes ranked search results
                    more precise and easier to explain.
                  </p>
                  <div className="mt-4">
                    <NextStepCard item={completeness.nextItem} />
                  </div>
                  <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2">
                    <Link
                      href="/workspace/profile"
                      className={buttonClasses({
                        variant: completeness.nextItem ? "secondary" : "soft",
                        size: "sm",
                      })}
                    >
                      {completeness.nextItem
                        ? "Continue in profile builder"
                        : "Review your profile"}
                      <ArrowRight aria-hidden="true" className="size-3.5" />
                    </Link>
                    <span className="font-mono text-[10px] tracking-[0.1em] text-slate-600 uppercase">
                      Completeness reflects saved data
                    </span>
                  </div>
                </div>
              </div>
            </section>

            <section className="glass-panel relative overflow-hidden rounded-3xl p-6">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <span className="grid size-8 place-items-center rounded-xl border border-signal-300/20 bg-signal-300/[0.08] text-signal-200">
                    <ShieldCheck aria-hidden="true" className="size-4" />
                  </span>
                  <div>
                    <h2 className="text-sm font-semibold text-white">
                      Session &amp; security
                    </h2>
                    <p className="font-mono text-[10px] tracking-[0.12em] text-slate-500 uppercase">
                      This device
                    </p>
                  </div>
                </div>
                <span
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium",
                    verified
                      ? "border-mint-400/25 bg-mint-400/[0.08] text-mint-300"
                      : "border-white/10 bg-white/[0.04] text-slate-300",
                  )}
                >
                  <span
                    aria-hidden="true"
                    className={cn(
                      "size-1.5 rounded-full",
                      verified ? "bg-mint-400" : "bg-slate-400",
                    )}
                  />
                  {verified ? "Email verified" : "Unverified email"}
                </span>
              </div>

              <dl className="mt-5 space-y-3">
                <div className="glass-inset rounded-xl px-3.5 py-3">
                  <dt className="flex items-center gap-2 text-[11px] text-slate-500">
                    <Mail aria-hidden="true" className="size-3.5 shrink-0" />
                    Email address
                  </dt>
                  <dd className="mt-1 flex items-center justify-between gap-3 pl-[22px]">
                    <span
                      className="min-w-0 truncate text-[13px] font-medium text-slate-100"
                      title={user.email}
                    >
                      {user.email}
                    </span>
                    {!verified ? (
                      <Link
                        href="/verify-email"
                        className="shrink-0 text-xs font-medium text-signal-300 transition hover:text-signal-100"
                      >
                        Verify
                      </Link>
                    ) : (
                      <span className="shrink-0 font-mono text-[10px] text-slate-500">
                        {formatDateTime(user.email_verified_at as string)}
                      </span>
                    )}
                  </dd>
                </div>

                <div className="glass-inset rounded-xl px-3.5 py-3">
                  <dt className="flex items-center gap-2 text-[11px] text-slate-500">
                    <Clock aria-hidden="true" className="size-3.5 shrink-0" />
                    Session started
                  </dt>
                  <dd className="mt-1 flex items-center justify-between gap-3 pl-[22px]">
                    <span className="min-w-0 truncate text-[13px] font-medium text-slate-100">
                      {formatDateTime(sessionInfo.created_at)}
                    </span>
                    <span
                      className="shrink-0 font-mono text-[10px] text-slate-500"
                      title={formatDateTime(sessionInfo.created_at)}
                    >
                      {formatRelativeTime(sessionInfo.created_at)}
                    </span>
                  </dd>
                </div>

                <div className="glass-inset rounded-xl px-3.5 py-3">
                  <dt className="flex items-center gap-2 text-[11px] text-slate-500">
                    <LockKeyhole aria-hidden="true" className="size-3.5 shrink-0" />
                    Idle session expires
                  </dt>
                  <dd className="mt-1 flex items-center justify-between gap-3 pl-[22px]">
                    <span className="min-w-0 truncate text-[13px] font-medium text-slate-100">
                      {formatDateTime(sessionInfo.expires_at)}
                    </span>
                    <span
                      className="shrink-0 font-mono text-[10px] text-signal-300"
                      title={formatDateTime(sessionInfo.expires_at)}
                    >
                      {formatRelativeTime(sessionInfo.expires_at)}
                    </span>
                  </dd>
                </div>
              </dl>

              <p className="mt-4 text-[11px] leading-5 text-slate-500">
                Sessions slide while you stay active and stop at{" "}
                {formatDateTime(sessionInfo.absolute_expires_at)}. The session
                cookie is HttpOnly; every change requires the CSRF companion
                token.
              </p>
            </section>
          </div>

          {/* Row 2: snapshot + goals */}
          <div className="grid gap-5 lg:grid-cols-[1.25fr_0.75fr]">
            <section className="glass-panel rounded-3xl p-6">
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <span className="grid size-8 place-items-center rounded-xl border border-orbit-300/20 bg-orbit-300/[0.08] text-orbit-300">
                    <GraduationCap aria-hidden="true" className="size-4" />
                  </span>
                  <div>
                    <h2 className="text-sm font-semibold text-white">
                      Academic snapshot
                    </h2>
                    <p className="font-mono text-[10px] tracking-[0.12em] text-slate-500 uppercase">
                      Saved profile fields
                    </p>
                  </div>
                </div>
                <Link
                  href="/workspace/profile#section-profile"
                  className="inline-flex items-center gap-1.5 text-xs font-medium text-signal-300 transition hover:text-signal-100"
                >
                  Edit
                  <ArrowUpRight aria-hidden="true" className="size-3.5" />
                </Link>
              </div>

              <dl className="mt-5 grid gap-2.5 sm:grid-cols-2">
                {snapshotFields.map((field) => (
                  <div
                    key={field.label}
                    className="glass-inset rounded-xl px-3.5 py-3"
                  >
                    <dt className="font-mono text-[10px] tracking-[0.12em] text-slate-500 uppercase">
                      {field.label}
                    </dt>
                    <dd
                      className={cn(
                        "mt-1 text-[13px] font-medium",
                        field.set ? "text-slate-100" : "text-slate-500",
                      )}
                    >
                      {field.value}
                    </dd>
                  </div>
                ))}
              </dl>

              <p className="mt-4 text-[11px] text-slate-500">
                {profile
                  ? `Last saved ${formatRelativeTime(profile.updated_at)} · ${formatDateTime(profile.updated_at)}`
                  : "No profile fields saved yet. Skills and domains can be saved independently."}
              </p>
            </section>

            <section className="glass-panel flex flex-col rounded-3xl p-6">
              <div className="flex items-center gap-2.5">
                <span className="grid size-8 place-items-center rounded-xl border border-ember-300/20 bg-ember-300/[0.08] text-ember-200">
                  <Target aria-hidden="true" className="size-4" />
                </span>
                <div>
                  <h2 className="text-sm font-semibold text-white">
                    Learning goals
                  </h2>
                  <p className="font-mono text-[10px] tracking-[0.12em] text-slate-500 uppercase">
                    Your own words
                  </p>
                </div>
              </div>

              {profile?.learning_goals ? (
                <blockquote className="relative mt-5 flex-1">
                  <span
                    aria-hidden="true"
                    className="absolute -top-2 -left-1 font-serif text-5xl leading-none text-ember-300/20"
                  >
                    &ldquo;
                  </span>
                  <p className="pretty relative whitespace-pre-line pl-4 text-sm leading-7 text-slate-200">
                    {profile.learning_goals}
                  </p>
                </blockquote>
              ) : (
                <div className="mt-5 flex-1 rounded-2xl border border-dashed border-white/10 bg-white/[0.018] p-5">
                  <p className="text-sm font-medium text-slate-200">
                    No learning goals written yet
                  </p>
                  <p className="mt-1.5 text-[13px] leading-6 text-slate-400">
                    Describe what you want to learn or build. Ranked search
                    uses this as one signal among many.
                  </p>
                </div>
              )}

              <Link
                href="/workspace/profile#section-profile"
                className="mt-4 inline-flex items-center gap-1.5 text-xs font-medium text-signal-300 transition hover:text-signal-100"
              >
                {profile?.learning_goals ? "Update goals" : "Write your goals"}
                <ArrowRight aria-hidden="true" className="size-3.5" />
              </Link>
            </section>
          </div>

          {/* Row 3: skills + domains */}
          <div className="grid gap-5 md:grid-cols-2">
            <section className="glass-panel flex flex-col rounded-3xl p-6">
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <span className="grid size-8 place-items-center rounded-xl border border-signal-300/20 bg-signal-300/[0.08] text-signal-200">
                    <Code aria-hidden="true" className="size-4" />
                  </span>
                  <div>
                    <h2 className="text-sm font-semibold text-white">Skills</h2>
                    <p className="font-mono text-[10px] tracking-[0.12em] text-slate-500 uppercase">
                      What you bring
                    </p>
                  </div>
                </div>
                <span className="rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-0.5 font-mono text-[10px] text-slate-300">
                  {skills.length} saved
                </span>
              </div>

              {skills.length === 0 ? (
                <EmptyPanel
                  className="mt-5 flex-1"
                  icon={<Layers aria-hidden="true" className="size-5" />}
                  title="No skills saved yet"
                  description="Add the languages, tools, and methods you can bring to a project, each with a proficiency level."
                  action={
                    <Link
                      href="/workspace/profile#section-skills"
                      className={buttonClasses({ variant: "soft", size: "sm" })}
                    >
                      Add skills
                      <ArrowRight aria-hidden="true" className="size-3.5" />
                    </Link>
                  }
                />
              ) : (
                <ul
                  aria-label="Saved skills"
                  tabIndex={0}
                  className="scroll-slim mt-5 grid max-h-72 gap-2 overflow-y-auto rounded-md pr-1 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal-300 sm:grid-cols-2"
                >
                  {skills.map((item) => (
                    <li
                      key={item.skill_id}
                      className="glass-inset flex items-center justify-between gap-2 rounded-xl px-3 py-2.5"
                    >
                      <span className="truncate text-[13px] font-medium text-slate-100">
                        {item.skill.name}
                      </span>
                      <span
                        className={cn(
                          "inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2 py-0.5 text-[10px] font-medium",
                          PROFICIENCY_STYLES[item.proficiency],
                        )}
                      >
                        <span
                          aria-hidden="true"
                          className={cn(
                            "size-1.5 rounded-full",
                            PROFICIENCY_DOTS[item.proficiency],
                          )}
                        />
                        {PROFICIENCY_LABELS[item.proficiency]}
                      </span>
                    </li>
                  ))}
                </ul>
              )}

              <Link
                href="/workspace/profile#section-skills"
                className="mt-4 inline-flex items-center gap-1.5 text-xs font-medium text-signal-300 transition hover:text-signal-100"
              >
                Manage skills
                <ArrowRight aria-hidden="true" className="size-3.5" />
              </Link>
            </section>

            <section className="glass-panel flex flex-col rounded-3xl p-6">
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <span className="grid size-8 place-items-center rounded-xl border border-orbit-300/20 bg-orbit-300/[0.08] text-orbit-300">
                    <Compass aria-hidden="true" className="size-4" />
                  </span>
                  <div>
                    <h2 className="text-sm font-semibold text-white">
                      Interest domains
                    </h2>
                    <p className="font-mono text-[10px] tracking-[0.12em] text-slate-500 uppercase">
                      What pulls your curiosity
                    </p>
                  </div>
                </div>
                <span className="rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-0.5 font-mono text-[10px] text-slate-300">
                  {domains.length} selected
                </span>
              </div>

              {domains.length === 0 ? (
                <EmptyPanel
                  className="mt-5 flex-1"
                  icon={<Compass aria-hidden="true" className="size-5" />}
                  title="No domains selected yet"
                  description="Pick the fields that genuinely interest you. Branch-related suggestions are highlighted in the builder."
                  action={
                    <Link
                      href="/workspace/profile#section-domains"
                      className={buttonClasses({ variant: "soft", size: "sm" })}
                    >
                      Choose domains
                      <ArrowRight aria-hidden="true" className="size-3.5" />
                    </Link>
                  }
                />
              ) : (
                <ul
                  aria-label="Selected interest domains"
                  tabIndex={0}
                  className="scroll-slim mt-5 flex max-h-72 flex-wrap content-start gap-2 overflow-y-auto rounded-md pr-1 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal-300"
                >
                  {domains.map((domain) => (
                    <li
                      key={domain.id}
                      className="rounded-xl border border-orbit-300/20 bg-orbit-300/[0.07] px-2.5 py-1.5 text-xs font-medium text-orbit-300"
                    >
                      {domain.name}
                    </li>
                  ))}
                </ul>
              )}

              <Link
                href="/workspace/profile#section-domains"
                className="mt-4 inline-flex items-center gap-1.5 text-xs font-medium text-signal-300 transition hover:text-signal-100"
              >
                Manage domains
                <ArrowRight aria-hidden="true" className="size-3.5" />
              </Link>
            </section>
          </div>

          {/* Row 4: delivery horizon */}
          <section className="glass-panel relative overflow-hidden rounded-3xl p-6">
            <div
              aria-hidden="true"
              className="pointer-events-none absolute -right-20 -bottom-24 size-72 rounded-full bg-orbit-500/[0.09] blur-3xl"
            />
            <div className="relative flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
              <div>
                <p className="eyebrow text-signal-300">Delivery horizon</p>
                <h2 className="mt-2 text-xl font-semibold tracking-[-0.025em] text-white">
                  What is live and what comes next
                </h2>
              </div>
              <p className="max-w-md text-[13px] leading-5 text-slate-400">
                All core workspace phases are live and backed by PostgreSQL +
                pgvector, with no simulated or placeholder results.
              </p>
            </div>

            <ol className="relative mt-6 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {UPCOMING_PHASES.map((item) => {
                const Icon = item.icon;
                return (
                  <li
                    key={item.phase}
                    className={cn(
                      "relative rounded-2xl border p-4",
                      item.live
                        ? "border-signal-300/25 bg-gradient-to-br from-signal-300/[0.09] via-white/[0.02] to-transparent"
                        : "glass-inset",
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={cn(
                          "grid size-8 place-items-center rounded-xl border",
                          item.live
                            ? "border-signal-300/30 bg-signal-300/15 text-signal-100"
                            : "border-white/10 bg-white/[0.03] text-slate-500",
                        )}
                      >
                        <Icon aria-hidden="true" className="size-4" />
                      </span>
                      <span
                        className={cn(
                          "inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 font-mono text-[9px] font-medium tracking-[0.1em] uppercase",
                          item.live
                            ? "border-mint-400/30 bg-mint-400/10 text-mint-300"
                            : "border-white/10 bg-white/[0.03] text-slate-500",
                        )}
                      >
                        {item.live ? (
                          <span className="relative flex size-1.5">
                            <span className="absolute inline-flex size-full animate-ping rounded-full bg-mint-400 opacity-70" />
                            <span className="relative inline-flex size-1.5 rounded-full bg-mint-400" />
                          </span>
                        ) : null}
                        {item.status}
                      </span>
                    </div>
                    <p className="mt-3.5 font-mono text-[10px] tracking-[0.14em] text-slate-500 uppercase">
                      {item.phase}
                    </p>
                    <h3
                      className={cn(
                        "mt-1 text-sm font-semibold",
                        item.live ? "text-white" : "text-slate-300",
                      )}
                    >
                      {item.title}
                    </h3>
                    <p className="mt-1.5 text-xs leading-5 text-slate-500">
                      {item.body}
                    </p>
                  </li>
                );
              })}
            </ol>

            <p className="relative mt-4 flex items-center gap-2 text-[11px] text-slate-500">
              <Gauge aria-hidden="true" className="size-3.5 text-slate-500" />
              All 11 ProjectScout phases are implemented and verified locally.
              Nothing on this page is simulated or placeholder data.
            </p>
          </section>
        </>
      )}
    </div>
  );
}
