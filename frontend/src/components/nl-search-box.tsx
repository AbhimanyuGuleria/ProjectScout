"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Search } from "lucide-react";

import { Button } from "@/components/ui/button";
import { EXAMPLE_SEARCH_SENTENCE } from "@/lib/nl-search";
import {
  SEARCH_QUERY_MAX_LENGTH,
  validateSearchQuery,
} from "@/lib/search";

export function NlSearchBox() {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const validation = validateSearchQuery(query);
    if (validation) {
      setError(validation);
      return;
    }
    setError(null);
    router.push(`/workspace/search?q=${encodeURIComponent(query.trim())}`);
  }

  return (
    <form
      onSubmit={handleSubmit}
      noValidate
      className="relative overflow-hidden rounded-2xl border border-white/10 bg-[#0c0c14]/85 p-4 shadow-[inset_0_1px_0_rgba(255,255,255,0.05),0_20px_50px_-30px_rgba(0,0,0,0.9)] backdrop-blur-xl sm:p-5"
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-24 -right-16 size-56 rounded-full bg-violet-500/[0.12] blur-3xl"
      />
      <div className="relative">
        <label
          htmlFor="landing-nl-query"
          className="text-sm font-medium text-slate-100"
        >
          Or type your own search right now
        </label>
        <p
          id="landing-nl-query-hint"
          className="mt-1 text-xs leading-5 text-slate-400"
        >
          Plain words work best. Mention your course, skills, topic, difficulty,
          time, or hardware.
        </p>
        <div className="mt-3 flex flex-col gap-3 sm:flex-row sm:items-center">
          <div className="relative min-w-0 flex-1">
            <Search
              aria-hidden="true"
              className="pointer-events-none absolute top-1/2 left-4 size-4 -translate-y-1/2 text-slate-500"
            />
            <input
              id="landing-nl-query"
              type="text"
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                if (error) {
                  setError(null);
                }
              }}
              placeholder={EXAMPLE_SEARCH_SENTENCE}
              maxLength={SEARCH_QUERY_MAX_LENGTH}
              autoComplete="off"
              aria-invalid={error ? true : undefined}
              aria-describedby={
                error ? "landing-nl-query-error" : "landing-nl-query-hint"
              }
              className="field py-3 pr-4 pl-11 text-[15px]"
            />
          </div>
          <Button
            type="submit"
            size="lg"
            className="shrink-0"
          >
            Find projects
            <ArrowRight aria-hidden="true" className="size-4" />
          </Button>
        </div>
        {error ? (
          <p
            id="landing-nl-query-error"
            role="alert"
            className="mt-2 text-xs leading-5 text-rose-300"
          >
            {error}
          </p>
        ) : null}
        <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2 text-[11px] text-slate-500">
          <span>Searches live across GitHub, arXiv, and Hugging Face.</span>
          <button
            type="button"
            onClick={() => {
              setQuery(EXAMPLE_SEARCH_SENTENCE);
              setError(null);
            }}
            className="font-medium text-signal-300 transition hover:text-signal-100"
          >
            Try an example
          </button>
        </div>
      </div>
    </form>
  );
}
