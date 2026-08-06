import { SkillPill } from '@/components/skills/SkillPill'
import {
  SKILL_TONE_BADGE_VARIANTS,
  SKILL_TONE_ICONS,
  SKILL_TONE_TEXT_CLASSES,
  type SkillTone,
} from '@/components/skills/skill-display'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { cn } from '@/lib/utils'
import type { SkillMatch } from '@/types/api'

export interface SkillGroupProps {
  title: string
  description?: string
  matches: SkillMatch[]
  tone: SkillTone
  /** Shown instead of the pill list when the group is empty. */
  emptyText: string
}

/** A titled, counted bucket of skill pills — the building block of the comparison page. */
export function SkillGroup({ title, description, matches, tone, emptyText }: SkillGroupProps) {
  const Icon = SKILL_TONE_ICONS[tone]

  return (
    <Card className="h-full" data-testid="skill-group" data-tone={tone}>
      <CardHeader className="gap-2">
        <div className="flex items-start justify-between gap-3">
          <CardTitle className="flex items-center gap-2">
            <Icon
              className={cn('size-4 shrink-0', SKILL_TONE_TEXT_CLASSES[tone])}
              aria-hidden="true"
            />
            {title}
          </CardTitle>
          <Badge variant={SKILL_TONE_BADGE_VARIANTS[tone]} className="tabular-nums">
            {matches.length}
            <span className="sr-only"> yetkinlik</span>
          </Badge>
        </div>
        {description && <CardDescription>{description}</CardDescription>}
      </CardHeader>
      <CardContent>
        {matches.length === 0 ? (
          <p className="text-sm text-muted-foreground">{emptyText}</p>
        ) : (
          <ul className="flex flex-wrap gap-2">
            {matches.map((match, index) => (
              <li key={`${match.canonical_skill}-${index}`} className="max-w-full">
                <SkillPill match={match} />
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  )
}
