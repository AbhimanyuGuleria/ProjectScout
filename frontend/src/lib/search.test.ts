import { describe, expect, it } from "vitest";

import {
  activeFilterChips,
  activeFilterCount,
  attributionEntries,
  briefProjectDescription,
  buildSearchRequest,
  emptySearchFilterDraft,
  formatPercent,
  groupProjectSources,
  humanizeToken,
  safeExternalUrl,
  searchFilterDraftFromFilters,
  searchFiltersFromDraft,
  validateSearchQuery,
} from "@/lib/search";
import type {
  SearchFilters,
  SearchProject,
  SearchSource,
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

function makeSource(overrides: Partial<SearchSource> = {}): SearchSource {
  return {
    id: "source-1",
    source: "github",
    external_id: "org/repo",
    source_url: "https://github.com/org/repo",
    source_updated_at: "2026-01-01T00:00:00Z",
    retrieved_at: "2026-01-02T00:00:00Z",
    attribution: null,
    ...overrides,
  };
}

describe("search query validation", () => {
  it("rejects empty, short, and overlong queries", () => {
    expect(validateSearchQuery("")).toBe(
      "Describe the kind of project you want first.",
    );
    expect(validateSearchQuery("   ")).toBe(
      "Describe the kind of project you want first.",
    );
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

  it("labels active chips with readable names and safe fallbacks", () => {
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
      { key: "category", label: "Project type", value: "Application" },
      { key: "domain-domain-ml", label: "Topic", value: "Machine Learning" },
      {
        key: "domain-unknown-domain",
        label: "Topic",
        value: "Selected topic",
      },
      { key: "technology-skill-py", label: "Technology", value: "Python" },
      { key: "difficulty", label: "Difficulty", value: "Intermediate" },
      { key: "duration", label: "Time needed", value: "3+ months" },
      { key: "hardware", label: "Hardware", value: "Specialized equipment" },
    ]);
    expect(activeFilterChips(makeFilters(), null)).toEqual([]);
  });
});

describe("display helpers", () => {
  it("normalizes numeric display safely", () => {
    expect(formatPercent(0.875)).toBe("88%");
    expect(formatPercent(null)).toBe("—");
    expect(formatPercent(Number.NaN)).toBe("—");
    expect(humanizeToken("rule_based")).toBe("Rule based");
    expect(humanizeToken("  ")).toBe("Not specified");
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
});

describe("groupProjectSources", () => {
  it("groups stored sources into papers, datasets, and project links", () => {
    const grouped = groupProjectSources([
      makeSource({
        id: "gh",
        source: "github",
        attribution: { full_name: "org/repo" },
      }),
      makeSource({
        id: "paper",
        source: "arxiv",
        external_id: "2401.00001",
        source_url: "https://arxiv.org/abs/2401.00001",
        attribution: { title: "A Useful Paper" },
      }),
      makeSource({
        id: "hf-dataset",
        source: "huggingface",
        external_id: "dataset:org/data",
        source_url: "https://huggingface.co/datasets/org/data",
        attribution: { resource_type: "dataset" },
      }),
      makeSource({
        id: "hf-model",
        source: "huggingface",
        external_id: "org/model",
        source_url: "https://huggingface.co/org/model",
        attribution: { resource_type: "model" },
      }),
      makeSource({
        id: "hf-dataset-prefix",
        source: "huggingface",
        external_id: "dataset:org/other",
        source_url: "https://huggingface.co/datasets/org/other",
      }),
    ]);

    expect(grouped.projectLinks.map((item) => item.id)).toEqual([
      "gh",
      "hf-model",
    ]);
    expect(grouped.papers.map((item) => item.id)).toEqual(["paper"]);
    expect(grouped.datasets.map((item) => item.id)).toEqual([
      "hf-dataset",
      "hf-dataset-prefix",
    ]);

    expect(grouped.projectLinks[0]).toMatchObject({
      title: "org/repo",
      sourceLabel: "GitHub",
      url: "https://github.com/org/repo",
    });
    expect(grouped.papers[0]?.title).toBe("A Useful Paper");
    expect(grouped.datasets[0]?.title).toBe("Dataset: org/data");
    expect(grouped.datasets[1]?.title).toBe("Dataset: org/other");
    expect(grouped.projectLinks[1]?.title).toBe("org/model");
  });

  it("falls back to readable titles and drops unsafe URLs", () => {
    const grouped = groupProjectSources([
      makeSource({
        id: "paper",
        source: "arxiv",
        external_id: "2401.00001",
        source_url: "javascript:alert(1)",
        attribution: null,
      }),
      makeSource({
        id: "repo",
        source: "github",
        external_id: "",
        source_url: "not a url",
        attribution: null,
      }),
      makeSource({
        id: "hf",
        source: "huggingface",
        external_id: "",
        source_url: "https://huggingface.co/x",
        attribution: null,
      }),
    ]);

    expect(grouped.papers[0]).toMatchObject({
      title: "Research paper (2401.00001)",
      url: null,
    });
    expect(grouped.projectLinks[0]?.title).toBe("GitHub repository");
    expect(grouped.projectLinks[1]?.title).toBe(
      "Resource on Hugging Face",
    );
  });

  it("returns three empty groups for no sources", () => {
    expect(groupProjectSources([])).toEqual({
      papers: [],
      datasets: [],
      projectLinks: [],
    });
  });
});

function makeProject(overrides: Partial<SearchProject> = {}): SearchProject {
  return {
    id: "project-1",
    title: "Demo Project",
    summary: null,
    description: null,
    primary_language: null,
    license: null,
    stars_count: null,
    forks_count: null,
    source_created_at: null,
    source_updated_at: null,
    published_at: null,
    sources: [],
    technologies: [],
    domains: [],
    categories: [],
    enrichment: {
      difficulty_level: null,
      difficulty_confidence: null,
      estimated_duration: null,
      duration_confidence: null,
      hardware_level: null,
      hardware_confidence: null,
      enrichment_method: null,
      enriched_at: null,
    },
    ...overrides,
  };
}

describe("briefProjectDescription", () => {
  it("returns a short summary directly without truncation", () => {
    const brief = briefProjectDescription(
      makeProject({
        summary: "An open-source toolkit for training lightweight vision models.",
      }),
    );
    expect(brief).toEqual({
      text: "An open-source toolkit for training lightweight vision models.",
      isFallback: false,
      isTruncated: false,
      fullText: null,
    });
  });

  it("exposes full description when longer than summary", () => {
    const brief = briefProjectDescription(
      makeProject({
        summary: "Short overview.",
        description: "Short overview. With much more detail about setup and benchmarks.",
      }),
    );
    expect(brief.text).toBe("Short overview.");
    expect(brief.isFallback).toBe(false);
    expect(brief.isTruncated).toBe(false);
    expect(brief.fullText).toBe(
      "Short overview. With much more detail about setup and benchmarks.",
    );
  });

  it("trims long descriptions cleanly at a sentence boundary", () => {
    const first =
      "A Python library that builds retrieval-augmented study guides from PDF lecture notes with local embeddings.";
    const second =
      "It evaluates recall across multiple chunk sizes and outputs clean markdown summaries with inline page citations for every single answer generated.";
    const brief = briefProjectDescription(
      makeProject({
        description: `${first}\n\n${second}`,
      }),
      180,
    );
    expect(brief.text).toBe(first);
    expect(brief.isFallback).toBe(false);
    expect(brief.isTruncated).toBe(true);
    expect(brief.fullText).toBe(`${first}\n\n${second}`);
  });

  it("trims a single long sentence on a word boundary with an ellipsis", () => {
    const text =
      "A comprehensive framework for distributed multimodal reasoning across large clusters of commodity laptops using quantized weights and deterministic caching";
    const brief = briefProjectDescription(makeProject({ summary: text }), 90);
    expect(brief.text.length).toBeLessThanOrEqual(90);
    expect(brief.text.endsWith("…")).toBe(true);
    expect(brief.isTruncated).toBe(true);
    expect(brief.fullText).toBe(text);
  });

  it("builds a factual fallback from stored sources, tags, and difficulty", () => {
    const brief = briefProjectDescription(
      makeProject({
        sources: [makeSource({ source: "github" })],
        technologies: [
          {
            id: "t1",
            slug: "python",
            name: "Python",
            derivation_method: "rule",
            confidence: 0.9,
          },
          {
            id: "t2",
            slug: "pytorch",
            name: "PyTorch",
            derivation_method: "rule",
            confidence: 0.8,
          },
        ],
        domains: [
          {
            id: "d1",
            slug: "nlp",
            name: "NLP",
            derivation_method: "rule",
            confidence: 0.8,
          },
        ],
        enrichment: {
          difficulty_level: "intermediate",
          difficulty_confidence: 0.7,
          estimated_duration: null,
          duration_confidence: null,
          hardware_level: null,
          hardware_confidence: null,
          enrichment_method: "rule-v1",
          enriched_at: "2026-01-01T00:00:00Z",
        },
      }),
    );
    expect(brief).toEqual({
      text: "GitHub project using Python and PyTorch focused on NLP. Intermediate difficulty.",
      isFallback: true,
      isTruncated: false,
      fullText: null,
    });
  });

  it("returns an honest message when no text or facts are stored", () => {
    const brief = briefProjectDescription(makeProject());
    expect(brief).toEqual({
      text: "No summary was provided by the source yet.",
      isFallback: true,
      isTruncated: false,
      fullText: null,
    });
  });
});
