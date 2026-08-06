/**
 * Presentation rules shared by every skill surface (pill, group header,
 * comparison table).
 *
 * They live in one module for two reasons: the components can never disagree
 * about what a status looks like, and every Tailwind colour class stays a
 * literal string that the JIT compiler can actually see.
 */
import { CheckCircle2, Sparkles, TriangleAlert, XCircle, type LucideIcon } from 'lucide-react'

import type { BadgeProps } from '@/components/ui/badge'
import { formatConfidence, matchTypeLabel, truncate } from '@/lib/formatters'
import type { RequirementLevel, SkillMatch, SkillMatchStatus } from '@/types/api'

export type SkillTone = 'success' | 'warning' | 'danger' | 'info'

export const SKILL_STATUS_LABELS: Record<SkillMatchStatus, string> = {
  matched: 'Eşleşti',
  partial: 'Kısmi eşleşme',
  missing: 'Eksik',
}

export const REQUIREMENT_LEVEL_LABELS: Record<RequirementLevel, string> = {
  required: 'Zorunlu',
  preferred: 'Tercih edilen',
  unspecified: 'İlanda istenmemiş',
}

/** Every tone carries an icon so colour is never the only signal. */
export const SKILL_TONE_ICONS: Record<SkillTone, LucideIcon> = {
  success: CheckCircle2,
  warning: TriangleAlert,
  danger: XCircle,
  info: Sparkles,
}

export const SKILL_TONE_BADGE_VARIANTS: Record<SkillTone, NonNullable<BadgeProps['variant']>> = {
  success: 'success',
  warning: 'warning',
  danger: 'danger',
  info: 'info',
}

export const SKILL_TONE_TEXT_CLASSES: Record<SkillTone, string> = {
  success: 'text-success',
  warning: 'text-warning',
  danger: 'text-danger',
  info: 'text-info',
}

/**
 * Colour band of a single comparison. Skills the posting never asked for are
 * informational rather than good or bad, so they get their own tone.
 */
export function skillMatchTone(match: SkillMatch): SkillTone {
  if (match.requirement_level === 'unspecified') return 'info'
  if (match.status === 'matched') return 'success'
  if (match.status === 'partial') return 'warning'
  return 'danger'
}

/** Text shown in the status column / pill icon slot. */
export function skillStatusText(match: SkillMatch): string {
  if (match.requirement_level === 'unspecified') return 'CV’de mevcut'
  return SKILL_STATUS_LABELS[match.status]
}

export function requirementLevelLabel(level: RequirementLevel): string {
  return REQUIREMENT_LEVEL_LABELS[level]
}

/**
 * The posting's wording. Skills the posting never mentioned deliberately have
 * no counterpart term, so we say that instead of echoing the canonical name.
 */
export function jobSkillText(match: SkillMatch): string | null {
  if (match.requirement_level === 'unspecified') return null
  return match.job_skill
}

export function skillDisplayName(match: SkillMatch): string {
  return match.job_skill || match.cv_skill || match.canonical_skill
}

/**
 * One-line accessible description used as the pill's tooltip and its
 * accessible name — the tooltip content must be reachable without hovering.
 */
export function skillMatchSummary(match: SkillMatch): string {
  const parts = [
    `${skillDisplayName(match)}: ${skillStatusText(match)}`,
    requirementLevelLabel(match.requirement_level),
    matchTypeLabel(match.match_type),
    `Güven ${formatConfidence(match.confidence)}`,
  ]
  if (match.cv_skill) parts.push(`CV’deki ifade: ${match.cv_skill}`)
  parts.push(match.evidence ? `Kanıt: ${truncate(match.evidence, 160)}` : 'Kanıt metni bulunamadı')
  return parts.join(' · ')
}
