import type {
  AnalysisStage,
  EducationFitVerdict,
  ExperienceFitVerdict,
  MatchLevel,
  MatchType,
  RecommendationCategory,
  RecommendationPriority,
  ScoreComponent,
} from '@/types/api'

export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? '/api/v1'

export const REQUEST_TIMEOUT_MS = 45_000
export const UPLOAD_TIMEOUT_MS = 120_000
/** How often the client asks the backend for the real pipeline stage. */
export const STATUS_POLL_INTERVAL_MS = 900
/** Give up polling after this long and show a timeout error card. */
export const STATUS_POLL_TIMEOUT_MS = 300_000

export const MAX_CV_FILE_BYTES = 10 * 1024 * 1024
export const MAX_JOB_FILE_BYTES = 5 * 1024 * 1024
export const MAX_JOB_TEXT_CHARS = 40_000
export const MIN_JOB_TEXT_CHARS = 80

export const CV_ACCEPTED_EXTENSIONS = ['.pdf', '.docx'] as const
export const JOB_ACCEPTED_EXTENSIONS = ['.pdf', '.docx', '.txt'] as const

export const CV_ACCEPTED_MIME_TYPES = [
  'application/pdf',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
] as const

export const JOB_ACCEPTED_MIME_TYPES = [...CV_ACCEPTED_MIME_TYPES, 'text/plain'] as const

export const MATCH_LEVEL_LABELS: Record<MatchLevel, string> = {
  low: 'Düşük uyum',
  improvable: 'Geliştirilebilir',
  moderate: 'Orta uyum',
  strong: 'Güçlü uyum',
  excellent: 'Çok güçlü uyum',
}

/** Score bands, mirrored from `docs/scoring.md` §5. */
export const MATCH_LEVEL_RANGES: Record<MatchLevel, [number, number]> = {
  low: [0, 39],
  improvable: [40, 59],
  moderate: [60, 74],
  strong: [75, 89],
  excellent: [90, 100],
}

export const SCORE_COMPONENT_LABELS: Record<ScoreComponent, string> = {
  semantic_similarity: 'Semantik uyum',
  required_skills: 'Zorunlu yetkinlikler',
  preferred_skills: 'Tercih edilen yetkinlikler',
  experience: 'Deneyim uyumu',
  education: 'Eğitim uyumu',
  keyword_coverage: 'Anahtar kelime kapsamı',
  project_relevance: 'Proje uygunluğu',
}

/** Short labels for the radar chart, where the full names do not fit. */
export const SCORE_COMPONENT_SHORT_LABELS: Record<ScoreComponent, string> = {
  semantic_similarity: 'Semantik',
  required_skills: 'Zorunlu',
  preferred_skills: 'Tercihen',
  experience: 'Deneyim',
  education: 'Eğitim',
  keyword_coverage: 'Anahtar kelime',
  project_relevance: 'Projeler',
}

export const STAGE_ORDER: AnalysisStage[] = [
  'queued',
  'extracting_text',
  'parsing_documents',
  'extracting_features',
  'matching',
  'generating_recommendations',
  'generating_report',
]

export const STAGE_LABELS: Record<AnalysisStage, string> = {
  queued: 'Sıraya alındı',
  extracting_text: 'Metin çıkarılıyor',
  parsing_documents: 'Belgeler ayrıştırılıyor',
  extracting_features: 'Yetkinlikler çıkarılıyor',
  matching: 'Eşleştirme yapılıyor',
  generating_recommendations: 'Öneriler oluşturuluyor',
  generating_report: 'Rapor hazırlanıyor',
  completed: 'Tamamlandı',
  failed: 'Başarısız',
}

export const MATCH_TYPE_LABELS: Record<MatchType, string> = {
  exact: 'Birebir eşleşme',
  normalized: 'Normalize edilmiş eşleşme',
  alias: 'Eş anlamlı ifade',
  token: 'Kelime bazlı eşleşme',
  fuzzy: 'Yaklaşık eşleşme',
  semantic: 'Anlamsal eşleşme',
}

export const EXPERIENCE_VERDICT_LABELS: Record<ExperienceFitVerdict, string> = {
  exceeds: 'Beklentinin üzerinde',
  meets: 'Beklentiyi karşılıyor',
  partial: 'Kısmen karşılıyor',
  insufficient: 'Yetersiz',
  not_required: 'İlanda belirtilmemiş',
  undetermined: 'Tespit edilemedi',
}

export const EDUCATION_VERDICT_LABELS: Record<EducationFitVerdict, string> = {
  meets: 'Beklentiyi karşılıyor',
  in_progress: 'Devam ediyor',
  partial: 'Kısmen karşılıyor',
  insufficient: 'Yetersiz',
  not_required: 'İlanda belirtilmemiş',
  undetermined: 'Tespit edilemedi',
}

export const PRIORITY_LABELS: Record<RecommendationPriority, string> = {
  critical: 'Kritik',
  important: 'Önemli',
  optional: 'İsteğe bağlı',
}

export const PRIORITY_ORDER: Record<RecommendationPriority, number> = {
  critical: 0,
  important: 1,
  optional: 2,
}

export const RECOMMENDATION_CATEGORY_LABELS: Record<RecommendationCategory, string> = {
  skill_gap: 'Yetkinlik boşluğu',
  skill_visibility: 'Yetkinlik görünürlüğü',
  keyword_coverage: 'Anahtar kelime',
  experience_framing: 'Deneyim sunumu',
  project_evidence: 'Proje kanıtı',
  education: 'Eğitim',
  structure: 'CV yapısı',
}

export const PRIVACY_NOTICE =
  'Yüklediğiniz belgeler yalnızca analiz süresince işlenir. Dosyalarınız kalıcı olarak ' +
  'saklanmaz. Kişisel bilgiler uyum puanına dahil edilmez.'

export const ROUTES = {
  home: '/',
  analysis: '/analiz',
  progress: (id: string) => `/analiz/${id}/durum`,
  results: (id: string) => `/analiz/${id}/sonuc`,
  comparison: (id: string) => `/analiz/${id}/karsilastirma`,
  recommendations: (id: string) => `/analiz/${id}/oneriler`,
  methodology: '/metodoloji',
} as const
