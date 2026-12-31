"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  Bookmark,
  CheckSquare,
  Layers,
  Square,
  Trash2,
} from "lucide-react";

import { useToast } from "@/components/providers/toast-provider";
import { Button, buttonClasses } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/spinner";
import { EmptyPanel, ErrorPanel } from "@/components/ui/state-panel";
import { api, describeError } from "@/lib/api";
import { formatDateTime, SOURCE_LABELS } from "@/lib/labels";
import type { SavedProject } from "@/lib/types";
import { cn } from "@/lib/utils";

export function SavedProjectsView() {
  const router = useRouter();
  const { toast } = useToast();
  const [items, setItems] = useState<SavedProject[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [creatingComparison, setCreatingComparison] = useState(false);
  const [removingId, setRemovingId] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  function load() {
    setLoading(true);
    setError(null);
    setReloadKey((k) => k + 1);
  }

  useEffect(() => {
    const controller = new AbortController();
    api.savedProjects
      .list(controller.signal)
      .then((res) => {
        if (controller.signal.aborted) {
          return;
        }
        setItems(res.items);
        setSelected((prev) =>
          prev.filter((id) => res.items.some((item) => item.project_id === id)),
        );
        setError(null);
      })
      .catch((caught) => {
        if (!controller.signal.aborted) {
          setError(describeError(caught));
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [reloadKey]);

  function toggleSelected(projectId: string) {
    setSelected((current) => {
      if (current.includes(projectId)) {
        return current.filter((id) => id !== projectId);
      }
      if (current.length >= 4) {
        toast({
          tone: "error",
          title: "Comparison limit reached",
          description: "You can compare up to 4 projects at a time.",
        });
        return current;
      }
      return [...current, projectId];
    });
  }

  async function handleRemove(projectId: string) {
    setRemovingId(projectId);
    try {
      await api.savedProjects.remove(projectId);
      setItems((prev) => prev.filter((item) => item.project_id !== projectId));
      setSelected((prev) => prev.filter((id) => id !== projectId));
      toast({ tone: "success", title: "Removed from saved projects" });
    } catch (caught) {
      toast({
        tone: "error",
        title: "Could not remove project",
        description: describeError(caught),
      });
    } finally {
      setRemovingId(null);
    }
  }

  async function handleCompareSelected() {
    if (selected.length < 2 || creatingComparison) {
      return;
    }
    setCreatingComparison(true);
    try {
      const comparison = await api.comparisons.create({
        project_ids: selected,
      });
      toast({
        tone: "success",
        title: "Comparison created",
        description: `Side-by-side table built for ${selected.length} saved projects.`,
      });
      router.push(`/workspace/comparisons?id=${encodeURIComponent(comparison.id)}`);
    } catch (caught) {
      toast({
        tone: "error",
        title: "Could not create comparison",
        description: describeError(caught),
      });
    } finally {
      setCreatingComparison(false);
    }
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="eyebrow text-signal-300">Shortlist</p>
          <h1 className="mt-1.5 text-2xl font-semibold tracking-[-0.03em] text-white sm:text-3xl">
            Saved projects
          </h1>
          <p className="mt-1.5 max-w-2xl text-sm text-slate-400">
            Select 2 to 4 saved projects to compare them side by side. Each row
            shows whether a detail came from the source, from our tags, or from
            an estimate.
          </p>
        </div>
        <Button
          variant="primary"
          disabled={selected.length < 2}
          loading={creatingComparison}
          onClick={() => void handleCompareSelected()}
        >
          <Layers aria-hidden="true" className="size-4" />
          Compare selected ({selected.length}/4)
        </Button>
      </header>

      {loading ? (
        <div className="space-y-3">
          <Skeleton className="h-28 w-full rounded-3xl" />
          <Skeleton className="h-28 w-full rounded-3xl" />
        </div>
      ) : error ? (
        <ErrorPanel
          title="Could not load saved projects"
          message={error}
          onRetry={() => load()}
        />
      ) : items.length === 0 ? (
        <EmptyPanel
          icon={<Bookmark aria-hidden="true" className="size-5" />}
          title="No saved projects yet"
          description="Find projects and save the ones you want to inspect or compare side by side."
          action={
            <Link
              href="/workspace/search"
              className={buttonClasses({ variant: "primary" })}
            >
              Search projects
              <ArrowRight aria-hidden="true" className="size-4" />
            </Link>
          }
        />
      ) : (
        <ul className="space-y-3.5">
          {items.map((item) => {
            const isSelected = selected.includes(item.project_id);
            const sources = Array.from(
              new Set(
                item.project.sources.map(
                  (src) => SOURCE_LABELS[src.source] ?? src.source,
                ),
              ),
            );
            return (
              <li
                key={item.project_id}
                className={cn(
                  "glass-panel rounded-3xl p-5 transition-colors",
                  isSelected && "border-signal-300/35 bg-signal-300/[0.04]",
                )}
              >
                <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      {sources.map((label) => (
                        <span
                          key={label}
                          className="rounded-full border border-signal-300/20 bg-signal-300/[0.07] px-2.5 py-0.5 text-[10px] font-medium tracking-[0.06em] text-signal-200 uppercase"
                        >
                          {label}
                        </span>
                      ))}
                      <span className="text-[10px] text-slate-500">
                        Saved {formatDateTime(item.created_at)}
                      </span>
                    </div>
                    <h2 className="mt-2 text-lg font-semibold text-white">
                      <Link
                        href={`/workspace/projects/${item.project_id}`}
                        className="transition-colors hover:text-signal-200"
                      >
                        {item.project.title}
                      </Link>
                    </h2>
                    {item.project.summary ? (
                      <p className="mt-1.5 line-clamp-2 text-sm text-slate-400">
                        {item.project.summary}
                      </p>
                    ) : null}
                  </div>
                  <div className="flex flex-wrap items-center gap-2 sm:shrink-0">
                    <Button
                      variant={isSelected ? "primary" : "secondary"}
                      size="sm"
                      onClick={() => toggleSelected(item.project_id)}
                      aria-pressed={isSelected}
                    >
                      {isSelected ? (
                        <CheckSquare aria-hidden="true" className="size-4" />
                      ) : (
                        <Square aria-hidden="true" className="size-4" />
                      )}
                      {isSelected ? "Selected" : "Compare"}
                    </Button>
                    <Link
                      href={`/workspace/projects/${item.project_id}`}
                      className={buttonClasses({
                        variant: "secondary",
                        size: "sm",
                      })}
                    >
                      Details
                    </Link>
                    <Button
                      variant="ghost"
                      size="sm"
                      loading={removingId === item.project_id}
                      onClick={() => void handleRemove(item.project_id)}
                      aria-label={`Remove ${item.project.title}`}
                    >
                      <Trash2 aria-hidden="true" className="size-4 text-rose-300" />
                    </Button>
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
