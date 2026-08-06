import { useMemo, useState } from 'react'

import { RecommendationCard } from '@/components/recommendations/RecommendationCard'
import { Button } from '@/components/ui/button'
import { Alert } from '@/components/ui/primitives'
import { PRIORITY_ORDER } from '@/lib/constants'
import { priorityLabel } from '@/lib/formatters'
import type { RecommendationBundle, RecommendationPriority } from '@/types/api'

export type RecommendationFilter = RecommendationPriority | 'all'

export interface RecommendationListProps {
  bundle: RecommendationBundle
  /** Controlled value. When omitted the list keeps its own filter state. */
  filter?: RecommendationFilter
  onFilterChange?: (filter: RecommendationFilter) => void
}

const FILTER_OPTIONS: RecommendationFilter[] = ['all', 'critical', 'important', 'optional']

function filterTitle(filter: RecommendationFilter): string {
  return filter === 'all' ? 'Tümü' : priorityLabel(filter)
}

function countFor(bundle: RecommendationBundle, filter: RecommendationFilter): number {
  switch (filter) {
    case 'critical':
      return bundle.critical_count
    case 'important':
      return bundle.important_count
    case 'optional':
      return bundle.optional_count
    default:
      return bundle.items.length
  }
}

export function RecommendationList({ bundle, filter, onFilterChange }: RecommendationListProps) {
  const [internalFilter, setInternalFilter] = useState<RecommendationFilter>(filter ?? 'all')
  const active = filter ?? internalFilter

  const visible = useMemo(() => {
    const items =
      active === 'all' ? bundle.items : bundle.items.filter((i) => i.priority === active)
    return [...items].sort((a, b) => PRIORITY_ORDER[a.priority] - PRIORITY_ORDER[b.priority])
  }, [bundle.items, active])

  function selectFilter(next: RecommendationFilter): void {
    setInternalFilter(next)
    onFilterChange?.(next)
  }

  return (
    <section
      className="space-y-6"
      aria-labelledby="recommendation-list-title"
      data-testid="recommendation-list"
    >
      <div className="space-y-4">
        <h2 id="recommendation-list-title" className="text-lg font-semibold">
          Öneriler
        </h2>

        <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {FILTER_OPTIONS.map((option) => (
            <div key={option} className="rounded-lg border border-border bg-card p-3">
              <dt className="text-xs text-muted-foreground">{filterTitle(option)}</dt>
              <dd className="text-xl font-semibold tabular-nums">{countFor(bundle, option)}</dd>
            </div>
          ))}
        </dl>

        <div className="flex flex-wrap gap-2" role="group" aria-label="Önceliğe göre filtrele">
          {FILTER_OPTIONS.map((option) => {
            const isActive = option === active
            return (
              <Button
                key={option}
                type="button"
                size="sm"
                variant={isActive ? 'default' : 'outline'}
                aria-pressed={isActive}
                onClick={() => {
                  selectFilter(option)
                }}
              >
                {filterTitle(option)}
                <span className="tabular-nums opacity-80">({countFor(bundle, option)})</span>
              </Button>
            )
          })}
        </div>
      </div>

      {bundle.items.length === 0 ? (
        <Alert variant="muted" title="Bu analiz için öneri üretilmedi">
          <p>
            Öneri motoru bu CV ve ilan çifti için uygulanabilir bir madde bulamadı. Analizi daha
            ayrıntılı bir ilan metniyle tekrarlayabilirsiniz.
          </p>
        </Alert>
      ) : visible.length === 0 ? (
        <Alert variant="muted" title="Seçilen öncelikte öneri yok">
          <p>
            {filterTitle(active)} önceliğinde öneri bulunmuyor. Tüm önerileri görmek için filtreyi
            temizleyin.
          </p>
        </Alert>
      ) : (
        <ul className="grid gap-6 lg:grid-cols-2">
          {visible.map((recommendation) => (
            <li key={recommendation.id}>
              <RecommendationCard recommendation={recommendation} />
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
