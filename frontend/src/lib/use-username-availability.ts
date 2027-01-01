"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import { isValidUsername, normalizeUsername } from "@/lib/validation";

export type UsernameCheckStatus =
  | "idle"
  | "checking"
  | "available"
  | "taken"
  | "invalid";

export interface UsernameAvailabilityState {
  status: UsernameCheckStatus;
  message: string | null;
}

/**
 * Debounced live uniqueness check against the PostgreSQL users table.
 * Skips requests when the input is blank, unchanged, or invalid format.
 */
export function useUsernameAvailability(
  rawUsername: string,
  currentUsername = "",
): UsernameAvailabilityState {
  const [state, setState] = useState<UsernameAvailabilityState>({
    status: "idle",
    message: null,
  });

  const normalized = normalizeUsername(rawUsername);
  const currentNormalized = normalizeUsername(currentUsername);

  useEffect(() => {
    if (!normalized || normalized === currentNormalized) {
      return;
    }
    if (!isValidUsername(normalized)) {
      return;
    }

    const controller = new AbortController();
    const timer = setTimeout(() => {
      setState({ status: "checking", message: "Checking availability…" });
      api.auth
        .checkUsername(normalized, controller.signal)
        .then((res) => {
          if (controller.signal.aborted) {
            return;
          }
          setState({
            status: res.available ? "available" : "taken",
            message: res.message,
          });
        })
        .catch(() => {
          if (!controller.signal.aborted) {
            setState({ status: "idle", message: null });
          }
        });
    }, 300);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [normalized, currentNormalized]);

  if (!normalized || normalized === currentNormalized) {
    return { status: "idle", message: null };
  }
  if (!isValidUsername(normalized)) {
    return {
      status: "invalid",
      message: "Use 3–30 letters, numbers, dots, underscores, or hyphens.",
    };
  }
  return state;
}
