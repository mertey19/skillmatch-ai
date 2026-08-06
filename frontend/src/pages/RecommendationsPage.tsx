import {
  AlertCircle,
  ArrowRight,
  Info,
  ShieldCheck,
  TriangleAlert,
  type LucideIcon,
} from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Link, useParams } from 'react-router-dom'

import { AnalysisErrorCard } from '@/components/analysis/AnalysisErrorCard'
import {
  RecommendationList,
  type RecommendationFilter,
} from '@/components/recommendations/RecommendationList'
import { Badge, type BadgeProps } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Alert, Skeleton } from '@/components/ui/primitives'
import { useAnalysisResult } from '@/features/analysis/hooks/use-analysis'
import { usePageTitle } from '@/hooks/use-page-title'
import { ROUTES } from '@/lib/constants'
import { formatScore, matchLevelLabel, priorityLabel } from '@/lib/formatters'
import type { AnalysisResult, RecommendationPriority } from '@/types/api'

interface PriorityPresentation {
  variant: NonNullable<BadgeProps['variant']>
  Icon: LucideIcon
  description: string
}

/** Priority is signalled by label, icon and colour together. */
const PRIORITY_PRESENTATION: Record<RecommendationPriority, PriorityPresentation> = {
  critical: {
    variant: 'danger',
    Icon: AlertCircle,
    description:
      'İlanın zorunlu beklentileriyle doğrudan ilgili, önce ele alınması gereken maddeler.',
  },
  important: {
    variant: 'warning',
    Icon: TriangleAlert,
    description: 'Puanı hissedilir biçimde etkileyen, orta vadede kapatılabilecek maddeler.',
  },
  optional: {
    variant: 'muted',
    Icon: Info,
    description: 'CV’nin okunabilirliğini ve görünürlüğünü artıran ince ayarlar.',
  },
}

const PRIORITY_SEQUENCE: RecommendationPriority[] = ['critical', 'important', 'optional']

/* ------------------------------------------------------------------ shells */

function PageShell({ children }: { children: ReactNode }) {
  return <div className="container space-y-8 py-10 sm:py-14">{children}</div>
}

function RecommendationsSkeleton() {
  return (
    <div className="space-y-8" role="status" aria-label="Öneriler yükleniyor">
      <Skeleton className="h-40 w-full rounded-lg" />
      <div className="grid gap-6 lg:grid-cols-2">
        <Skeleton className="h-64" />
        <Skeleton className="h-64" />
        <Skeleton className="h-64" />
        <Skeleton className="h-64" />
      </div>
      <span className="sr-only">Öneriler yükleniyor…</span>
    </div>
  )
}

function MissingIdCard() {
  return (
    <Card role="alert" className="border-danger/30">
      <CardHeader>
        <h1 className="text-base font-semibold leading-tight tracking-tight">
          Analiz kimliği bulunamadı
        </h1>
        <CardDescription>
          Öneriler sayfası yalnızca tamamlanmış bir analizin bağlantısıyla açılır.
        </CardDescription>
      </CardHeader>
      <CardFooter className="flex-wrap">
        <Button asChild>
          <Link to={ROUTES.analysis}>Yeni analiz başlat</Link>
        </Button>
        <Button asChild variant="outline">
          <Link to={ROUTES.home}>Ana sayfaya dön</Link>
        </Button>
      </CardFooter>
    </Card>
  )
}

/* ------------------------------------------------------------- summary card */

function SummaryCard({ result }: { result: AnalysisResult }) {
  const bundle = result.recommendations
  const counts: Record<RecommendationPriority, number> = {
    critical: bundle.critical_count,
    important: bundle.important_count,
    optional: bundle.optional_count,
  }

  return (
    <Card data-testid="recommendation-summary">
      <CardHeader>
        <CardTitle as="h2">Öneri özeti</CardTitle>
        <CardDescription>
          {bundle.items.length} öneri,{' '}
          {matchLevelLabel(result.score.match_level).toLocaleLowerCase('tr-TR')} bandındaki{' '}
          {formatScore(result.overall_score)} / 100 puanlık analizden üretildi. Her madde, ilanın
          somut bir beklentisine dayanır.
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-5">
        <ul className="grid gap-3 sm:grid-cols-3">
          {PRIORITY_SEQUENCE.map((priority) => {
            const presentation = PRIORITY_PRESENTATION[priority]
            return (
              <li key={priority} className="rounded-lg border border-border p-4">
                <div className="flex items-center justify-between gap-2">
                  <Badge variant={presentation.variant}>
                    <presentation.Icon aria-hidden="true" />
                    {priorityLabel(priority)}
                  </Badge>
                  <span className="text-2xl font-semibold tabular-nums">{counts[priority]}</span>
                </div>
                <p className="mt-2 text-xs leading-relaxed text-muted-foreground">
                  {presentation.description}
                </p>
              </li>
            )
          })}
        </ul>

        <div className="flex items-start gap-2.5 rounded-lg border border-success/25 bg-success-soft p-3">
          <ShieldCheck className="mt-0.5 size-5 shrink-0 text-success" aria-hidden="true" />
          <p className="text-xs leading-relaxed text-navy-700">
            Öneri motoru, sahip olmadığınız bir beceriyi CV’ye eklemenizi asla önermez. Eksik
            yetkinlikler için öğrenme ve gerçek bir projeyle kanıtlama yolunu; mevcut ama görünmeyen
            yetkinlikler için ise ifade ve yerleşim düzeltmesini önerir.
          </p>
        </div>
      </CardContent>
    </Card>
  )
}

/* -------------------------------------------------------------------- page */

export function RecommendationsPage() {
  usePageTitle('Öneriler')
  const { analysisId } = useParams<{ analysisId: string }>()
  const query = useAnalysisResult(analysisId)
  const [filter, setFilter] = useState<RecommendationFilter>('all')

  if (!analysisId) {
    return (
      <PageShell>
        <MissingIdCard />
      </PageShell>
    )
  }

  if (query.isPending) {
    return (
      <PageShell>
        <RecommendationsSkeleton />
      </PageShell>
    )
  }

  if (query.isError) {
    const notReady = query.error.code === 'ANALYSIS_NOT_READY'
    return (
      <PageShell>
        <AnalysisErrorCard
          error={query.error}
          onRetry={() => {
            void query.refetch()
          }}
        />
        <div className="flex flex-wrap gap-3">
          {notReady && (
            <Button asChild>
              <Link to={ROUTES.progress(analysisId)}>Analiz durumuna dön</Link>
            </Button>
          )}
          <Button asChild variant="outline">
            <Link to={ROUTES.analysis}>Yeni analiz başlat</Link>
          </Button>
        </div>
      </PageShell>
    )
  }

  const result = query.data

  return (
    <PageShell>
      <header className="space-y-2">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">
          Öneriler
        </p>
        <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">
          CV’yi bu ilana göre nasıl güçlendirirsiniz?
        </h1>
        <p className="max-w-3xl text-sm leading-relaxed text-muted-foreground">
          Aşağıdaki maddeler, skorun düşük çıktığı bileşenlerden ve karşılanmayan ilan
          gereksinimlerinden türetilmiştir. Hiçbiri genel kariyer tavsiyesi değildir.
        </p>
        <p>
          <Button asChild variant="link" size="sm" className="h-auto p-0">
            <Link to={ROUTES.results(result.analysis_id)}>
              Skor özetine dön
              <ArrowRight aria-hidden="true" />
            </Link>
          </Button>
        </p>
      </header>

      <div className="animate-fade-up space-y-10">
        <SummaryCard result={result} />

        <RecommendationList
          bundle={result.recommendations}
          filter={filter}
          onFilterChange={setFilter}
        />

        <Alert variant="info" title="Önerileri nasıl okumalı?">
          <p>
            Öneriler bir işe alım değerlendirmesi değildir ve uygulanmaları bir görüşme garantisi
            vermez. Her madde, yalnızca bu ilan metnine göre ölçülen eksikliği kapatmayı hedefler;
            başka bir ilan için sıralama da içerik de değişir.
          </p>
        </Alert>

        <section
          className="flex flex-wrap items-center gap-3 border-t border-border pt-8"
          aria-label="Sonraki adımlar"
        >
          <Button asChild variant="outline">
            <Link to={ROUTES.comparison(result.analysis_id)}>Yetkinlik karşılaştırması</Link>
          </Button>
          <Button asChild variant="ghost">
            <Link to={ROUTES.analysis}>Yeni analiz</Link>
          </Button>
        </section>
      </div>
    </PageShell>
  )
}

export default RecommendationsPage
