"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";

export interface AuthProvidersState {
  loading: boolean;
  googleEnabled: boolean;
}

/** Checks which sign-in methods are configured on the server. */
export function useAuthProviders(): AuthProvidersState {
  const [state, setState] = useState<AuthProvidersState>({
    loading: true,
    googleEnabled: false,
  });

  useEffect(() => {
    const controller = new AbortController();
    api.auth
      .providers(controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) {
          setState({ loading: false, googleEnabled: res.google_enabled });
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setState({ loading: false, googleEnabled: false });
        }
      });
    return () => controller.abort();
  }, []);

  return state;
}

export function GoogleSignInButton({
  nextPath = "/workspace",
  label = "Continue with Google",
}: {
  nextPath?: string;
  label?: string;
}) {
  const href = `/api/v1/auth/google/start?next=${encodeURIComponent(nextPath)}`;

  return (
    <a
      href={href}
      className="inline-flex h-11 w-full items-center justify-center gap-2.5 rounded-full border border-white/15 bg-white/[0.05] px-5 text-sm font-medium text-white transition hover:border-violet-400/45 hover:bg-white/[0.09] focus-visible:ring-2 focus-visible:ring-violet-400 focus-visible:ring-offset-2 focus-visible:ring-offset-[#06060b]"
    >
      <svg aria-hidden="true" viewBox="0 0 24 24" className="size-4 shrink-0">
        <path
          fill="#EA4335"
          d="M12 10.2v3.9h5.5c-.2 1.3-1.5 3.7-5.5 3.7-3.3 0-6-2.7-6-6.1s2.7-6.1 6-6.1c1.9 0 3.2.8 3.9 1.5l2.7-2.6C16.9 2.9 14.7 2 12 2 6.5 2 2 6.5 2 12s4.5 10 10 10c5.8 0 9.6-4.1 9.6-9.8 0-.7-.1-1.2-.2-1.7H12Z"
        />
        <path
          fill="#34A853"
          d="M3.2 7.3 6.4 9.7C7.3 7.5 9.4 6 12 6c1.9 0 3.2.8 3.9 1.5l2.7-2.6C16.9 2.9 14.7 2 12 2 8.2 2 4.9 4.2 3.2 7.3Z"
        />
        <path
          fill="#FBBC05"
          d="M12 22c2.6 0 4.8-.9 6.4-2.4l-3-2.5c-.8.6-1.9 1-3.4 1-2.6 0-4.8-1.7-5.6-4.1l-3.2 2.5C4.9 19.8 8.2 22 12 22Z"
        />
        <path
          fill="#4285F4"
          d="M21.6 12.2c0-.7-.1-1.2-.2-1.7H12v3.9h5.5c-.3 1.2-1 2.2-2.1 2.9l3 2.5c1.8-1.6 3.2-4.1 3.2-7.6Z"
        />
      </svg>
      {label}
    </a>
  );
}
