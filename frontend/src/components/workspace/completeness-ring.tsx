import { cn } from "@/lib/utils";

interface CompletenessRingProps {
  percent: number;
  completed: number;
  total: number;
  size?: "sm" | "md" | "lg";
  className?: string;
}

const SIZES = {
  sm: { box: "size-24", text: "text-2xl", sub: "text-[9px]" },
  md: { box: "size-32", text: "text-3xl", sub: "text-[10px]" },
  lg: { box: "size-40", text: "text-4xl", sub: "text-[10px]" },
} as const;

/** SVG progress ring showing how many of the 11 profile signals are saved. */
export function CompletenessRing({
  percent,
  completed,
  total,
  size = "md",
  className,
}: CompletenessRingProps) {
  const radius = 42;
  const circumference = 2 * Math.PI * radius;
  const clamped = Math.max(0, Math.min(100, percent));
  const offset = circumference - (clamped / 100) * circumference;
  const styles = SIZES[size];
  const complete = completed === total && total > 0;

  return (
    <div
      role="img"
      aria-label={`${completed} of ${total} profile signals saved (${clamped}%)`}
      className={cn(
        "relative grid shrink-0 place-items-center rounded-full",
        styles.box,
        className,
      )}
    >
      <svg
        viewBox="0 0 100 100"
        fill="none"
        aria-hidden="true"
        className="absolute inset-0 size-full -rotate-90"
      >
        <defs>
          <linearGradient
            id={`ring-gradient-${size}`}
            x1="0"
            y1="0"
            x2="1"
            y2="1"
          >
            <stop offset="0%" stopColor="#75e8f7" />
            <stop offset="55%" stopColor="#38d4ee" />
            <stop offset="100%" stopColor="#7af0c7" />
          </linearGradient>
        </defs>
        <circle
          cx="50"
          cy="50"
          r={radius}
          stroke="rgba(255,255,255,0.07)"
          strokeWidth="6"
        />
        <circle
          cx="50"
          cy="50"
          r={radius}
          stroke={`url(#ring-gradient-${size})`}
          strokeWidth="6"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          className="transition-[stroke-dashoffset] duration-700 ease-out"
          style={
            complete
              ? { filter: "drop-shadow(0 0 6px rgba(122,240,199,0.55))" }
              : undefined
          }
        />
      </svg>
      <div className="relative flex flex-col items-center">
        <span
          className={cn(
            "font-mono leading-none font-semibold tracking-tight text-white",
            styles.text,
          )}
        >
          {clamped}
          <span className="text-[0.5em] text-signal-300">%</span>
        </span>
        <span
          className={cn(
            "mt-1 font-mono tracking-[0.14em] text-slate-500 uppercase",
            styles.sub,
          )}
        >
          {completed}/{total} signals
        </span>
      </div>
    </div>
  );
}
