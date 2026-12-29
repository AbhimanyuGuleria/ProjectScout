import { AlertCircle } from "lucide-react";

export function FormAlert({ message }: { message: string }) {
  return (
    <div
      role="alert"
      className="flex items-start gap-2.5 rounded-2xl border border-rose-400/25 bg-rose-400/[0.07] px-3.5 py-3 text-[13px] leading-5 text-rose-100"
    >
      <AlertCircle
        aria-hidden="true"
        className="mt-0.5 size-4 shrink-0 text-rose-300"
      />
      <span>{message}</span>
    </div>
  );
}
