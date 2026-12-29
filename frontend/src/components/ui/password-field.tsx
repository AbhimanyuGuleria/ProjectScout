"use client";

import { useId, useState } from "react";
import { Eye, EyeOff, LockKeyhole } from "lucide-react";

import { cn } from "@/lib/utils";

interface PasswordFieldProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
  name?: string;
  autoComplete?: string;
  placeholder?: string;
  error?: string | null;
  hint?: string;
  maxLength?: number;
  disabled?: boolean;
  id?: string;
  onBlur?: () => void;
}

export function PasswordField({
  label,
  value,
  onChange,
  name,
  autoComplete,
  placeholder = "••••••••••••",
  error,
  hint,
  maxLength = 128,
  disabled,
  id,
  onBlur,
}: PasswordFieldProps) {
  const generatedId = useId();
  const inputId = id ?? generatedId;
  const [visible, setVisible] = useState(false);
  const describedBy = error
    ? `${inputId}-error`
    : hint
      ? `${inputId}-hint`
      : undefined;

  return (
    <div className="space-y-1.5">
      <label
        htmlFor={inputId}
        className="flex items-center gap-2 text-[13px] font-medium text-slate-200"
      >
        <LockKeyhole aria-hidden="true" className="size-3.5 text-signal-300" />
        {label}
      </label>
      <div className="relative">
        <input
          id={inputId}
          name={name}
          type={visible ? "text" : "password"}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          onBlur={onBlur}
          autoComplete={autoComplete}
          placeholder={placeholder}
          maxLength={maxLength}
          disabled={disabled}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
          className="field pr-12"
        />
        <button
          type="button"
          onClick={() => setVisible((current) => !current)}
          aria-label={visible ? "Hide password" : "Show password"}
          aria-pressed={visible}
          className="absolute inset-y-0 right-0 flex w-11 items-center justify-center rounded-r-[0.85rem] text-slate-400 transition hover:text-signal-200"
        >
          {visible ? (
            <EyeOff aria-hidden="true" className="size-4.5" />
          ) : (
            <Eye aria-hidden="true" className="size-4.5" />
          )}
        </button>
      </div>
      {error ? (
        <p id={`${inputId}-error`} role="alert" className="text-[13px] text-rose-300">
          {error}
        </p>
      ) : hint ? (
        <p id={`${inputId}-hint`} className={cn("text-xs leading-5 text-slate-400")}>
          {hint}
        </p>
      ) : null}
    </div>
  );
}

interface TextFieldProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
  type?: "text" | "email";
  name?: string;
  autoComplete?: string;
  placeholder?: string;
  error?: string | null;
  hint?: string;
  icon?: React.ReactNode;
  disabled?: boolean;
  id?: string;
  onBlur?: () => void;
  inputMode?: "email" | "text";
  autoCapitalize?: string;
  spellCheck?: boolean;
  maxLength?: number;
}

export function TextField({
  label,
  value,
  onChange,
  type = "text",
  name,
  autoComplete,
  placeholder,
  error,
  hint,
  icon,
  disabled,
  id,
  onBlur,
  inputMode,
  autoCapitalize,
  spellCheck,
  maxLength,
}: TextFieldProps) {
  const generatedId = useId();
  const inputId = id ?? generatedId;
  const describedBy = error
    ? `${inputId}-error`
    : hint
      ? `${inputId}-hint`
      : undefined;

  return (
    <div className="space-y-1.5">
      <label
        htmlFor={inputId}
        className="flex items-center gap-2 text-[13px] font-medium text-slate-200"
      >
        {icon ? (
          <span className="text-signal-300" aria-hidden="true">
            {icon}
          </span>
        ) : null}
        {label}
      </label>
      <input
        id={inputId}
        name={name}
        type={type}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onBlur={onBlur}
        autoComplete={autoComplete}
        placeholder={placeholder}
        disabled={disabled}
        inputMode={inputMode}
        autoCapitalize={autoCapitalize}
        spellCheck={spellCheck}
        maxLength={maxLength}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className="field"
      />
      {error ? (
        <p id={`${inputId}-error`} role="alert" className="text-[13px] text-rose-300">
          {error}
        </p>
      ) : hint ? (
        <p id={`${inputId}-hint`} className="text-xs leading-5 text-slate-400">
          {hint}
        </p>
      ) : null}
    </div>
  );
}
