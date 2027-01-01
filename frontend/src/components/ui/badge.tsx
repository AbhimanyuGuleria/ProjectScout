import type { HTMLAttributes } from "react";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/utils";

export const badgeVariants = cva(
  "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium whitespace-nowrap transition-colors",
  {
    variants: {
      variant: {
        default:
          "border-violet-400/30 bg-violet-500/15 text-violet-200",
        secondary:
          "border-white/10 bg-white/[0.05] text-slate-300",
        outline:
          "border-white/15 bg-transparent text-slate-300",
        success:
          "border-emerald-400/25 bg-emerald-400/10 text-emerald-300",
        warning:
          "border-amber-400/25 bg-amber-400/10 text-amber-200",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  },
);

export interface BadgeProps
  extends HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return (
    <span className={cn(badgeVariants({ variant }), className)} {...props} />
  );
}
