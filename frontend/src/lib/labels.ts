import type {
  ComponentStatus,
  DifficultyLevel,
  DurationBucket,
  HardwareLevel,
  RetrievalMode,
  SkillProficiency,
  SourceName,
  StudyLevel,
} from "@/lib/types";

export const STUDY_LEVEL_LABELS: Record<StudyLevel, string> = {
  undergraduate: "Undergraduate",
  postgraduate: "Postgraduate",
  other: "Other / lifelong learner",
};

export const DIFFICULTY_LABELS: Record<DifficultyLevel, string> = {
  beginner: "Beginner",
  intermediate: "Intermediate",
  advanced: "Advanced",
};

export const DURATION_LABELS: Record<DurationBucket, string> = {
  up_to_1_month: "Up to 1 month",
  "1_to_3_months": "1–3 months",
  "3_plus_months": "3+ months",
};

export const HARDWARE_LABELS: Record<HardwareLevel, string> = {
  none: "No special hardware",
  basic: "Standard laptop",
  gpu: "GPU available",
  specialized: "Specialized equipment",
};

export const PROFICIENCY_LABELS: Record<SkillProficiency, string> = {
  beginner: "Beginner",
  intermediate: "Intermediate",
  advanced: "Advanced",
};

export const HARDWARE_HINTS: Record<HardwareLevel, string> = {
  none: "Browser or lightweight coding is enough.",
  basic: "A typical laptop or lab desktop.",
  gpu: "A consumer or cloud GPU is available.",
  specialized: "Sensors, robotics, lab kit, or similar.",
};

export const SOURCE_LABELS: Record<SourceName, string> = {
  github: "GitHub",
  arxiv: "arXiv",
  huggingface: "Hugging Face",
};

export const RETRIEVAL_MODE_LABELS: Record<RetrievalMode, string> = {
  hybrid: "Hybrid retrieval",
  keyword_only: "Keyword-only retrieval",
};

export const COMPONENT_STATUS_LABELS: Record<ComponentStatus, string> = {
  scored: "Scored",
  no_preference: "No preference",
  missing_evidence: "Missing evidence",
};

/** Ranking component keys follow the backend RANKING_COMPONENT_KEYS order. */
export const RANKING_COMPONENT_ORDER = [
  "semantic",
  "keyword",
  "branch",
  "domain",
  "technology",
  "difficulty",
  "duration",
  "hardware",
  "project_type",
  "source_quality",
] as const;

export const COMPONENT_LABELS: Record<string, string> = {
  semantic: "Semantic similarity",
  keyword: "Keyword match",
  branch: "Academic branch fit",
  domain: "Domain fit",
  technology: "Technology fit",
  difficulty: "Difficulty fit",
  duration: "Duration fit",
  hardware: "Hardware fit",
  project_type: "Project type fit",
  source_quality: "Source quality & freshness",
};

/** Short node labels for the eight seeded branches; unknown slugs fall back to initials. */
const BRANCH_SHORT_LABELS: Record<string, string> = {
  "computer-science": "CSE",
  "electronics-communication": "ECE",
  "electrical-engineering": "EE",
  "mechanical-mechatronics": "Mech",
  "civil-environmental": "Civil",
  "biomedical-life-sciences": "Bio",
  "mathematics-statistics": "Math",
  "interdisciplinary-other": "Cross",
};

export function branchShortLabel(slug: string, name: string): string {
  if (BRANCH_SHORT_LABELS[slug]) {
    return BRANCH_SHORT_LABELS[slug];
  }
  const words = name.split(/[\s/&-]+/).filter(Boolean);
  return words
    .slice(0, 2)
    .map((word) => word[0]?.toUpperCase() ?? "")
    .join("");
}

const rtf = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });

export function formatRelativeTime(iso: string): string {
  const target = new Date(iso).getTime();
  if (!Number.isFinite(target)) {
    return "Unknown";
  }
  const diffSeconds = Math.round((target - Date.now()) / 1000);
  const absolute = Math.abs(diffSeconds);
  if (absolute < 45) {
    return "Just now";
  }
  if (absolute < 3600) {
    return rtf.format(Math.round(diffSeconds / 60), "minute");
  }
  if (absolute < 86_400) {
    return rtf.format(Math.round(diffSeconds / 3600), "hour");
  }
  if (absolute < 2_592_000) {
    return rtf.format(Math.round(diffSeconds / 86_400), "day");
  }
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(new Date(target));
}

export function formatDateTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return "Unknown";
  }
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}

export function formatLongDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return "Unknown";
  }
  return new Intl.DateTimeFormat(undefined, {
    weekday: "long",
    month: "long",
    day: "numeric",
  }).format(date);
}
