import { describe, expect, it } from "vitest";

import {
  EXAMPLE_SEARCH_SENTENCE,
  parseNaturalLanguageSearch,
} from "@/lib/nl-search";
import type { TaxonomyResponse } from "@/lib/types";

function term(id: string, slug: string, name: string) {
  return { id, slug, name, description: null };
}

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
    {
      id: "branch-ece",
      slug: "electronics-communication",
      name: "Electronics & Communication",
      description: null,
      specializations: [],
      domains: [],
    },
  ],
  domains: [
    term("domain-ai", "artificial-intelligence", "Artificial Intelligence"),
    term("domain-ml", "machine-learning", "Machine Learning"),
    term("domain-nlp", "natural-language-processing", "Natural Language Processing"),
    term("domain-health", "health-bioinformatics", "Health & Bioinformatics"),
    term("domain-web", "web-mobile", "Web & Mobile"),
  ],
  categories: [],
  skills: [
    term("skill-python", "python", "Python"),
    term("skill-react", "react", "React"),
    term("skill-react-native", "react-native", "React Native"),
    term("skill-pytorch", "pytorch", "PyTorch"),
  ],
  constraint_options: {
    study_levels: ["undergraduate", "postgraduate", "other"],
    difficulty_levels: ["beginner", "intermediate", "advanced"],
    duration_buckets: ["up_to_1_month", "1_to_3_months", "3_plus_months"],
    hardware_levels: ["none", "basic", "gpu", "specialized"],
    skill_proficiencies: ["beginner", "intermediate", "advanced"],
  },
};

describe("parseNaturalLanguageSearch", () => {
  it("parses the example sentence into branch, skills, topic, difficulty, and hardware", () => {
    const intent = parseNaturalLanguageSearch(EXAMPLE_SEARCH_SENTENCE, TAXONOMY);

    expect(intent.branchId).toBe("branch-cs");
    expect(intent.skillIds).toEqual(["skill-python"]);
    expect(intent.domainIds).toEqual(["domain-ai", "domain-health"]);
    expect(intent.difficulty).toBe("intermediate");
    expect(intent.duration).toBeNull();
    expect(intent.hardware).toBe("none");

    // The concise query keeps meaningful keywords and expands short acronyms.
    expect(intent.query).toContain("python");
    expect(intent.query).toContain("ai");
    expect(intent.query).toContain("healthcare");
    expect(intent.query).toContain("artificial");
    expect(intent.query).toContain("intelligence");
    expect(intent.query).not.toContain("software");
    expect(intent.query).not.toContain("intermediate");
    expect(intent.query).not.toContain("cse");
  });

  it("expands short domain acronyms only and keeps skill names in the query", () => {
    const intent = parseNaturalLanguageSearch(
      "ml project for medical data using pytorch",
      TAXONOMY,
    );

    expect(intent.domainIds).toEqual(["domain-ml", "domain-health"]);
    expect(intent.skillIds).toEqual(["skill-pytorch"]);
    expect(intent.query).toContain("ml");
    expect(intent.query).toContain("machine");
    expect(intent.query).toContain("learning");
    expect(intent.query).toContain("medical");
    expect(intent.query).toContain("pytorch");
    expect(intent.query).not.toContain("bioinformatics");
  });

  it("does not add a separate React chip when React Native is mentioned", () => {
    const intent = parseNaturalLanguageSearch(
      "build a react native app",
      TAXONOMY,
    );

    expect(intent.skillIds).toEqual(["skill-react-native"]);
  });

  it("parses duration, hardware, and difficulty phrases", () => {
    expect(
      parseNaturalLanguageSearch("beginner project over 3 months", TAXONOMY),
    ).toMatchObject({
      difficulty: "beginner",
      duration: "3_plus_months",
      hardware: null,
    });
    expect(
      parseNaturalLanguageSearch("advanced project on a gpu", TAXONOMY),
    ).toMatchObject({
      difficulty: "advanced",
      hardware: "gpu",
    });
    expect(
      parseNaturalLanguageSearch("a robotics project with arduino", TAXONOMY),
    ).toMatchObject({
      hardware: "specialized",
    });
    expect(
      parseNaturalLanguageSearch("semester project on my laptop", TAXONOMY),
    ).toMatchObject({
      duration: "1_to_3_months",
      hardware: "basic",
    });
  });

  it("returns raw keywords and constraint guesses when taxonomy is missing", () => {
    const intent = parseNaturalLanguageSearch(
      "computer vision chatbot in 2 months",
      null,
    );

    expect(intent.branchId).toBeNull();
    expect(intent.skillIds).toEqual([]);
    expect(intent.domainIds).toEqual([]);
    expect(intent.duration).toBe("1_to_3_months");
    expect(intent.query).toContain("vision");
    expect(intent.query).toContain("chatbot");
    expect(intent.query).not.toContain("months");
  });

  it("falls back to the cleaned sentence when only stop words remain", () => {
    const intent = parseNaturalLanguageSearch("I want a project", TAXONOMY);
    expect(intent.query).toBe("I want a project");
    expect(intent.branchId).toBeNull();
  });

  it("caps the derived query at 300 characters", () => {
    const long = `${"vision ".repeat(80)}`;
    const intent = parseNaturalLanguageSearch(long, TAXONOMY);
    expect(intent.query.length).toBeLessThanOrEqual(300);
  });
});
