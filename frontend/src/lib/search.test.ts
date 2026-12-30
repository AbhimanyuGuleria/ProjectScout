import { describe, expect, it } from "vitest";

import { COMPONENT_LABELS, RANKING_COMPONENT_ORDER } from "@/lib/labels";
import {
  activeFilterChips,
  activeFilterCount,
  attributionEntries,
  buildSearchRequest,
  componentRows,
  contributionPercent,
  emptySearchFilterDraft,
  formatContribution,
  formatPercent,
  formatScore,
  humanizeToken,
  retrievalModeDescription,
  safeExternalUrl,
  searchFilterDraftFromFilters,
  searchFiltersFromDraft,
  validateSearchQuery,
} from "@/lib/search";
import type {
  ComponentScore,
  ScoreBreakdown,
  SearchFilters,
  TaxonomyResponse,
} from "@/lib/types";

const TAXONOMY: TaxonomyResponse = {
  branches: [
    {
      id: "branch-cs",
      slug: "computer-science",
      name: "Computer Science & Engineering",
      description: null,
      specializations: [],
      domains: [],
    },
  ],
  domains: [
    {
      id: "domain-ml",
      slug: "machine-learning",
      name: "Machine Learning",
      description: null,
    },
    {
      id: "domain-cv",
      slug: "computer-vision",
      name: "Computer Vision",
      description: null,
    },
  ],
  categories: [
    {
      id: "cat-app",
      slug: "application",
      name: "Application",
      description: null,
    },
  ],
  skills: [
    {
      id: "skill-py",
      slug: "python",
      name: "Python",
      description: null,
    },
  ],
  constraint_options: {
    study_levels: ["undergraduate", "postgraduate", "other"],
    difficulty_levels: ["beginner", "intermediate", "advanced"],
    duration_buckets: ["up_to_1_month", "1_to_3_months", "3_plus_months"],
    hardware_levels: ["none", "basic", "gpu", "specialized"],
    skill_proficiencies: ["beginner", "intermediate", "advanced"],
  },
};

function makeFilters(overrides: Partial<SearchFilters> = {}): SearchFilters {
  return {
    branch_id: null,
    domain_ids: [],
    technology_ids: [],
    difficulty: null,
    duration: null,
    hardware: null,
    category_id: null,
    ...overrides,
  };
}

function scored(overrides: Partial<ComponentScore> = {}): ComponentScore {
  return {
    status: "scored",
    score: 0.8,
    weight: 0.28,
    active_weight: 0.28,
    contribution: 0.224,
    ...overrides,
  };
}

describe("search query validation", () => {
  it("rejects empty, short, and overlong queries", () => {
    expect(validateSearchQuery("")).toBe("Enter a search query.");
    expect(validateSearchQuery("   ")).toBe("Enter a search query.");
    expect(validateSearchQuery("a")).toMatch(/at least 2 characters/);
    expect(validateSearchQuery("a".repeat(301))).toMatch(/300 characters/);
  });

  it("accepts trimmed queries within bounds", () => {
    expect(validateSearchQuery("  vision  ")).toBeNull();
    expect(validateSearchQuery("  " + "a".repeat(300) + "  ")).toBeNull();
  });
});

describe("search filter drafts", () => {
  it("builds requests with trimmed query, defaulted limits, and null filters", () => {
    const draft = emptySearchFilterDraft();
    expect(
      buildSearchRequest("  vision transformer  ", 20, {
        ...draft,
        domain_ids: ["domain-ml"],
        difficulty: "advanced",
      }),
    ).toEqual({
      query: "vision transformer",
      limit: 20,
      filters: {
        branch_id: null,
        category_id: null,
        domain_ids: ["domain-ml"],
        technology_ids: [],
        difficulty: "advanced",
        duration: null,
        hardware: null,
      },
    });

    expect(buildSearchRequest("vision", 999, draft).limit).toBe(10);
    expect(buildSearchRequest("vision", 0, draft).limit).toBe(10);
    expect(buildSearchRequest("vision", 12.5, draft).limit).toBe(10);
    expect(buildSearchRequest("vision", 50, draft).limit).toBe(50);
  });

  it("round-trips filters through draft state without sharing arrays", () => {
    const filters = makeFilters({
      branch_id: "branch-cs",
      category_id: "cat-app",
      domain_ids: ["domain-ml"],
      technology_ids: ["skill-py"],
      difficulty: "beginner",
      duration: "1_to_3_months",
      hardware: "gpu",
    });
    const draft = searchFilterDraftFromFilters(filters);
    expect(draft).toEqual({
      branch_id: "branch-cs",
      category_id: "cat-app",
      domain_ids: ["domain-ml"],
      technology_ids: ["skill-py"],
      difficulty: "beginner",
      duration: "1_to_3_months",
      hardware: "gpu",
    });
    const rebuilt = searchFiltersFromDraft(draft);
    expect(rebuilt).toEqual(filters);
    rebuilt.domain_ids.push("domain-cv");
    expect(draft.domain_ids).toEqual(["domain-ml"]);
  });

  it("counts active filter groups and groups list filters once", () => {
    expect(activeFilterCount(makeFilters())).toBe(0);
    expect(
      activeFilterCount(
        makeFilters({
          domain_ids: ["domain-ml", "domain-cv"],
          technology_ids: ["skill-py"],
        }),
      ),
    ).toBe(2);
    expect(
      activeFilterCount(
        makeFilters({
          branch_id: "branch-cs",
          category_id: "cat-app",
          difficulty: "advanced",
          duration: "up_to_1_month",
          hardware: "none",
        }),
      ),
    ).toBe(5);
  });

  it("labels active chips with taxonomy names and safe fallbacks", () => {
    const chips = activeFilterChips(
      makeFilters({
        branch_id: "branch-cs",
        category_id: "cat-app",
        domain_ids: ["domain-ml", "unknown-domain"],
        technology_ids: ["skill-py"],
        difficulty: "intermediate",
        duration: "3_plus_months",
        hardware: "specialized",
      }),
      TAXONOMY,
    );
    expect(chips).toEqual([
      { key: "branch", label: "Branch", value: "Computer Science & Engineering" },
      { key: "category", label: "Category", value: "Application" },
      { key: "domain-domain-ml", label: "Domain", value: "Machine Learning" },
      {
        key: "domain-unknown-domain",
        label: "Domain",
        value: "Selected domain",
      },
      { key: "technology-skill-py", label: "Technology", value: "Python" },
      { key: "difficulty", label: "Difficulty", value: "Intermediate" },
      { key: "duration", label: "Duration", value: "3+ months" },
      { key: "hardware", label: "Hardware", value: "Specialized equipment" },
    ]);
    expect(activeFilterChips(makeFilters(), null)).toEqual([]);
  });
});

describe("score breakdown helpers", () => {
  it("orders components canonically and appends unknown keys", () => {
    const rows = componentRows({
      components: {
        keyword: scored({ weight: 0.08 }),
        semantic: scored(),
        custom_metric: scored({ weight: 0.01 }),
        another: scored({ weight: 0.01 }),
      },
      active_weight_total: 0.5,
      missing_evidence: [],
      no_preference: [],
      keyword: { query_terms: [], matched_terms: [] },
      source_facts: {
        source_count: 1,
        sources: ["github"],
        completeness: 1,
        reliability: 1,
        recency: 1,
        age_days: 1,
        newest_source_at: null,
      },
    });
    expect(rows.map((row) => row.key)).toEqual([
      "semantic",
      "keyword",
      "another",
      "custom_metric",
    ]);
    expect(rows[0]?.label).toBe(COMPONENT_LABELS.semantic);
    expect(rows[2]?.label).toBe("Another");
    expect(RANKING_COMPONENT_ORDER).toHaveLength(10);
    for (const key of RANKING_COMPONENT_ORDER) {
      expect(COMPONENT_LABELS[key]).toBeTruthy();
    }
  });

  it("normalizes numeric display safely", () => {
    expect(contributionPercent(scored({ contribution: 0.224 }))).toBeCloseTo(
      22.4,
    );
    expect(contributionPercent(scored({ contribution: -1 }))).toBe(0);
    expect(contributionPercent(scored({ contribution: 2 }))).toBe(100);
    expect(contributionPercent(scored({ contribution: Number.NaN }))).toBe(0);
    expect(formatScore(0.7421)).toBe("0.742");
    expect(formatScore(Number.NaN)).toBe("—");
    expect(formatContribution(0.224)).toBe("+0.224");
    expect(formatContribution(0)).toBe("0.000");
    expect(formatPercent(0.875)).toBe("88%");
    expect(formatPercent(null)).toBe("—");
    expect(humanizeToken("rule_based")).toBe("Rule based");
    expect(humanizeToken("  ")).toBe("Not specified");
  });

  it("describes hybrid and degraded retrieval modes", () => {
    expect(
      retrievalModeDescription({ mode: "hybrid", degraded_reason: null }),
    ).toBe("Hybrid retrieval");
    expect(
      retrievalModeDescription({
        mode: "keyword_only",
        degraded_reason: "EMBEDDING_UNAVAILABLE",
      }),
    ).toBe("Keyword-only fallback — embeddings unavailable");
    expect(
      retrievalModeDescription({
        mode: "keyword_only",
        degraded_reason: "OTHER",
      }),
    ).toBe("Keyword-only retrieval");
  });

  it("accepts only http(s) external URLs", () => {
    expect(safeExternalUrl("https://github.com/org/repo")).toBe(
      "https://github.com/org/repo",
    );
    expect(safeExternalUrl("http://example.com/a")).toBe(
      "http://example.com/a",
    );
    expect(safeExternalUrl("javascript:alert(1)")).toBeNull();
    expect(safeExternalUrl("data:text/html,hi")).toBeNull();
    expect(safeExternalUrl("/relative/path")).toBeNull();
    expect(safeExternalUrl("not a url")).toBeNull();
  });

  it("extracts primitive attribution values and skips nested payloads", () => {
    expect(
      attributionEntries({
        license: "MIT",
        authors: ["Ada", "Grace"],
        year: 2024,
        nested: { secret: true },
        flags: [true, false],
        empty: [],
        blank: "   ",
      }),
    ).toEqual([
      { key: "license", label: "License", value: "MIT" },
      { key: "authors", label: "Authors", value: "Ada, Grace" },
      { key: "year", label: "Year", value: "2024" },
    ]);
    expect(attributionEntries(null)).toEqual([]);
  });

  it("keeps the breakdown type compatible with fixture shapes", () => {
    const breakdown: ScoreBreakdown = {
      components: { semantic: scored() },
      active_weight_total: 0.28,
      missing_evidence: [],
      no_preference: [],
      keyword: { query_terms: ["vision"], matched_terms: ["vision"] },
      source_facts: {
        source_count: 2,
        sources: ["github", "arxiv"],
        completeness: 1,
        reliability: 0.9,
        recency: 0.8,
        age_days: 30,
        newest_source_at: "2026-01-01T00:00:00Z",
      },
    };
    expect(breakdown.components.semantic?.contribution).toBe(0.224);
  });
});
