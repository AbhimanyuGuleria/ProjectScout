"use client";

import type { ReactNode } from "react";
import { CircleCheck, LoaderCircle, Save } from "lucide-react";

import { Button } from "@/components/ui/button";
import type { ProfileDraft } from "@/lib/profile";
import { cn } from "@/lib/utils";

export interface ProfileFormErrors {
  fields: Partial<Record<keyof ProfileDraft, string>>;
  form: string | null;
}

export const NO_PROFILE_ERRORS: ProfileFormErrors = { fields: {}, form: null };

export function DirtyBadge({
  dirty,
  saving,
}: {
  dirty: boolean;
  saving: boolean;
}) {
  if (saving) {
    return (
      <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-signal-300/25 bg-signal-300/[0.08] px-2.5 py-1 font-mono text-[10px] tracking-[0.1em] text-signal-200 uppercase">
        <LoaderCircle aria-hidden="true" className="size-3 animate-spin" />
        Saving
      </span>
    );
  }
  if (dirty) {
    return (
      <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-ember-300/25 bg-ember-300/[0.08] px-2.5 py-1 font-mono text-[10px] tracking-[0.1em] text-ember-200 uppercase">
        <span aria-hidden="true" className="size-1.5 rounded-full bg-ember-300" />
        Unsaved changes
      </span>
    );
  }
  return (
    <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-white/10 bg-white/[0.03] px-2.5 py-1 font-mono text-[10px] tracking-[0.1em] text-slate-400 uppercase">
      <CircleCheck aria-hidden="true" className="size-3 text-mint-400/80" />
      Saved
    </span>
  );
}

export function SectionCard({
  id,
  icon,
  title,
  description,
  dirty,
  saving,
  children,
}: {
  id: string;
  icon: ReactNode;
  title: string;
  description: string;
  dirty: boolean;
  saving: boolean;
  children: ReactNode;
}) {
  return (
    <section
      id={id}
      aria-labelledby={`${id}-title`}
      className="glass-panel relative scroll-mt-24 overflow-hidden rounded-3xl p-5 sm:p-6"
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-24 -right-16 size-56 rounded-full bg-signal-400/[0.07] blur-3xl"
      />
      <div className="relative flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <span className="grid size-10 shrink-0 place-items-center rounded-2xl border border-signal-300/20 bg-signal-300/[0.08] text-signal-200">
            {icon}
          </span>
          <div>
            <h2
              id={`${id}-title`}
              className="text-lg font-semibold tracking-[-0.02em] text-white"
            >
              {title}
            </h2>
            <p className="mt-1 max-w-xl text-[13px] leading-6 text-slate-400">
              {description}
            </p>
          </div>
        </div>
        <DirtyBadge dirty={dirty} saving={saving} />
      </div>
      <div className="relative mt-6">{children}</div>
    </section>
  );
}

export function SectionActions({
  dirty,
  saving,
  onSave,
  onReset,
  error,
  idleNote = "Saving applies to this section only. Other sections keep their own changes until you save them.",
  saveLabel = "Save changes",
}: {
  dirty: boolean;
  saving: boolean;
  onSave: () => void;
  onReset: () => void;
  error: string | null;
  idleNote?: string;
  saveLabel?: string;
}) {
  return (
    <div className="mt-6 border-t border-white/[0.07] pt-5">
      {error ? (
        <p
          role="alert"
          className="mb-3 flex items-start gap-2 rounded-xl border border-rose-400/25 bg-rose-400/[0.07] px-3.5 py-2.5 text-[13px] leading-5 text-rose-100"
        >
          {error}
        </p>
      ) : null}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-xs leading-5 text-slate-500">{idleNote}</p>
        <div className="flex shrink-0 items-center justify-end gap-2">
          <Button
            variant="ghost"
            size="sm"
            onClick={onReset}
            disabled={!dirty || saving}
          >
            Reset
          </Button>
          <Button
            variant="primary"
            size="sm"
            onClick={onSave}
            loading={saving}
            loadingLabel="Saving…"
            disabled={!dirty}
          >
            <Save aria-hidden="true" className="size-3.5" />
            {saveLabel}
          </Button>
        </div>
      </div>
    </div>
  );
}

export function FieldMessage({
  id,
  error,
  hint,
  className,
}: {
  id?: string;
  error?: string | null;
  hint?: ReactNode;
  className?: string;
}) {
  if (error) {
    return (
      <p id={id} role="alert" className={cn("text-xs leading-5 text-rose-300", className)}>
        {error}
      </p>
    );
  }
  if (!hint) {
    return null;
  }
  return (
    <p id={id} className={cn("text-xs leading-5 text-slate-500", className)}>
      {hint}
    </p>
  );
}

export function formErrorText(error: unknown): string | null {
  if (!error) {
    return null;
  }
  return typeof error === "string" ? error : null;
}
