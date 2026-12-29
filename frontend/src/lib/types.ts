/** Shared API contract types mirroring the FastAPI Pydantic schemas. */

export type UserStatus = "active" | "disabled";

export type StudyLevel = "undergraduate" | "postgraduate" | "other";
export type DifficultyLevel = "beginner" | "intermediate" | "advanced";
export type DurationBucket = "up_to_1_month" | "1_to_3_months" | "3_plus_months";
export type HardwareLevel = "none" | "basic" | "gpu" | "specialized";
export type SkillProficiency = "beginner" | "intermediate" | "advanced";

export interface User {
  id: string;
  email: string;
  status: UserStatus;
  email_verified_at: string | null;
  created_at: string;
}

export interface SessionInfo {
  created_at: string;
  last_seen_at: string;
  expires_at: string;
  absolute_expires_at: string;
}

export interface SessionResponse {
  user: User;
  session: SessionInfo;
}

export interface MessageResponse {
  message: string;
}

export interface VerifyEmailResponse {
  status: "verified";
  verified_at: string;
}

export interface PasswordResetResponse {
  status: "password_reset";
}

export interface TaxonomyTerm {
  id: string;
  slug: string;
  name: string;
  description: string | null;
}

export interface Branch extends TaxonomyTerm {
  specializations: TaxonomyTerm[];
  domains: TaxonomyTerm[];
}

export interface ConstraintOptions {
  study_levels: StudyLevel[];
  difficulty_levels: DifficultyLevel[];
  duration_buckets: DurationBucket[];
  hardware_levels: HardwareLevel[];
  skill_proficiencies: SkillProficiency[];
}

export interface TaxonomyResponse {
  branches: Branch[];
  domains: TaxonomyTerm[];
  categories: TaxonomyTerm[];
  skills: TaxonomyTerm[];
  constraint_options: ConstraintOptions;
}

export interface Profile {
  user_id: string;
  academic_branch_id: string | null;
  specialization_id: string | null;
  study_level: StudyLevel | null;
  learning_goals: string | null;
  preferred_difficulty: DifficultyLevel | null;
  available_duration: DurationBucket | null;
  available_hardware: HardwareLevel | null;
  preferred_category_id: string | null;
  weekly_hours: number | null;
  created_at: string;
  updated_at: string;
}

export interface ProfileUpdate {
  academic_branch_id?: string | null;
  specialization_id?: string | null;
  study_level?: StudyLevel | null;
  learning_goals?: string | null;
  preferred_difficulty?: DifficultyLevel | null;
  available_duration?: DurationBucket | null;
  available_hardware?: HardwareLevel | null;
  preferred_category_id?: string | null;
  weekly_hours?: number | null;
}

export interface UserSkill {
  skill_id: string;
  skill: TaxonomyTerm;
  proficiency: SkillProficiency;
}

export interface ProfileOverview {
  profile: Profile | null;
  skills: UserSkill[];
  domains: TaxonomyTerm[];
}

export interface SkillSelection {
  skill_id: string;
  proficiency: SkillProficiency;
}

export interface ValidationIssue {
  location: (string | number)[];
  message: string;
  type: string;
}

export interface ErrorEnvelope {
  error: {
    code: string;
    message: string;
    request_id?: string;
    details?: ValidationIssue[] | { retry_after_seconds?: number } | unknown;
  };
}
