import {
  apiDelete,
  apiDownload,
  apiGet,
  apiPostEmpty,
  apiPostForm,
  type DownloadedFile,
  type RequestOptions,
  type UploadOptions,
} from '@/lib/api-client'
import type {
  AnalysisCreatedResponse,
  AnalysisResult,
  AnalysisStatusResponse,
  DemoScenarioList,
  HealthResponse,
  ReadinessResponse,
} from '@/types/api'

export interface CreateAnalysisPayload {
  cvFile: File
  jobFile?: File | null
  jobText?: string | null
  languagePreference: 'auto' | 'tr' | 'en'
  includeOptionalSkills: boolean
}

/** Build the multipart body the backend expects for `POST /analyses`. */
export function buildAnalysisFormData(payload: CreateAnalysisPayload): FormData {
  const form = new FormData()
  form.append('cv_file', payload.cvFile)
  if (payload.jobFile) form.append('job_file', payload.jobFile)
  if (payload.jobText && payload.jobText.trim().length > 0) {
    form.append('job_text', payload.jobText.trim())
  }
  form.append('language_preference', payload.languagePreference)
  form.append('include_optional_skills', String(payload.includeOptionalSkills))
  return form
}

export function createAnalysis(
  payload: CreateAnalysisPayload,
  options: UploadOptions = {},
): Promise<AnalysisCreatedResponse> {
  return apiPostForm<AnalysisCreatedResponse>('/analyses', buildAnalysisFormData(payload), options)
}

export function fetchAnalysisStatus(
  analysisId: string,
  options: RequestOptions = {},
): Promise<AnalysisStatusResponse> {
  return apiGet<AnalysisStatusResponse>(`/analyses/${analysisId}/status`, options)
}

export function fetchAnalysisResult(
  analysisId: string,
  options: RequestOptions = {},
): Promise<AnalysisResult> {
  return apiGet<AnalysisResult>(`/analyses/${analysisId}`, options)
}

export function deleteAnalysis(analysisId: string, options: RequestOptions = {}): Promise<void> {
  return apiDelete(`/analyses/${analysisId}`, options)
}

export function fetchDemoScenarios(options: RequestOptions = {}): Promise<DemoScenarioList> {
  return apiGet<DemoScenarioList>('/demo-scenarios', options)
}

export function startDemoAnalysis(
  scenarioId: string,
  options: RequestOptions = {},
): Promise<AnalysisCreatedResponse> {
  return apiPostEmpty<AnalysisCreatedResponse>(`/demo-scenarios/${scenarioId}/analyses`, options)
}

export function fetchHealth(options: RequestOptions = {}): Promise<HealthResponse> {
  return apiGet<HealthResponse>('/health', options)
}

export function fetchReadiness(options: RequestOptions = {}): Promise<ReadinessResponse> {
  return apiGet<ReadinessResponse>('/readiness', options)
}

export function downloadJsonReport(
  analysisId: string,
  options: RequestOptions = {},
): Promise<DownloadedFile> {
  return apiDownload(
    `/analyses/${analysisId}/reports/json`,
    `cv-uyum-raporu-${analysisId.slice(0, 8)}.json`,
    options,
  )
}

export function downloadPdfReport(
  analysisId: string,
  options: RequestOptions = {},
): Promise<DownloadedFile> {
  return apiDownload(
    `/analyses/${analysisId}/reports/pdf`,
    `cv-uyum-raporu-${analysisId.slice(0, 8)}.pdf`,
    options,
  )
}
