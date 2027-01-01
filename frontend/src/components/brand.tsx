import { cn } from "@/lib/utils";

interface BrandMarkProps {
  className?: string;
}

export function BrandMark({ className }: BrandMarkProps) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "relative grid size-10 shrink-0 place-items-center overflow-hidden rounded-[14px] border border-violet-400/35 bg-gradient-to-br from-violet-500/30 via-[#12121f] to-indigo-500/30 text-violet-200 shadow-[inset_0_1px_0_rgba(255,255,255,0.2),0_10px_28px_-10px_rgba(139,92,246,0.65)]",
        className,
      )}
    >
      <span className="absolute inset-x-1 top-0 h-px bg-gradient-to-r from-transparent via-violet-200/80 to-transparent" />
      <svg viewBox="0 0 40 40" fill="none" className="size-[72%]">
        <circle
          cx="20"
          cy="20"
          r="12.6"
          stroke="currentColor"
          strokeOpacity="0.32"
          strokeWidth="1.2"
        />
        <circle
          cx="20"
          cy="20"
          r="7.2"
          stroke="currentColor"
          strokeOpacity="0.5"
          strokeWidth="1"
          strokeDasharray="2.4 3.2"
        />
        <path
          d="M20 4.5v6M20 29.5v6M4.5 20h6M29.5 20h6"
          stroke="currentColor"
          strokeOpacity="0.55"
          strokeWidth="1.2"
          strokeLinecap="round"
        />
        <path
          d="M27.4 12.6 22.3 25.4 14.7 30l4.9-12.7z"
          fill="currentColor"
          stroke="none"
        />
        <circle cx="20.8" cy="19.8" r="2" fill="#04101c" />
      </svg>
    </span>
  );
}

interface BrandLockupProps {
  className?: string;
  markClassName?: string;
  subtitle?: string | null;
  compact?: boolean;
}

export function BrandLockup({
  className,
  markClassName,
  subtitle = "Academic project intelligence",
  compact = false,
}: BrandLockupProps) {
  return (
    <span className={cn("flex min-w-0 items-center gap-3", className)}>
      <BrandMark className={markClassName} />
      <span className="flex min-w-0 flex-col">
        <span
          className={cn(
            "font-semibold tracking-[-0.03em] text-white",
            compact ? "text-[15px]" : "text-[17px]",
          )}
        >
          Project<span className="text-signal-300">Scout</span>
        </span>
        {subtitle ? (
          <span
            className={cn(
              "truncate font-mono tracking-[0.08em] text-slate-500 uppercase",
              compact ? "text-[9px]" : "text-[10px]",
            )}
          >
            {subtitle}
          </span>
        ) : null}
      </span>
    </span>
  );
}
