import {
  EDUCATION_VERDICT_LABELS,
  EXPERIENCE_VERDICT_LABELS,
  MATCH_LEVEL_LABELS,
  MATCH_TYPE_LABELS,
  PRIORITY_LABELS,
  SCORE_COMPONENT_LABELS,
  SCORE_COMPONENT_SHORT_LABELS,
  STAGE_LABELS,
} from '@/lib/constants'
import type {
  AnalysisStage,
  ConfidenceLevel,
  EducationFitVerdict,
  ExperienceFitVerdict,
  MatchLevel,
  MatchType,
  RecommendationPriority,
  ScoreComponent,
} from '@/types/api'

export function formatScore(value: number): string {
  return `${Math.round(value)}`
}

export function formatPercent(ratio: number, fractionDigits = 0): string {
  return `%${(ratio * 100).toFixed(fractionDigits)}`
}

export function formatConfidence(value: number): string {
  return `%${Math.round(value * 100)}`
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

/** Turn a month count into `2 yıl 3 ay`, omitting zero parts. */
export function formatDuration(months: number | null): string {
  if (months === null) return 'Tespit edilemedi'
  if (months <= 0) return '0 ay'
  const years = Math.floor(months / 12)
  const remainder = months % 12
  const parts: string[] = []
  if (years > 0) parts.push(`${years} yıl`)
  if (remainder > 0) parts.push(`${remainder} ay`)
  return parts.join(' ')
}

export function formatYears(years: number | null): string {
  if (years === null) return 'Tespit edilemedi'
  return `${years.toFixed(1).replace('.0', '')} yıl`
}

export function formatDateTime(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat('tr-TR', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(date)
}

export function formatDuration_ms(ms: number | null): string {
  if (ms === null) return '—'
  if (ms < 1000) return `${ms} ms`
  return `${(ms / 1000).toFixed(1)} sn`
}

export function matchLevelLabel(level: MatchLevel): string {
  return MATCH_LEVEL_LABELS[level]
}

export function componentLabel(component: ScoreComponent): string {
  return SCORE_COMPONENT_LABELS[component]
}

export function componentShortLabel(component: ScoreComponent): string {
  return SCORE_COMPONENT_SHORT_LABELS[component]
}

export function stageLabel(stage: AnalysisStage): string {
  return STAGE_LABELS[stage]
}

export function matchTypeLabel(type: MatchType | null): string {
  return type ? MATCH_TYPE_LABELS[type] : 'Eşleşme yok'
}

export function experienceVerdictLabel(verdict: ExperienceFitVerdict): string {
  return EXPERIENCE_VERDICT_LABELS[verdict]
}

export function educationVerdictLabel(verdict: EducationFitVerdict): string {
  return EDUCATION_VERDICT_LABELS[verdict]
}

export function priorityLabel(priority: RecommendationPriority): string {
  return PRIORITY_LABELS[priority]
}

export function confidenceLabel(level: ConfidenceLevel): string {
  const labels: Record<ConfidenceLevel, string> = {
    low: 'Düşük güven',
    medium: 'Orta güven',
    high: 'Yüksek güven',
  }
  return labels[level]
}

/**
 * Tailwind text colour for a score. Colour is always paired with a label or
 * icon elsewhere in the UI — it is never the only signal.
 */
export function scoreToneClass(score: number): string {
  if (score >= 75) return 'text-success'
  if (score >= 60) return 'text-info'
  if (score >= 40) return 'text-warning'
  return 'text-danger'
}

export function scoreToneVariable(score: number): string {
  if (score >= 75) return 'hsl(var(--success))'
  if (score >= 60) return 'hsl(var(--info))'
  if (score >= 40) return 'hsl(var(--warning))'
  return 'hsl(var(--danger))'
}

/** Read a design-token CSS variable so charts share the app palette. */
export function readCssVariable(name: string, fallback: string): string {
  if (typeof window === 'undefined') return fallback
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim()
  return value ? `hsl(${value})` : fallback
}

export function truncate(value: string, maxLength: number): string {
  if (value.length <= maxLength) return value
  return `${value.slice(0, maxLength - 1).trimEnd()}…`
}

/** Trigger a browser download for an already-fetched blob. */
export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  URL.revokeObjectURL(url)
}
