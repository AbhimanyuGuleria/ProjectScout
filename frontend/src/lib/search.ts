import {
  DIFFICULTY_LABELS,
  DURATION_LABELS,
  HARDWARE_LABELS,
  SOURCE_LABELS,
} from "@/lib/labels";
import type {
  DifficultyLevel,
  DurationBucket,
  HardwareLevel,
  SearchFilters,
  SearchProject,
  SearchRequest,
  SearchSource,
  SourceName,
  TaxonomyResponse,
} from "@/lib/types";

export const SEARCH_QUERY_MIN_LENGTH = 2;
export const SEARCH_QUERY_MAX_LENGTH = 300;
export const SEARCH_MAX_DOMAINS = 20;
export const SEARCH_MAX_TECHNOLOGIES = 50;
export const SEARCH_DEFAULT_LIMIT = 20;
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
    return "Describe the kind of project you want first.";
  }
  if (length < SEARCH_QUERY_MIN_LENGTH) {
    return `Add a little more detail (at least ${SEARCH_QUERY_MIN_LENGTH} characters).`;
  }
  if (length > SEARCH_QUERY_MAX_LENGTH) {
    return `Keep your description to ${SEARCH_QUERY_MAX_LENGTH} characters or fewer.`;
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
      label: "Project type",
      value: lookupName(
        taxonomy?.categories,
        filters.category_id,
        "Selected project type",
      ),
    });
  }
  for (const domainId of filters.domain_ids) {
    chips.push({
      key: `domain-${domainId}`,
      label: "Topic",
      value: lookupName(taxonomy?.domains, domainId, "Selected topic"),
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
      label: "Time needed",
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

export interface AttributionEntry {
  key: string;
  label: string;
  value: string;
}

/**
 * Shows only primitive attribution values (and string/number arrays) so raw
 * nested payloads are not dumped into the page.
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

export interface GroupedSourceLink {
  id: string;
  source: SourceName;
  sourceLabel: string;
  title: string;
  url: string | null;
  externalId: string;
  updatedAt: string | null;
}

export interface GroupedProjectSources {
  papers: GroupedSourceLink[];
  datasets: GroupedSourceLink[];
  projectLinks: GroupedSourceLink[];
}

function isDatasetSource(source: SearchSource): boolean {
  if (source.source !== "huggingface") {
    return false;
  }
  const resourceType = source.attribution?.resource_type;
  return (
    resourceType === "dataset" ||
    source.external_id.startsWith("dataset:")
  );
}

function sourceDisplayTitle(source: SearchSource): string {
  const attribution = source.attribution ?? {};
  const candidateKeys = ["title", "full_name", "repo_id", "name"];
  for (const key of candidateKeys) {
    const raw = attribution[key];
    if (typeof raw === "string" && raw.trim()) {
      return raw.trim();
    }
  }
  if (source.source === "arxiv") {
    return source.external_id
      ? `Research paper (${source.external_id})`
      : "Research paper";
  }
  if (source.source === "github") {
    return source.external_id || "GitHub repository";
  }
  if (source.source === "huggingface") {
    const cleaned = source.external_id.replace(/^(dataset|model|space):/, "");
    if (isDatasetSource(source)) {
      return cleaned ? `Dataset: ${cleaned}` : "Dataset on Hugging Face";
    }
    return cleaned || "Resource on Hugging Face";
  }
  return source.external_id || "Project link";
}

/**
 * Groups stored source links so students see research papers, datasets, and
 * project pages separately. Nothing is invented: only stored sources are shown.
 */
export function groupProjectSources(
  sources: readonly SearchSource[],
): GroupedProjectSources {
  const grouped: GroupedProjectSources = {
    papers: [],
    datasets: [],
    projectLinks: [],
  };
  for (const source of sources) {
    const link: GroupedSourceLink = {
      id: source.id,
      source: source.source,
      sourceLabel: SOURCE_LABELS[source.source] ?? humanizeToken(source.source),
      title: sourceDisplayTitle(source),
      url: safeExternalUrl(source.source_url),
      externalId: source.external_id,
      updatedAt: source.source_updated_at,
    };
    if (source.source === "arxiv") {
      grouped.papers.push(link);
    } else if (isDatasetSource(source)) {
      grouped.datasets.push(link);
    } else {
      grouped.projectLinks.push(link);
    }
  }
  return grouped;
}

export interface BriefProjectDescription {
  text: string;
  isFallback: boolean;
  isTruncated: boolean;
  fullText: string | null;
}

function normalizeWhitespace(value: string): string {
  return value.replace(/\s+/g, " ").trim();
}

function joinNaturalList(items: readonly string[]): string {
  if (items.length <= 1) {
    return items[0] ?? "";
  }
  if (items.length === 2) {
    return `${items[0]} and ${items[1]}`;
  }
  return `${items.slice(0, -1).join(", ")}, and ${items[items.length - 1]}`;
}

function trimToBriefSnippet(text: string, maxChars: number): {
  snippet: string;
  truncated: boolean;
} {
  if (text.length <= maxChars) {
    return { snippet: text, truncated: false };
  }

  const window = text.slice(0, maxChars + 1);
  const sentenceMatches = Array.from(window.matchAll(/[.!?](?=\s|$)/g));
  const minSentenceEnd = Math.floor(maxChars * 0.4);
  const bestSentence = sentenceMatches
    .map((match) => (match.index ?? -1) + 1)
    .filter((end) => end >= minSentenceEnd && end <= maxChars)
    .pop();

  if (bestSentence !== undefined) {
    return { snippet: text.slice(0, bestSentence).trim(), truncated: true };
  }

  const cutLimit = Math.max(1, maxChars - 1);
  const lastSpace = text.lastIndexOf(" ", cutLimit);
  const minWordCut = Math.floor(cutLimit * 0.4);
  const end = lastSpace >= minWordCut ? lastSpace : cutLimit;
  const trimmed = text.slice(0, end).replace(/[\s,;:.!?-]+$/, "");
  return { snippet: `${trimmed}…`, truncated: true };
}

function fallbackSourcePhrase(sources: readonly SearchSource[]): string {
  if (sources.length === 0) {
    return "Project";
  }
  if (sources.length === 1) {
    const only = sources[0];
    if (only.source === "arxiv") {
      return "Research paper on arXiv";
    }
    if (only.source === "huggingface") {
      return isDatasetSource(only)
        ? "Dataset on Hugging Face"
        : "Hugging Face resource";
    }
    const label = SOURCE_LABELS[only.source] ?? humanizeToken(only.source);
    return `${label} project`;
  }
  const labels = Array.from(
    new Set(
      sources.map(
        (source) => SOURCE_LABELS[source.source] ?? humanizeToken(source.source),
      ),
    ),
  );
  return `${joinNaturalList(labels)} project`;
}

/**
 * Produces an instant (zero-AI) 1-2 sentence overview for search cards from
 * stored source text, falling back to factual tags/estimates when blank.
 */
export function briefProjectDescription(
  project: SearchProject,
  maxChars = 220,
): BriefProjectDescription {
  const rawSummary = project.summary ? normalizeWhitespace(project.summary) : "";
  const rawDescription = project.description
    ? normalizeWhitespace(project.description)
    : "";
  const chosen = rawSummary || rawDescription;
  const fullTextRaw =
    project.description && rawDescription.length > 0
      ? project.description.trim()
      : project.summary && rawSummary.length > 0
        ? project.summary.trim()
        : null;

  if (chosen.length > 0) {
    const { snippet, truncated } = trimToBriefSnippet(chosen, maxChars);
    const hasMore =
      truncated ||
      (rawDescription.length > 0 && rawDescription !== snippet);
    return {
      text: snippet,
      isFallback: false,
      isTruncated: truncated,
      fullText: hasMore ? fullTextRaw : null,
    };
  }

  const techNames = project.technologies
    .map((tag) => tag.name.trim())
    .filter(Boolean)
    .slice(0, 3);
  if (techNames.length === 0 && project.primary_language?.trim()) {
    techNames.push(project.primary_language.trim());
  }
  const domainNames = project.domains
    .map((tag) => tag.name.trim())
    .filter(Boolean)
    .slice(0, 2);
  const difficulty = project.enrichment.difficulty_level
    ? DIFFICULTY_LABELS[project.enrichment.difficulty_level]
    : null;

  const hasFacts =
    project.sources.length > 0 ||
    techNames.length > 0 ||
    domainNames.length > 0 ||
    difficulty !== null;

  if (!hasFacts) {
    return {
      text: "No summary was provided by the source yet.",
      isFallback: true,
      isTruncated: false,
      fullText: null,
    };
  }

  let sentence = fallbackSourcePhrase(project.sources);
  if (techNames.length > 0) {
    sentence += ` using ${joinNaturalList(techNames)}`;
  }
  if (domainNames.length > 0) {
    sentence += ` focused on ${joinNaturalList(domainNames)}`;
  }
  sentence += ".";
  if (difficulty) {
    sentence += ` ${difficulty} difficulty.`;
  }

  return {
    text: sentence,
    isFallback: true,
    isTruncated: false,
    fullText: null,
  };
}
