/**
 * Hand-maintained mirror of the backend Pydantic schemas.
 *
 * Regenerate/verify with `npm run typecheck` after running
 * `python backend/scripts/export_openapi.py` — the CI job diffs the exported
 * OpenAPI schema against these declarations, so drift fails the build rather
 * than surfacing as a runtime surprise.
 */

/* ------------------------------------------------------------------ enums */

export const ANALYSIS_STAGES = [
  'queued',
  'extracting_text',
  'parsing_documents',
  'extracting_features',
  'matching',
  'generating_recommendations',
  'generating_report',
  'completed',
  'failed',
] as const
export type AnalysisStage = (typeof ANALYSIS_STAGES)[number]

export type MatchLevel = 'low' | 'improvable' | 'moderate' | 'strong' | 'excellent'

export type ScoreComponent =
  | 'semantic_similarity'
  | 'required_skills'
  | 'preferred_skills'
  | 'experience'
  | 'education'
  | 'keyword_coverage'
  | 'project_relevance'

export type ConfidenceLevel = 'low' | 'medium' | 'high'
export type Language = 'tr' | 'en' | 'unknown'
export type LanguagePreference = 'auto' | 'tr' | 'en'
export type DocumentFormat = 'pdf' | 'docx' | 'txt'
export type EmbeddingBackendKind =
  'sentence_transformers' | 'transformers_mean_pooling' | 'lexical_tfidf'

export type RequirementLevel = 'required' | 'preferred' | 'unspecified'
export type SkillMatchStatus = 'matched' | 'partial' | 'missing'
export type MatchType = 'exact' | 'normalized' | 'alias' | 'token' | 'fuzzy' | 'semantic'
export type EvidenceKind =
  'summary' | 'skills' | 'experience' | 'project' | 'education' | 'certification' | 'other'

export type SkillCategory = string

export type SeniorityLevel = 'intern' | 'junior' | 'mid' | 'senior' | 'lead' | 'unknown'
export type EducationLevelValue =
  'high_school' | 'associate' | 'bachelor' | 'master' | 'phd' | 'unknown'
export type EmploymentType =
  'full_time' | 'part_time' | 'internship' | 'freelance' | 'contract' | 'unknown'

export type ExperienceFitVerdict =
  'exceeds' | 'meets' | 'partial' | 'insufficient' | 'not_required' | 'undetermined'

export type EducationFitVerdict =
  'meets' | 'in_progress' | 'partial' | 'insufficient' | 'not_required' | 'undetermined'

export type RecommendationPriority = 'critical' | 'important' | 'optional'
export type RecommendationCategory =
  | 'skill_gap'
  | 'skill_visibility'
  | 'keyword_coverage'
  | 'experience_framing'
  | 'project_evidence'
  | 'education'
  | 'structure'

export type CVSectionType =
  | 'summary'
  | 'skills'
  | 'experience'
  | 'internship'
  | 'projects'
  | 'education'
  | 'certifications'
  | 'languages'
  | 'publications'
  | 'awards'
  | 'volunteering'
  | 'references'
  | 'contact'
  | 'unknown'

/* ------------------------------------------------------------------ error */

export interface ErrorDetail {
  code: string
  message: string
  details: Record<string, unknown> | null
  request_id: string
}

export interface ErrorResponse {
  error: ErrorDetail
}

/* ----------------------------------------------------------------- system */

export interface HealthResponse {
  status: string
  app_name: string
  version: string
  environment: string
}

export interface ReadinessResponse {
  status: string
  embedding_backend: string
  model_name: string
  model_loaded: boolean
  taxonomy_skills: number
  active_analyses: number
  detail: string | null
}

/* --------------------------------------------------------------------- cv */

export interface DateRange {
  start: string | null
  end: string | null
  is_current: boolean
  raw_text: string
  confidence: number
  months: number | null
}

export interface Skill {
  canonical_name: string
  surface_form: string
  category: SkillCategory
  confidence: number
  evidence_kind: EvidenceKind
  evidence: string | null
  occurrences: number
}

export interface CVSection {
  section_type: CVSectionType
  heading: string | null
  content: string
  start_line: number
  end_line: number
  confidence: number
}

export interface ExperienceEntry {
  title: string | null
  organization: string | null
  location: string | null
  employment_type: EmploymentType
  period: DateRange | null
  description: string
  technologies: string[]
  confidence: number
  is_internship: boolean
}

export interface EducationEntry {
  institution: string | null
  field_of_study: string | null
  degree_level: EducationLevelValue
  degree_text: string | null
  period: DateRange | null
  is_ongoing: boolean
  gpa: number | null
  relevant_courses: string[]
  confidence: number
}

export interface ProjectEntry {
  name: string | null
  description: string
  technologies: string[]
  period: DateRange | null
  has_quantified_outcome: boolean
  confidence: number
}

export interface CertificationEntry {
  name: string
  issuer: string | null
  year: number | null
}

export interface ExperienceSummary {
  total_months: number | null
  professional_months: number | null
  internship_months: number | null
  entries_with_dates: number
  entries_without_dates: number
  confidence: number
  is_determinable: boolean
  total_years: number | null
}

export interface PiiRedactionSummary {
  emails: number
  phones: number
  urls: number
  addresses: number
  identity_numbers: number
  dates_of_birth: number
  demographic_mentions: number
  total: number
}

export interface ParsedCV {
  language: Language
  language_confidence: number
  sections: CVSection[]
  skills: Skill[]
  experiences: ExperienceEntry[]
  education: EducationEntry[]
  projects: ProjectEntry[]
  certifications: CertificationEntry[]
  spoken_languages: string[]
  keywords: string[]
  experience_summary: ExperienceSummary
  pii_redactions: PiiRedactionSummary
  word_count: number
  page_count: number | null
  parse_warnings: string[]
  skill_count: number
}

/* -------------------------------------------------------------------- job */

export interface SkillRequirement {
  canonical_name: string
  surface_form: string
  category: SkillCategory
  requirement_level: RequirementLevel
  confidence: number
  evidence: string | null
  is_required: boolean
}

export interface ExperienceRequirement {
  min_years: number | null
  max_years: number | null
  raw_text: string | null
  confidence: number
  is_specified: boolean
}

export interface EducationRequirement {
  minimum_level: EducationLevelValue
  preferred_level: EducationLevelValue
  fields_of_study: string[]
  accepts_students: boolean
  accepts_new_graduates: boolean
  raw_text: string | null
  confidence: number
  is_specified: boolean
}

export interface JobSection {
  heading: string | null
  content: string
  requirement_level: RequirementLevel
}

export interface ParsedJobDescription {
  language: Language
  language_confidence: number
  title: string | null
  seniority: SeniorityLevel
  sections: JobSection[]
  required_skills: SkillRequirement[]
  preferred_skills: SkillRequirement[]
  responsibilities: string[]
  soft_skill_expectations: string[]
  domain_keywords: string[]
  language_requirements: string[]
  experience_requirement: ExperienceRequirement
  education_requirement: EducationRequirement
  word_count: number
  parse_warnings: string[]
  required_skill_count: number
  preferred_skill_count: number
}

/* --------------------------------------------------------------- matching */

export interface SkillMatch {
  canonical_skill: string
  job_skill: string
  cv_skill: string | null
  category: SkillCategory
  requirement_level: RequirementLevel
  status: SkillMatchStatus
  match_type: MatchType | null
  confidence: number
  evidence: string | null
  evidence_kind: EvidenceKind | null
  confidence_level: ConfidenceLevel
}

export interface SkillMatchReport {
  matched_required: SkillMatch[]
  partial_required: SkillMatch[]
  missing_required: SkillMatch[]
  matched_preferred: SkillMatch[]
  partial_preferred: SkillMatch[]
  missing_preferred: SkillMatch[]
  additional_cv_skills: SkillMatch[]
  required_total: number
  preferred_total: number
}

export interface SemanticPair {
  cv_text: string
  job_text: string
  similarity: number
  cv_source: EvidenceKind
}

export interface SemanticMatchResult {
  backend: EmbeddingBackendKind
  model_name: string
  summary_vs_job_similarity: number | null
  experience_vs_responsibilities: number | null
  projects_vs_responsibilities: number | null
  skills_context_similarity: number | null
  aggregate_similarity: number
  calibrated_score: number
  top_pairs: SemanticPair[]
  comparisons_made: number
  confidence: number
}

export interface ExperienceMatchResult {
  verdict: ExperienceFitVerdict
  required_years: number | null
  detected_years: number | null
  detected_months: number | null
  internship_months: number | null
  score: number
  confidence: number
  explanation: string
  relevant_experience_similarity: number | null
}

export interface EducationMatchResult {
  verdict: EducationFitVerdict
  required_level: string | null
  detected_level: string | null
  field_match: boolean | null
  matched_fields: string[]
  is_ongoing: boolean
  score: number
  confidence: number
  explanation: string
}

export interface KeywordCoverageResult {
  covered_keywords: string[]
  missing_keywords: string[]
  coverage_ratio: number
  score: number
  confidence: number
}

export interface ProjectRelevanceItem {
  project_name: string | null
  similarity: number
  shared_technologies: string[]
  has_quantified_outcome: boolean
}

export interface ProjectRelevanceResult {
  items: ProjectRelevanceItem[]
  best_similarity: number | null
  technology_overlap_ratio: number
  score: number
  confidence: number
  has_projects: boolean
}

export interface SubScore {
  component: ScoreComponent
  label_tr: string
  label_en: string
  score: number
  weight: number
  confidence: number
  explanation: string
  data_available: boolean
  weighted_points: number
}

export interface MatchScoreBreakdown {
  overall_score: number
  match_level: MatchLevel
  sub_scores: SubScore[]
  overall_confidence: number
  weights_used: Record<string, number>
  components_without_data: ScoreComponent[]
  confidence_level: ConfidenceLevel
}

export interface ExplanationItem {
  title: string
  detail: string
  impact: number | null
  component: ScoreComponent | null
}

export interface MatchExplanation {
  summary: string
  strengths: ExplanationItem[]
  gaps: ExplanationItem[]
  top_contributors: ExplanationItem[]
  top_detractors: ExplanationItem[]
  low_confidence_areas: string[]
  data_quality_notes: string[]
}

/* -------------------------------------------------------- recommendations */

export interface Recommendation {
  id: string
  title: string
  detail: string
  reason: string
  priority: RecommendationPriority
  category: RecommendationCategory
  related_cv_section: CVSectionType | null
  related_job_requirement: string | null
  related_skills: string[]
  expected_impact: string | null
}

export interface RecommendationBundle {
  items: Recommendation[]
  critical_count: number
  important_count: number
  optional_count: number
}

/* ---------------------------------------------------------------- analysis */

export interface AnalysisOptions {
  language_preference: LanguagePreference
  include_optional_skills: boolean
  include_semantic_details: boolean
}

export interface DocumentMetadata {
  file_format: DocumentFormat
  size_bytes: number
  page_count: number | null
  character_count: number
  detected_language: Language
}

export interface ModelInfo {
  embedding_backend: EmbeddingBackendKind
  model_name: string
  embedding_dimension: number | null
  taxonomy_version: string
  scoring_version: string
  is_degraded: boolean
  degradation_reason: string | null
}

export interface AnalysisMetadata {
  analysis_id: string
  created_at: string
  completed_at: string | null
  duration_ms: number | null
  expires_at: string
  options: AnalysisOptions
  cv_document: DocumentMetadata | null
  job_document: DocumentMetadata | null
  model_info: ModelInfo
  demo_scenario_id: string | null
}

export interface AnalysisStatusResponse {
  analysis_id: string
  stage: AnalysisStage
  progress: number
  stage_label_tr: string
  stage_label_en: string
  started_at: string
  updated_at: string
  expires_at: string
  error: ErrorDetail | null
  is_terminal: boolean
}

export interface AnalysisCreatedResponse {
  analysis_id: string
  stage: AnalysisStage
  status_url: string
  result_url: string
  expires_at: string
}

export interface AnalysisResult {
  analysis_id: string
  metadata: AnalysisMetadata
  score: MatchScoreBreakdown
  skills: SkillMatchReport
  semantic: SemanticMatchResult
  experience: ExperienceMatchResult
  education: EducationMatchResult
  keywords: KeywordCoverageResult
  projects: ProjectRelevanceResult
  explanation: MatchExplanation
  recommendations: RecommendationBundle
  cv: ParsedCV
  job: ParsedJobDescription
  overall_score: number
  confidence_level: ConfidenceLevel
}

/* -------------------------------------------------------------------- demo */

export interface DemoScenario {
  id: string
  title_tr: string
  title_en: string
  role: string
  expected_band: string
  description_tr: string
  description_en: string
  cv_language: string
  job_language: string
  highlights: string[]
}

export interface DemoScenarioList {
  scenarios: DemoScenario[]
}
