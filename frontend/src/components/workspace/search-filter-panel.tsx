"use client";

import { useMemo, useState } from "react";
import {
  Check,
  ChevronDown,
  ListFilter,
  RotateCcw,
  Search,
  X,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  DIFFICULTY_LABELS,
  DURATION_LABELS,
  HARDWARE_LABELS,
} from "@/lib/labels";
import {
  activeFilterCount,
  searchFiltersFromDraft,
  SEARCH_MAX_DOMAINS,
  SEARCH_MAX_TECHNOLOGIES,
  type SearchFilterDraft,
} from "@/lib/search";
import type {
  DifficultyLevel,
  DurationBucket,
  HardwareLevel,
  TaxonomyResponse,
  TaxonomyTerm,
} from "@/lib/types";
import type { TaxonomyState } from "@/lib/use-taxonomy";
import { cn } from "@/lib/utils";

interface SearchFilterPanelProps {
  taxonomy: TaxonomyResponse | null;
  taxonomyStatus: TaxonomyState["status"];
  onRetryTaxonomy: () => void;
  draft: SearchFilterDraft;
  onChange: (next: SearchFilterDraft) => void;
  onReset: () => void;
  disabled: boolean;
}

function FilterSelect({
  label,
  value,
  onChange,
  disabled,
  children,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
  children: React.ReactNode;
}) {
  return (
    <label className="block min-w-0">
      <span className="text-xs font-medium text-slate-300">{label}</span>
      <select
        value={value}
        onChange={(event) => onChange(event.target.value)}
        disabled={disabled}
        className="field mt-1.5 text-sm"
      >
        {children}
      </select>
    </label>
  );
}

function FilterMultiSelect({
  label,
  description,
  searchPlaceholder,
  options,
  selectedIds,
  maxSelected,
  disabled,
  onToggle,
  onClear,
}: {
  label: string;
  description: string;
  searchPlaceholder: string;
  options: TaxonomyTerm[];
  selectedIds: string[];
  maxSelected: number;
  disabled?: boolean;
  onToggle: (id: string) => void;
  onClear: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const selectedSet = useMemo(() => new Set(selectedIds), [selectedIds]);
  const selectedNames = useMemo(
    () =>
      selectedIds.map((id) => ({
        id,
        name: options.find((option) => option.id === id)?.name ?? "Selected",
      })),
    [options, selectedIds],
  );
  const normalizedQuery = query.trim().toLowerCase();
  const filtered = useMemo(() => {
    if (!normalizedQuery) {
      return options;
    }
    return options.filter(
      (option) =>
        option.name.toLowerCase().includes(normalizedQuery) ||
        option.slug.toLowerCase().includes(normalizedQuery),
    );
  }, [normalizedQuery, options]);
  const atLimit = selectedIds.length >= maxSelected;

  return (
    <div className="glass-inset rounded-2xl p-3.5">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        disabled={disabled}
        className="flex w-full items-center justify-between gap-3 text-left disabled:cursor-not-allowed disabled:opacity-55"
      >
        <span className="min-w-0">
          <span className="flex flex-wrap items-center gap-2">
            <span className="text-[13px] font-medium text-slate-100">
              {label}
            </span>
            <span
              className={cn(
                "rounded-full border px-2 py-0.5 font-mono text-[10px]",
                selectedIds.length > 0
                  ? "border-signal-300/25 bg-signal-300/[0.08] text-signal-200"
                  : "border-white/10 bg-white/[0.04] text-slate-400",
              )}
            >
              {selectedIds.length} selected
            </span>
          </span>
          <span className="mt-1 block text-xs leading-5 text-slate-500">
            {description}
          </span>
        </span>
        <ChevronDown
          aria-hidden="true"
          className={cn(
            "size-4 shrink-0 text-slate-400 transition-transform duration-200",
            open && "rotate-180",
          )}
        />
      </button>

      {selectedNames.length > 0 ? (
        <ul
          aria-label={`Selected ${label.toLowerCase()}`}
          className="mt-3 flex flex-wrap gap-1.5"
        >
          {selectedNames.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                onClick={() => onToggle(item.id)}
                disabled={disabled}
                aria-label={`Remove ${item.name}`}
                className="inline-flex items-center gap-1.5 rounded-full border border-signal-300/25 bg-signal-300/[0.08] px-2.5 py-1 text-[11px] font-medium text-signal-100 transition hover:border-rose-300/35 hover:bg-rose-400/[0.1] hover:text-rose-100"
              >
                {item.name}
                <X aria-hidden="true" className="size-3" />
              </button>
            </li>
          ))}
        </ul>
      ) : null}

      {open ? (
        <div className="mt-3 space-y-2.5 border-t border-white/[0.07] pt-3">
          <div className="relative">
            <Search
              aria-hidden="true"
              className="pointer-events-none absolute top-1/2 left-3 size-3.5 -translate-y-1/2 text-slate-500"
            />
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder={searchPlaceholder}
              aria-label={searchPlaceholder}
              autoComplete="off"
              spellCheck={false}
              className="field py-2 pr-9 pl-9 text-sm"
            />
            {query ? (
              <button
                type="button"
                onClick={() => setQuery("")}
                aria-label="Clear filter search"
                className="absolute top-1/2 right-2.5 grid size-6 -translate-y-1/2 place-items-center rounded-md text-slate-400 transition hover:bg-white/[0.06] hover:text-white"
              >
                <X aria-hidden="true" className="size-3" />
              </button>
            ) : null}
          </div>

          {options.length === 0 ? (
            <p className="px-1 py-3 text-xs leading-5 text-slate-500">
              Filter options are not available right now, so this list cannot
              be changed.
            </p>
          ) : filtered.length === 0 ? (
            <p className="px-1 py-3 text-xs leading-5 text-slate-500">
              No options match &ldquo;{query.trim()}&rdquo;.
            </p>
          ) : (
            <ul
              tabIndex={0}
              className="scroll-slim grid max-h-56 gap-1 overflow-y-auto rounded-lg pr-1 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal-300 sm:grid-cols-2"
            >
              {filtered.map((option) => {
                const selected = selectedSet.has(option.id);
                const blocked = !selected && atLimit;
                return (
                  <li key={option.id}>
                    <button
                      type="button"
                      role="checkbox"
                      aria-checked={selected}
                      disabled={disabled || blocked}
                      onClick={() => onToggle(option.id)}
                      className={cn(
                        "flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-xs transition",
                        selected
                          ? "bg-signal-300/[0.09] text-signal-100"
                          : "text-slate-300 hover:bg-white/[0.04] hover:text-white",
                        blocked && "cursor-not-allowed opacity-40",
                      )}
                    >
                      <span
                        aria-hidden="true"
                        className={cn(
                          "grid size-4 shrink-0 place-items-center rounded border transition",
                          selected
                            ? "border-signal-100 bg-signal-300 text-ink-950"
                            : "border-white/20 text-transparent",
                        )}
                      >
                        <Check className="size-2.5" strokeWidth={3} />
                      </span>
                      <span className="min-w-0 flex-1 truncate">
                        {option.name}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}

          <div className="flex items-center justify-between gap-2 text-[11px] text-slate-500">
            <span>
              {selectedIds.length} of {maxSelected} maximum
            </span>
            {selectedIds.length > 0 ? (
              <button
                type="button"
                onClick={onClear}
                disabled={disabled}
                className="font-medium text-signal-300 transition hover:text-signal-100"
              >
                Clear selection
              </button>
            ) : null}
          </div>
        </div>
      ) : null}
    </div>
  );
}

export function SearchFilterPanel({
  taxonomy,
  taxonomyStatus,
  onRetryTaxonomy,
  draft,
  onChange,
  onReset,
  disabled,
}: SearchFilterPanelProps) {
  const [open, setOpen] = useState(false);
  const activeCount = activeFilterCount(searchFiltersFromDraft(draft));
  const taxonomyReady = taxonomyStatus === "ready" && taxonomy !== null;
  const taxonomyUnavailable = !taxonomyReady;

  return (
    <section
      aria-labelledby="search-filters-title"
      className="glass-panel relative overflow-hidden rounded-3xl p-5 sm:p-6"
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-24 -right-16 size-56 rounded-full bg-orbit-400/[0.08] blur-3xl"
      />
      <div className="relative flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <span className="grid size-10 shrink-0 place-items-center rounded-2xl border border-orbit-300/20 bg-orbit-300/[0.08] text-orbit-300">
            <ListFilter aria-hidden="true" className="size-5" />
          </span>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2
                id="search-filters-title"
                className="text-lg font-semibold tracking-[-0.02em] text-white"
              >
                Refine filters (optional)
              </h2>
              {activeCount > 0 ? (
                <span className="rounded-full border border-signal-300/25 bg-signal-300/[0.08] px-2 py-0.5 text-[10px] font-medium text-signal-200">
                  {activeCount} applied
                </span>
              ) : null}
            </div>
            <p className="mt-1 max-w-2xl text-[13px] leading-6 text-slate-400">
              Add must-have filters to narrow results. Leave them empty to let
              your description and profile guide the search.
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {activeCount > 0 ? (
            <Button
              variant="ghost"
              size="sm"
              onClick={onReset}
              disabled={disabled}
            >
              <RotateCcw aria-hidden="true" className="size-3.5" />
              Clear filters
            </Button>
          ) : null}
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setOpen((value) => !value)}
            aria-expanded={open}
            aria-controls="search-filters-body"
          >
            {open ? "Hide filters" : "Show filters"}
            <ChevronDown
              aria-hidden="true"
              className={cn(
                "size-4 transition-transform duration-200",
                open && "rotate-180",
              )}
            />
          </Button>
        </div>
      </div>

      {open ? (
        <div id="search-filters-body" className="relative">
          {taxonomyUnavailable ? (
            <div className="relative mt-5 flex flex-col gap-2 rounded-xl border border-white/10 bg-white/[0.03] px-3.5 py-3 text-xs leading-5 text-slate-400 sm:flex-row sm:items-center sm:justify-between">
              {taxonomyStatus === "error" ? (
                <>
                  <span>
                    Filter options could not load right now, so these filters
                    are turned off. Try again in a moment.
                  </span>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={onRetryTaxonomy}
                  >
                    Try again
                  </Button>
                </>
              ) : (
                <span>Loading filter options…</span>
              )}
            </div>
          ) : null}

          <div className="relative mt-5 grid gap-3.5 sm:grid-cols-2 xl:grid-cols-3">
            <FilterSelect
              label="Branch"
              value={draft.branch_id}
              disabled={disabled || taxonomyUnavailable}
              onChange={(value) => onChange({ ...draft, branch_id: value })}
            >
              <option value="">Any branch</option>
              {(taxonomy?.branches ?? []).map((branch) => (
                <option key={branch.id} value={branch.id}>
                  {branch.name}
                </option>
              ))}
            </FilterSelect>

            <FilterSelect
              label="Project type"
              value={draft.category_id}
              disabled={disabled || taxonomyUnavailable}
              onChange={(value) => onChange({ ...draft, category_id: value })}
            >
              <option value="">Any project type</option>
              {(taxonomy?.categories ?? []).map((category) => (
                <option key={category.id} value={category.id}>
                  {category.name}
                </option>
              ))}
            </FilterSelect>

            <FilterSelect
              label="Difficulty"
              value={draft.difficulty}
              disabled={disabled}
              onChange={(value) =>
                onChange({ ...draft, difficulty: value as DifficultyLevel | "" })
              }
            >
              <option value="">Any difficulty</option>
              {(
                Object.entries(DIFFICULTY_LABELS) as [DifficultyLevel, string][]
              ).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </FilterSelect>

            <FilterSelect
              label="Time available"
              value={draft.duration}
              disabled={disabled}
              onChange={(value) =>
                onChange({ ...draft, duration: value as DurationBucket | "" })
              }
            >
              <option value="">Any time</option>
              {(Object.entries(DURATION_LABELS) as [DurationBucket, string][]).map(
                ([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ),
              )}
            </FilterSelect>

            <FilterSelect
              label="Hardware you have"
              value={draft.hardware}
              disabled={disabled}
              onChange={(value) =>
                onChange({ ...draft, hardware: value as HardwareLevel | "" })
              }
            >
              <option value="">Any hardware</option>
              {(Object.entries(HARDWARE_LABELS) as [HardwareLevel, string][]).map(
                ([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ),
              )}
            </FilterSelect>
          </div>

          <div className="relative mt-4 grid gap-3.5 lg:grid-cols-2">
            <FilterMultiSelect
              label="Topics"
              description="Match projects tagged with any selected topic."
              searchPlaceholder="Search topics…"
              options={taxonomy?.domains ?? []}
              selectedIds={draft.domain_ids}
              maxSelected={SEARCH_MAX_DOMAINS}
              disabled={disabled || taxonomyUnavailable}
              onToggle={(id) => {
                const exists = draft.domain_ids.includes(id);
                if (exists) {
                  onChange({
                    ...draft,
                    domain_ids: draft.domain_ids.filter((item) => item !== id),
                  });
                } else if (draft.domain_ids.length < SEARCH_MAX_DOMAINS) {
                  onChange({
                    ...draft,
                    domain_ids: [...draft.domain_ids, id],
                  });
                }
              }}
              onClear={() => onChange({ ...draft, domain_ids: [] })}
            />
            <FilterMultiSelect
              label="Technologies"
              description="Match projects that use any selected skill or tool."
              searchPlaceholder="Search technologies…"
              options={taxonomy?.skills ?? []}
              selectedIds={draft.technology_ids}
              maxSelected={SEARCH_MAX_TECHNOLOGIES}
              disabled={disabled || taxonomyUnavailable}
              onToggle={(id) => {
                const exists = draft.technology_ids.includes(id);
                if (exists) {
                  onChange({
                    ...draft,
                    technology_ids: draft.technology_ids.filter(
                      (item) => item !== id,
                    ),
                  });
                } else if (draft.technology_ids.length < SEARCH_MAX_TECHNOLOGIES) {
                  onChange({
                    ...draft,
                    technology_ids: [...draft.technology_ids, id],
                  });
                }
              }}
              onClear={() => onChange({ ...draft, technology_ids: [] })}
            />
          </div>
        </div>
      ) : null}
    </section>
  );
}
