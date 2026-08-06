/**
 * Typed factories for API payloads.
 *
 * The shapes mirror `@/types/api` exactly, so a backend contract change breaks
 * these fixtures at compile time instead of producing a green-but-wrong suite.
 */
import type {
  AnalysisMetadata,
  AnalysisResult,
  AnalysisStatusResponse,
  MatchScoreBreakdown,
  ParsedCV,
  ParsedJobDescription,
  Recommendation,
  RecommendationBundle,
  ScoreComponent,
  SkillMatch,
  SkillMatchReport,
  SubScore,
} from '@/types/api'

export function buildSkillMatch(overrides: Partial<SkillMatch> = {}): SkillMatch {
  return {
    canonical_skill: 'PostgreSQL',
    job_skill: 'PostgreSQL',
    cv_skill: 'Postgres',
    category: 'Databases',
    requirement_level: 'required',
    status: 'matched',
    match_type: 'alias',
    confidence: 0.94,
    evidence: 'FastAPI ve Postgres ile REST API geliştirdim.',
    evidence_kind: 'experience',
    confidence_level: 'high',
    ...overrides,
  }
}

export function buildSubScore(overrides: Partial<SubScore> = {}): SubScore {
  const score = overrides.score ?? 72
  const weight = overrides.weight ?? 0.25
  return {
    component: 'required_skills' as ScoreComponent,
    label_tr: 'Zorunlu yetkinlik uyumu',
    label_en: 'Required skills',
    score,
    weight,
    confidence: 0.9,
    explanation: '8 zorunlu beceriden 6 tanesi CV’de bulundu.',
    data_available: true,
    weighted_points: Number((score * weight).toFixed(4)),
    ...overrides,
  }
}

export function buildSkillMatchReport(overrides: Partial<SkillMatchReport> = {}): SkillMatchReport {
  const matchedRequired = overrides.matched_required ?? [
    buildSkillMatch(),
    buildSkillMatch({
      canonical_skill: 'Python',
      job_skill: 'Python',
      cv_skill: 'Python',
      match_type: 'exact',
      confidence: 0.98,
      category: 'Programming Languages',
    }),
  ]
  const missingRequired = overrides.missing_required ?? [
    buildSkillMatch({
      canonical_skill: 'Kubernetes',
      job_skill: 'Kubernetes',
      cv_skill: null,
      status: 'missing',
      match_type: null,
      confidence: 0,
      evidence: null,
      evidence_kind: null,
      confidence_level: 'low',
      category: 'DevOps',
    }),
  ]
  const report: SkillMatchReport = {
    matched_required: matchedRequired,
    partial_required: overrides.partial_required ?? [],
    missing_required: missingRequired,
    matched_preferred: overrides.matched_preferred ?? [],
    partial_preferred: overrides.partial_preferred ?? [],
    missing_preferred: overrides.missing_preferred ?? [],
    additional_cv_skills: overrides.additional_cv_skills ?? [],
    required_total: 0,
    preferred_total: 0,
  }
  report.required_total =
    report.matched_required.length + report.partial_required.length + report.missing_required.length
  report.preferred_total =
    report.matched_preferred.length +
    report.partial_preferred.length +
    report.missing_preferred.length
  return report
}

export function buildScoreBreakdown(
  overrides: Partial<MatchScoreBreakdown> = {},
): MatchScoreBreakdown {
  return {
    overall_score: 72.4,
    match_level: 'moderate',
    sub_scores: [
      buildSubScore({
        component: 'semantic_similarity',
        label_tr: 'Semantik uyum',
        label_en: 'Semantic fit',
        score: 68,
        weight: 0.25,
      }),
      buildSubScore({ component: 'required_skills', score: 85, weight: 0.25 }),
      buildSubScore({
        component: 'preferred_skills',
        label_tr: 'Tercih edilen yetkinlikler',
        label_en: 'Preferred skills',
        score: 40,
        weight: 0.1,
      }),
      buildSubScore({
        component: 'experience',
        label_tr: 'Deneyim uyumu',
        label_en: 'Experience',
        score: 60,
        weight: 0.15,
      }),
      buildSubScore({
        component: 'education',
        label_tr: 'Eğitim uyumu',
        label_en: 'Education',
        score: 100,
        weight: 0.08,
      }),
      buildSubScore({
        component: 'keyword_coverage',
        label_tr: 'Anahtar kelime kapsamı',
        label_en: 'Keyword coverage',
        score: 55,
        weight: 0.07,
      }),
      buildSubScore({
        component: 'project_relevance',
        label_tr: 'Proje uygunluğu',
        label_en: 'Project relevance',
        score: 62,
        weight: 0.1,
      }),
    ],
    overall_confidence: 0.86,
    weights_used: {
      semantic_similarity: 0.25,
      required_skills: 0.25,
      preferred_skills: 0.1,
      experience: 0.15,
      education: 0.08,
      keyword_coverage: 0.07,
      project_relevance: 0.1,
    },
    components_without_data: [],
    confidence_level: 'high',
    ...overrides,
  }
}

export function buildRecommendation(overrides: Partial<Recommendation> = {}): Recommendation {
  return {
    id: 'skill-gap-kubernetes',
    title: 'Kubernetes deneyimi kazanın ve bir projede kanıtlayın',
    detail:
      'İlan Kubernetes’i zorunlu tutuyor ancak CV’nizde bu beceriye dair bir kanıt bulunamadı. ' +
      'Küçük bir servisi bir kümede yayına alarak gerçek deneyim edinin.',
    reason: 'İlanda zorunlu olarak listelenen Kubernetes becerisi CV’de tespit edilemedi.',
    priority: 'critical',
    category: 'skill_gap',
    related_cv_section: 'skills',
    related_job_requirement: 'Kubernetes',
    related_skills: ['Kubernetes'],
    expected_impact: 'Zorunlu yetkinlik uyumu: şu an 85/100, ağırlık %25',
    ...overrides,
  }
}

export function buildRecommendationBundle(
  overrides: Partial<RecommendationBundle> = {},
): RecommendationBundle {
  const items = overrides.items ?? [
    buildRecommendation(),
    buildRecommendation({
      id: 'project-evidence-1',
      title: 'Proje sonucunuzu ölçülebilir bir metrikle anlatın',
      priority: 'important',
      category: 'project_evidence',
      related_skills: [],
      related_job_requirement: null,
    }),
    buildRecommendation({
      id: 'structure-summary',
      title: 'CV’nize kısa bir profesyonel özet ekleyin',
      priority: 'optional',
      category: 'structure',
      related_skills: [],
      related_job_requirement: null,
    }),
  ]
  return {
    items,
    critical_count: items.filter((item) => item.priority === 'critical').length,
    important_count: items.filter((item) => item.priority === 'important').length,
    optional_count: items.filter((item) => item.priority === 'optional').length,
    ...overrides,
  }
}

function buildMetadata(overrides: Partial<AnalysisMetadata> = {}): AnalysisMetadata {
  return {
    analysis_id: 'analysis-1234',
    created_at: '2026-08-06T09:00:00Z',
    completed_at: '2026-08-06T09:00:12Z',
    duration_ms: 12_400,
    expires_at: '2026-08-06T09:30:00Z',
    options: {
      language_preference: 'auto',
      include_optional_skills: true,
      include_semantic_details: true,
    },
    cv_document: {
      file_format: 'pdf',
      size_bytes: 182_400,
      page_count: 2,
      character_count: 4_210,
      detected_language: 'tr',
    },
    job_document: null,
    model_info: {
      embedding_backend: 'sentence_transformers',
      model_name: 'sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2',
      embedding_dimension: 384,
      taxonomy_version: '1.0.0',
      scoring_version: '1.0',
      is_degraded: false,
      degradation_reason: null,
    },
    demo_scenario_id: null,
    ...overrides,
  }
}

function buildParsedCV(overrides: Partial<ParsedCV> = {}): ParsedCV {
  return {
    language: 'tr',
    language_confidence: 0.93,
    sections: [],
    skills: [],
    experiences: [],
    education: [],
    projects: [],
    certifications: [],
    spoken_languages: ['İngilizce (C1)'],
    keywords: ['rest api', 'mikroservis'],
    experience_summary: {
      total_months: 20,
      professional_months: 17,
      internship_months: 3,
      entries_with_dates: 2,
      entries_without_dates: 0,
      confidence: 0.88,
      is_determinable: true,
      total_years: 1.67,
    },
    pii_redactions: {
      emails: 1,
      phones: 1,
      urls: 2,
      addresses: 0,
      identity_numbers: 0,
      dates_of_birth: 0,
      demographic_mentions: 0,
      total: 4,
    },
    word_count: 640,
    page_count: 2,
    parse_warnings: [],
    skill_count: 14,
    ...overrides,
  }
}

function buildParsedJob(overrides: Partial<ParsedJobDescription> = {}): ParsedJobDescription {
  return {
    language: 'en',
    language_confidence: 0.9,
    title: 'Junior Python Backend Developer',
    seniority: 'junior',
    sections: [],
    required_skills: [],
    preferred_skills: [],
    responsibilities: ['Design and ship REST APIs'],
    soft_skill_expectations: ['Teamwork'],
    domain_keywords: ['rest api', 'mikroservis', 'ölçeklenebilirlik'],
    language_requirements: ['English'],
    experience_requirement: {
      min_years: 2,
      max_years: null,
      raw_text: 'at least 2 years',
      confidence: 0.9,
      is_specified: true,
    },
    education_requirement: {
      minimum_level: 'bachelor',
      preferred_level: 'unknown',
      fields_of_study: ['Computer Engineering'],
      accepts_students: false,
      accepts_new_graduates: true,
      raw_text: "Bachelor's degree in Computer Engineering",
      confidence: 0.85,
      is_specified: true,
    },
    word_count: 380,
    parse_warnings: [],
    required_skill_count: 3,
    preferred_skill_count: 0,
    ...overrides,
  }
}

export function buildAnalysisResult(overrides: Partial<AnalysisResult> = {}): AnalysisResult {
  const score = overrides.score ?? buildScoreBreakdown()
  return {
    analysis_id: 'analysis-1234',
    metadata: buildMetadata(),
    score,
    skills: buildSkillMatchReport(),
    semantic: {
      backend: 'sentence_transformers',
      model_name: 'paraphrase-multilingual-MiniLM-L12-v2',
      summary_vs_job_similarity: 0.62,
      experience_vs_responsibilities: 0.58,
      projects_vs_responsibilities: 0.51,
      skills_context_similarity: 0.6,
      aggregate_similarity: 0.58,
      calibrated_score: 68,
      top_pairs: [],
      comparisons_made: 4,
      confidence: 0.9,
    },
    experience: {
      verdict: 'partial',
      required_years: 2,
      detected_years: 1.67,
      detected_months: 20,
      internship_months: 3,
      score: 60,
      confidence: 0.88,
      explanation: 'İlan en az 2 yıl deneyim istiyor; CV’de 1 yıl 8 ay tespit edildi.',
      relevant_experience_similarity: 0.57,
    },
    education: {
      verdict: 'meets',
      required_level: 'bachelor',
      detected_level: 'bachelor',
      field_match: true,
      matched_fields: ['Computer Engineering'],
      is_ongoing: false,
      score: 100,
      confidence: 0.9,
      explanation: 'İlan lisans derecesi istiyor; CV’de ilgili alanda lisans tespit edildi.',
    },
    keywords: {
      covered_keywords: ['rest api', 'mikroservis'],
      missing_keywords: ['ölçeklenebilirlik'],
      coverage_ratio: 0.667,
      score: 55,
      confidence: 0.7,
    },
    projects: {
      items: [],
      best_similarity: 0.51,
      technology_overlap_ratio: 0.5,
      score: 62,
      confidence: 0.75,
      has_projects: true,
    },
    explanation: {
      summary:
        'Genel uyum puanınız 72 (orta uyum). İlandaki 3 zorunlu beceriden 2 tanesi CV’nizde bulundu.',
      strengths: [],
      gaps: [],
      top_contributors: [],
      top_detractors: [],
      low_confidence_areas: [],
      data_quality_notes: [],
    },
    recommendations: buildRecommendationBundle(),
    cv: buildParsedCV(),
    job: buildParsedJob(),
    overall_score: score.overall_score,
    confidence_level: 'high',
    ...overrides,
  }
}

export function buildStatus(
  overrides: Partial<AnalysisStatusResponse> = {},
): AnalysisStatusResponse {
  return {
    analysis_id: 'analysis-1234',
    stage: 'matching',
    progress: 0.5714,
    stage_label_tr: 'Eşleştirme yapılıyor',
    stage_label_en: 'Matching',
    started_at: '2026-08-06T09:00:00Z',
    updated_at: '2026-08-06T09:00:06Z',
    expires_at: '2026-08-06T09:30:00Z',
    error: null,
    is_terminal: false,
    ...overrides,
  }
}
