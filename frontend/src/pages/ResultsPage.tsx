import type { ReactNode } from 'react'
import { Link, useParams } from 'react-router-dom'

import { AnalysisErrorCard } from '@/components/analysis/AnalysisErrorCard'
import { AnalysisMetaPanel } from '@/components/analysis/AnalysisMetaPanel'
import { ExplanationPanel } from '@/components/analysis/ExplanationPanel'
import { ReportDownloadButtons } from '@/components/analysis/ReportDownloadButtons'
import { QuickStatsGrid } from '@/components/analysis/results/QuickStatsGrid'
import { ResultsCharts } from '@/components/analysis/results/ResultsCharts'
import { ResultsHeader } from '@/components/analysis/results/ResultsHeader'
import { ResultsNavigation } from '@/components/analysis/results/ResultsNavigation'
import { ScoreBreakdownGrid } from '@/components/analysis/results/ScoreBreakdownGrid'
import { ScoreHeroCard } from '@/components/analysis/ScoreHeroCard'
import { Button } from '@/components/ui/button'
import { Card, CardDescription, CardFooter, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/primitives'
import { useAnalysisResult } from '@/features/analysis/hooks/use-analysis'
import { usePageTitle } from '@/hooks/use-page-title'
import { ROUTES } from '@/lib/constants'

function PageShell({ children }: { children: ReactNode }) {
  return <div className="container space-y-8 py-10 sm:py-14">{children}</div>
}

function ResultsSkeleton() {
  return (
    <div className="space-y-8" role="status" aria-label="Analiz sonucu yükleniyor">
      <Skeleton className="h-64 w-full rounded-lg" />
      <div className="flex flex-wrap gap-3">
        <Skeleton className="h-10 w-44" />
        <Skeleton className="h-10 w-44" />
      </div>
      <div className="grid gap-6 sm:grid-cols-2 xl:grid-cols-3">
        <Skeleton className="h-48" />
        <Skeleton className="h-48" />
        <Skeleton className="h-48" />
        <Skeleton className="h-48" />
        <Skeleton className="h-48" />
        <Skeleton className="h-48" />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Skeleton className="h-80" />
        <Skeleton className="h-80" />
      </div>
      <span className="sr-only">Sonuçlar yükleniyor…</span>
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
          Adreste geçerli bir analiz kimliği yok. Sonuç sayfası yalnızca tamamlanmış bir analizin
          bağlantısıyla açılır.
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

export function ResultsPage() {
  usePageTitle('Analiz sonucu')
  const { analysisId } = useParams<{ analysisId: string }>()
  const query = useAnalysisResult(analysisId)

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
        <ResultsSkeleton />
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
      <ResultsHeader confidenceLevel={result.confidence_level} />

      <div className="animate-fade-up space-y-10">
        <ScoreHeroCard result={result} />

        <ReportDownloadButtons analysisId={result.analysis_id} />

        <ScoreBreakdownGrid
          subScores={result.score.sub_scores}
          missingComponents={result.score.components_without_data}
        />

        <ResultsCharts
          analysisId={result.analysis_id}
          subScores={result.score.sub_scores}
          skills={result.skills}
        />

        <QuickStatsGrid
          analysisId={result.analysis_id}
          experience={result.experience}
          education={result.education}
          keywords={result.keywords}
          projects={result.projects}
        />

        <ExplanationPanel explanation={result.explanation} />

        <AnalysisMetaPanel metadata={result.metadata} />

        <ResultsNavigation analysisId={result.analysis_id} />
      </div>
    </PageShell>
  )
}

export default ResultsPage
