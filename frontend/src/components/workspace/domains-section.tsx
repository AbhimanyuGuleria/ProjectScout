"use client";

import { useMemo, useState } from "react";
import { Check, Compass, Search, X } from "lucide-react";

import { SegmentedControl } from "@/components/ui/segmented";
import { branchShortLabel } from "@/lib/labels";
import type { Branch, TaxonomyTerm } from "@/lib/types";
import { MAX_DOMAINS } from "@/lib/validation";
import { cn } from "@/lib/utils";

import { SectionActions, SectionCard } from "./profile-ui";

type DomainFilter = "all" | "branch";

interface DomainsSectionProps {
  domains: TaxonomyTerm[];
  selectedIds: string[];
  /** The branch currently selected in the profile form, if any. */
  branch: Branch | null;
  dirty: boolean;
  saving: boolean;
  error: string | null;
  onToggle: (domainId: string) => void;
  onReset: () => void;
  onSave: () => void;
}

export function DomainsSection({
  domains,
  selectedIds,
  branch,
  dirty,
  saving,
  error,
  onToggle,
  onReset,
  onSave,
}: DomainsSectionProps) {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<DomainFilter>("all");

  const selectedSet = useMemo(() => new Set(selectedIds), [selectedIds]);
  const relatedIds = useMemo(
    () => new Set((branch?.domains ?? []).map((domain) => domain.id)),
    [branch],
  );

  const effectiveFilter: DomainFilter = branch ? filter : "all";
  const normalizedQuery = query.trim().toLowerCase();
  const filtered = domains.filter((domain) => {
    if (effectiveFilter === "branch" && !relatedIds.has(domain.id)) {
      return false;
    }
    if (!normalizedQuery) {
      return true;
    }
    return (
      domain.name.toLowerCase().includes(normalizedQuery) ||
      domain.slug.toLowerCase().includes(normalizedQuery) ||
      (domain.description?.toLowerCase().includes(normalizedQuery) ?? false)
    );
  });

  const atLimit = selectedIds.length >= MAX_DOMAINS;
  const progressPercent = Math.round((selectedIds.length / MAX_DOMAINS) * 100);
  const shortBranch = branch
    ? branchShortLabel(branch.slug, branch.name)
    : null;

  const filterOptions = branch
    ? ([
        { value: "all", label: `All ${domains.length}` },
        {
          value: "branch",
          label: `${shortBranch} related ${relatedIds.size}`,
        },
      ] as const)
    : [];

  return (
    <SectionCard
      id="section-domains"
      icon={<Compass aria-hidden="true" className="size-5" />}
      title="Interest domains"
      description="Choose the fields that genuinely pull your curiosity. Domains linked to your branch in the canonical taxonomy are marked as related."
      dirty={dirty}
      saving={saving}
    >
      <div className="space-y-4">
        {/* Selection progress */}
        <div className="glass-inset rounded-2xl p-3.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-[13px] font-medium text-slate-200">
              Selected domains
            </p>
            <span
              className={cn(
                "rounded-full border px-2.5 py-0.5 font-mono text-[10px]",
                atLimit
                  ? "border-ember-300/30 bg-ember-300/[0.08] text-ember-200"
                  : "border-white/10 bg-white/[0.04] text-slate-300",
              )}
            >
              {selectedIds.length} / {MAX_DOMAINS} selected
            </span>
          </div>
          <div
            role="progressbar"
            aria-label="Domains selected"
            aria-valuemin={0}
            aria-valuemax={MAX_DOMAINS}
            aria-valuenow={selectedIds.length}
            className="mt-3 h-1.5 overflow-hidden rounded-full bg-white/[0.06]"
          >
            <div
              className="h-full rounded-full bg-gradient-to-r from-orbit-400 via-signal-300 to-mint-300 transition-[width] duration-500 ease-out"
              style={{ width: `${progressPercent}%` }}
            />
          </div>
        </div>

        {/* Toolbar */}
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
          <div className="relative min-w-0 flex-1">
            <Search
              aria-hidden="true"
              className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-slate-500"
            />
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search domains…"
              aria-label="Search interest domains"
              autoComplete="off"
              spellCheck={false}
              className="field pr-10 pl-10"
            />
            {query ? (
              <button
                type="button"
                onClick={() => setQuery("")}
                aria-label="Clear domain search"
                className="absolute top-1/2 right-3 grid size-7 -translate-y-1/2 place-items-center rounded-lg text-slate-400 transition hover:bg-white/[0.06] hover:text-white"
              >
                <X aria-hidden="true" className="size-3.5" />
              </button>
            ) : null}
          </div>

          {branch ? (
            <SegmentedControl
              label="Filter domains by branch relation"
              value={effectiveFilter}
              options={filterOptions}
              onChange={setFilter}
              disabled={saving}
              className="shrink-0 lg:w-72"
            />
          ) : null}
        </div>

        <p className="text-xs leading-5 text-slate-500">
          {branch ? (
            effectiveFilter === "branch" ? (
              <>
                Showing {relatedIds.size}{" "}
                {relatedIds.size === 1 ? "domain" : "domains"} linked to{" "}
                <span className="text-slate-300">{branch.name}</span> in the
                canonical taxonomy.
              </>
            ) : (
              <>
                Filtering by{" "}
                <span className="text-slate-300">{branch.name}</span> highlights
                branch-related domains. Change your branch in section 01 to
                update this view.
              </>
            )
          ) : (
            <>
              Choose an academic branch in section 01 to unlock branch-related
              domain filtering. All {domains.length} canonical domains are shown
              for now.
            </>
          )}
        </p>

        {atLimit ? (
          <p className="rounded-xl border border-ember-300/20 bg-ember-300/[0.06] px-3.5 py-2.5 text-xs leading-5 text-ember-100/90">
            You have reached the limit of {MAX_DOMAINS} domains. Unselect one
            before choosing another.
          </p>
        ) : null}

        {filtered.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-white/10 bg-white/[0.018] px-5 py-8 text-center">
            <p className="text-sm font-medium text-slate-200">
              No domains match the current filters
            </p>
            <p className="mt-1 text-xs leading-5 text-slate-500">
              {normalizedQuery
                ? `Nothing matched “${query.trim()}”. Try a broader term or clear the search.`
                : "Switch the filter back to all domains to see every option."}
            </p>
            <button
              type="button"
              onClick={() => {
                setQuery("");
                setFilter("all");
              }}
              className="mt-4 rounded-full border border-white/12 bg-white/[0.04] px-3.5 py-1.5 text-xs font-medium text-slate-100 transition hover:border-signal-300/40 hover:bg-signal-300/[0.08]"
            >
              Clear filters
            </button>
          </div>
        ) : (
          <ul className="grid gap-2.5 sm:grid-cols-2">
            {filtered.map((domain) => {
              const selected = selectedSet.has(domain.id);
              const related = Boolean(branch) && relatedIds.has(domain.id);
              const blocked = !selected && atLimit;
              return (
                <li key={domain.id}>
                  <button
                    type="button"
                    onClick={() => onToggle(domain.id)}
                    disabled={blocked || saving}
                    aria-pressed={selected}
                    className={cn(
                      "flex h-full w-full items-start gap-3 rounded-2xl border p-3.5 text-left transition-all duration-200",
                      selected
                        ? "border-signal-300/40 bg-signal-300/[0.08] shadow-[inset_0_1px_0_rgba(255,255,255,0.06)]"
                        : "glass-inset hover:border-white/15 hover:bg-white/[0.03]",
                      blocked && "cursor-not-allowed opacity-45",
                      saving && "cursor-wait",
                    )}
                  >
                    <span
                      aria-hidden="true"
                      className={cn(
                        "mt-0.5 grid size-4.5 shrink-0 place-items-center rounded-md border transition",
                        selected
                          ? "border-signal-100 bg-signal-300 text-ink-950"
                          : "border-white/20 text-transparent",
                      )}
                    >
                      <Check className="size-3" strokeWidth={3} />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="flex flex-wrap items-center gap-1.5">
                        <span
                          className={cn(
                            "text-[13px] font-medium",
                            selected ? "text-white" : "text-slate-200",
                          )}
                        >
                          <span className="sr-only">
                            {blocked
                              ? "Domain limit reached: "
                              : selected
                                ? "Unselect domain: "
                                : "Select domain: "}
                          </span>
                          {domain.name}
                        </span>
                        {related ? (
                          <span className="rounded-full border border-orbit-300/25 bg-orbit-300/[0.09] px-1.5 py-0.5 font-mono text-[9px] tracking-[0.08em] text-orbit-300 uppercase">
                            Related
                          </span>
                        ) : null}
                      </span>
                      {domain.description ? (
                        <span className="mt-1 block text-xs leading-5 text-slate-500">
                          {domain.description}
                        </span>
                      ) : null}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      <SectionActions
        dirty={dirty}
        saving={saving}
        onSave={onSave}
        onReset={onReset}
        error={error}
        idleNote="Saving replaces your complete domain selection."
        saveLabel="Save domains"
      />
    </SectionCard>
  );
}
