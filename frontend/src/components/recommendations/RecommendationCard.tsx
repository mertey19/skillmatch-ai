import { AlertCircle, Info, Target, TrendingUp, TriangleAlert, type LucideIcon } from 'lucide-react'

import { Badge, type BadgeProps } from '@/components/ui/badge'
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'
import { RECOMMENDATION_CATEGORY_LABELS } from '@/lib/constants'
import { priorityLabel } from '@/lib/formatters'
import type { Recommendation, RecommendationPriority } from '@/types/api'

export interface RecommendationCardProps {
  recommendation: Recommendation
}

const PRIORITY_VARIANTS: Record<RecommendationPriority, NonNullable<BadgeProps['variant']>> = {
  critical: 'danger',
  important: 'warning',
  optional: 'muted',
}

/** Priority is signalled by the label, the icon and the colour together. */
const PRIORITY_ICONS: Record<RecommendationPriority, LucideIcon> = {
  critical: AlertCircle,
  important: TriangleAlert,
  optional: Info,
}

export function RecommendationCard({ recommendation }: RecommendationCardProps) {
  const PriorityIcon = PRIORITY_ICONS[recommendation.priority]

  return (
    <Card
      className="h-full"
      data-testid="recommendation-card"
      data-priority={recommendation.priority}
    >
      <CardHeader className="gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={PRIORITY_VARIANTS[recommendation.priority]}>
            <PriorityIcon aria-hidden="true" />
            {priorityLabel(recommendation.priority)}
          </Badge>
          <Badge variant="outline">{RECOMMENDATION_CATEGORY_LABELS[recommendation.category]}</Badge>
        </div>
        <CardTitle>{recommendation.title}</CardTitle>
      </CardHeader>

      <CardContent className="space-y-4">
        <p className="text-sm leading-relaxed text-muted-foreground">{recommendation.detail}</p>

        <div className="rounded-lg border border-border bg-muted/50 p-3">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-foreground">
            Neden önemli?
          </h4>
          <p className="mt-1 text-sm leading-relaxed text-muted-foreground">
            {recommendation.reason}
          </p>
        </div>

        {recommendation.related_job_requirement && (
          <p className="flex items-start gap-2 text-sm text-muted-foreground">
            <Target className="mt-0.5 size-4 shrink-0 text-info" aria-hidden="true" />
            <span>
              <span className="font-medium text-foreground">İlgili ilan gereksinimi: </span>
              {recommendation.related_job_requirement}
            </span>
          </p>
        )}

        {recommendation.related_skills.length > 0 && (
          <div>
            <p
              className="text-xs font-medium text-muted-foreground"
              id={`${recommendation.id}-skills`}
            >
              İlgili yetkinlikler
            </p>
            <ul
              className="mt-1.5 flex flex-wrap gap-1.5"
              aria-labelledby={`${recommendation.id}-skills`}
            >
              {recommendation.related_skills.map((skill) => (
                <li key={skill}>
                  <Badge variant="outline" size="sm">
                    {skill}
                  </Badge>
                </li>
              ))}
            </ul>
          </div>
        )}
      </CardContent>

      {recommendation.expected_impact && (
        <CardFooter className="items-start">
          <p className="flex items-start gap-2 text-xs leading-relaxed text-muted-foreground">
            <TrendingUp className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            <span>
              <span className="font-medium">Beklenen etki: </span>
              {recommendation.expected_impact}
            </span>
          </p>
        </CardFooter>
      )}
    </Card>
  )
}
