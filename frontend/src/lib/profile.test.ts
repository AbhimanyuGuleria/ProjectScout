import { describe, expect, it } from "vitest";

import {
  DIFFICULTY_LABELS,
  DURATION_LABELS,
  HARDWARE_LABELS,
  STUDY_LEVEL_LABELS,
} from "@/lib/labels";
import {
  domainSelectionKey,
  draftFromProfile,
  draftKey,
  emptyProfileDraft,
  profileCompleteness,
  profileUpdateFromDraft,
  resolveProfileSummary,
  skillSelectionsKey,
  type ProfileDraft,
} from "@/lib/profile";
import type {
  Branch,
  Profile,
  ProfileOverview,
  TaxonomyResponse,
  UserSkill,
} from "@/lib/types";

const LABEL_PACK = {
  study: STUDY_LEVEL_LABELS,
  difficulty: DIFFICULTY_LABELS,
  duration: DURATION_LABELS,
  hardware: HARDWARE_LABELS,
};

function makeProfile(overrides: Partial<Profile> = {}): Profile {
  return {
    user_id: "user-1",
    academic_branch_id: null,
    specialization_id: null,
    study_level: null,
    learning_goals: null,
    preferred_difficulty: null,
    available_duration: null,
    available_hardware: null,
    preferred_category_id: null,
    weekly_hours: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-02T00:00:00Z",
    ...overrides,
  };
}

function makeOverview(overrides: Partial<ProfileOverview> = {}): ProfileOverview {
  return {
    profile: null,
    skills: [],
    domains: [],
    ...overrides,
  };
}

const BRANCH_CSE: Branch = {
  id: "branch-cse",
  slug: "computer-science",
  name: "Computer Science",
  description: "Computing branch",
  specializations: [
    {
      id: "spec-ai",
      slug: "artificial-intelligence",
      name: "Artificial Intelligence",
      description: "AI specialization",
    },
  ],
  domains: [
    { id: "dom-ai", slug: "ai", name: "Artificial Intelligence", description: null },
  ],
};

const BRANCH_ECE: Branch = {
  id: "branch-ece",
  slug: "electronics-communication",
  name: "Electronics & Communication",
  description: "ECE branch",
  specializations: [
    {
      id: "spec-vlsi",
      slug: "vlsi",
      name: "VLSI Design",
      description: null,
    },
  ],
  domains: [
    { id: "dom-iot", slug: "iot", name: "Internet of Things", description: null },
  ],
};

const TAXONOMY: TaxonomyResponse = {
  branches: [BRANCH_CSE, BRANCH_ECE],
  domains: [...BRANCH_CSE.domains, ...BRANCH_ECE.domains],
  categories: [
    { id: "cat-capstone", slug: "capstone", name: "Capstone Project", description: null },
  ],
  skills: [
    { id: "skill-py", slug: "python", name: "Python", description: null },
    { id: "skill-go", slug: "go", name: "Go", description: null },
  ],
  constraint_options: {
    study_levels: ["undergraduate", "postgraduate", "other"],
    difficulty_levels: ["beginner", "intermediate", "advanced"],
    duration_buckets: ["up_to_1_month", "1_to_3_months", "3_plus_months"],
    hardware_levels: ["none", "basic", "gpu", "specialized"],
    skill_proficiencies: ["beginner", "intermediate", "advanced"],
  },
};

describe("profile draft conversions", () => {
  it("returns an empty draft when no profile exists", () => {
    expect(draftFromProfile(null)).toEqual(emptyProfileDraft());
  });

  it("reads saved values and replaces nulls with empty form values", () => {
    const profile = makeProfile({
      academic_branch_id: "branch-cse",
      study_level: "postgraduate",
      learning_goals: "Learn evaluation",
      weekly_hours: 12,
    });
    expect(draftFromProfile(profile)).toEqual({
      academic_branch_id: "branch-cse",
      specialization_id: "",
      study_level: "postgraduate",
      learning_goals: "Learn evaluation",
      preferred_difficulty: "",
      available_duration: "",
      available_hardware: "",
      preferred_category_id: "",
      weekly_hours: 12,
    });
  });

  it("turns empty form values into explicit nulls and trims goals", () => {
    const payload = profileUpdateFromDraft({
      ...emptyProfileDraft(),
      academic_branch_id: "branch-cse",
      learning_goals: "  Build a vision project  ",
      weekly_hours: 9,
    });
    expect(payload).toEqual({
      academic_branch_id: "branch-cse",
      specialization_id: null,
      study_level: null,
      learning_goals: "Build a vision project",
      preferred_difficulty: null,
      available_duration: null,
      available_hardware: null,
      preferred_category_id: null,
      weekly_hours: 9,
    });
  });

  it("clears whitespace-only goals and keeps zero-like numbers intact", () => {
    const payload = profileUpdateFromDraft({
      ...emptyProfileDraft(),
      learning_goals: "   \n  ",
      weekly_hours: 0,
    });
    expect(payload.learning_goals).toBeNull();
    expect(payload.weekly_hours).toBe(0);
  });
});

describe("dirty tracking keys", () => {
  const base: ProfileDraft = {
    ...emptyProfileDraft(),
    academic_branch_id: "branch-cse",
    weekly_hours: 10,
    learning_goals: "Learn retrieval",
  };

  it("ignores insignificant goals whitespace but catches real edits", () => {
    const padded: ProfileDraft = {
      ...base,
      learning_goals: "  Learn retrieval  ",
    };
    expect(draftKey(padded)).toBe(draftKey(base));
    expect(draftKey({ ...base, weekly_hours: 11 })).not.toBe(draftKey(base));
    expect(draftKey({ ...base, learning_goals: "Learn ranking" })).not.toBe(
      draftKey(base),
    );
    expect(draftKey({ ...base, study_level: "other" })).not.toBe(draftKey(base));
  });

  it("treats empty draft and explicit defaults as equal", () => {
    expect(draftKey(emptyProfileDraft())).toBe(
      draftKey({ ...emptyProfileDraft(), learning_goals: "   " }),
    );
  });

  it("compares skill selections regardless of order but sensitive to proficiency", () => {
    const first = [
      { skill_id: "skill-go", proficiency: "beginner" as const },
      { skill_id: "skill-py", proficiency: "advanced" as const },
    ];
    const reordered = [...first].reverse();
    expect(skillSelectionsKey(reordered)).toBe(skillSelectionsKey(first));
    expect(
      skillSelectionsKey([
        { skill_id: "skill-go", proficiency: "intermediate" as const },
        { skill_id: "skill-py", proficiency: "advanced" as const },
      ]),
    ).not.toBe(skillSelectionsKey(first));
    expect(skillSelectionsKey([])).not.toBe(skillSelectionsKey(first));
  });

  it("compares domain selections as an order-insensitive set", () => {
    expect(domainSelectionKey(["dom-iot", "dom-ai"])).toBe(
      domainSelectionKey(["dom-ai", "dom-iot"]),
    );
    expect(domainSelectionKey(["dom-ai"])).not.toBe(
      domainSelectionKey(["dom-ai", "dom-iot"]),
    );
  });
});

describe("profileCompleteness", () => {
  it("starts empty with 11 signals and points at the branch first", () => {
    const completeness = profileCompleteness(null);
    expect(completeness.total).toBe(11);
    expect(completeness.completed).toBe(0);
    expect(completeness.percent).toBe(0);
    expect(completeness.nextItem?.key).toBe("branch");
    expect(completeness.items.map((item) => item.section)).toEqual([
      "profile",
      "profile",
      "profile",
      "profile",
      "profile",
      "profile",
      "profile",
      "profile",
      "profile",
      "skills",
      "domains",
    ]);
  });

  it("counts every saved signal exactly once", () => {
    const overview = makeOverview({
      profile: makeProfile({
        academic_branch_id: "branch-cse",
        specialization_id: "spec-ai",
        study_level: "undergraduate",
        learning_goals: "Ship a project",
        preferred_difficulty: "intermediate",
        available_duration: "1_to_3_months",
        available_hardware: "basic",
        preferred_category_id: "cat-capstone",
        weekly_hours: 6,
      }),
      skills: [
        {
          skill_id: "skill-py",
          proficiency: "advanced",
          skill: TAXONOMY.skills[0]!,
        } satisfies UserSkill,
      ],
      domains: [TAXONOMY.domains[0]!],
    });
    const completeness = profileCompleteness(overview);
    expect(completeness.completed).toBe(11);
    expect(completeness.percent).toBe(100);
    expect(completeness.nextItem).toBeNull();
  });

  it("computes rounded percentages and the next open signal", () => {
    const overview = makeOverview({
      profile: makeProfile({
        academic_branch_id: "branch-cse",
        weekly_hours: 1,
      }),
    });
    const completeness = profileCompleteness(overview);
    expect(completeness.completed).toBe(2);
    expect(completeness.percent).toBe(18);
    expect(completeness.nextItem?.key).toBe("specialization");

    const skillsOnly = profileCompleteness(
      makeOverview({
        skills: [
          {
            skill_id: "skill-py",
            proficiency: "intermediate",
            skill: TAXONOMY.skills[0]!,
          },
        ],
      }),
    );
    expect(skillsOnly.completed).toBe(1);
    expect(skillsOnly.nextItem?.key).toBe("branch");
    expect(skillsOnly.items.find((item) => item.key === "skills")?.done).toBe(
      true,
    );
  });
});

describe("resolveProfileSummary", () => {
  it("returns all nulls without a profile", () => {
    expect(resolveProfileSummary(null, TAXONOMY, LABEL_PACK)).toEqual({
      branchName: null,
      specializationName: null,
      categoryName: null,
      studyLevel: null,
      difficulty: null,
      duration: null,
      hardware: null,
    });
    expect(resolveProfileSummary(makeOverview(), TAXONOMY, LABEL_PACK)).toEqual({
      branchName: null,
      specializationName: null,
      categoryName: null,
      studyLevel: null,
      difficulty: null,
      duration: null,
      hardware: null,
    });
  });

  it("resolves taxonomy ids and enum labels", () => {
    const overview = makeOverview({
      profile: makeProfile({
        academic_branch_id: "branch-cse",
        specialization_id: "spec-ai",
        preferred_category_id: "cat-capstone",
        study_level: "postgraduate",
        preferred_difficulty: "advanced",
        available_duration: "3_plus_months",
        available_hardware: "gpu",
      }),
    });
    expect(resolveProfileSummary(overview, TAXONOMY, LABEL_PACK)).toEqual({
      branchName: "Computer Science",
      specializationName: "Artificial Intelligence",
      categoryName: "Capstone Project",
      studyLevel: "Postgraduate",
      difficulty: "Advanced",
      duration: "3+ months",
      hardware: "GPU available",
    });
  });

  it("does not resolve a specialization from a different branch", () => {
    const overview = makeOverview({
      profile: makeProfile({
        academic_branch_id: "branch-ece",
        specialization_id: "spec-ai",
        preferred_category_id: "cat-missing",
      }),
    });
    const summary = resolveProfileSummary(overview, TAXONOMY, LABEL_PACK);
    expect(summary.branchName).toBe("Electronics & Communication");
    expect(summary.specializationName).toBeNull();
    expect(summary.categoryName).toBeNull();
  });

  it("returns null names when the taxonomy is not loaded yet", () => {
    const overview = makeOverview({
      profile: makeProfile({
        academic_branch_id: "branch-cse",
        specialization_id: "spec-ai",
        preferred_category_id: "cat-capstone",
        study_level: "other",
      }),
    });
    const summary = resolveProfileSummary(overview, null, LABEL_PACK);
    expect(summary).toEqual({
      branchName: null,
      specializationName: null,
      categoryName: null,
      studyLevel: "Other / lifelong learner",
      difficulty: null,
      duration: null,
      hardware: null,
    });
  });
});
