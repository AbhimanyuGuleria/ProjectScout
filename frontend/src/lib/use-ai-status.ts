"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";

export const AI_OFFLINE_MESSAGE =
  "AI suggestions are not switched on for this server yet. Everything else still works without them.";

export interface AiStatusState {
  loading: boolean;
  available: boolean;
  message: string | null;
}

/** Reads whether optional AI suggestions are configured, without calling a provider. */
export function useAiStatus(): AiStatusState {
  const [state, setState] = useState<AiStatusState>({
    loading: true,
    available: false,
    message: null,
  });

  useEffect(() => {
    const controller = new AbortController();
    api.ai
      .status(controller.signal)
      .then((status) => {
        if (!controller.signal.aborted) {
          setState({
            loading: false,
            available: status.available,
            message: status.available ? null : status.message || AI_OFFLINE_MESSAGE,
          });
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setState({
            loading: false,
            available: false,
            message: AI_OFFLINE_MESSAGE,
          });
        }
      });
    return () => controller.abort();
  }, []);

  return state;
}
