"use client";

import { useEffect, useSyncExternalStore } from "react";

import { api, describeError } from "@/lib/api";
import type { TaxonomyResponse } from "@/lib/types";

export type TaxonomyState =
  | { status: "idle"; data: null; error: null }
  | { status: "loading"; data: null; error: null }
  | { status: "ready"; data: TaxonomyResponse; error: null }
  | { status: "error"; data: null; error: string };

const INITIAL_STATE: TaxonomyState = { status: "idle", data: null, error: null };

let state: TaxonomyState = INITIAL_STATE;
let requestToken = 0;
const listeners = new Set<() => void>();

function emit(next: TaxonomyState): void {
  state = next;
  for (const listener of listeners) {
    listener();
  }
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function getSnapshot(): TaxonomyState {
  return state;
}

function getServerSnapshot(): TaxonomyState {
  return INITIAL_STATE;
}

export function loadTaxonomy(force = false): void {
  if (!force && (state.status === "loading" || state.status === "ready")) {
    return;
  }
  const token = ++requestToken;
  emit({ status: "loading", data: null, error: null });
  api.taxonomy
    .get()
    .then((data) => {
      if (token === requestToken) {
        emit({ status: "ready", data, error: null });
      }
    })
    .catch((error: unknown) => {
      if (token === requestToken) {
        emit({ status: "error", data: null, error: describeError(error) });
      }
    });
}

export function useTaxonomy(): TaxonomyState & { retry: () => void } {
  const snapshot = useSyncExternalStore(
    subscribe,
    getSnapshot,
    getServerSnapshot,
  );

  useEffect(() => {
    if (getSnapshot().status === "idle") {
      loadTaxonomy();
    }
  }, []);

  return { ...snapshot, retry: () => loadTaxonomy(true) };
}
