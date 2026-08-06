import { ArrowRight, CheckCircle2, CircleHelp, Sparkles, XCircle } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link, useParams } from 'react-router-dom'

import { AnalysisErrorCard } from '@/components/analysis/AnalysisErrorCard'
import { ConfidenceDistributionChart } from '@/components/charts/ConfidenceDistributionChart'
import { SkillComparisonTable } from '@/components/skills/SkillComparisonTable'
import { SkillGroup } from '@/components/skills/SkillGroup'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Progress } from '@/components/ui/progress'
import { Alert, Skeleton } from '@/components/ui/primitives'
import { useAnalysisResult } from '@/features/analysis/hooks/use-analysis'
import { usePageTitle } from '@/hooks/use-page-title'
import { ROUTES } from '@/lib/constants'
import { formatConfidence, formatPercent, formatScore } from '@/lib/formatters'
import type { AnalysisResult, KeywordCoverageResult, SkillMatch } from '@/types/api'

/* ------------------------------------------------------------ keyword split */

interface KeywordSplit {
  covered: string[]
  missing: string[]
  /** Terms the coverage step did not classify either way. */
  unevaluated: string[]
}

function normaliseKeyword(value: string): string {
  return value.trim().toLocaleLowerCase('tr-TR')
}

/**
 * Classify the posting's domain keywords with the coverage result the backend
 * already produced. Nothing is re-decided here: a term is "covered" only if the
 * keyword matcher listed it as covered.
 */
function splitDomainKeywords(
  domainKeywords: string[],
  coverage: KeywordCoverageResult,
): KeywordSplit {
  const covered = new Set(coverage.covered_keywords.map(normaliseKeyword))
  const missing = new Set(coverage.missing_keywords.map(normaliseKeyword))

  const split: KeywordSplit = { covered: [], missing: [], unevaluated: [] }
  for (const keyword of domainKeywords) {
    const key = normaliseKeyword(keyword)
    if (covered.has(key)) split.covered.push(keyword)
    else if (missing.has(key)) split.missing.push(keyword)
    else split.unevaluated.push(keyword)
  }
  return split
}

/** Every comparison row, in the same order the table renders them. */
function allMatches(result: AnalysisResult): SkillMatch[] {
  const { skills } = result
  return [
    ...skills.matched_required,
    ...skills.partial_required,
    ...skills.missing_required,
    ...skills.matched_preferred,
    ...skills.partial_preferred,
    ...skills.missing_preferred,
    ...skills.additional_cv_skills,
  ]
}

/* ------------------------------------------------------------------ shells */

function PageShell({ children }: { children: ReactNode }) {
  return <div className="container space-y-8 py-10 sm:py-14">{children}</div>
}

function ComparisonSkeleton() {
  return (
    <div className="space-y-8" role="status" aria-label="Karşılaştırma yükleniyor">
      <Skeleton className="h-80 w-full rounded-lg" />
      <div className="grid gap-6 sm:grid-cols-2 xl:grid-cols-3">
        <Skeleton className="h-44" />
        <Skeleton className="h-44" />
        <Skeleton className="h-44" />
        <Skeleton className="h-44" />
        <Skeleton className="h-44" />
        <Skeleton className="h-44" />
      </div>
      <span className="sr-only">Yetkinlik karşılaştırması yükleniyor…</span>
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
          Karşılaştırma sayfası yalnızca tamamlanmış bir analizin bağlantısıyla açılır.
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

/* -------------------------------------------------------------- keywords */

function KeywordList({
  id,
  title,
  keywords,
  variant,
  icon,
  emptyText,
}: {
  id: string
  title: string
  keywords: string[]
  variant: 'success' | 'danger' | 'muted'
  icon: ReactNode
  emptyText: string
}) {
  return (
    <div className="space-y-2">
      <h3 id={id} className="flex items-center gap-2 text-sm font-semibold">
        {icon}
        {title}
        <span className="tabular-nums text-muted-foreground">({keywords.length})</span>
      </h3>
      {keywords.length === 0 ? (
        <p className="text-sm text-muted-foreground">{emptyText}</p>
      ) : (
        <ul className="flex flex-wrap gap-2" aria-labelledby={id}>
          {keywords.map((keyword) => (
            <li key={keyword}>
              <Badge variant={variant} className="max-w-full">
                <span className="truncate">{keyword}</span>
              </Badge>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function DomainKeywordCard({ result }: { result: AnalysisResult }) {
  const split = splitDomainKeywords(result.job.domain_keywords, result.keywords)
  const { keywords } = result

  return (
    <Card data-testid="domain-keyword-card">
      <CardHeader>
        <CardTitle as="h2">İlana özgü terimler</CardTitle>
        <CardDescription>
          İlandan çıkarılan, beceri sayılmayan alan terimlerinin CV’de geçip geçmediği. Kapsama
          oranı {formatPercent(keywords.coverage_ratio)}, bileşen puanı{' '}
          {formatScore(keywords.score)} / 100, güven {formatConfidence(keywords.confidence)}.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-6">
        <Progress
          value={keywords.coverage_ratio * 100}
          indicatorClassName="bg-success"
          aria-label={`Anahtar kelime kapsama oranı: ${formatPercent(keywords.coverage_ratio)}`}
        />

        {result.job.domain_keywords.length === 0 ? (
          <Alert variant="muted" title="İlanda alan terimi tespit edilemedi">
            <p>
              İlan metninden role özgü terim çıkarılamadığı için bu bileşen puanlamaya dahil
              edilmedi.
            </p>
          </Alert>
        ) : (
          <div className="grid gap-6 md:grid-cols-2">
            <KeywordList
              id="keywords-covered"
              title="CV’de karşılığı bulunanlar"
              keywords={split.covered}
              variant="success"
              icon={<CheckCircle2 className="size-4 shrink-0 text-success" aria-hidden="true" />}
              emptyText="İlandaki terimlerden hiçbiri CV’de tespit edilemedi."
            />
            <KeywordList
              id="keywords-missing"
              title="CV’de bulunamayanlar"
              keywords={split.missing}
              variant="danger"
              icon={<XCircle className="size-4 shrink-0 text-danger" aria-hidden="true" />}
              emptyText="İlandaki terimlerin tamamı CV’de geçiyor."
            />
          </div>
        )}

        {split.unevaluated.length > 0 && (
          <KeywordList
            id="keywords-unevaluated"
            title="Kapsama hesabına girmeyen terimler"
            keywords={split.unevaluated}
            variant="muted"
            icon={
              <CircleHelp className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
            }
            emptyText="Kapsama hesabının dışında kalan terim yok."
          />
        )}
      </CardContent>
    </Card>
  )
}

/* -------------------------------------------------------------- main body */

function ComparisonBody({ result }: { result: AnalysisResult }) {
  const { skills } = result
  const partialMatches = [...skills.partial_required, ...skills.partial_preferred]
  const matches = allMatches(result)

  return (
    <div className="animate-fade-up space-y-10">
      <SkillComparisonTable report={result.skills} />

      <section className="space-y-4" aria-labelledby="skill-groups-title">
        <div className="space-y-1">
          <h2 id="skill-groups-title" className="text-xl font-semibold">
            Yetkinlikler gruplar hâlinde
          </h2>
          <p className="text-sm text-muted-foreground">
            Her rozetin üzerine gelerek eşleşmenin türünü, güvenini ve CV’deki kanıt alıntısını
            görebilirsiniz.
          </p>
        </div>

        <div className="grid gap-6 md:grid-cols-2 xl:grid-cols-3">
          <SkillGroup
            title="Eşleşen zorunlu yetkinlikler"
            description="İlanın zorunlu tuttuğu ve CV’de kanıtıyla bulunan yetkinlikler."
            matches={skills.matched_required}
            tone="success"
            emptyText="İlanın zorunlu yetkinliklerinden hiçbiri CV’de tam olarak eşleşmedi."
          />
          <SkillGroup
            title="Eksik zorunlu yetkinlikler"
            description="Puanı en çok etkileyen grup: ilan istiyor, CV’de bulunamadı."
            matches={skills.missing_required}
            tone="danger"
            emptyText="Zorunlu yetkinliklerin tamamı karşılanıyor."
          />
          <SkillGroup
            title="Kısmi eşleşmeler"
            description="Yakın ama tam kabul eşiğinin altında kalan eşleşmeler; yarım ağırlıkla sayılır."
            matches={partialMatches}
            tone="warning"
            emptyText="Kısmi eşleşme bulunmuyor."
          />
          <SkillGroup
            title="Eşleşen tercih edilen yetkinlikler"
            description="İlanın “artı olur” dediği ve CV’de bulunan yetkinlikler."
            matches={skills.matched_preferred}
            tone="success"
            emptyText="Tercih edilen yetkinliklerden eşleşen bulunamadı."
          />
          <SkillGroup
            title="Eksik tercih edilen yetkinlikler"
            description="Zorunlu değil; kapatıldığında puanı yükseltebilecek yetkinlikler."
            matches={skills.missing_preferred}
            tone="warning"
            emptyText="Tercih edilen yetkinliklerin tamamı karşılanıyor."
          />
          <SkillGroup
            title="CV’deki ek güçlü yönler"
            description="İlanda istenmeyen, bu nedenle puanı etkilemeyen ama CV’de tespit edilen yetkinlikler."
            matches={skills.additional_cv_skills}
            tone="info"
            emptyText="İlan dışında ek bir yetkinlik tespit edilemedi."
          />
        </div>
      </section>

      <DomainKeywordCard result={result} />

      <section aria-labelledby="confidence-distribution-title">
        <Card>
          <CardHeader>
            <CardTitle as="h2" id="confidence-distribution-title">
              Eşleşme güveninin dağılımı
            </CardTitle>
            <CardDescription>
              Yukarıdaki tablodaki {matches.length} karşılaştırmanın ölçülen güven değerlerine göre
              dağılımı. Dağılım düşük aralıklarda yoğunlaşıyorsa skoru daha temkinli okumak gerekir.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ConfidenceDistributionChart matches={matches} />
          </CardContent>
        </Card>
      </section>

      <section
        className="flex flex-wrap items-center gap-3 border-t border-border pt-8"
        aria-label="Sonraki adımlar"
      >
        <Button asChild>
          <Link to={ROUTES.recommendations(result.analysis_id)}>
            <Sparkles aria-hidden="true" />
            Önerileri görüntüle
          </Link>
        </Button>
        <Button asChild variant="outline">
          <Link to={ROUTES.results(result.analysis_id)}>Skor özetine dön</Link>
        </Button>
        <Button asChild variant="ghost">
          <Link to={ROUTES.analysis}>Yeni analiz</Link>
        </Button>
      </section>
    </div>
  )
}

/* -------------------------------------------------------------------- page */

export function ComparisonPage() {
  usePageTitle('Yetkinlik karşılaştırması')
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
        <ComparisonSkeleton />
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
          Yetkinlik karşılaştırması
        </p>
        <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">
          İlan ne istiyor, CV ne gösteriyor?
        </h1>
        <p className="max-w-3xl text-sm leading-relaxed text-muted-foreground">
          İlandan çıkarılan {result.skills.required_total} zorunlu ve{' '}
          {result.skills.preferred_total} tercih edilen yetkinliğin CV’deki karşılığı, eşleşmenin
          hangi teknikle kurulduğu ve ölçülen güven değeri.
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

      <ComparisonBody result={result} />
    </PageShell>
  )
}

export default ComparisonPage
