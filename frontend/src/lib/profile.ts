import type {
  DifficultyLevel,
  DurationBucket,
  HardwareLevel,
  Profile,
  ProfileOverview,
  ProfileUpdate,
  SkillProficiency,
  StudyLevel,
  TaxonomyResponse,
} from "@/lib/types";

export interface ProfileDraft {
  academic_branch_id: string;
  specialization_id: string;
  study_level: StudyLevel | "";
  learning_goals: string;
  preferred_difficulty: DifficultyLevel | "";
  available_duration: DurationBucket | "";
  available_hardware: HardwareLevel | "";
  preferred_category_id: string;
  weekly_hours: number | "";
}

export function emptyProfileDraft(): ProfileDraft {
  return {
    academic_branch_id: "",
    specialization_id: "",
    study_level: "",
    learning_goals: "",
    preferred_difficulty: "",
    available_duration: "",
    available_hardware: "",
    preferred_category_id: "",
    weekly_hours: "",
  };
}

export function draftFromProfile(profile: Profile | null): ProfileDraft {
  if (!profile) {
    return emptyProfileDraft();
  }
  return {
    academic_branch_id: profile.academic_branch_id ?? "",
    specialization_id: profile.specialization_id ?? "",
    study_level: profile.study_level ?? "",
    learning_goals: profile.learning_goals ?? "",
    preferred_difficulty: profile.preferred_difficulty ?? "",
    available_duration: profile.available_duration ?? "",
    available_hardware: profile.available_hardware ?? "",
    preferred_category_id: profile.preferred_category_id ?? "",
    weekly_hours: profile.weekly_hours ?? "",
  };
}

export function profileUpdateFromDraft(draft: ProfileDraft): ProfileUpdate {
  const goals = draft.learning_goals.trim();
  return {
    academic_branch_id: draft.academic_branch_id || null,
    specialization_id: draft.specialization_id || null,
    study_level: draft.study_level || null,
    learning_goals: goals || null,
    preferred_difficulty: draft.preferred_difficulty || null,
    available_duration: draft.available_duration || null,
    available_hardware: draft.available_hardware || null,
    preferred_category_id: draft.preferred_category_id || null,
    weekly_hours:
      draft.weekly_hours === "" ? null : Number(draft.weekly_hours),
  };
}

export function draftKey(draft: ProfileDraft): string {
  return JSON.stringify(profileUpdateFromDraft(draft));
}

export function skillSelectionsKey(
  selections: { skill_id: string; proficiency: SkillProficiency }[],
): string {
  return JSON.stringify(
    [...selections]
      .map((item) => ({ skill_id: item.skill_id, proficiency: item.proficiency }))
      .sort((a, b) => a.skill_id.localeCompare(b.skill_id)),
  );
}

export function domainSelectionKey(domainIds: string[]): string {
  return JSON.stringify([...domainIds].sort((a, b) => a.localeCompare(b)));
}

export interface CompletenessItem {
  key: string;
  label: string;
  done: boolean;
  section: "profile" | "skills" | "domains";
  hint: string;
}

export interface ProfileCompleteness {
  items: CompletenessItem[];
  completed: number;
  total: number;
  percent: number;
  nextItem: CompletenessItem | null;
}

export function profileCompleteness(
  overview: ProfileOverview | null,
): ProfileCompleteness {
  const profile = overview?.profile ?? null;
  const items: CompletenessItem[] = [
    {
      key: "branch",
      label: "Academic branch",
      done: Boolean(profile?.academic_branch_id),
      section: "profile",
      hint: "Choose the field your project should belong to.",
    },
    {
      key: "specialization",
      label: "Specialization",
      done: Boolean(profile?.specialization_id),
      section: "profile",
      hint: "Narrow your branch to a focus area.",
    },
    {
      key: "study_level",
      label: "Study level",
      done: Boolean(profile?.study_level),
      section: "profile",
      hint: "Tell ProjectScout where you are in your studies.",
    },
    {
      key: "difficulty",
      label: "Difficulty target",
      done: Boolean(profile?.preferred_difficulty),
      section: "profile",
      hint: "Set how ambitious the project should be.",
    },
    {
      key: "duration",
      label: "Time available",
      done: Boolean(profile?.available_duration),
      section: "profile",
      hint: "Pick the project length that fits your term.",
    },
    {
      key: "weekly_hours",
      label: "Weekly hours",
      done: profile?.weekly_hours != null,
      section: "profile",
      hint: "Estimate how many hours you can invest each week.",
    },
    {
      key: "hardware",
      label: "Hardware access",
      done: Boolean(profile?.available_hardware),
      section: "profile",
      hint: "Note whether you have a GPU or lab equipment.",
    },
    {
      key: "category",
      label: "Project category",
      done: Boolean(profile?.preferred_category_id),
      section: "profile",
      hint: "Choose the kind of project you want to build.",
    },
    {
      key: "goals",
      label: "Learning goals",
      done: Boolean(profile?.learning_goals),
      section: "profile",
      hint: "Describe what you want to learn or build.",
    },
    {
      key: "skills",
      label: "Skills",
      done: (overview?.skills.length ?? 0) > 0,
      section: "skills",
      hint: "Add at least one skill you can bring to a project.",
    },
    {
      key: "domains",
      label: "Interest domains",
      done: (overview?.domains.length ?? 0) > 0,
      section: "domains",
      hint: "Select the domains that pull your curiosity.",
    },
  ];
  const completed = items.filter((item) => item.done).length;
  const total = items.length;
  return {
    items,
    completed,
    total,
    percent: Math.round((completed / total) * 100),
    nextItem: items.find((item) => !item.done) ?? null,
  };
}

export interface ResolvedProfileSummary {
  branchName: string | null;
  specializationName: string | null;
  categoryName: string | null;
  studyLevel: string | null;
  difficulty: string | null;
  duration: string | null;
  hardware: string | null;
}

export function resolveProfileSummary(
  overview: ProfileOverview | null,
  taxonomy: TaxonomyResponse | null,
  labels: {
    study: Record<StudyLevel, string>;
    difficulty: Record<DifficultyLevel, string>;
    duration: Record<DurationBucket, string>;
    hardware: Record<HardwareLevel, string>;
  },
): ResolvedProfileSummary {
  const profile = overview?.profile;
  if (!profile) {
    return {
      branchName: null,
      specializationName: null,
      categoryName: null,
      studyLevel: null,
      difficulty: null,
      duration: null,
      hardware: null,
    };
  }
  const branch = taxonomy?.branches.find(
    (item) => item.id === profile.academic_branch_id,
  );
  const specialization = branch?.specializations.find(
    (item) => item.id === profile.specialization_id,
  );
  const category = taxonomy?.categories.find(
    (item) => item.id === profile.preferred_category_id,
  );
  return {
    branchName: branch?.name ?? null,
    specializationName: specialization?.name ?? null,
    categoryName: category?.name ?? null,
    studyLevel: profile.study_level ? labels.study[profile.study_level] : null,
    difficulty: profile.preferred_difficulty
      ? labels.difficulty[profile.preferred_difficulty]
      : null,
    duration: profile.available_duration
      ? labels.duration[profile.available_duration]
      : null,
    hardware: profile.available_hardware
      ? labels.hardware[profile.available_hardware]
      : null,
  };
}
