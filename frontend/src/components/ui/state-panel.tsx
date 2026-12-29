import type { ReactNode } from "react";
import { AlertCircle, RefreshCw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function ErrorPanel({
  title = "Something went off course",
  message,
  onRetry,
  retryLabel = "Try again",
  compact = false,
  className,
  children,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
  retryLabel?: string;
  compact?: boolean;
  className?: string;
  children?: ReactNode;
}) {
  return (
    <div
      role="alert"
      className={cn(
        "flex flex-col items-start gap-4 rounded-2xl border border-rose-400/20 bg-rose-400/[0.055] text-left",
        compact ? "p-4" : "p-6",
        className,
      )}
    >
      <div className="flex items-start gap-3">
        <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-xl border border-rose-300/25 bg-rose-400/10 text-rose-200">
          <AlertCircle aria-hidden="true" className="size-4" />
        </span>
        <div>
          <p className="text-sm font-semibold text-rose-50">{title}</p>
          <p className="mt-1 text-sm leading-6 text-rose-100/70">{message}</p>
        </div>
      </div>
      {children}
      {onRetry ? (
        <Button variant="secondary" size="sm" onClick={onRetry}>
          <RefreshCw aria-hidden="true" className="size-3.5" />
          {retryLabel}
        </Button>
      ) : null}
    </div>
  );
}

export function EmptyPanel({
  icon,
  title,
  description,
  action,
  className,
}: {
  icon: ReactNode;
  title: string;
  description: string;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center rounded-2xl border border-dashed border-white/12 bg-white/[0.018] px-6 py-10 text-center",
        className,
      )}
    >
      <div className="grid size-12 place-items-center rounded-2xl border border-signal-300/20 bg-signal-300/[0.07] text-signal-200">
        {icon}
      </div>
      <p className="mt-4 text-sm font-semibold text-white">{title}</p>
      <p className="mt-1.5 max-w-sm text-sm leading-6 text-slate-400">{description}</p>
      {action ? <div className="mt-5">{action}</div> : null}
    </div>
  );
}
