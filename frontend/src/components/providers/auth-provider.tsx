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

import { useToast } from "@/components/providers/toast-provider";
import {
  api,
  describeError,
  isApiError,
  SESSION_EXPIRED_EVENT,
} from "@/lib/api";
import type { SessionResponse } from "@/lib/types";

export type AuthStatus =
  | "loading"
  | "authenticated"
  | "anonymous"
  | "unavailable";

interface AuthContextValue {
  status: AuthStatus;
  session: SessionResponse | null;
  error: string | null;
  refresh: () => Promise<void>;
  establish: (session: SessionResponse) => void;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [session, setSession] = useState<SessionResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const { toast } = useToast();
  const requestRef = useRef(0);

  // Session bootstrap runs in an effect; state updates happen only in the
  // async callbacks so pre-render output stays deterministic.
  useEffect(() => {
    const controller = new AbortController();
    const requestId = ++requestRef.current;

    api.auth
      .session(controller.signal)
      .then((next) => {
        if (requestId !== requestRef.current) {
          return;
        }
        setSession(next);
        setError(null);
        setStatus("authenticated");
      })
      .catch((caught: unknown) => {
        if (caught instanceof DOMException && caught.name === "AbortError") {
          return;
        }
        if (requestId !== requestRef.current) {
          return;
        }
        if (isApiError(caught) && caught.status === 401) {
          setSession(null);
          setError(null);
          setStatus("anonymous");
          return;
        }
        setSession(null);
        setError(describeError(caught));
        setStatus("unavailable");
      });

    return () => controller.abort();
  }, [reloadKey]);

  useEffect(() => {
    function handleExpired() {
      setSession(null);
      setError(null);
      requestRef.current += 1;
      setStatus((current) => {
        if (current === "authenticated") {
          return "anonymous";
        }
        return current;
      });
      toast({
        tone: "error",
        title: "Session expired",
        description: "Sign in again to pick up where you left off.",
      });
    }
    window.addEventListener(SESSION_EXPIRED_EVENT, handleExpired);
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, handleExpired);
  }, [toast]);

  const refresh = useCallback(async () => {
    setError(null);
    setStatus("loading");
    setReloadKey((value) => value + 1);
  }, []);

  const establish = useCallback((next: SessionResponse) => {
    requestRef.current += 1;
    setSession(next);
    setError(null);
    setStatus("authenticated");
  }, []);

  const signOut = useCallback(async () => {
    try {
      await api.auth.logout();
    } catch (caught) {
      if (!(isApiError(caught) && caught.status === 401)) {
        throw caught;
      }
    }
    requestRef.current += 1;
    setSession(null);
    setError(null);
    setStatus("anonymous");
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      session,
      error,
      refresh,
      establish,
      signOut,
    }),
    [status, session, error, refresh, establish, signOut],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return context;
}
