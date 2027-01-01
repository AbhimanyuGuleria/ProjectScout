"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  Bookmark,
  ClipboardList,
  Clock,
  Eye,
  Layers,
  Route,
  Search,
} from "lucide-react";

import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/spinner";
import { FadeIn } from "@/components/ui/motion";
import { api } from "@/lib/api";
import { formatRelativeTime } from "@/lib/labels";
import type { DashboardResponse } from "@/lib/types";

export function ActivityHub() {
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    api.profile
      .dashboard(controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) {
          setData(res);
        }
      })
      .catch(() => {
        // Non-blocking supplementary dashboard panel.
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, []);

  if (loading) {
    return <Skeleton className="h-44 w-full rounded-3xl" />;
  }

  if (!data) {
    return null;
  }

  const statCards = [
    {
      label: "Saved",
      value: data.counts.saved_projects,
      href: "/workspace/saved",
      icon: Bookmark,
    },
    {
      label: "Comparisons",
      value: data.counts.comparisons,
      href: "/workspace/comparisons",
      icon: Layers,
    },
    {
      label: "Learning gaps",
      value: data.counts.analysis_reports,
      href: "/workspace/roadmaps?tab=reports",
      icon: ClipboardList,
    },
    {
      label: "Roadmaps",
      value: data.counts.roadmaps,
      href: "/workspace/roadmaps",
      icon: Route,
    },
    {
      label: "Searches",
      value: data.counts.searches,
      href: "/workspace/search",
      icon: Search,
    },
    {
      label: "Views",
      value: data.counts.project_views,
      href: "/workspace/saved",
      icon: Eye,
    },
  ];

  return (
    <FadeIn>
    <Card className="p-6" aria-label="Activity summary">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="eyebrow text-violet-300">Your activity</p>
          <h2 className="mt-1 text-lg font-semibold text-white">
            Your workspace at a glance
          </h2>
        </div>
        <Link
          href="/workspace/search"
          className="text-xs font-medium text-violet-300 transition hover:text-white"
        >
          Find projects
        </Link>
      </div>

      <dl className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
        {statCards.map((card) => {
          const Icon = card.icon;
          return (
            <Link
              key={card.label}
              href={card.href}
              className="group rounded-2xl border border-white/10 bg-[#06060b]/70 p-3.5 transition-all duration-200 hover:-translate-y-0.5 hover:border-violet-400/40 hover:bg-violet-500/[0.06]"
            >
              <dt className="flex items-center gap-1.5 text-[11px] text-slate-400">
                <Icon
                  aria-hidden="true"
                  className="size-3.5 text-violet-400 transition-colors group-hover:text-violet-300"
                />
                {card.label}
              </dt>
              <dd className="mt-1.5 text-2xl font-semibold tabular-nums text-white">
                {card.value}
              </dd>
            </Link>
          );
        })}
      </dl>

      <div className="mt-5 grid gap-4 md:grid-cols-2">
        <div className="glass-inset rounded-2xl p-4">
          <p className="flex items-center gap-1.5 text-[11px] font-medium text-slate-400">
            <Search aria-hidden="true" className="size-3.5 text-signal-300" />
            Recent searches
          </p>
          {data.recent_searches.length === 0 ? (
            <p className="mt-2.5 text-xs leading-5 text-slate-500">
              No searches yet. Find projects to see your recent searches here.
            </p>
          ) : (
            <ul className="mt-2.5 space-y-2">
              {data.recent_searches.map((entry) => (
                <li
                  key={entry.id}
                  className="flex items-center justify-between gap-3 text-xs"
                >
                  <Link
                    href={`/workspace/search?queryId=${encodeURIComponent(entry.id)}`}
                    className="truncate text-slate-200 transition-colors hover:text-signal-200"
                  >
                    {entry.query_text}
                  </Link>
                  <span className="shrink-0 text-[10px] text-slate-500">
                    {formatRelativeTime(entry.created_at)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="glass-inset rounded-2xl p-4">
          <p className="flex items-center gap-1.5 text-[11px] font-medium text-slate-400">
            <Clock aria-hidden="true" className="size-3.5 text-orbit-300" />
            Recently viewed projects
          </p>
          {data.recent_views.length === 0 ? (
            <p className="mt-2.5 text-xs leading-5 text-slate-500">
              Projects you open will appear here.
            </p>
          ) : (
            <ul className="mt-2.5 space-y-2">
              {data.recent_views.map((entry, idx) => (
                <li
                  key={`${entry.project_id}-${idx}`}
                  className="flex items-center justify-between gap-3 text-xs"
                >
                  <Link
                    href={`/workspace/projects/${entry.project_id}`}
                    className="truncate text-slate-200 hover:text-signal-200"
                  >
                    {entry.project_title}
                  </Link>
                  <span className="shrink-0 text-[10px] text-slate-500">
                    {formatRelativeTime(entry.viewed_at)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </Card>
    </FadeIn>
  );
}
