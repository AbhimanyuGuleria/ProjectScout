"use client";

import { useMemo, useState } from "react";
import { CircleCheck, Code, Plus, Search, X } from "lucide-react";

import { SegmentedControl } from "@/components/ui/segmented";
import type {
  SkillProficiency,
  SkillSelection,
  TaxonomyTerm,
  UserSkill,
} from "@/lib/types";
import { MAX_SKILLS } from "@/lib/validation";
import { cn } from "@/lib/utils";

import { SectionActions, SectionCard } from "./profile-ui";

const PROFICIENCY_OPTIONS: { value: SkillProficiency; label: string }[] = [
  { value: "beginner", label: "Beginner" },
  { value: "intermediate", label: "Intermediate" },
  { value: "advanced", label: "Advanced" },
];

interface SkillsSectionProps {
  catalog: TaxonomyTerm[];
  savedSkills: UserSkill[];
  selections: SkillSelection[];
  dirty: boolean;
  saving: boolean;
  error: string | null;
  onToggle: (skillId: string) => void;
  onChangeProficiency: (skillId: string, proficiency: SkillProficiency) => void;
  onReset: () => void;
  onSave: () => void;
}

export function SkillsSection({
  catalog,
  savedSkills,
  selections,
  dirty,
  saving,
  error,
  onToggle,
  onChangeProficiency,
  onReset,
  onSave,
}: SkillsSectionProps) {
  const [query, setQuery] = useState("");

  const catalogById = useMemo(
    () => new Map(catalog.map((skill) => [skill.id, skill])),
    [catalog],
  );
  const savedSkillById = useMemo(
    () => new Map(savedSkills.map((item) => [item.skill_id, item.skill])),
    [savedSkills],
  );
  const selectedIds = useMemo(
    () => new Set(selections.map((item) => item.skill_id)),
    [selections],
  );

  const selectedRows = selections.map((selection) => {
    const term =
      catalogById.get(selection.skill_id) ??
      savedSkillById.get(selection.skill_id) ?? {
        id: selection.skill_id,
        slug: "",
        name: "Unavailable skill",
        description: "This skill is no longer in the canonical catalogue.",
      };
    return { selection, term };
  });

  const normalizedQuery = query.trim().toLowerCase();
  const filtered = catalog.filter((skill) => {
    if (!normalizedQuery) {
      return true;
    }
    return (
      skill.name.toLowerCase().includes(normalizedQuery) ||
      skill.slug.toLowerCase().includes(normalizedQuery) ||
      (skill.description?.toLowerCase().includes(normalizedQuery) ?? false)
    );
  });

  const atLimit = selections.length >= MAX_SKILLS;

  return (
    <SectionCard
      id="section-skills"
      icon={<Code aria-hidden="true" className="size-5" />}
      title="Skills"
      description="Add the languages, tools, and methods you can bring to a project. Each skill carries your own proficiency estimate."
      dirty={dirty}
      saving={saving}
    >
      <div className="space-y-5">
        {/* Selected skills */}
        <div className="rounded-2xl border border-white/[0.07] bg-ink-950/35 p-3.5 sm:p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="text-[13px] font-semibold text-white">
                Your selected skills
              </p>
              <p className="mt-0.5 text-xs text-slate-500">
                Proficiency is self-reported and used later as a transparent
                fit signal.
              </p>
            </div>
            <span
              className={cn(
                "rounded-full border px-2.5 py-0.5 font-mono text-[10px]",
                atLimit
                  ? "border-ember-300/30 bg-ember-300/[0.08] text-ember-200"
                  : "border-white/10 bg-white/[0.04] text-slate-300",
              )}
            >
              {selections.length} / {MAX_SKILLS} selected
            </span>
          </div>

          {selectedRows.length === 0 ? (
            <div className="mt-3.5 flex items-start gap-3 rounded-xl border border-dashed border-white/10 bg-white/[0.018] px-3.5 py-4">
              <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-lg border border-signal-300/20 bg-signal-300/[0.07] text-signal-200">
                <Plus aria-hidden="true" className="size-4" />
              </span>
              <div>
                <p className="text-[13px] font-medium text-slate-200">
                  No skills selected yet
                </p>
                <p className="mt-0.5 text-xs leading-5 text-slate-500">
                  Search the catalogue below and click a skill to add it. New
                  skills start at intermediate proficiency; adjust as needed.
                </p>
              </div>
            </div>
          ) : (
            <ul className="mt-3.5 space-y-2">
              {selectedRows.map(({ selection, term }) => (
                <li
                  key={selection.skill_id}
                  className="glass-inset flex flex-col gap-3 rounded-xl p-3 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0">
                    <p className="truncate text-[13px] font-medium text-slate-100">
                      {term.name}
                    </p>
                    {term.description ? (
                      <p className="mt-0.5 line-clamp-1 text-xs text-slate-500">
                        {term.description}
                      </p>
                    ) : null}
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <SegmentedControl
                      label={`Proficiency for ${term.name}`}
                      value={selection.proficiency}
                      options={PROFICIENCY_OPTIONS}
                      onChange={(value) =>
                        onChangeProficiency(selection.skill_id, value)
                      }
                      disabled={saving}
                      size="sm"
                      className="w-full sm:w-[16.5rem]"
                    />
                    <button
                      type="button"
                      onClick={() => onToggle(selection.skill_id)}
                      disabled={saving}
                      aria-label={`Remove ${term.name}`}
                      title="Remove skill"
                      className="grid size-8 shrink-0 place-items-center rounded-lg border border-white/10 bg-white/[0.03] text-slate-400 transition hover:border-rose-400/30 hover:bg-rose-400/10 hover:text-rose-200 disabled:opacity-50"
                    >
                      <X aria-hidden="true" className="size-3.5" />
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Catalogue */}
        <div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-[13px] font-semibold text-white">
              Skill catalogue
            </p>
            <span className="font-mono text-[10px] text-slate-500">
              {normalizedQuery
                ? `${filtered.length} of ${catalog.length} match`
                : `${catalog.length} canonical skills`}
            </span>
          </div>

          <div className="relative mt-3">
            <Search
              aria-hidden="true"
              className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-slate-500"
            />
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search skills by name or keyword…"
              aria-label="Search skills"
              autoComplete="off"
              spellCheck={false}
              className="field pr-10 pl-10"
            />
            {query ? (
              <button
                type="button"
                onClick={() => setQuery("")}
                aria-label="Clear skill search"
                className="absolute top-1/2 right-3 grid size-7 -translate-y-1/2 place-items-center rounded-lg text-slate-400 transition hover:bg-white/[0.06] hover:text-white"
              >
                <X aria-hidden="true" className="size-3.5" />
              </button>
            ) : null}
          </div>

          {atLimit ? (
            <p className="mt-3 rounded-xl border border-ember-300/20 bg-ember-300/[0.06] px-3.5 py-2.5 text-xs leading-5 text-ember-100/90">
              You have reached the limit of {MAX_SKILLS} skills. Remove one from
              your selected list before adding another.
            </p>
          ) : null}

          {filtered.length === 0 ? (
            <div className="mt-3 rounded-2xl border border-dashed border-white/10 bg-white/[0.018] px-5 py-8 text-center">
              <p className="text-sm font-medium text-slate-200">
                No skills match &ldquo;{query.trim()}&rdquo;
              </p>
              <p className="mt-1 text-xs leading-5 text-slate-500">
                Try a broader term, or clear the search to browse all{" "}
                {catalog.length} canonical skills.
              </p>
              <button
                type="button"
                onClick={() => setQuery("")}
                className="mt-4 rounded-full border border-white/12 bg-white/[0.04] px-3.5 py-1.5 text-xs font-medium text-slate-100 transition hover:border-signal-300/40 hover:bg-signal-300/[0.08]"
              >
                Clear search
              </button>
            </div>
          ) : (
            <ul className="scroll-slim mt-3 max-h-[22rem] space-y-1.5 overflow-y-auto pr-1">
              {filtered.map((skill) => {
                const selected = selectedIds.has(skill.id);
                const blocked = !selected && atLimit;
                return (
                  <li key={skill.id}>
                    <button
                      type="button"
                      onClick={() => onToggle(skill.id)}
                      disabled={blocked || saving}
                      aria-pressed={selected}
                      className={cn(
                        "flex w-full items-center justify-between gap-3 rounded-xl border px-3.5 py-2.5 text-left transition-all duration-200",
                        selected
                          ? "border-mint-400/25 bg-mint-400/[0.06]"
                          : "border-white/[0.07] bg-white/[0.02] hover:border-signal-300/30 hover:bg-signal-300/[0.05]",
                        blocked && "cursor-not-allowed opacity-45",
                        saving && "cursor-wait",
                      )}
                    >
                      <span className="min-w-0">
                        <span
                          className={cn(
                            "block truncate text-[13px] font-medium",
                            selected ? "text-mint-100" : "text-slate-100",
                          )}
                        >
                          <span className="sr-only">
                            {blocked
                              ? "Skill limit reached: "
                              : selected
                                ? "Remove skill: "
                                : "Add skill: "}
                          </span>
                          {skill.name}
                        </span>
                        {skill.description ? (
                          <span className="mt-0.5 block truncate text-xs text-slate-500">
                            {skill.description}
                          </span>
                        ) : null}
                      </span>
                      <span className="flex shrink-0 items-center gap-2">
                        {selected ? (
                          <>
                            <span className="hidden font-mono text-[9px] tracking-[0.1em] text-mint-300 uppercase sm:inline">
                              Added
                            </span>
                            <CircleCheck
                              aria-hidden="true"
                              className="size-4.5 text-mint-300"
                            />
                          </>
                        ) : (
                          <span className="grid size-6 place-items-center rounded-lg border border-white/10 bg-white/[0.03] text-slate-300">
                            <Plus aria-hidden="true" className="size-3.5" />
                          </span>
                        )}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}

          <p className="mt-3 text-[11px] leading-5 text-slate-500">
            Click an added skill again to remove it. Proficiency levels:{" "}
            {PROFICIENCY_OPTIONS.map((option) => option.label).join(" · ")}.
            Saved skills appear on your overview in the catalogue&apos;s
            canonical order.
          </p>
        </div>
      </div>

      <SectionActions
        dirty={dirty}
        saving={saving}
        onSave={onSave}
        onReset={onReset}
        error={error}
        idleNote="Saving replaces your complete skill selection."
        saveLabel="Save skills"
      />
    </SectionCard>
  );
}
