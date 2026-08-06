import {
  ArrowRight,
  BriefcaseBusiness,
  CheckCircle2,
  CircleHelp,
  FolderGit2,
  GraduationCap,
  Info,
  ListChecks,
  Sparkles,
  TriangleAlert,
  XCircle,
  type LucideIcon,
} from 'lucide-react'
import type { ReactNode } from 'react'
import { Link, useParams } from 'react-router-dom'

import { AnalysisErrorCard } from '@/components/analysis/AnalysisErrorCard'
import { AnalysisMetaPanel } from '@/components/analysis/AnalysisMetaPanel'
import { ExplanationPanel } from '@/components/analysis/ExplanationPanel'
import { ReportDownloadButtons } from '@/components/analysis/ReportDownloadButtons'
import { ScoreHeroCard } from '@/components/analysis/ScoreHeroCard'
import { SubScoreCard } from '@/components/analysis/SubScoreCard'
import { ExperienceComparisonChart } from '@/components/charts/ExperienceComparisonChart'
import { SkillCoverageChart } from '@/components/charts/SkillCoverageChart'
import { SubScoreBars } from '@/components/charts/SubScoreBars'
import { SubScoreRadar } from '@/components/charts/SubScoreRadar'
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
import { Progress } from '@/components/ui/progress'
import { Alert, Skeleton } from '@/components/ui/primitives'
import { useAnalysisResult } from '@/features/analysis/hooks/use-analysis'
import { usePageTitle } from '@/hooks/use-page-title'
import { ROUTES } from '@/lib/constants'
import {
  componentLabel,
  confidenceLabel,
  educationVerdictLabel,
  experienceVerdictLabel,
  formatConfidence,
  formatDuration,
  formatPercent,
  formatScore,
  formatYears,
} from '@/lib/formatters'
import type {
  AnalysisResult,
  EducationFitVerdict,
  EducationMatchResult,
  ExperienceFitVerdict,
  ExperienceMatchResult,
  KeywordCoverageResult,
  ProjectRelevanceResult,
} from '@/types/api'

const NOT_DETECTED = 'Tespit edilemedi'
const NOT_IN_POSTING = 'İlanda belirtilmemiş'

interface VerdictTone {
  variant: NonNullable<BadgeProps['variant']>
  Icon: LucideIcon
}

/** Colour is always paired with the verdict text and an icon. */
const EXPERIENCE_VERDICT_TONES: Record<ExperienceFitVerdict, VerdictTone> = {
  exceeds: { variant: 'success', Icon: CheckCircle2 },
  meets: { variant: 'success', Icon: CheckCircle2 },
  partial: { variant: 'warning', Icon: TriangleAlert },
  insufficient: { variant: 'danger', Icon: XCircle },
  not_required: { variant: 'muted', Icon: Info },
  undetermined: { variant: 'muted', Icon: CircleHelp },
}

const EDUCATION_VERDICT_TONES: Record<EducationFitVerdict, VerdictTone> = {
  meets: { variant: 'success', Icon: CheckCircle2 },
  in_progress: { variant: 'info', Icon: Info },
  partial: { variant: 'warning', Icon: TriangleAlert },
  insufficient: { variant: 'danger', Icon: XCircle },
  not_required: { variant: 'muted', Icon: Info },
  undetermined: { variant: 'muted', Icon: CircleHelp },
}

/* ------------------------------------------------------------------ shells */

function PageShell({ children }: { children: ReactNode }) {
  return <div className="container space-y-8 py-10 sm:py-14">{children}</div>
}

interface StatRow {
  term: string
  value: string
}

function StatList({ rows }: { rows: StatRow[] }) {
  return (
    <dl className="grid gap-x-6 gap-y-2 sm:grid-cols-2">
      {rows.map((row) => (
        <div key={row.term} className="min-w-0">
          <dt className="text-xs uppercase tracking-wide text-muted-foreground">{row.term}</dt>
          <dd className="text-sm font-medium">{row.value}</dd>
        </div>
      ))}
    </dl>
  )
}

function StatCard({
  id,
  title,
  description,
  Icon,
  badge,
  children,
}: {
  id: string
  title: string
  description: string
  Icon: LucideIcon
  badge?: { label: string; tone: VerdictTone }
  children: ReactNode
}) {
  return (
    <Card className="h-full" data-testid={`result-stat-${id}`}>
      <CardHeader>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1.5">
            <CardTitle as="h3" className="flex items-center gap-2">
              <Icon className="size-4 shrink-0 text-primary" aria-hidden="true" />
              {title}
            </CardTitle>
            <CardDescription>{description}</CardDescription>
          </div>
          {badge && (
            <Badge variant={badge.tone.variant}>
              <badge.tone.Icon aria-hidden="true" />
              {badge.label}
            </Badge>
          )}
        </div>
      </CardHeader>
      <CardContent className="space-y-4">{children}</CardContent>
    </Card>
  )
}

/* ------------------------------------------------------------- stat cards */

function ExperienceCard({ experience }: { experience: ExperienceMatchResult }) {
  const rows: StatRow[] = [
    {
      term: 'İlan beklentisi',
      value:
        experience.required_years === null
          ? NOT_IN_POSTING
          : formatYears(experience.required_years),
    },
    {
      term: 'CV’de tespit edilen',
      value:
        experience.detected_years === null ? NOT_DETECTED : formatYears(experience.detected_years),
    },
    { term: 'Toplam süre', value: formatDuration(experience.detected_months) },
    { term: 'Staj süresi', value: formatDuration(experience.internship_months) },
    { term: 'Bileşen puanı', value: `${formatScore(experience.score)} / 100` },
    { term: 'Güven', value: formatConfidence(experience.confidence) },
  ]

  return (
    <StatCard
      id="experience"
      title="Deneyim uyumu"
      description="İlanın istediği süre ile CV’den çıkarılan süre karşılaştırması."
      Icon={BriefcaseBusiness}
      badge={{
        label: experienceVerdictLabel(experience.verdict),
        tone: EXPERIENCE_VERDICT_TONES[experience.verdict],
      }}
    >
      <StatList rows={rows} />
      <ExperienceComparisonChart experience={experience} />
      <p className="text-sm leading-relaxed text-muted-foreground">{experience.explanation}</p>
    </StatCard>
  )
}

function EducationCard({ education }: { education: EducationMatchResult }) {
  const fieldMatchValue =
    education.field_match === null
      ? 'Değerlendirilemedi'
      : education.field_match
        ? 'Alan eşleşiyor'
        : 'Alan eşleşmiyor'

  const rows: StatRow[] = [
    { term: 'İlanın istediği seviye', value: education.required_level ?? NOT_IN_POSTING },
    { term: 'CV’de tespit edilen seviye', value: education.detected_level ?? NOT_DETECTED },
    { term: 'Alan uyumu', value: fieldMatchValue },
    {
      term: 'Eşleşen alanlar',
      value:
        education.matched_fields.length > 0 ? education.matched_fields.join(', ') : NOT_DETECTED,
    },
    {
      term: 'Öğrenim durumu',
      value: education.is_ongoing ? 'Devam eden öğrenim var' : 'Devam eden öğrenim tespit edilmedi',
    },
    { term: 'Bileşen puanı', value: `${formatScore(education.score)} / 100` },
    { term: 'Güven', value: formatConfidence(education.confidence) },
  ]

  return (
    <StatCard
      id="education"
      title="Eğitim uyumu"
      description="Yalnızca ilanın eğitim gereksinimi üzerinden; okul adı ve sıralama kullanılmaz."
      Icon={GraduationCap}
      badge={{
        label: educationVerdictLabel(education.verdict),
        tone: EDUCATION_VERDICT_TONES[education.verdict],
      }}
    >
      <StatList rows={rows} />
      <p className="text-sm leading-relaxed text-muted-foreground">{education.explanation}</p>
    </StatCard>
  )
}

function KeywordCard({
  keywords,
  analysisId,
}: {
  keywords: KeywordCoverageResult
  analysisId: string
}) {
  const total = keywords.covered_keywords.length + keywords.missing_keywords.length
  const rows: StatRow[] = [
    { term: 'CV’de geçen terim', value: `${keywords.covered_keywords.length}` },
    { term: 'CV’de geçmeyen terim', value: `${keywords.missing_keywords.length}` },
    { term: 'Toplam terim', value: `${total}` },
    { term: 'Bileşen puanı', value: `${formatScore(keywords.score)} / 100` },
    { term: 'Güven', value: formatConfidence(keywords.confidence) },
  ]

  return (
    <StatCard
      id="keywords"
      title="Anahtar kelime kapsamı"
      description="İlana özgü, beceri olmayan terimlerin CV’de doğal biçimde geçme oranı."
      Icon={ListChecks}
    >
      <div className="space-y-2">
        <div className="flex items-baseline justify-between gap-3">
          <span className="text-sm text-muted-foreground">Kapsama oranı</span>
          <span className="text-lg font-semibold tabular-nums">
            {formatPercent(keywords.coverage_ratio)}
          </span>
        </div>
        <Progress
          value={keywords.coverage_ratio * 100}
          aria-label={`Anahtar kelime kapsama oranı: ${formatPercent(keywords.coverage_ratio)}`}
        />
      </div>
      <StatList rows={rows} />
      <Button asChild variant="link" size="sm" className="h-auto p-0">
        <Link to={ROUTES.comparison(analysisId)}>
          Terimlerin tam listesini karşılaştırma sayfasında görün
          <ArrowRight aria-hidden="true" />
        </Link>
      </Button>
    </StatCard>
  )
}

function ProjectCard({ projects }: { projects: ProjectRelevanceResult }) {
  if (!projects.has_projects) {
    return (
      <StatCard
        id="projects"
        title="Proje uygunluğu"
        description="CV’deki projelerin ilan sorumluluklarıyla örtüşmesi."
        Icon={FolderGit2}
      >
        <Alert variant="muted" title="CV’de proje bölümü tespit edilemedi">
          <p>
            Proje bölümü bulunamadığı için bu bileşen puanlamaya dahil edilmedi; ağırlığı veri
            bulunan bileşenlere dağıtıldı. Sıfır puan verilmedi.
          </p>
        </Alert>
      </StatCard>
    )
  }

  const rows: StatRow[] = [
    {
      term: 'En yüksek benzerlik',
      value:
        projects.best_similarity === null ? NOT_DETECTED : formatPercent(projects.best_similarity),
    },
    { term: 'Teknoloji örtüşmesi', value: formatPercent(projects.technology_overlap_ratio) },
    { term: 'Değerlendirilen proje', value: `${projects.items.length}` },
    { term: 'Bileşen puanı', value: `${formatScore(projects.score)} / 100` },
    { term: 'Güven', value: formatConfidence(projects.confidence) },
  ]

  return (
    <StatCard
      id="projects"
      title="Proje uygunluğu"
      description="CV’deki projelerin ilan sorumluluklarıyla örtüşmesi."
      Icon={FolderGit2}
    >
      <StatList rows={rows} />
      {projects.items.length > 0 && (
        <ul className="space-y-2">
          {projects.items.map((item, index) => (
            <li
              key={`${item.project_name ?? 'proje'}-${index}`}
              className="rounded-lg border border-border p-3"
            >
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <p className="text-sm font-medium">{item.project_name ?? 'Adı tespit edilemedi'}</p>
                <span className="text-xs tabular-nums text-muted-foreground">
                  Benzerlik {formatPercent(item.similarity)}
                </span>
              </div>
              <p className="mt-1 text-xs text-muted-foreground">
                {item.shared_technologies.length > 0
                  ? `Ortak teknolojiler: ${item.shared_technologies.join(', ')}`
                  : 'İlanla ortak teknoloji tespit edilemedi'}
              </p>
              {item.has_quantified_outcome && (
                <Badge variant="success" size="sm" className="mt-2">
                  <CheckCircle2 aria-hidden="true" />
                  Ölçülebilir sonuç içeriyor
                </Badge>
              )}
            </li>
          ))}
        </ul>
      )}
    </StatCard>
  )
}

/* ------------------------------------------------------- loading & errors */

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

/* -------------------------------------------------------------- main body */

function ResultsBody({ result }: { result: AnalysisResult }) {
  const analysisId = result.analysis_id
  const missingComponents = result.score.components_without_data

  return (
    <div className="animate-fade-up space-y-10">
      <ScoreHeroCard result={result} />

      <ReportDownloadButtons analysisId={analysisId} />

      <section className="space-y-4" aria-labelledby="sub-scores-title">
        <div className="space-y-1">
          <h2 id="sub-scores-title" className="text-xl font-semibold">
            Puanı oluşturan bileşenler
          </h2>
          <p className="text-sm text-muted-foreground">
            Genel skor, aşağıdaki bileşenlerin etkin ağırlıklarıyla toplanmasından oluşur.
          </p>
        </div>

        {missingComponents.length > 0 && (
          <Alert variant="muted" title="Veri bulunamadığı için puanlama dışında kalan bileşenler">
            <p>
              {missingComponents.map((component) => componentLabel(component)).join(', ')}. Bu
              bileşenler sıfır puan olarak sayılmaz; ağırlıkları veri bulunan bileşenlere oranlı
              biçimde dağıtılır.
            </p>
          </Alert>
        )}

        <div className="grid gap-6 sm:grid-cols-2 xl:grid-cols-3">
          {result.score.sub_scores.map((subScore) => (
            <SubScoreCard key={subScore.component} subScore={subScore} />
          ))}
        </div>
      </section>

      <section className="grid gap-6 lg:grid-cols-2" aria-labelledby="score-charts-title">
        <h2 id="score-charts-title" className="sr-only">
          Bileşen skorlarının grafikleri
        </h2>
        <Card>
          <CardHeader>
            <CardTitle as="h3">Bileşen dengesi</CardTitle>
            <CardDescription>
              Her eksen bir puan bileşenini, uzaklık ise o bileşenin 100 üzerinden skorunu gösterir.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <SubScoreRadar subScores={result.score.sub_scores} />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle as="h3">Bileşen skorları</CardTitle>
            <CardDescription>
              Kesikli çizgi, “orta uyum” bandının başladığı 60 puanlık eşiktir.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <SubScoreBars subScores={result.score.sub_scores} />
          </CardContent>
        </Card>
      </section>

      <section aria-labelledby="skill-coverage-title">
        <Card>
          <CardHeader>
            <CardTitle as="h2" id="skill-coverage-title">
              Yetkinlik kapsamı
            </CardTitle>
            <CardDescription>
              İlanın zorunlu ve tercih edilen yetkinliklerinin CV’deki karşılanma durumu.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <SkillCoverageChart report={result.skills} />
            <Button asChild variant="outline" size="sm">
              <Link to={ROUTES.comparison(analysisId)}>
                Yetkinlik karşılaştırmasının tamamı
                <ArrowRight aria-hidden="true" />
              </Link>
            </Button>
          </CardContent>
        </Card>
      </section>

      <section className="space-y-4" aria-labelledby="detail-cards-title">
        <div className="space-y-1">
          <h2 id="detail-cards-title" className="text-xl font-semibold">
            Bileşen ayrıntıları
          </h2>
          <p className="text-sm text-muted-foreground">
            Deneyim, eğitim, anahtar kelime ve proje bileşenlerinin ölçüm kaynakları.
          </p>
        </div>
        <div className="grid gap-6 lg:grid-cols-2">
          <ExperienceCard experience={result.experience} />
          <EducationCard education={result.education} />
          <KeywordCard keywords={result.keywords} analysisId={analysisId} />
          <ProjectCard projects={result.projects} />
        </div>
      </section>

      <ExplanationPanel explanation={result.explanation} />

      <AnalysisMetaPanel metadata={result.metadata} />

      <section
        className="flex flex-wrap items-center gap-3 border-t border-border pt-8"
        aria-label="Sonraki adımlar"
      >
        <Button asChild>
          <Link to={ROUTES.recommendations(analysisId)}>
            <Sparkles aria-hidden="true" />
            Önerileri görüntüle
          </Link>
        </Button>
        <Button asChild variant="outline">
          <Link to={ROUTES.comparison(analysisId)}>Yetkinlik karşılaştırması</Link>
        </Button>
        <Button asChild variant="ghost">
          <Link to={ROUTES.analysis}>Yeni analiz</Link>
        </Button>
      </section>
    </div>
  )
}

/* -------------------------------------------------------------------- page */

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

  return (
    <PageShell>
      <header className="space-y-2">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">
          Analiz sonucu
        </p>
        <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">CV – ilan uyum raporu</h1>
        <p className="max-w-3xl text-sm leading-relaxed text-muted-foreground">
          Aşağıdaki her sayı, analiz motorunun raporladığı değerdir; tarayıcıda yeniden hesaplanmaz.
          Güven düzeyi{' '}
          <span className="font-medium text-foreground">
            {confidenceLabel(query.data.confidence_level)}
          </span>{' '}
          olarak ölçüldü.
        </p>
      </header>

      <ResultsBody result={query.data} />
    </PageShell>
  )
}

export default ResultsPage
