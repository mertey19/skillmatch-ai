import {
  SKILL_TONE_BADGE_VARIANTS,
  SKILL_TONE_ICONS,
  skillDisplayName,
  skillMatchSummary,
  skillMatchTone,
} from '@/components/skills/skill-display'
import { Badge } from '@/components/ui/badge'
import { InfoTooltip } from '@/components/ui/tooltip'
import { formatConfidence } from '@/lib/formatters'
import type { SkillMatch } from '@/types/api'

export interface SkillPillProps {
  match: SkillMatch
  /** Appends the measured confidence to the pill body. */
  showConfidence?: boolean
}

/**
 * A single skill comparison. The status drives the colour, the icon and the
 * accessible description, so the meaning survives without colour perception.
 */
export function SkillPill({ match, showConfidence = false }: SkillPillProps) {
  const tone = skillMatchTone(match)
  const Icon = SKILL_TONE_ICONS[tone]

  return (
    <InfoTooltip label={skillMatchSummary(match)}>
      <Badge
        variant={SKILL_TONE_BADGE_VARIANTS[tone]}
        className="max-w-full align-middle"
        data-testid="skill-pill"
        data-tone={tone}
        data-status={match.status}
      >
        <Icon aria-hidden="true" />
        <span className="truncate">{skillDisplayName(match)}</span>
        {showConfidence && (
          <span className="font-normal tabular-nums opacity-80">
            {formatConfidence(match.confidence)}
          </span>
        )}
      </Badge>
    </InfoTooltip>
  )
}
