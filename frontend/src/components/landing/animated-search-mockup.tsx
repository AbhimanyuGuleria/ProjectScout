"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { motion, useReducedMotion } from "framer-motion";
import {
  ArrowRight,
  CheckCircle2,
  Search,
  Sparkles,
} from "lucide-react";

interface DemoPrompt {
  text: string;
  chips: { label: string; value: string }[];
  sources: string[];
}

const DEMO_PROMPTS: DemoPrompt[] = [
  {
    text: "I know Python and want an intermediate AI project for healthcare, software only.",
    chips: [
      { label: "Skill", value: "Python" },
      { label: "Topic", value: "AI & Healthcare" },
      { label: "Level", value: "Intermediate" },
      { label: "Setup", value: "Software only" },
    ],
    sources: ["GitHub", "arXiv", "Hugging Face"],
  },
  {
    text: "Final year CSE project in computer vision using PyTorch under 2 months.",
    chips: [
      { label: "Branch", value: "CSE" },
      { label: "Topic", value: "Computer Vision" },
      { label: "Skill", value: "PyTorch" },
      { label: "Time", value: "Under 2 months" },
    ],
    sources: ["GitHub", "arXiv", "Hugging Face"],
  },
  {
    text: "Beginner-friendly web app with machine learning recommendations on a normal laptop.",
    chips: [
      { label: "Level", value: "Beginner" },
      { label: "Topic", value: "Web & ML" },
      { label: "Hardware", value: "Standard laptop" },
    ],
    sources: ["GitHub", "arXiv"],
  },
];

export function AnimatedSearchMockup() {
  const prefersReduced = useReducedMotion();
  const [promptIndex, setPromptIndex] = useState(0);
  const [charCount, setCharCount] = useState(
    DEMO_PROMPTS[0]!.text.length,
  );

  const active = DEMO_PROMPTS[promptIndex] ?? DEMO_PROMPTS[0]!;
  const displayedText = prefersReduced
    ? active.text
    : active.text.slice(0, charCount);
  const doneTyping = prefersReduced || charCount >= active.text.length;

  useEffect(() => {
    if (prefersReduced) {
      return;
    }
    if (charCount < active.text.length) {
      const timer = setTimeout(() => {
        setCharCount((c) => Math.min(active.text.length, c + 2));
      }, 36);
      return () => clearTimeout(timer);
    }
    const pause = setTimeout(() => {
      const next = (promptIndex + 1) % DEMO_PROMPTS.length;
      setPromptIndex(next);
      setCharCount(0);
    }, 2900);
    return () => clearTimeout(pause);
  }, [charCount, promptIndex, active.text.length, prefersReduced]);

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.65, delay: 0.2, ease: [0.22, 1, 0.36, 1] }}
      className="relative mx-auto w-full max-w-2xl"
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -inset-px rounded-[1.6rem] bg-gradient-to-r from-violet-500/40 via-indigo-400/25 to-violet-500/40 opacity-75 blur-sm"
      />
      <div className="relative overflow-hidden rounded-2xl border border-white/10 bg-[#0b0b13]/92 p-4 shadow-[0_32px_90px_-36px_rgba(124,58,237,0.55)] backdrop-blur-2xl sm:p-5">
        <div className="flex items-center justify-between gap-2 pb-3 text-[11px] text-slate-400">
          <span className="inline-flex items-center gap-1.5 font-medium text-violet-300">
            <Sparkles aria-hidden="true" className="size-3.5" />
            Live search preview
          </span>
          <div className="flex items-center gap-1.5">
            {DEMO_PROMPTS.map((item, index) => (
              <button
                key={item.text}
                type="button"
                aria-label={`Preview example ${index + 1}`}
                onClick={() => {
                  setPromptIndex(index);
                  setCharCount(prefersReduced ? item.text.length : 0);
                }}
                className={`h-1.5 rounded-full transition-all duration-300 ${
                  index === promptIndex
                    ? "w-5 bg-violet-400"
                    : "w-1.5 bg-white/15 hover:bg-white/30"
                }`}
              />
            ))}
          </div>
        </div>

        <div className="flex min-h-[56px] items-center gap-3 rounded-xl border border-white/10 bg-[#06060b]/90 px-4 py-3 text-left">
          <Search
            aria-hidden="true"
            className="size-4 shrink-0 text-violet-400"
          />
          <p className="min-w-0 flex-1 text-sm leading-6 text-slate-100 sm:text-[15px]">
            <span>{displayedText}</span>
            {!prefersReduced ? (
              <span
                aria-hidden="true"
                className="ml-0.5 inline-block h-4 w-[2px] translate-y-0.5 animate-pulse bg-violet-400"
              />
            ) : null}
          </p>
        </div>

        <div className="mt-4 flex flex-col gap-3 border-t border-white/[0.08] pt-3.5 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-wrap items-center gap-1.5">
            {active.chips.map((chip, idx) => (
              <motion.span
                key={`${promptIndex}-${chip.label}`}
                initial={{ opacity: 0, scale: 0.92 }}
                animate={{
                  opacity: doneTyping ? 1 : 0.45,
                  scale: 1,
                }}
                transition={{
                  duration: 0.25,
                  delay: doneTyping ? idx * 0.05 : 0,
                }}
                className="inline-flex items-center gap-1 rounded-full border border-violet-400/25 bg-violet-500/10 px-2.5 py-0.5 text-[11px]"
              >
                <span className="text-slate-400">{chip.label}</span>
                <span className="font-medium text-violet-100">
                  {chip.value}
                </span>
              </motion.span>
            ))}
          </div>

          <Link
            href={`/workspace/search?q=${encodeURIComponent(active.text)}`}
            className="inline-flex shrink-0 items-center gap-1.5 text-xs font-medium text-violet-300 transition hover:text-white"
          >
            Try this search
            <ArrowRight aria-hidden="true" className="size-3.5" />
          </Link>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-slate-500">
          {active.sources.map((src) => (
            <span key={src} className="inline-flex items-center gap-1">
              <CheckCircle2
                aria-hidden="true"
                className="size-3 text-emerald-400/80"
              />
              {src}
            </span>
          ))}
          <span className="text-slate-600">
            Real source links · Build blueprint included
          </span>
        </div>
      </div>
    </motion.div>
  );
}
