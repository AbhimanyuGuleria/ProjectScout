"use client";

import type { CSSProperties, ReactNode } from "react";
import { GraduationCap, Target } from "lucide-react";

import { SegmentedControl } from "@/components/ui/segmented";
import {
  DIFFICULTY_LABELS,
  DURATION_LABELS,
  HARDWARE_HINTS,
  HARDWARE_LABELS,
  STUDY_LEVEL_LABELS,
} from "@/lib/labels";
import type { ProfileDraft } from "@/lib/profile";
import type { TaxonomyResponse } from "@/lib/types";
import {
  GOALS_MAX_LENGTH,
  WEEKLY_HOURS_MAX,
  WEEKLY_HOURS_MIN,
} from "@/lib/validation";
import { cn } from "@/lib/utils";

import {
  FieldMessage,
  SectionActions,
  SectionCard,
  type ProfileFormErrors,
} from "./profile-ui";

interface BasicsSectionProps {
  taxonomy: TaxonomyResponse;
  draft: ProfileDraft;
  dirty: boolean;
  saving: boolean;
  errors: ProfileFormErrors;
  onDraftChange: (next: ProfileDraft, cleared: (keyof ProfileDraft)[]) => void;
  onSave: () => void;
  onReset: () => void;
}

const LABEL_CLASS = "flex items-center gap-2 text-[13px] font-medium text-slate-200";

function ClearButton({
  onClick,
  disabled,
  label,
}: {
  onClick: () => void;
  disabled?: boolean;
  label: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className="rounded-md px-1.5 py-0.5 text-[11px] font-medium text-slate-500 transition hover:bg-white/[0.05] hover:text-signal-200 disabled:opacity-50"
    >
      {label}
    </button>
  );
}

function LabelRow({
  htmlFor,
  children,
  onClear,
  clearLabel = "Clear",
}: {
  htmlFor?: string;
  children: ReactNode;
  onClear?: () => void;
  clearLabel?: string;
}) {
  return (
    <div className="flex items-center justify-between gap-2">
      {htmlFor ? (
        <label htmlFor={htmlFor} className={LABEL_CLASS}>
          {children}
        </label>
      ) : (
        <span className={LABEL_CLASS}>{children}</span>
      )}
      {onClear ? <ClearButton onClick={onClear} label={clearLabel} /> : null}
    </div>
  );
}

export function BasicsSection({
  taxonomy,
  draft,
  dirty,
  saving,
  errors,
  onDraftChange,
  onSave,
  onReset,
}: BasicsSectionProps) {
  const fieldErrors = errors.fields;
  const selectedBranch =
    taxonomy.branches.find((branch) => branch.id === draft.academic_branch_id) ??
    null;
  const selectedSpecialization =
    selectedBranch?.specializations.find(
      (item) => item.id === draft.specialization_id,
    ) ?? null;
  const selectedCategory =
    taxonomy.categories.find((item) => item.id === draft.preferred_category_id) ??
    null;
  const specializations = selectedBranch?.specializations ?? [];

  function patch(
    changes: Partial<ProfileDraft>,
    cleared: (keyof ProfileDraft)[],
  ) {
    onDraftChange({ ...draft, ...changes }, cleared);
  }

  function handleBranchChange(value: string) {
    const branch = taxonomy.branches.find((item) => item.id === value);
    const keepSpecialization = Boolean(
      branch?.specializations.some(
        (item) => item.id === draft.specialization_id,
      ),
    );
    patch(
      {
        academic_branch_id: value,
        specialization_id: keepSpecialization ? draft.specialization_id : "",
      },
      ["academic_branch_id", "specialization_id"],
    );
  }

  const hoursNumber = draft.weekly_hours === "" ? null : Number(draft.weekly_hours);
  const hoursValid =
    hoursNumber !== null &&
    Number.isInteger(hoursNumber) &&
    hoursNumber >= WEEKLY_HOURS_MIN &&
    hoursNumber <= WEEKLY_HOURS_MAX;
  const rangeValue =
    hoursNumber !== null && Number.isFinite(hoursNumber)
      ? Math.min(WEEKLY_HOURS_MAX, Math.max(WEEKLY_HOURS_MIN, hoursNumber))
      : 10;
  const rangeProgress =
    ((rangeValue - WEEKLY_HOURS_MIN) / (WEEKLY_HOURS_MAX - WEEKLY_HOURS_MIN)) *
    100;

  return (
    <SectionCard
      id="section-profile"
      icon={<GraduationCap aria-hidden="true" className="size-5" />}
      title="Academic foundation & goals"
      description="Where you are in your studies, what kind of project you want, and the time, difficulty, and hardware limits you are working with."
      dirty={dirty}
      saving={saving}
    >
      <div className="grid gap-5 sm:grid-cols-2">
        {/* Branch */}
        <div className="space-y-1.5">
          <LabelRow htmlFor="profile-branch">Academic branch</LabelRow>
          <select
            id="profile-branch"
            value={draft.academic_branch_id}
            onChange={(event) => handleBranchChange(event.target.value)}
            disabled={saving}
            aria-invalid={fieldErrors.academic_branch_id ? true : undefined}
            aria-describedby={
              fieldErrors.academic_branch_id
                ? "profile-branch-error"
                : "profile-branch-hint"
            }
            className="field"
          >
            <option value="">Select a branch</option>
            {taxonomy.branches.map((branch) => (
              <option key={branch.id} value={branch.id}>
                {branch.name}
              </option>
            ))}
          </select>
          <FieldMessage
            id={
              fieldErrors.academic_branch_id
                ? "profile-branch-error"
                : "profile-branch-hint"
            }
            error={fieldErrors.academic_branch_id}
            hint={
              selectedBranch?.description ??
              "Choose the field your project should belong to."
            }
          />
        </div>

        {/* Specialization */}
        <div className="space-y-1.5">
          <LabelRow htmlFor="profile-specialization">Specialization</LabelRow>
          <select
            id="profile-specialization"
            value={draft.specialization_id}
            onChange={(event) =>
              patch({ specialization_id: event.target.value }, [
                "specialization_id",
              ])
            }
            disabled={saving || !selectedBranch || specializations.length === 0}
            aria-invalid={fieldErrors.specialization_id ? true : undefined}
            aria-describedby={
              fieldErrors.specialization_id
                ? "profile-specialization-error"
                : "profile-specialization-hint"
            }
            className="field"
          >
            <option value="">
              {!selectedBranch
                ? "Select a branch first"
                : specializations.length === 0
                  ? "No specializations listed"
                  : "Select a specialization"}
            </option>
            {specializations.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
          <FieldMessage
            id={
              fieldErrors.specialization_id
                ? "profile-specialization-error"
                : "profile-specialization-hint"
            }
            error={fieldErrors.specialization_id}
            hint={
              selectedSpecialization?.description ??
              (selectedBranch
                ? "Narrow your branch to the focus area that fits you best."
                : "Pick an academic branch first; its specializations will appear here.")
            }
          />
        </div>

        {/* Study level */}
        <div className="space-y-1.5">
          <LabelRow htmlFor="profile-study-level">Study level</LabelRow>
          <select
            id="profile-study-level"
            value={draft.study_level}
            onChange={(event) =>
              patch(
                {
                  study_level: event.target
                    .value as ProfileDraft["study_level"],
                },
                ["study_level"],
              )
            }
            disabled={saving}
            aria-invalid={fieldErrors.study_level ? true : undefined}
            aria-describedby={
              fieldErrors.study_level ? "profile-study-level-error" : undefined
            }
            className="field"
          >
            <option value="">Select study level</option>
            {taxonomy.constraint_options.study_levels.map((level) => (
              <option key={level} value={level}>
                {STUDY_LEVEL_LABELS[level]}
              </option>
            ))}
          </select>
          <FieldMessage
            id="profile-study-level-error"
            error={fieldErrors.study_level}
            hint="Helps us explain project scope in a way that fits you."
          />
        </div>

        {/* Project category */}
        <div className="space-y-1.5">
          <LabelRow htmlFor="profile-category">Project category</LabelRow>
          <select
            id="profile-category"
            value={draft.preferred_category_id}
            onChange={(event) =>
              patch({ preferred_category_id: event.target.value }, [
                "preferred_category_id",
              ])
            }
            disabled={saving}
            aria-invalid={fieldErrors.preferred_category_id ? true : undefined}
            aria-describedby={
              fieldErrors.preferred_category_id
                ? "profile-category-error"
                : "profile-category-hint"
            }
            className="field"
          >
            <option value="">Select a category</option>
            {taxonomy.categories.map((category) => (
              <option key={category.id} value={category.id}>
                {category.name}
              </option>
            ))}
          </select>
          <FieldMessage
            id={
              fieldErrors.preferred_category_id
                ? "profile-category-error"
                : "profile-category-hint"
            }
            error={fieldErrors.preferred_category_id}
            hint={
              selectedCategory?.description ??
              "Choose the kind of project you want to build."
            }
          />
        </div>

        {/* Difficulty */}
        <div className="space-y-1.5">
          <LabelRow
            onClear={
              draft.preferred_difficulty
                ? () =>
                    patch({ preferred_difficulty: "" }, [
                      "preferred_difficulty",
                    ])
                : undefined
            }
          >
            <span id="profile-difficulty-label">Difficulty target</span>
          </LabelRow>
          <SegmentedControl
            label="Difficulty target"
            value={draft.preferred_difficulty}
            options={taxonomy.constraint_options.difficulty_levels.map(
              (level) => ({ value: level, label: DIFFICULTY_LABELS[level] }),
            )}
            onChange={(value) =>
              patch({ preferred_difficulty: value }, ["preferred_difficulty"])
            }
            disabled={saving}
          />
          <FieldMessage
            id="profile-difficulty-error"
            error={fieldErrors.preferred_difficulty}
            hint="How ambitious should matching projects be?"
          />
        </div>

        {/* Duration */}
        <div className="space-y-1.5">
          <LabelRow
            onClear={
              draft.available_duration
                ? () =>
                    patch({ available_duration: "" }, ["available_duration"])
                : undefined
            }
          >
            <span id="profile-duration-label">Time available</span>
          </LabelRow>
          <SegmentedControl
            label="Time available"
            value={draft.available_duration}
            options={taxonomy.constraint_options.duration_buckets.map(
              (bucket) => ({ value: bucket, label: DURATION_LABELS[bucket] }),
            )}
            onChange={(value) =>
              patch({ available_duration: value }, ["available_duration"])
            }
            disabled={saving}
          />
          <FieldMessage
            id="profile-duration-error"
            error={fieldErrors.available_duration}
            hint="Pick the project length that fits your term or break."
          />
        </div>

        {/* Weekly hours */}
        <div className="space-y-1.5 sm:col-span-2">
          <LabelRow
            htmlFor="profile-weekly-hours"
            onClear={
              draft.weekly_hours !== ""
                ? () => patch({ weekly_hours: "" }, ["weekly_hours"])
                : undefined
            }
          >
            Weekly hours
          </LabelRow>
          <div className="glass-inset flex flex-col gap-4 rounded-2xl p-4 sm:flex-row sm:items-center">
            <div className="flex-1">
              <input
                id="profile-weekly-hours-range"
                type="range"
                min={WEEKLY_HOURS_MIN}
                max={WEEKLY_HOURS_MAX}
                step={1}
                value={rangeValue}
                disabled={saving}
                aria-label="Weekly hours slider"
                onChange={(event) =>
                  patch(
                    { weekly_hours: Number.parseInt(event.target.value, 10) },
                    ["weekly_hours"],
                  )
                }
                className="range-signal"
                style={
                  { "--range-progress": `${rangeProgress}%` } as CSSProperties
                }
              />
              <div className="mt-2 flex justify-between font-mono text-[10px] text-slate-600">
                <span>{WEEKLY_HOURS_MIN} hr</span>
                <span>{WEEKLY_HOURS_MAX} hrs</span>
              </div>
            </div>
            <div className="flex items-center gap-2.5">
              <input
                id="profile-weekly-hours"
                type="number"
                inputMode="numeric"
                min={WEEKLY_HOURS_MIN}
                max={WEEKLY_HOURS_MAX}
                step={1}
                value={draft.weekly_hours}
                disabled={saving}
                placeholder="—"
                aria-invalid={fieldErrors.weekly_hours ? true : undefined}
                aria-describedby={
                  fieldErrors.weekly_hours ? "profile-hours-error" : undefined
                }
                onChange={(event) => {
                  const raw = event.target.value;
                  if (raw === "") {
                    patch({ weekly_hours: "" }, ["weekly_hours"]);
                    return;
                  }
                  const parsed = Number(raw);
                  patch(
                    {
                      weekly_hours: Number.isFinite(parsed) ? parsed : "",
                    },
                    ["weekly_hours"],
                  );
                }}
                className={cn(
                  "field w-24 text-center font-mono text-base font-semibold",
                  hoursValid && "border-signal-300/35",
                )}
              />
              <span className="text-xs leading-4 text-slate-500">
                hours
                <br />
                per week
              </span>
            </div>
          </div>
          <FieldMessage
            id={fieldErrors.weekly_hours ? "profile-hours-error" : "profile-hours-hint"}
            error={fieldErrors.weekly_hours}
            hint="A whole number from 1 to 80. We use this to suggest projects that fit your weekly time."
          />
        </div>

        {/* Hardware */}
        <div className="space-y-2 sm:col-span-2">
          <LabelRow
            onClear={
              draft.available_hardware
                ? () =>
                    patch({ available_hardware: "" }, ["available_hardware"])
                : undefined
            }
          >
            <span id="profile-hardware-label">Hardware access</span>
          </LabelRow>
          <div
            role="radiogroup"
            aria-labelledby="profile-hardware-label"
            className="grid gap-2.5 sm:grid-cols-2"
          >
            {taxonomy.constraint_options.hardware_levels.map((level) => {
              const selected = draft.available_hardware === level;
              return (
                <label
                  key={level}
                  className={cn(
                    "relative flex cursor-pointer items-start gap-3 rounded-2xl border p-3.5 transition-all duration-200 has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-signal-300/70 has-[:focus-visible]:ring-offset-2 has-[:focus-visible]:ring-offset-ink-950",
                    selected
                      ? "border-signal-300/45 bg-signal-300/[0.08] shadow-[inset_0_1px_0_rgba(255,255,255,0.06)]"
                      : "glass-inset hover:border-white/15 hover:bg-white/[0.03]",
                    saving && "pointer-events-none opacity-60",
                  )}
                >
                  <input
                    type="radio"
                    name="available_hardware"
                    value={level}
                    checked={selected}
                    disabled={saving}
                    onChange={() =>
                      patch({ available_hardware: level }, [
                        "available_hardware",
                      ])
                    }
                    className="sr-only"
                  />
                  <span
                    aria-hidden="true"
                    className={cn(
                      "mt-0.5 grid size-4.5 shrink-0 place-items-center rounded-full border transition",
                      selected
                        ? "border-signal-200 bg-signal-300"
                        : "border-white/20",
                    )}
                  >
                    {selected ? (
                      <span className="size-1.5 rounded-full bg-ink-950" />
                    ) : null}
                  </span>
                  <span className="min-w-0">
                    <span
                      className={cn(
                        "block text-[13px] font-medium",
                        selected ? "text-white" : "text-slate-200",
                      )}
                    >
                      {HARDWARE_LABELS[level]}
                    </span>
                    <span className="mt-0.5 block text-xs leading-5 text-slate-500">
                      {HARDWARE_HINTS[level]}
                    </span>
                  </span>
                </label>
              );
            })}
          </div>
          <FieldMessage
            id="profile-hardware-error"
            error={fieldErrors.available_hardware}
          />
        </div>

        {/* Learning goals */}
        <div className="space-y-1.5 sm:col-span-2">
          <LabelRow htmlFor="profile-goals">
            <Target aria-hidden="true" className="size-3.5 text-ember-300" />
            Learning goals
          </LabelRow>
          <textarea
            id="profile-goals"
            value={draft.learning_goals}
            onChange={(event) =>
              patch({ learning_goals: event.target.value }, ["learning_goals"])
            }
            disabled={saving}
            maxLength={GOALS_MAX_LENGTH}
            rows={4}
            placeholder="What do you want to learn, build, or get better at? For example: build a computer-vision project end to end and learn how to evaluate models properly."
            aria-invalid={fieldErrors.learning_goals ? true : undefined}
            aria-describedby={
              fieldErrors.learning_goals ? "profile-goals-error" : "profile-goals-hint"
            }
            className="field min-h-[7.5rem]"
          />
          <div className="flex flex-col gap-1 sm:flex-row sm:items-start sm:justify-between">
            <FieldMessage
              id={fieldErrors.learning_goals ? "profile-goals-error" : "profile-goals-hint"}
              error={fieldErrors.learning_goals}
              hint="Optional. Leading and trailing spaces are trimmed when saved."
            />
            <span
              className={cn(
                "shrink-0 font-mono text-[10px] tabular-nums",
                draft.learning_goals.length > GOALS_MAX_LENGTH - 100
                  ? "text-ember-300"
                  : "text-slate-600",
              )}
            >
              {draft.learning_goals.length} / {GOALS_MAX_LENGTH}
            </span>
          </div>
        </div>
      </div>

      <SectionActions
        dirty={dirty}
        saving={saving}
        onSave={onSave}
        onReset={onReset}
        error={errors.form}
        saveLabel="Save profile"
      />
    </SectionCard>
  );
}
