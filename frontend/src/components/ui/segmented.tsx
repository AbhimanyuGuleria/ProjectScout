"use client";

import { useRef, type KeyboardEvent } from "react";

import { cn } from "@/lib/utils";

export interface SegmentedOption<T extends string> {
  value: T;
  label: string;
  /** Accessible label when the visible label is abbreviated. */
  ariaLabel?: string;
}

interface SegmentedControlProps<T extends string> {
  /** Accessible name for the radio group. */
  label: string;
  value: T | "";
  options: readonly SegmentedOption<T>[];
  onChange: (value: T) => void;
  disabled?: boolean;
  size?: "sm" | "md";
  className?: string;
}

/**
 * A small accessible radio group rendered as a segmented control.
 * Roving tabindex + arrow keys follow the WAI-ARIA radio group pattern.
 */
export function SegmentedControl<T extends string>({
  label,
  value,
  options,
  onChange,
  disabled = false,
  size = "md",
  className,
}: SegmentedControlProps<T>) {
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);
  const focusIndex = Math.max(
    0,
    options.findIndex((option) => option.value === value),
  );

  function handleKeyDown(
    event: KeyboardEvent<HTMLButtonElement>,
    index: number,
  ) {
    if (disabled) {
      return;
    }
    let nextIndex: number | null = null;
    if (event.key === "ArrowRight" || event.key === "ArrowDown") {
      nextIndex = (index + 1) % options.length;
    } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
      nextIndex = (index - 1 + options.length) % options.length;
    } else if (event.key === "Home") {
      nextIndex = 0;
    } else if (event.key === "End") {
      nextIndex = options.length - 1;
    }
    if (nextIndex === null) {
      return;
    }
    event.preventDefault();
    const next = options[nextIndex];
    if (next) {
      onChange(next.value);
      buttons.current[nextIndex]?.focus();
    }
  }

  return (
    <div
      role="radiogroup"
      aria-label={label}
      aria-disabled={disabled || undefined}
      className={cn(
        "flex w-full rounded-xl border border-white/[0.08] bg-ink-950/55 p-1",
        disabled && "opacity-60",
        className,
      )}
    >
      {options.map((option, index) => {
        const selected = option.value === value;
        return (
          <button
            key={option.value}
            ref={(node) => {
              buttons.current[index] = node;
            }}
            type="button"
            role="radio"
            aria-checked={selected}
            aria-label={option.ariaLabel}
            disabled={disabled}
            tabIndex={index === focusIndex ? 0 : -1}
            onClick={() => onChange(option.value)}
            onKeyDown={(event) => handleKeyDown(event, index)}
            className={cn(
              "flex-1 rounded-lg font-medium whitespace-nowrap transition-all duration-200 ease-out",
              size === "sm"
                ? "px-2.5 py-1.5 text-[11px]"
                : "px-3 py-2 text-xs",
              selected
                ? "bg-gradient-to-b from-signal-300 to-signal-400 text-ink-950 shadow-[0_6px_18px_-8px_rgba(56,212,238,0.85),inset_0_1px_0_rgba(255,255,255,0.4)]"
                : "text-slate-400 hover:bg-white/[0.04] hover:text-white",
            )}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}
