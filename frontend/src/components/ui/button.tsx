import type { ButtonHTMLAttributes } from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { LoaderCircle } from "lucide-react";

import { cn } from "@/lib/utils";

export const buttonVariants = cva(
  "inline-flex shrink-0 items-center justify-center rounded-full font-medium tracking-[-0.01em] whitespace-nowrap transition-all duration-200 ease-out select-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-violet-400 focus-visible:ring-offset-2 focus-visible:ring-offset-[#06060b] disabled:pointer-events-none disabled:opacity-55",
  {
    variants: {
      variant: {
        primary:
          "border border-violet-300/35 bg-gradient-to-b from-violet-500 to-indigo-600 text-white shadow-[0_12px_32px_-12px_rgba(139,92,246,0.75),inset_0_1px_0_rgba(255,255,255,0.28)] hover:brightness-110 hover:shadow-[0_16px_40px_-10px_rgba(139,92,246,0.9),inset_0_1px_0_rgba(255,255,255,0.38)] active:translate-y-px",
        secondary:
          "border border-white/12 bg-white/[0.06] text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.06)] hover:border-violet-400/40 hover:bg-white/[0.1] active:translate-y-px",
        outline:
          "border border-white/15 bg-transparent text-slate-100 hover:border-violet-400/45 hover:bg-violet-500/10 hover:text-white active:translate-y-px",
        ghost:
          "border border-transparent text-slate-300 hover:bg-white/[0.07] hover:text-white",
        soft:
          "border border-violet-400/25 bg-violet-500/12 text-violet-100 hover:border-violet-400/45 hover:bg-violet-500/20",
        danger:
          "border border-rose-400/30 bg-rose-500/12 text-rose-100 hover:border-rose-300/50 hover:bg-rose-500/22",
      },
      size: {
        sm: "h-9 gap-1.5 px-3.5 text-[13px]",
        md: "h-10 gap-2 px-4 text-sm",
        lg: "h-12 gap-2.5 px-6 text-[15px]",
        icon: "size-10 p-0",
      },
    },
    defaultVariants: {
      variant: "primary",
      size: "md",
    },
  },
);

export type ButtonVariant = NonNullable<
  VariantProps<typeof buttonVariants>["variant"]
>;
export type ButtonSize = NonNullable<
  VariantProps<typeof buttonVariants>["size"]
>;

export function buttonClasses(
  options: {
    variant?: ButtonVariant;
    size?: ButtonSize;
    className?: string;
  } = {},
): string {
  return cn(
    buttonVariants({ variant: options.variant, size: options.size }),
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
