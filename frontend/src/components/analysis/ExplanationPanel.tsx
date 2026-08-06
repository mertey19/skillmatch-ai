import {
  ArrowDownRight,
  ArrowUpRight,
  CheckCircle2,
  TrendingDown,
  TrendingUp,
  TriangleAlert,
  type LucideIcon,
} from 'lucide-react'

import { Badge, type BadgeProps } from '@/components/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Alert } from '@/components/ui/primitives'
import { componentLabel } from '@/lib/formatters'
import { cn } from '@/lib/utils'
import type { ExplanationItem, MatchExplanation } from '@/types/api'

export interface ExplanationPanelProps {
  explanation: MatchExplanation
}

type SectionTone = 'success' | 'warning' | 'info' | 'danger'

const TONE_TEXT_CLASSES: Record<SectionTone, string> = {
  success: 'text-success',
  warning: 'text-warning',
  info: 'text-info',
  danger: 'text-danger',
}

/**
 * `impact` is a signed number of points on the 0–100 scale, exactly as the
 * scoring engine reported it. It is displayed, never recomputed.
 */
const POINT_FORMATTER = new Intl.NumberFormat('tr-TR', {
  signDisplay: 'exceptZero',
  maximumFractionDigits: 1,
})

interface ImpactBadge {
  text: string
  variant: NonNullable<BadgeProps['variant']>
  Icon: LucideIcon | null
}

function impactBadge(impact: number | null): ImpactBadge {
  if (impact === null) {
    return { text: 'Puan etkisi hesaplanmadı', variant: 'muted', Icon: null }
  }
  const text = `${POINT_FORMATTER.format(impact)} puan`
  if (impact > 0) return { text, variant: 'success', Icon: ArrowUpRight }
  if (impact < 0) return { text, variant: 'danger', Icon: ArrowDownRight }
  return { text, variant: 'muted', Icon: null }
}

interface SectionSpec {
  id: string
  title: string
  description: string
  tone: SectionTone
  Icon: LucideIcon
  items: ExplanationItem[]
}

function buildSections(explanation: MatchExplanation): SectionSpec[] {
  return [
    {
      id: 'strengths',
      title: 'Güçlü yönler',
      description: 'CV’de kanıtıyla bulunan ve ilanla örtüşen noktalar.',
      tone: 'success',
      Icon: CheckCircle2,
      items: explanation.strengths,
    },
    {
      id: 'gaps',
      title: 'Açıklar',
      description: 'İlanın beklediği ancak CV’de bulunamayan noktalar.',
      tone: 'warning',
      Icon: TriangleAlert,
      items: explanation.gaps,
    },
    {
      id: 'contributors',
      title: 'Puanı en çok yükselten bileşenler',
      description: 'Genel puana en fazla katkı veren ağırlıklı bileşenler.',
      tone: 'info',
      Icon: TrendingUp,
      items: explanation.top_contributors,
    },
    {
      id: 'detractors',
      title: 'Puanı en çok düşüren bileşenler',
      description: 'Tam puana olan mesafesi genel puana en çok mal olan bileşenler.',
      tone: 'danger',
      Icon: TrendingDown,
      items: explanation.top_detractors,
    },
  ]
}

function ExplanationItemRow({ item }: { item: ExplanationItem }) {
  const badge = impactBadge(item.impact)
  return (
    <li className="rounded-lg border border-border p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h4 className="text-sm font-semibold">{item.title}</h4>
        <Badge variant={badge.variant} size="sm" className="tabular-nums">
          {badge.Icon && <badge.Icon aria-hidden="true" />}
          {badge.text}
        </Badge>
      </div>
      <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">{item.detail}</p>
      {item.component && (
        <p className="mt-2 text-xs text-muted-foreground">
          Bileşen: <span className="font-medium">{componentLabel(item.component)}</span>
        </p>
      )}
    </li>
  )
}

/** The "why" behind the score: strengths, gaps and the biggest movers. */
export function ExplanationPanel({ explanation }: ExplanationPanelProps) {
  const sections = buildSections(explanation).filter((section) => section.items.length > 0)

  return (
    <Card data-testid="explanation-panel">
      <CardHeader>
        <CardTitle as="h2">Skorun açıklaması</CardTitle>
        <CardDescription>
          Her madde, puanı oluşturan ağırlıklı bileşenlerden türetilmiştir; yorum eklenmemiştir.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-8">
        {sections.length === 0 ? (
          <Alert variant="muted" title="Açıklama üretilemedi">
            <p>
              Bu analiz için öne çıkan bir güçlü yön veya açık raporlanmadı. Alt skor kartları
              bileşen bazındaki ayrıntıyı gösterir.
            </p>
          </Alert>
        ) : (
          sections.map((section) => (
            <section key={section.id} aria-labelledby={`explanation-${section.id}`}>
              <div className="flex items-start gap-2">
                <section.Icon
                  className={cn('mt-0.5 size-5 shrink-0', TONE_TEXT_CLASSES[section.tone])}
                  aria-hidden="true"
                />
                <div>
                  <h3 id={`explanation-${section.id}`} className="text-base font-semibold">
                    {section.title}
                  </h3>
                  <p className="text-sm text-muted-foreground">{section.description}</p>
                </div>
              </div>
              <ul className="mt-3 space-y-3">
                {section.items.map((item, index) => (
                  <ExplanationItemRow key={`${section.id}-${item.title}-${index}`} item={item} />
                ))}
              </ul>
            </section>
          ))
        )}

        {explanation.low_confidence_areas.length > 0 && (
          <Alert variant="warning" title="Düşük güvenle ölçülen alanlar">
            <ul className="list-disc space-y-1 pl-4">
              {explanation.low_confidence_areas.map((area) => (
                <li key={area}>{area}</li>
              ))}
            </ul>
          </Alert>
        )}

        {explanation.data_quality_notes.length > 0 && (
          <Alert variant="muted" title="Veri kalitesi notları">
            <ul className="list-disc space-y-1 pl-4">
              {explanation.data_quality_notes.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
          </Alert>
        )}
      </CardContent>
    </Card>
  )
}
