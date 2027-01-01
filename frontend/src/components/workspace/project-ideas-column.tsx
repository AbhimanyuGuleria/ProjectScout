"use client";

import { useEffect, useState } from "react";
import {
  Clock,
  Lightbulb,
  RefreshCw,
  Search,
  Sparkles,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api, describeError, isApiError } from "@/lib/api";
import { DIFFICULTY_LABELS } from "@/lib/labels";
import type { ProjectIdeaItem } from "@/lib/types";
import { useAiStatus } from "@/lib/use-ai-status";

function IdeaSkeleton() {
  return (
    <div className="space-y-3" role="status" aria-label="Generating project ideas">
      {Array.from({ length: 3 }, (_, idx) => (
        <div
          key={idx}
          className="space-y-2.5 rounded-2xl border border-white/[0.08] bg-[#06060b]/60 p-4"
        >
          <div className="flex items-center justify-between gap-2">
            <div className="skeleton h-4 w-20 rounded-full" />
            <div className="skeleton h-3 w-16" />
          </div>
          <div className="skeleton h-4 w-3/4" />
          <div className="skeleton h-3.5 w-full" />
          <div className="skeleton h-3.5 w-5/6" />
          <div className="flex gap-1.5 pt-1">
            <div className="skeleton h-5 w-14 rounded-full" />
            <div className="skeleton h-5 w-16 rounded-full" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function ProjectIdeasColumn({
  query,
  onSearchIdea,
}: {
  query: string;
  onSearchIdea: (text: string) => void;
}) {
  const aiStatus = useAiStatus();
  const [ideas, setIdeas] = useState<ProjectIdeaItem[]>([]);
  const [model, setModel] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);

  const trimmed = query.trim();

  useEffect(() => {
    if (!trimmed || trimmed.length < 2 || aiStatus.loading || !aiStatus.available) {
      return;
    }

    const controller = new AbortController();
    const isRefresh = refreshTick > 0;

    api.search
      .ideas(
        { query: trimmed, count: 5 },
        { refresh: isRefresh, signal: controller.signal },
      )
      .then((res) => {
        if (controller.signal.aborted) {
          return;
        }
        setIdeas(res.ideas);
        setModel(res.model);
        setError(null);
      })
      .catch((caught: unknown) => {
        if (
          controller.signal.aborted ||
          (caught instanceof DOMException && caught.name === "AbortError")
        ) {
          return;
        }
        if (isApiError(caught) && caught.code === "AI_DISABLED") {
          setError("AI project ideas are not switched on right now.");
        } else {
          setError(describeError(caught));
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });

    return () => controller.abort();
  }, [trimmed, refreshTick, aiStatus.loading, aiStatus.available]);

  const showInitialSkeleton =
    trimmed.length >= 2 &&
    (aiStatus.loading ||
      (aiStatus.available && (loading || (ideas.length === 0 && !error))));

  return (
    <aside
      aria-labelledby="project-ideas-heading"
      className="xl:sticky xl:top-6"
    >
      <Card className="relative overflow-hidden border-violet-400/20 p-5">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-20 -right-16 size-48 rounded-full bg-violet-500/15 blur-3xl"
        />

        <div className="relative flex items-start justify-between gap-2">
          <div className="flex items-start gap-2.5">
            <span className="grid size-9 shrink-0 place-items-center rounded-xl border border-violet-400/30 bg-violet-500/15 text-violet-200">
              <Lightbulb aria-hidden="true" className="size-4" />
            </span>
            <div>
              <p className="font-mono text-[10px] font-medium tracking-[0.16em] text-violet-300 uppercase">
                Ideas for you
              </p>
              <h2
                id="project-ideas-heading"
                className="mt-0.5 text-base font-semibold text-white"
              >
                Projects you can build
              </h2>
            </div>
          </div>

          {aiStatus.available && trimmed.length >= 2 ? (
            <Button
              variant="ghost"
              size="icon"
              aria-label="Generate fresh project ideas"
              title="Generate fresh project ideas"
              disabled={loading}
              onClick={() => {
                setLoading(true);
                setError(null);
                setRefreshTick((t) => t + 1);
              }}
            >
              <RefreshCw
                aria-hidden="true"
                className={loading ? "size-4 animate-spin" : "size-4"}
              />
            </Button>
          ) : null}
        </div>

        <p className="relative mt-2 text-xs leading-5 text-slate-400">
          Original project concepts tailored to your search and profile. These
          are ideas to build yourself, not existing links.
        </p>

        <div className="relative mt-4">
          {!aiStatus.loading && !aiStatus.available ? (
            <p className="rounded-2xl border border-white/[0.08] bg-[#06060b]/60 p-4 text-xs leading-5 text-slate-400">
              {aiStatus.message ??
                "AI project ideas are not switched on for this server yet."}
            </p>
          ) : error ? (
            <div className="space-y-3 rounded-2xl border border-amber-400/20 bg-amber-400/[0.06] p-4">
              <p className="text-xs leading-5 text-amber-100">{error}</p>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  setLoading(true);
                  setError(null);
                  setRefreshTick((t) => t + 1);
                }}
              >
                Try again
              </Button>
            </div>
          ) : showInitialSkeleton || loading ? (
            <IdeaSkeleton />
          ) : ideas.length > 0 ? (
            <ul className="space-y-3">
              {ideas.map((idea) => (
                <li
                  key={idea.title}
                  className="group rounded-2xl border border-white/10 bg-[#06060b]/70 p-4 transition-colors hover:border-violet-400/35"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <Badge
                      variant={
                        idea.difficulty === "beginner"
                          ? "success"
                          : idea.difficulty === "advanced"
                            ? "warning"
                            : "default"
                      }
                    >
                      {DIFFICULTY_LABELS[idea.difficulty] ?? idea.difficulty}
                    </Badge>
                    <span className="inline-flex items-center gap-1 text-[11px] text-slate-400">
                      <Clock aria-hidden="true" className="size-3" />
                      {idea.estimated_time}
                    </span>
                  </div>

                  <h3 className="mt-2.5 text-sm font-semibold text-white">
                    {idea.title}
                  </h3>
                  <p className="mt-1 text-xs leading-5 text-slate-300">
                    {idea.pitch}
                  </p>

                  {idea.core_stack.length > 0 ? (
                    <ul className="mt-2.5 flex flex-wrap gap-1">
                      {idea.core_stack.map((tech) => (
                        <li
                          key={tech}
                          className="rounded-full border border-white/10 bg-white/[0.04] px-2 py-0.5 text-[10px] font-medium text-slate-300"
                        >
                          {tech}
                        </li>
                      ))}
                    </ul>
                  ) : null}

                  <p className="mt-2.5 border-t border-white/[0.07] pt-2 text-[11px] leading-5 text-slate-400">
                    <span className="font-medium text-violet-300">
                      Day 1:{" "}
                    </span>
                    {idea.first_step}
                  </p>

                  <button
                    type="button"
                    onClick={() => onSearchIdea(idea.title)}
                    className="mt-2.5 inline-flex items-center gap-1 text-[11px] font-medium text-violet-300 transition hover:text-white"
                  >
                    <Search aria-hidden="true" className="size-3" />
                    Search related projects
                  </button>
                </li>
              ))}
            </ul>
          ) : null}

          {ideas.length > 0 && model ? (
            <p className="mt-3 flex items-center gap-1.5 text-[10px] text-slate-500">
              <Sparkles aria-hidden="true" className="size-3 text-violet-400" />
              Generated as original ideas ({model})
            </p>
          ) : null}
        </div>
      </Card>
    </aside>
  );
}
