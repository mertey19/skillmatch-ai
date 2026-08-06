/**
 * Presentation data for the four component-detail cards on the results page:
 * the verdict tones and the term/value rows every card lists.
 *
 * The rows live here so the cards stay pure markup, so each label exists in
 * exactly one place, and so the "not detected" wording can never diverge
 * between two cards. The numbers themselves are API values, only formatted.
 */
import {
  CheckCircle2,
  CircleHelp,
  Info,
  TriangleAlert,
  XCircle,
  type LucideIcon,
} from 'lucide-react'

import type { BadgeProps } from '@/components/ui/badge'
import {
  formatConfidence,
  formatDuration,
  formatPercent,
  formatScore,
  formatYears,
} from '@/lib/formatters'
import type {
  EducationFitVerdict,
  EducationMatchResult,
  ExperienceFitVerdict,
  ExperienceMatchResult,
  KeywordCoverageResult,
  ProjectRelevanceItem,
  ProjectRelevanceResult,
} from '@/types/api'

const NOT_DETECTED = 'Tespit edilemedi'
const NOT_IN_POSTING = 'İlanda belirtilmemiş'

export interface VerdictTone {
  variant: NonNullable<BadgeProps['variant']>
  Icon: LucideIcon
}

/** One `<dt>`/`<dd>` pair of a stat card. */
export interface StatRow {
  term: string
  value: string
}

/** Colour is always paired with the verdict text and an icon. */
export const EXPERIENCE_VERDICT_TONES: Record<ExperienceFitVerdict, VerdictTone> = {
  exceeds: { variant: 'success', Icon: CheckCircle2 },
  meets: { variant: 'success', Icon: CheckCircle2 },
  partial: { variant: 'warning', Icon: TriangleAlert },
  insufficient: { variant: 'danger', Icon: XCircle },
  not_required: { variant: 'muted', Icon: Info },
  undetermined: { variant: 'muted', Icon: CircleHelp },
}

export const EDUCATION_VERDICT_TONES: Record<EducationFitVerdict, VerdictTone> = {
  meets: { variant: 'success', Icon: CheckCircle2 },
  in_progress: { variant: 'info', Icon: Info },
  partial: { variant: 'warning', Icon: TriangleAlert },
  insufficient: { variant: 'danger', Icon: XCircle },
  not_required: { variant: 'muted', Icon: Info },
  undetermined: { variant: 'muted', Icon: CircleHelp },
}

export function experienceStatRows(experience: ExperienceMatchResult): StatRow[] {
  return [
    {
      term: 'İlan beklentisi',
      value:
        experience.required_years === null
          ? NOT_IN_POSTING
          : formatYears(experience.required_years),
    },
    {
      term: 'CV’de tespit edilen',
      value:
        experience.detected_years === null ? NOT_DETECTED : formatYears(experience.detected_years),
    },
    { term: 'Toplam süre', value: formatDuration(experience.detected_months) },
    { term: 'Staj süresi', value: formatDuration(experience.internship_months) },
    { term: 'Bileşen puanı', value: `${formatScore(experience.score)} / 100` },
    { term: 'Güven', value: formatConfidence(experience.confidence) },
  ]
}

export function educationStatRows(education: EducationMatchResult): StatRow[] {
  const fieldMatchValue =
    education.field_match === null
      ? 'Değerlendirilemedi'
      : education.field_match
        ? 'Alan eşleşiyor'
        : 'Alan eşleşmiyor'

  return [
    { term: 'İlanın istediği seviye', value: education.required_level ?? NOT_IN_POSTING },
    { term: 'CV’de tespit edilen seviye', value: education.detected_level ?? NOT_DETECTED },
    { term: 'Alan uyumu', value: fieldMatchValue },
    {
      term: 'Eşleşen alanlar',
      value:
        education.matched_fields.length > 0 ? education.matched_fields.join(', ') : NOT_DETECTED,
    },
    {
      term: 'Öğrenim durumu',
      value: education.is_ongoing ? 'Devam eden öğrenim var' : 'Devam eden öğrenim tespit edilmedi',
    },
    { term: 'Bileşen puanı', value: `${formatScore(education.score)} / 100` },
    { term: 'Güven', value: formatConfidence(education.confidence) },
  ]
}

export function keywordStatRows(keywords: KeywordCoverageResult): StatRow[] {
  const total = keywords.covered_keywords.length + keywords.missing_keywords.length

  return [
    { term: 'CV’de geçen terim', value: `${keywords.covered_keywords.length}` },
    { term: 'CV’de geçmeyen terim', value: `${keywords.missing_keywords.length}` },
    { term: 'Toplam terim', value: `${total}` },
    { term: 'Bileşen puanı', value: `${formatScore(keywords.score)} / 100` },
    { term: 'Güven', value: formatConfidence(keywords.confidence) },
  ]
}

export function projectStatRows(projects: ProjectRelevanceResult): StatRow[] {
  return [
    {
      term: 'En yüksek benzerlik',
      value:
        projects.best_similarity === null ? NOT_DETECTED : formatPercent(projects.best_similarity),
    },
    { term: 'Teknoloji örtüşmesi', value: formatPercent(projects.technology_overlap_ratio) },
    { term: 'Değerlendirilen proje', value: `${projects.items.length}` },
    { term: 'Bileşen puanı', value: `${formatScore(projects.score)} / 100` },
    { term: 'Güven', value: formatConfidence(projects.confidence) },
  ]
}

export function projectDisplayName(item: ProjectRelevanceItem): string {
  return item.project_name ?? 'Adı tespit edilemedi'
}

export function projectTechnologiesText(item: ProjectRelevanceItem): string {
  if (item.shared_technologies.length > 0) {
    return `Ortak teknolojiler: ${item.shared_technologies.join(', ')}`
  }
  return 'İlanla ortak teknoloji tespit edilemedi'
}
