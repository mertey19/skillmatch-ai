import { ArrowLeft, CircleSlash, SearchX } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { AnalysisErrorCard } from '@/components/analysis/AnalysisErrorCard'
import { StageTimeline } from '@/components/analysis/StageTimeline'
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
import { Progress } from '@/components/ui/progress'
import { useAnalysisStatus, useDeleteAnalysis } from '@/features/analysis/hooks/use-analysis'
import { usePageTitle } from '@/hooks/use-page-title'
import { ROUTES, STATUS_POLL_TIMEOUT_MS } from '@/lib/constants'
import { formatDateTime, formatPercent, stageLabel } from '@/lib/formatters'
import type { ErrorDetail } from '@/types/api'

/**
 * Client-side give-up condition. It is not a server error, so it carries no
 * request id — the card renders the code and the hint only.
 */
const TIMEOUT_ERROR: ErrorDetail = {
  code: 'ANALYSIS_TIMEOUT',
  message:
    'Analiz beklenen süre içinde tamamlanmadı, bu yüzden durum sorgulaması durduruldu. ' +
    'Analiz sunucuda hâlâ sürüyor olabilir.',
  details: null,
  request_id: '',
}

function PageShell({ children }: { children: ReactNode }) {
  return (
    <div className="container max-w-4xl py-10 sm:py-14">
      <header className="max-w-2xl">
        <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">Analiz sürüyor</h1>
        <p className="mt-3 text-base leading-relaxed text-muted-foreground">
          Belgeleriniz işlem hattından geçiyor. Aşağıdaki aşamalar sunucunun bildirdiği gerçek
          durumu gösterir; bu sayfada simüle edilen bir ilerleme yoktur.
        </p>
      </header>
      <div className="mt-8 space-y-6">{children}</div>
    </div>
  )
}

export default function ProgressPage() {
  usePageTitle('Analiz durumu')

  const { analysisId } = useParams<{ analysisId: string }>()
  const navigate = useNavigate()
  const [pollTimedOut, setPollTimedOut] = useState(false)

  const statusQuery = useAnalysisStatus(analysisId, { enabled: !pollTimedOut })
  const deleteAnalysis = useDeleteAnalysis()

  const status = statusQuery.data
  const stage = status?.stage

  useEffect(() => {
    if (!analysisId) return undefined
    const timer = window.setTimeout(() => setPollTimedOut(true), STATUS_POLL_TIMEOUT_MS)
    return () => window.clearTimeout(timer)
  }, [analysisId])

  useEffect(() => {
    if (!analysisId || stage !== 'completed') return
    void navigate(ROUTES.results(analysisId), { replace: true })
  }, [analysisId, navigate, stage])

  if (!analysisId) {
    return (
      <div className="container flex min-h-[50vh] max-w-2xl items-center py-14">
        <Card className="w-full">
          <CardHeader className="items-start">
            <span className="grid size-11 place-items-center rounded-lg bg-muted text-muted-foreground">
              <SearchX className="size-5" aria-hidden="true" />
            </span>
            <h1 className="text-xl font-semibold leading-tight tracking-tight">
              Analiz kimliği bulunamadı
            </h1>
            <CardDescription>
              Bu adres bir analiz kimliği içermiyor. Bağlantı eksik kopyalanmış olabilir.
            </CardDescription>
          </CardHeader>
          <CardFooter>
            <Button asChild>
              <Link to={ROUTES.analysis}>Yeni analiz başlat</Link>
            </Button>
          </CardFooter>
        </Card>
      </div>
    )
  }

  const cancelAnalysis = () => {
    deleteAnalysis.mutate(analysisId, {
      onSettled: () => {
        void navigate(ROUTES.analysis)
      },
    })
  }

  const cancelButton = (
    <Button
      type="button"
      variant="outline"
      loading={deleteAnalysis.isPending}
      onClick={cancelAnalysis}
      data-testid="cancel-analysis"
    >
      {!deleteAnalysis.isPending && <CircleSlash aria-hidden="true" />}
      İptal et ve geri dön
    </Button>
  )

  if (statusQuery.error) {
    return (
      <PageShell>
        <AnalysisErrorCard error={statusQuery.error} onRetry={() => void statusQuery.refetch()} />
        <Button asChild variant="outline">
          <Link to={ROUTES.analysis}>
            <ArrowLeft aria-hidden="true" />
            Yeni analiz başlat
          </Link>
        </Button>
      </PageShell>
    )
  }

  if (pollTimedOut && status?.is_terminal !== true) {
    return (
      <PageShell>
        <AnalysisErrorCard
          error={TIMEOUT_ERROR}
          onRetry={() => {
            setPollTimedOut(false)
            void statusQuery.refetch()
          }}
        />
        {cancelButton}
      </PageShell>
    )
  }

  if (status?.stage === 'failed') {
    return (
      <PageShell>
        {status.error ? (
          <AnalysisErrorCard error={status.error} />
        ) : (
          <Alert variant="danger" title="Analiz başarısız oldu">
            <p>
              Sunucu analizi başarısız olarak işaretledi ancak ayrıntı döndürmedi. Belgelerinizi
              kontrol edip yeni bir analiz başlatabilirsiniz.
            </p>
          </Alert>
        )}
        <Button asChild>
          <Link to={ROUTES.analysis}>
            <ArrowLeft aria-hidden="true" />
            Yeni analiz başlat
          </Link>
        </Button>
      </PageShell>
    )
  }

  if (!status) {
    return (
      <PageShell>
        <Card className="p-5 sm:p-6">
          <Skeleton className="h-4 w-40" />
          <Skeleton className="mt-4 h-2 w-full" />
          <div className="mt-8 space-y-4">
            <Skeleton className="h-8 w-full" />
            <Skeleton className="h-8 w-full" />
            <Skeleton className="h-8 w-3/4" />
          </div>
        </Card>
        <p role="status" className="text-sm text-muted-foreground">
          Analiz durumu alınıyor…
        </p>
      </PageShell>
    )
  }

  const percent = Math.round(Math.min(1, Math.max(0, status.progress)) * 100)

  return (
    <PageShell>
      <Card data-testid="progress-card">
        <CardHeader>
          <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
            <CardTitle as="h2" className="text-lg">
              {stageLabel(status.stage)}
            </CardTitle>
            <span className="text-sm font-medium tabular-nums text-muted-foreground">
              {formatPercent(status.progress)}
            </span>
          </div>
          <CardDescription>
            Aşamalar sırayla ilerler; her adım sunucudan gelen durum bilgisiyle güncellenir.
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-8">
          <Progress
            value={percent}
            aria-label="Analiz ilerlemesi"
            data-testid="analysis-progress"
          />
          <StageTimeline stage={status.stage} progress={status.progress} />
        </CardContent>

        <CardFooter className="flex-wrap gap-3">
          {cancelButton}
          <span className="text-xs leading-relaxed text-muted-foreground">
            İptal ettiğinizde bu analiz ve ilgili geçici veriler sunucudan silinir.
          </span>
        </CardFooter>
      </Card>

      <dl className="grid gap-x-8 gap-y-2 text-xs text-muted-foreground sm:grid-cols-3">
        <div className="flex flex-wrap gap-1.5">
          <dt>Analiz kimliği:</dt>
          <dd className="font-mono">{analysisId}</dd>
        </div>
        <div className="flex flex-wrap gap-1.5">
          <dt>Başlangıç:</dt>
          <dd>{formatDateTime(status.started_at)}</dd>
        </div>
        <div className="flex flex-wrap gap-1.5">
          <dt>Sonuçların geçerlilik sonu:</dt>
          <dd>{formatDateTime(status.expires_at)}</dd>
        </div>
      </dl>
    </PageShell>
  )
}

export { ProgressPage }
