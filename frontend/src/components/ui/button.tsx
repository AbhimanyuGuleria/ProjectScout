import type { ButtonHTMLAttributes } from "react";
import { LoaderCircle } from "lucide-react";

import { cn } from "@/lib/utils";

export type ButtonVariant =
  | "primary"
  | "secondary"
  | "outline"
  | "ghost"
  | "soft"
  | "danger";

export type ButtonSize = "sm" | "md" | "lg" | "icon";

const VARIANTS: Record<ButtonVariant, string> = {
  primary:
    "border border-signal-200/60 bg-gradient-to-b from-signal-200 via-signal-300 to-mint-300 text-ink-950 shadow-[0_14px_36px_-14px_rgba(56,212,238,0.75),inset_0_1px_0_rgba(255,255,255,0.55)] hover:shadow-[0_18px_44px_-12px_rgba(56,212,238,0.9),inset_0_1px_0_rgba(255,255,255,0.65)] hover:brightness-105 active:translate-y-px",
  secondary:
    "border border-white/12 bg-white/[0.055] text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.07)] hover:border-signal-300/35 hover:bg-white/[0.09] active:translate-y-px",
  outline:
    "border border-white/15 bg-transparent text-slate-100 hover:border-signal-300/45 hover:bg-signal-300/[0.07] hover:text-white active:translate-y-px",
  ghost:
    "border border-transparent text-slate-300 hover:bg-white/[0.06] hover:text-white",
  soft: "border border-signal-300/20 bg-signal-300/[0.09] text-signal-100 hover:border-signal-300/40 hover:bg-signal-300/[0.15]",
  danger:
    "border border-rose-400/30 bg-rose-400/10 text-rose-100 hover:border-rose-300/50 hover:bg-rose-400/20",
};

const SIZES: Record<ButtonSize, string> = {
  sm: "h-9 gap-1.5 px-3.5 text-[13px]",
  md: "h-10 gap-2 px-4 text-sm",
  lg: "h-12 gap-2.5 px-6 text-[15px]",
  icon: "size-10 p-0",
};

export function buttonClasses(
  options: {
    variant?: ButtonVariant;
    size?: ButtonSize;
    className?: string;
  } = {},
): string {
  return cn(
    "inline-flex shrink-0 items-center justify-center rounded-full font-medium tracking-[-0.01em] whitespace-nowrap transition-all duration-200 ease-out select-none disabled:pointer-events-none disabled:opacity-55",
    VARIANTS[options.variant ?? "primary"],
    SIZES[options.size ?? "md"],
    options.className,
  );
}

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  loadingLabel?: string;
}

export function Button({
  variant = "primary",
  size = "md",
  loading = false,
  loadingLabel = "Working…",
  className,
  children,
  disabled,
  type = "button",
  ...props
}: ButtonProps) {
  return (
    <button
      type={type}
      className={buttonClasses({ variant, size, className })}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...props}
    >
      {loading ? (
        <LoaderCircle aria-hidden="true" className="size-4 animate-spin" />
      ) : null}
      {loading ? loadingLabel : children}
    </button>
  );
}
