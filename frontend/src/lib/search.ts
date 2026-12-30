import {
  COMPONENT_LABELS,
  DIFFICULTY_LABELS,
  DURATION_LABELS,
  HARDWARE_LABELS,
  RANKING_COMPONENT_ORDER,
  RETRIEVAL_MODE_LABELS,
} from "@/lib/labels";
import type {
  ComponentScore,
  DifficultyLevel,
  DurationBucket,
  HardwareLevel,
  RetrievalInfo,
  ScoreBreakdown,
  SearchFilters,
  SearchRequest,
  TaxonomyResponse,
} from "@/lib/types";

export const SEARCH_QUERY_MIN_LENGTH = 2;
export const SEARCH_QUERY_MAX_LENGTH = 300;
export const SEARCH_MAX_DOMAINS = 20;
export const SEARCH_MAX_TECHNOLOGIES = 50;
export const SEARCH_DEFAULT_LIMIT = 10;
export const SEARCH_LIMIT_OPTIONS = [10, 20, 30, 50] as const;

export interface SearchFilterDraft {
  branch_id: string;
  category_id: string;
  domain_ids: string[];
  technology_ids: string[];
  difficulty: DifficultyLevel | "";
  duration: DurationBucket | "";
  hardware: HardwareLevel | "";
}

export function emptySearchFilterDraft(): SearchFilterDraft {
  return {
    branch_id: "",
    category_id: "",
    domain_ids: [],
    technology_ids: [],
    difficulty: "",
    duration: "",
    hardware: "",
  };
}

export function searchFiltersFromDraft(draft: SearchFilterDraft): SearchFilters {
  return {
    branch_id: draft.branch_id || null,
    category_id: draft.category_id || null,
    domain_ids: [...draft.domain_ids],
    technology_ids: [...draft.technology_ids],
    difficulty: draft.difficulty || null,
    duration: draft.duration || null,
    hardware: draft.hardware || null,
  };
}

export function searchFilterDraftFromFilters(
  filters: SearchFilters,
): SearchFilterDraft {
  return {
    branch_id: filters.branch_id ?? "",
    category_id: filters.category_id ?? "",
    domain_ids: [...filters.domain_ids],
    technology_ids: [...filters.technology_ids],
    difficulty: filters.difficulty ?? "",
    duration: filters.duration ?? "",
    hardware: filters.hardware ?? "",
  };
}

export function validateSearchQuery(query: string): string | null {
  const length = query.trim().length;
  if (length === 0) {
    return "Enter a search query.";
  }
  if (length < SEARCH_QUERY_MIN_LENGTH) {
    return `Enter at least ${SEARCH_QUERY_MIN_LENGTH} characters to search.`;
  }
  if (length > SEARCH_QUERY_MAX_LENGTH) {
    return `Keep the query to ${SEARCH_QUERY_MAX_LENGTH} characters or fewer.`;
  }
  return null;
}

export function buildSearchRequest(
  query: string,
  limit: number,
  draft: SearchFilterDraft,
): SearchRequest {
  const safeLimit =
    Number.isInteger(limit) && limit >= 1 && limit <= 50
      ? limit
      : SEARCH_DEFAULT_LIMIT;
  return {
    query: query.trim(),
    limit: safeLimit,
    filters: searchFiltersFromDraft(draft),
  };
}

export function activeFilterCount(filters: SearchFilters): number {
  let count = 0;
  if (filters.branch_id) {
    count += 1;
  }
  if (filters.category_id) {
    count += 1;
  }
  if (filters.domain_ids.length > 0) {
    count += 1;
  }
  if (filters.technology_ids.length > 0) {
    count += 1;
  }
  if (filters.difficulty) {
    count += 1;
  }
  if (filters.duration) {
    count += 1;
  }
  if (filters.hardware) {
    count += 1;
  }
  return count;
}

export interface ActiveFilterChip {
  key: string;
  label: string;
  value: string;
}

function lookupName<T extends { id: string; name: string }>(
  items: readonly T[] | undefined,
  id: string,
  fallback: string,
): string {
  return items?.find((item) => item.id === id)?.name ?? fallback;
}

export function activeFilterChips(
  filters: SearchFilters,
  taxonomy: TaxonomyResponse | null,
): ActiveFilterChip[] {
  const chips: ActiveFilterChip[] = [];
  if (filters.branch_id) {
    chips.push({
      key: "branch",
      label: "Branch",
      value: lookupName(
        taxonomy?.branches,
        filters.branch_id,
        "Selected branch",
      ),
    });
  }
  if (filters.category_id) {
    chips.push({
      key: "category",
      label: "Category",
      value: lookupName(
        taxonomy?.categories,
        filters.category_id,
        "Selected category",
      ),
    });
  }
  for (const domainId of filters.domain_ids) {
    chips.push({
      key: `domain-${domainId}`,
      label: "Domain",
      value: lookupName(taxonomy?.domains, domainId, "Selected domain"),
    });
  }
  for (const technologyId of filters.technology_ids) {
    chips.push({
      key: `technology-${technologyId}`,
      label: "Technology",
      value: lookupName(taxonomy?.skills, technologyId, "Selected technology"),
    });
  }
  if (filters.difficulty) {
    chips.push({
      key: "difficulty",
      label: "Difficulty",
      value: DIFFICULTY_LABELS[filters.difficulty],
    });
  }
  if (filters.duration) {
    chips.push({
      key: "duration",
      label: "Duration",
      value: DURATION_LABELS[filters.duration],
    });
  }
  if (filters.hardware) {
    chips.push({
      key: "hardware",
      label: "Hardware",
      value: HARDWARE_LABELS[filters.hardware],
    });
  }
  return chips;
}

export interface ComponentRow {
  key: string;
  label: string;
  component: ComponentScore;
}

export function componentRows(breakdown: ScoreBreakdown): ComponentRow[] {
  const known: string[] = RANKING_COMPONENT_ORDER.filter(
    (key) => key in breakdown.components,
  );
  const extra = Object.keys(breakdown.components)
    .filter(
      (key) => !(RANKING_COMPONENT_ORDER as readonly string[]).includes(key),
    )
    .sort();
  return [...known, ...extra].map((key) => ({
    key,
    label: COMPONENT_LABELS[key] ?? humanizeToken(key),
    component: breakdown.components[key] as ComponentScore,
  }));
}

export function contributionPercent(score: ComponentScore): number {
  if (!Number.isFinite(score.contribution)) {
    return 0;
  }
  return Math.max(0, Math.min(100, score.contribution * 100));
}

export function formatScore(value: number, digits = 3): string {
  if (!Number.isFinite(value)) {
    return "—";
  }
  return value.toFixed(digits);
}

export function formatContribution(value: number): string {
  if (!Number.isFinite(value)) {
    return "—";
  }
  return value > 0 ? `+${value.toFixed(3)}` : value.toFixed(3);
}

export function formatPercent(value: number | null): string {
  if (value === null || !Number.isFinite(value)) {
    return "—";
  }
  return `${Math.round(value * 100)}%`;
}

export function humanizeToken(value: string): string {
  const cleaned = value.trim().replace(/[_-]+/g, " ");
  if (!cleaned) {
    return "Not specified";
  }
  return cleaned.charAt(0).toUpperCase() + cleaned.slice(1);
}

export function retrievalModeDescription(retrieval: RetrievalInfo): string {
  if (retrieval.mode === "hybrid") {
    return RETRIEVAL_MODE_LABELS.hybrid;
  }
  if (retrieval.degraded_reason === "EMBEDDING_UNAVAILABLE") {
    return "Keyword-only fallback — embeddings unavailable";
  }
  return RETRIEVAL_MODE_LABELS.keyword_only;
}

export interface AttributionEntry {
  key: string;
  label: string;
  value: string;
}

/**
 * Shows only primitive attribution values (and string/number arrays) so raw
 * nested payloads are not dumped into the card.
 */
export function attributionEntries(
  attribution: Record<string, unknown> | null,
): AttributionEntry[] {
  if (!attribution) {
    return [];
  }
  const entries: AttributionEntry[] = [];
  for (const [key, raw] of Object.entries(attribution)) {
    let value: string | null = null;
    if (
      typeof raw === "string" ||
      typeof raw === "number" ||
      typeof raw === "boolean"
    ) {
      value = String(raw).trim();
    } else if (
      Array.isArray(raw) &&
      raw.length > 0 &&
      raw.every(
        (item) => typeof item === "string" || typeof item === "number",
      )
    ) {
      value = raw.map(String).join(", ").trim();
    }
    if (value) {
      entries.push({ key, label: humanizeToken(key), value });
    }
  }
  return entries;
}

/** Returns a safe http(s) URL; source text is never turned into other schemes. */
export function safeExternalUrl(value: string): string | null {
  try {
    const url = new URL(value);
    if (url.protocol !== "http:" && url.protocol !== "https:") {
      return null;
    }
    return url.toString();
  } catch {
    return null;
  }
}
