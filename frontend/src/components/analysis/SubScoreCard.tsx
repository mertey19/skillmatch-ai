import { CircleHelp } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Progress } from '@/components/ui/progress'
import {
  componentLabel,
  formatConfidence,
  formatPercent,
  formatScore,
  scoreToneClass,
} from '@/lib/formatters'
import { cn } from '@/lib/utils'
import type { SubScore } from '@/types/api'

export interface SubScoreCardProps {
  subScore: SubScore
}

/**
 * The tone decision stays in `scoreToneClass`; this map only translates it into
 * a background class so Tailwind can see every class name as a literal.
 */
const BAR_CLASS_BY_TONE: Record<string, string> = {
  'text-success': 'bg-success',
  'text-info': 'bg-info',
  'text-warning': 'bg-warning',
  'text-danger': 'bg-danger',
}

export function SubScoreCard({ subScore }: SubScoreCardProps) {
  const label = componentLabel(subScore.component)

  if (!subScore.data_available) {
    return (
      <Card className="h-full" data-testid="sub-score-card" data-available="false">
        <CardHeader className="pb-3">
          <div className="flex items-start justify-between gap-3">
            <CardTitle>{label}</CardTitle>
            <Badge variant="muted">
              <CircleHelp aria-hidden="true" />
              Veri bulunamadı
            </Badge>
          </div>
        </CardHeader>
        <CardContent className="space-y-2">
          <p className="text-sm leading-relaxed text-muted-foreground">{subScore.explanation}</p>
          <p className="text-xs leading-relaxed text-muted-foreground">
            Yeterli veri bulunmadığı için bu bileşen genel skora dahil edilmedi; ağırlığı veri
            bulunan bileşenlere dağıtıldı.
          </p>
        </CardContent>
      </Card>
    )
  }

  const toneClass = scoreToneClass(subScore.score)
  const barClass = BAR_CLASS_BY_TONE[toneClass] ?? 'bg-primary'
  const scoreText = formatScore(subScore.score)

  return (
    <Card className="h-full" data-testid="sub-score-card" data-available="true">
      <CardHeader className="pb-3">
        <div className="flex items-start justify-between gap-3">
          <CardTitle>{label}</CardTitle>
          <p className="shrink-0">
            <span className={cn('text-2xl font-semibold tabular-nums', toneClass)}>
              {scoreText}
            </span>
            <span className="text-sm text-muted-foreground"> / 100</span>
          </p>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        <Progress
          value={subScore.score}
          indicatorClassName={barClass}
          aria-label={`${label} puanı: ${scoreText} / 100`}
        />

        <dl className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted-foreground">
          <div className="flex items-baseline gap-1">
            <dt>Etkin ağırlık:</dt>
            <dd className="font-medium tabular-nums text-foreground">
              {formatPercent(subScore.weight)}
            </dd>
          </div>
          <div className="flex items-baseline gap-1">
            <dt>Güven:</dt>
            <dd className="font-medium tabular-nums text-foreground">
              {formatConfidence(subScore.confidence)}
            </dd>
          </div>
        </dl>

        <p className="text-sm leading-relaxed text-muted-foreground">{subScore.explanation}</p>
      </CardContent>
    </Card>
  )
}
