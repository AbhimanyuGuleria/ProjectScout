"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";

import { cn } from "@/lib/utils";

type ToastTone = "success" | "error" | "info";

interface ToastOptions {
  title: string;
  description?: string;
  tone?: ToastTone;
  duration?: number;
}

interface ToastItem extends Required<Omit<ToastOptions, "description">> {
  id: string;
  description?: string;
}

interface ToastContextValue {
  toast: (options: ToastOptions) => void;
  dismiss: (id: string) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

const TONE_STYLES: Record<
  ToastTone,
  { icon: ReactNode; accent: string; iconWrap: string }
> = {
  success: {
    icon: <CheckCircle2 aria-hidden="true" className="size-4.5" />,
    accent: "bg-mint-400",
    iconWrap: "border-mint-400/30 bg-mint-400/12 text-mint-300",
  },
  error: {
    icon: <AlertCircle aria-hidden="true" className="size-4.5" />,
    accent: "bg-rose-400",
    iconWrap: "border-rose-400/30 bg-rose-400/12 text-rose-200",
  },
  info: {
    icon: <Info aria-hidden="true" className="size-4.5" />,
    accent: "bg-signal-400",
    iconWrap: "border-signal-400/30 bg-signal-400/12 text-signal-200",
  },
};

let toastSequence = 0;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const timers = useRef(new Map<string, ReturnType<typeof setTimeout>>());

  const dismiss = useCallback((id: string) => {
    const timer = timers.current.get(id);
    if (timer) {
      clearTimeout(timer);
      timers.current.delete(id);
    }
    setToasts((current) => current.filter((item) => item.id !== id));
  }, []);

  const toast = useCallback(
    (options: ToastOptions) => {
      toastSequence += 1;
      const id =
        typeof crypto !== "undefined" && "randomUUID" in crypto
          ? crypto.randomUUID()
          : `toast-${Date.now()}-${toastSequence}`;
      const item: ToastItem = {
        id,
        title: options.title,
        description: options.description,
        tone: options.tone ?? "info",
        duration: options.duration ?? 5000,
      };
      setToasts((current) => [...current.slice(-3), item]);
      const timer = setTimeout(() => {
        timers.current.delete(id);
        setToasts((current) => current.filter((entry) => entry.id !== id));
      }, item.duration);
      timers.current.set(id, timer);
    },
    [],
  );

  useEffect(() => {
    const activeTimers = timers.current;
    return () => {
      for (const timer of activeTimers.values()) {
        clearTimeout(timer);
      }
      activeTimers.clear();
    };
  }, []);

  const value = useMemo<ToastContextValue>(
    () => ({ toast, dismiss }),
    [toast, dismiss],
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        role="region"
        aria-label="Notifications"
        className="pointer-events-none fixed inset-x-0 bottom-0 z-[100] flex flex-col items-end gap-2.5 p-4 sm:p-6"
      >
        {toasts.map((item) => {
          const style = TONE_STYLES[item.tone];
          return (
            <div
              key={item.id}
              role={item.tone === "error" ? "alert" : "status"}
              className="glass-panel pointer-events-auto relative flex w-full max-w-sm animate-toast-in items-start gap-3 overflow-hidden rounded-2xl p-4 pr-10"
            >
              <span
                aria-hidden="true"
                className={cn("absolute inset-y-0 left-0 w-[3px]", style.accent)}
              />
              <span
                aria-hidden="true"
                className={cn(
                  "mt-0.5 grid size-8 shrink-0 place-items-center rounded-xl border",
                  style.iconWrap,
                )}
              >
                {style.icon}
              </span>
              <div className="min-w-0">
                <p className="text-sm font-semibold text-white">{item.title}</p>
                {item.description ? (
                  <p className="mt-1 text-[13px] leading-5 text-slate-300">
                    {item.description}
                  </p>
                ) : null}
              </div>
              <button
                type="button"
                onClick={() => dismiss(item.id)}
                aria-label="Dismiss notification"
                className="absolute top-2.5 right-2.5 grid size-7 place-items-center rounded-lg text-slate-400 transition hover:bg-white/[0.07] hover:text-white"
              >
                <X aria-hidden="true" className="size-3.5" />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextValue {
  const context = useContext(ToastContext);
  if (!context) {
    throw new Error("useToast must be used inside ToastProvider");
  }
  return context;
}
