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
  username?: string | null;
  status: UserStatus;
  email_verified_at: string | null;
  created_at: string;
}

export interface AuthProviders {
  google_enabled: boolean;
  username_login_enabled: boolean;
}

export interface UsernameAvailability {
  username: string;
  available: boolean;
  message: string;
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

export type RetrievalMode = "hybrid" | "keyword_only";
export type ComponentStatus = "scored" | "no_preference" | "missing_evidence";
export type SourceName = "github" | "arxiv" | "huggingface";

export interface SearchFilters {
  branch_id: string | null;
  domain_ids: string[];
  technology_ids: string[];
  difficulty: DifficultyLevel | null;
  duration: DurationBucket | null;
  hardware: HardwareLevel | null;
  category_id: string | null;
}

export interface SearchRequest {
  query: string;
  limit?: number;
  filters?: Partial<SearchFilters>;
}

export interface ComponentScore {
  status: ComponentStatus;
  score: number | null;
  weight: number;
  active_weight: number;
  contribution: number;
}

export interface KeywordEvidence {
  query_terms: string[];
  matched_terms: string[];
}

export interface SourceFacts {
  source_count: number;
  sources: string[];
  completeness: number;
  reliability: number;
  recency: number | null;
  age_days: number | null;
  newest_source_at: string | null;
}

export interface ScoreBreakdown {
  components: Record<string, ComponentScore>;
  active_weight_total: number;
  missing_evidence: string[];
  no_preference: string[];
  keyword: KeywordEvidence;
  source_facts: SourceFacts;
}

export interface SearchSource {
  id: string;
  source: SourceName;
  external_id: string;
  source_url: string;
  source_updated_at: string | null;
  retrieved_at: string;
  attribution: Record<string, unknown> | null;
}

export interface SearchTag {
  id: string;
  slug: string;
  name: string;
  derivation_method: string;
  confidence: number | null;
}

export interface ProjectEnrichment {
  difficulty_level: DifficultyLevel | null;
  difficulty_confidence: number | null;
  estimated_duration: DurationBucket | null;
  duration_confidence: number | null;
  hardware_level: HardwareLevel | null;
  hardware_confidence: number | null;
  enrichment_method: string | null;
  enriched_at: string | null;
}

export interface SearchProject {
  id: string;
  title: string;
  summary: string | null;
  description: string | null;
  primary_language: string | null;
  license: string | null;
  stars_count: number | null;
  forks_count: number | null;
  source_created_at: string | null;
  source_updated_at: string | null;
  published_at: string | null;
  sources: SearchSource[];
  technologies: SearchTag[];
  domains: SearchTag[];
  categories: SearchTag[];
  enrichment: ProjectEnrichment;
}

export type SearchResultKind = "project" | "related";

export interface SearchResult {
  id: string;
  rank_position: number;
  final_score: number;
  score_contributions: ScoreBreakdown;
  explanation: string | null;
  match_reasons: string[];
  result_kind?: SearchResultKind;
  related_label?: string | null;
  project: SearchProject;
}

export interface DiscoveryRequest {
  query: string;
  limit?: number;
}

export interface DiscoveryJobRead {
  id: string;
  source: SourceName;
  job_type: string;
  status: string;
}

export interface DiscoveryResponse {
  query: string;
  jobs: DiscoveryJobRead[];
}

export type JobStatus = "queued" | "running" | "succeeded" | "failed";

export interface JobRead {
  id: string;
  job_type: string;
  status: JobStatus;
  payload: Record<string, unknown> | null;
  priority: number;
  attempts: number;
  max_attempts: number;
  idempotency_key: string | null;
  run_at: string | null;
  locked_at: string | null;
  locked_by: string | null;
  lease_expires_at: string | null;
  result: Record<string, unknown> | null;
  error_code: string | null;
  error_message: string | null;
  finished_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface AiStatus {
  available: boolean;
  provider: string;
  model: string | null;
  message: string;
}

export interface BlueprintGapItem {
  title: string;
  detail: string;
}

export interface BuildYourOwnStep {
  step: string;
  deliverable: string;
  tip?: string;
}

export interface RelatedProjectIdea {
  title: string;
  field: string;
  pitch: string;
  twist: string;
}

export interface ProjectImprovementContent {
  overview: string;
  standout_tip?: string;
  what_it_lacks?: BlueprintGapItem[];
  improvements: string[];
  build_your_own?: BuildYourOwnStep[];
  related_project_ideas?: RelatedProjectIdea[];
  suggested_features: string[];
  suggested_technologies: string[];
}

export interface ProjectImprovement {
  project_id: string;
  content: ProjectImprovementContent;
  provider: string;
  model: string;
  generated_at: string;
}

export interface RetrievalInfo {
  mode: RetrievalMode;
  degraded_reason: string | null;
}

export interface ProjectIdeaItem {
  title: string;
  pitch: string;
  difficulty: DifficultyLevel;
  estimated_time: string;
  core_stack: string[];
  first_step: string;
}

export interface ProjectIdeasResponse {
  query: string;
  ideas: ProjectIdeaItem[];
  provider: string;
  model: string;
  generated_at: string;
}

export interface SearchResponse {
  query_id: string;
  query: string;
  filters: SearchFilters;
  embedding_model: string | null;
  retrieval: RetrievalInfo;
  has_exact_projects?: boolean;
  fallback_notice?: string | null;
  results: SearchResult[];
  created_at: string;
}

export interface ProjectDetail {
  project: SearchProject;
  is_saved: boolean;
  saved_at: string | null;
  view_count: number;
  last_viewed_at: string | null;
  evidence_ids: string[];
}

export interface ProjectView {
  id: string;
  project_id: string;
  viewed_at: string;
}

export interface SavedProject {
  project_id: string;
  created_at: string;
  project: SearchProject;
}

export interface SavedProjectsResponse {
  items: SavedProject[];
  total: number;
}

export type ComparisonCategory =
  | "source_fact"
  | "derived_tag"
  | "heuristic_estimate";

export interface ComparisonCellValue {
  project_id: string;
  display: string;
  items: string[];
  missing: boolean;
  confidence: number | null;
}

export interface ComparisonMatrixRow {
  key: string;
  label: string;
  category: ComparisonCategory;
  values: ComparisonCellValue[];
}

export interface ComparisonEvidenceItem {
  id: string;
  kind: "project" | "source";
  project_id: string;
  label: string;
  source: SourceName | null;
  source_url: string | null;
  retrieved_at: string | null;
}

export interface ComparisonHighlight {
  project_id: string;
  strengths: string[];
  tradeoffs: string[];
  evidence_ids: string[];
}

export interface ComparisonSummaryContent {
  overview: string;
  project_highlights: ComparisonHighlight[];
  key_tradeoffs: string[];
  evidence_gaps: string[];
  evidence_ids: string[];
}

export type ComparisonSummaryStatus =
  | "not_requested"
  | "completed"
  | "failed";

export interface ComparisonSummary {
  status: ComparisonSummaryStatus;
  content: ComparisonSummaryContent | null;
  provider: string | null;
  model: string | null;
  prompt_version: string | null;
  schema_version: string | null;
  evidence_refs: string[];
  error_code: string | null;
  error_message: string | null;
  generated_at: string | null;
}

export interface ComparisonListItem {
  id: string;
  title: string | null;
  project_ids: string[];
  project_titles: string[];
  summary_status: ComparisonSummaryStatus;
  created_at: string;
  updated_at: string;
}

export interface ComparisonListResponse {
  items: ComparisonListItem[];
  total: number;
}

export interface ComparisonDetail {
  id: string;
  title: string | null;
  projects: SearchProject[];
  matrix: ComparisonMatrixRow[];
  evidence: ComparisonEvidenceItem[];
  summary: ComparisonSummary;
  created_at: string;
  updated_at: string;
}

export type AnalysisType = "fit" | "gap" | "combined";
export type GenerationStatus =
  | "pending"
  | "generating"
  | "completed"
  | "failed";

export interface GapItem {
  kind: "skill" | "domain" | "constraint";
  item_id: string | null;
  name: string;
  status: "matched" | "missing" | "uncertain";
  student_value: string | null;
  project_value: string | null;
  rationale: string;
  evidence_ids: string[];
}

export interface AnalysisReportContent {
  fit_score: number | null;
  matched_count: number;
  missing_count: number;
  uncertain_count: number;
  summary: string;
  gaps: GapItem[];
  evidence_gaps: string[];
  ai_narrative: string | null;
  ai_status: "not_requested" | "completed" | "unavailable" | "failed";
  ai_error: string | null;
}

export interface AnalysisReport {
  id: string;
  project_id: string;
  project_title: string;
  report_type: AnalysisType;
  status: GenerationStatus;
  content: AnalysisReportContent | null;
  evidence: ComparisonEvidenceItem[];
  evidence_refs: string[];
  provider: string | null;
  model: string | null;
  prompt_version: string | null;
  schema_version: string | null;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface AnalysisReportListItem {
  id: string;
  project_id: string;
  project_title: string;
  report_type: AnalysisType;
  status: GenerationStatus;
  fit_score: number | null;
  matched_count: number;
  missing_count: number;
  uncertain_count: number;
  created_at: string;
}

export interface AnalysisReportListResponse {
  items: AnalysisReportListItem[];
  total: number;
}

export interface RoadmapMilestone {
  order: number;
  phase:
    | "prerequisites"
    | "foundation"
    | "implementation"
    | "validation"
    | "wrap_up";
  title: string;
  estimated_hours: number;
  estimated_weeks: string;
  goals: string[];
  checkpoint: string;
  evidence_ids: string[];
  is_heuristic_estimate: boolean;
}

export interface RoadmapContent {
  summary: string;
  weekly_hours: number;
  target_duration: DurationBucket | null;
  total_estimated_hours: number;
  estimated_duration_label: string;
  missing_skills: string[];
  milestones: RoadmapMilestone[];
  evidence_gaps: string[];
  estimation_note: string;
  ai_narrative: string | null;
  ai_status: "not_requested" | "completed" | "unavailable" | "failed";
  ai_error: string | null;
}

export interface Roadmap {
  id: string;
  project_id: string;
  project_title: string;
  status: GenerationStatus;
  weekly_hours: number | null;
  target_duration: DurationBucket | null;
  content: RoadmapContent | null;
  evidence: ComparisonEvidenceItem[];
  evidence_refs: string[];
  provider: string | null;
  model: string | null;
  prompt_version: string | null;
  schema_version: string | null;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface RoadmapListItem {
  id: string;
  project_id: string;
  project_title: string;
  status: GenerationStatus;
  total_estimated_hours: number | null;
  milestone_count: number;
  created_at: string;
}

export interface RoadmapListResponse {
  items: RoadmapListItem[];
  total: number;
}

export interface DashboardCounts {
  saved_projects: number;
  comparisons: number;
  analysis_reports: number;
  roadmaps: number;
  searches: number;
  project_views: number;
}

export interface RecentSearch {
  id: string;
  query_text: string;
  embedding_model: string | null;
  created_at: string;
}

export interface RecentProjectView {
  project_id: string;
  project_title: string;
  viewed_at: string;
}

export interface DashboardResponse {
  counts: DashboardCounts;
  recent_searches: RecentSearch[];
  recent_views: RecentProjectView[];
}

export interface ErrorEnvelope {
  error: {
    code: string;
    message: string;
    request_id?: string;
    details?: ValidationIssue[] | { retry_after_seconds?: number } | unknown;
  };
}
