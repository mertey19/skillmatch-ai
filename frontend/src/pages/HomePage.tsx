import {
  ArrowRight,
  BrainCircuit,
  Check,
  ClipboardPaste,
  Cpu,
  FileDown,
  FileSearch,
  Gauge,
  GraduationCap,
  Lightbulb,
  ListChecks,
  PlayCircle,
  RotateCcw,
  Scale,
  ShieldCheck,
  Sparkles,
  UploadCloud,
  type LucideIcon,
} from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'

import { AnalysisErrorCard } from '@/components/analysis/AnalysisErrorCard'
import { PrivacyNotice } from '@/components/analysis/PrivacyNotice'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'
import { Alert, Skeleton } from '@/components/ui/primitives'
import { useDemoScenarios, useStartDemoAnalysis } from '@/features/analysis/hooks/use-analysis'
import { usePageTitle } from '@/hooks/use-page-title'
import { MATCH_LEVEL_RANGES, ROUTES } from '@/lib/constants'
import { matchLevelLabel, scoreToneVariable } from '@/lib/formatters'
import type { DemoScenario, MatchLevel } from '@/types/api'

interface IconItem {
  icon: LucideIcon
  title: string
  description: string
}

/** Score bands in ascending order, mirrored from `docs/scoring.md` §5. */
const SCORE_BANDS: MatchLevel[] = ['low', 'improvable', 'moderate', 'strong', 'excellent']

const TRUST_POINTS: { icon: LucideIcon; label: string }[] = [
  { icon: Cpu, label: 'Yerel modeller' },
  { icon: ShieldCheck, label: 'Veri saklanmaz' },
  { icon: Scale, label: 'Açıklanabilir skor' },
]

/** What the report actually contains — every line maps to a rendered section. */
const HERO_OUTPUTS: string[] = [
  '0–100 arası genel uyum skoru ve uyum bandı',
  'Yedi bileşene ayrılmış, ağırlıklı alt skorlar',
  'Eşleşen, kısmi ve eksik yetkinlik listeleri',
  'Deneyim, eğitim ve anahtar kelime karşılaştırması',
  'Önceliklendirilmiş CV geliştirme önerileri',
]

const FEATURES: IconItem[] = [
  {
    icon: Gauge,
    title: 'Ağırlıklı uyum skoru',
    description:
      'Genel skor yedi bileşenin ağırlıklı toplamıdır. Hangi bileşenin kaç puan getirdiğini, ' +
      'ağırlığını ve güven düzeyini tek tek görürsünüz.',
  },
  {
    icon: ListChecks,
    title: 'Yetkinlik eşleştirme',
    description:
      'İlandaki zorunlu ve tercih edilen nitelikler eşleşen, kısmi ve eksik olarak ayrılır; her ' +
      "satırda eşleşmenin türü ve CV'deki kanıt ifadesi yer alır.",
  },
  {
    icon: BrainCircuit,
    title: 'Anlamsal benzerlik',
    description:
      'Cümle gömme modelleriyle CV bölümleri ilanın sorumluluklarıyla karşılaştırılır. Model ' +
      'yüklenemezse sistem sözcük tabanlı yönteme düşer ve bunu raporda açıkça belirtir.',
  },
  {
    icon: GraduationCap,
    title: 'Deneyim ve eğitim uyumu',
    description:
      "İlanın istediği süre ve öğrenim düzeyi, CV'den çıkarılan verilerle karşılaştırılır. Veri " +
      'çıkarılamadığında puan üretilmez, sonuç "tespit edilemedi" olarak işaretlenir.',
  },
  {
    icon: Lightbulb,
    title: 'Önceliklendirilmiş öneriler',
    description:
      'Kritik, önemli ve isteğe bağlı olarak sıralanan öneriler; her birinin gerekçesi ve ' +
      'beklenen etkisi birlikte sunulur. Sahip olmadığınız bir yetkinliği yazmanız önerilmez.',
  },
  {
    icon: FileDown,
    title: 'İndirilebilir rapor',
    description:
      'Skorları, eşleşmeleri ve önerileri içeren raporu PDF veya JSON olarak indirebilir, ' +
      'kendi arşivinizde saklayabilirsiniz.',
  },
]

const STEPS: IconItem[] = [
  {
    icon: UploadCloud,
    title: 'CV dosyanızı yükleyin',
    description:
      'Metin katmanı içeren bir PDF ya da DOCX seçin. Dosya yalnızca analiz süresince işlenir.',
  },
  {
    icon: ClipboardPaste,
    title: 'İş ilanını ekleyin',
    description:
      'İlan metnini yapıştırın veya ilanın dosyasını yükleyin. İlanın tamamı, aranan ' +
      'niteliklerin doğru çıkarılmasına yardımcı olur.',
  },
  {
    icon: FileSearch,
    title: 'Skoru ve gerekçelerini inceleyin',
    description:
      'Alt skorları, eşleşen ve eksik yetkinlikleri, güven düzeylerini ve önerileri aynı ' +
      'ekranda karşılaştırın.',
  },
]

const PRIVACY_POINTS: string[] = [
  'Belgeler analiz bittiğinde silinir; sonuç kaydı da belirli bir süre sonra otomatik olarak sona erer.',
  'CV içeriği tarayıcı deposuna yazılmaz; adres çubuğunda yalnızca analiz kimliği taşınır.',
  'Ad, iletişim ve demografik bilgiler puanlamaya dahil edilmez; ayrıştırma sırasında ayıklanır.',
  'Sayfada izleme veya analitik betiği çalışmaz.',
]

/**
 * `expected_band` is a free-form design tag from the demo catalogue
 * (`strong` / `moderate` / `weak`) and not a `MatchLevel`, so it cannot be
 * routed through `matchLevelLabel`. Unknown values are shown verbatim.
 */
const DEMO_BAND_LABELS: Record<string, string> = {
  strong: 'Güçlü uyum',
  moderate: 'Orta uyum',
  weak: 'Düşük uyum',
}

function demoBandLabel(band: string): string {
  return DEMO_BAND_LABELS[band] ?? band
}

function bandMidpoint(level: MatchLevel): number {
  const [min, max] = MATCH_LEVEL_RANGES[level]
  return (min + max) / 2
}

function DemoScenarioCard({
  scenario,
  isRunning,
  disabled,
  onRun,
}: {
  scenario: DemoScenario
  isRunning: boolean
  disabled: boolean
  onRun: (scenarioId: string) => void
}) {
  return (
    <Card
      className="flex h-full flex-col"
      data-testid="demo-scenario-card"
      data-scenario-id={scenario.id}
    >
      <CardHeader>
        <Badge variant="muted" className="self-start">
          Senaryo tasarımı · {demoBandLabel(scenario.expected_band)}
        </Badge>
        <CardTitle as="h3" className="mt-1 text-lg">
          {scenario.title_tr}
        </CardTitle>
        <p className="text-sm font-medium text-primary">{scenario.role}</p>
      </CardHeader>

      <CardContent className="flex-1 space-y-4">
        <p className="text-sm leading-relaxed text-muted-foreground">{scenario.description_tr}</p>
        {scenario.highlights.length > 0 && (
          <ul className="space-y-2">
            {scenario.highlights.map((highlight) => (
              <li key={highlight} className="flex gap-2 text-sm leading-relaxed">
                <Check className="mt-0.5 size-4 shrink-0 text-success" aria-hidden="true" />
                <span>{highlight}</span>
              </li>
            ))}
          </ul>
        )}
      </CardContent>

      <CardFooter>
        <Button
          type="button"
          className="w-full"
          loading={isRunning}
          disabled={disabled}
          onClick={() => onRun(scenario.id)}
        >
          {!isRunning && <PlayCircle aria-hidden="true" />}
          {isRunning ? 'Analiz başlatılıyor…' : 'Bu senaryoyu çalıştır'}
        </Button>
      </CardFooter>
    </Card>
  )
}

export default function HomePage() {
  usePageTitle('Açıklanabilir CV / ilan uyum analizi')

  const navigate = useNavigate()
  const scenariosQuery = useDemoScenarios()
  const startDemo = useStartDemoAnalysis()

  const runScenario = (scenarioId: string) => {
    startDemo.mutate(scenarioId, {
      onSuccess: (created) => {
        void navigate(ROUTES.progress(created.analysis_id))
      },
    })
  }

  const scenarios = scenariosQuery.data?.scenarios ?? []

  return (
    <>
      {/* ------------------------------------------------------------ hero */}
      <section className="hero-gradient text-white" aria-labelledby="hero-heading">
        <div className="container py-16 sm:py-24 lg:py-28">
          <div className="grid items-center gap-12 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,0.95fr)] lg:gap-16">
            <div className="animate-fade-up max-w-2xl">
              <p className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/10 px-3 py-1 text-xs font-medium text-white/90">
                <Sparkles className="size-3.5" aria-hidden="true" />
                Yerel NLP modelleriyle çalışan açık kaynak proje
              </p>

              <h1
                id="hero-heading"
                className="mt-6 text-[2rem] font-semibold leading-[1.12] tracking-tight sm:text-5xl lg:text-[3.25rem]"
              >
                CV&apos;nizin iş ilanıyla ne kadar eşleştiğini görün
              </h1>

              <p className="mt-5 max-w-xl text-base leading-relaxed text-navy-100 sm:text-lg">
                Skor tek bir sayıdan ibaret değil: yedi bileşene ayrılmış alt skorlar, eşleşen ve
                eksik yetkinlikler, kanıt ifadeleri ve güven düzeyleriyle birlikte, neden o puanı
                aldığınızı satır satır açıklıyoruz.
              </p>

              <div className="mt-8 flex flex-col gap-3 sm:flex-row sm:flex-wrap">
                <Button asChild size="lg" variant="inverse">
                  <Link to={ROUTES.analysis}>
                    Analize Başla
                    <ArrowRight aria-hidden="true" />
                  </Link>
                </Button>
                <Button
                  asChild
                  size="lg"
                  variant="outline"
                  className="border-white/25 bg-white/5 text-white hover:bg-white/15 hover:text-white"
                >
                  <a href="#demo-senaryolari">
                    <PlayCircle aria-hidden="true" />
                    Demo analizi çalıştır
                  </a>
                </Button>
              </div>

              <ul className="mt-9 flex flex-wrap items-center gap-x-6 gap-y-3 text-sm text-white/85">
                {TRUST_POINTS.map((point) => (
                  <li key={point.label} className="flex items-center gap-2">
                    <point.icon className="size-4 shrink-0 text-white/70" aria-hidden="true" />
                    {point.label}
                  </li>
                ))}
              </ul>
            </div>

            <div className="rounded-lg border border-white/10 bg-white/[0.06] p-6 shadow-card sm:p-7">
              <h2 className="text-xs font-semibold uppercase tracking-[0.14em] text-white/60">
                Analiz sonucunda ne alırsınız?
              </h2>

              <ul className="mt-5 space-y-3.5">
                {HERO_OUTPUTS.map((output) => (
                  <li key={output} className="flex gap-3 text-sm leading-relaxed text-white/90">
                    <span
                      className="mt-0.5 grid size-5 shrink-0 place-items-center rounded-full bg-white/15"
                      aria-hidden="true"
                    >
                      <Check className="size-3" />
                    </span>
                    <span>{output}</span>
                  </li>
                ))}
              </ul>

              <div className="mt-7 border-t border-white/10 pt-6">
                <p className="text-xs font-semibold uppercase tracking-[0.14em] text-white/60">
                  Uyum bantları
                </p>
                <div
                  className="mt-3 flex h-2 gap-0.5 overflow-hidden rounded-full"
                  aria-hidden="true"
                >
                  {SCORE_BANDS.map((level) => {
                    const [min, max] = MATCH_LEVEL_RANGES[level]
                    return (
                      <span
                        key={level}
                        className="block"
                        style={{
                          flexGrow: max - min + 1,
                          backgroundColor: scoreToneVariable(bandMidpoint(level)),
                        }}
                      />
                    )
                  })}
                </div>
                <ul className="mt-3.5 grid gap-x-6 gap-y-2 text-xs sm:grid-cols-2">
                  {SCORE_BANDS.map((level) => {
                    const [min, max] = MATCH_LEVEL_RANGES[level]
                    return (
                      <li key={level} className="flex items-center justify-between gap-3">
                        <span className="flex items-center gap-2 text-white/85">
                          <span
                            className="size-2 shrink-0 rounded-full"
                            style={{ backgroundColor: scoreToneVariable(bandMidpoint(level)) }}
                            aria-hidden="true"
                          />
                          {matchLevelLabel(level)}
                        </span>
                        <span className="tabular-nums text-white/60">
                          {min}–{max}
                        </span>
                      </li>
                    )
                  })}
                </ul>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* -------------------------------------------------------- features */}
      <section className="container py-14 sm:py-20" aria-labelledby="features-heading">
        <div className="max-w-2xl">
          <h2 id="features-heading" className="text-2xl font-semibold tracking-tight sm:text-3xl">
            Skorun arkasındaki her adım görünür
          </h2>
          <p className="mt-3 text-base leading-relaxed text-muted-foreground">
            Analiz, kapalı bir kutu üretmez. Her bileşen kendi puanını, ağırlığını, güvenini ve bu
            puana yol açan kanıtı taşır.
          </p>
        </div>

        <div className="mt-10 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((feature) => (
            <Card key={feature.title} className="h-full">
              <CardHeader>
                <span className="grid size-11 place-items-center rounded-lg bg-accent text-accent-foreground">
                  <feature.icon className="size-5" aria-hidden="true" />
                </span>
                <CardTitle as="h3" className="mt-2 text-base">
                  {feature.title}
                </CardTitle>
              </CardHeader>
              <CardContent>
                <p className="text-sm leading-relaxed text-muted-foreground">
                  {feature.description}
                </p>
              </CardContent>
            </Card>
          ))}
        </div>
      </section>

      {/* ---------------------------------------------------- how it works */}
      <section className="border-y border-border bg-muted/40" aria-labelledby="steps-heading">
        <div className="container py-14 sm:py-20">
          <h2 id="steps-heading" className="text-2xl font-semibold tracking-tight sm:text-3xl">
            Nasıl çalışır?
          </h2>
          <p className="mt-3 max-w-2xl text-base leading-relaxed text-muted-foreground">
            Üç adım, tek sayfa. Analiz süresince sunucu tarafında gerçekte hangi aşamada olunduğunu
            canlı olarak izleyebilirsiniz.
          </p>

          <ol className="mt-10 grid gap-6 md:grid-cols-3">
            {STEPS.map((step, index) => (
              <li key={step.title} className="surface-card flex h-full flex-col gap-3 p-6">
                <div className="flex items-center gap-3">
                  <span className="grid size-9 shrink-0 place-items-center rounded-full bg-primary text-sm font-semibold text-primary-foreground">
                    {index + 1}
                  </span>
                  <step.icon className="size-5 text-primary" aria-hidden="true" />
                </div>
                <h3 className="text-base font-semibold leading-tight">{step.title}</h3>
                <p className="text-sm leading-relaxed text-muted-foreground">{step.description}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* ------------------------------------------------------------ demo */}
      <section
        id="demo-senaryolari"
        className="container scroll-mt-20 py-14 sm:py-20"
        aria-labelledby="demo-heading"
      >
        <div className="max-w-2xl">
          <h2 id="demo-heading" className="text-2xl font-semibold tracking-tight sm:text-3xl">
            Kendi CV&apos;niz olmadan deneyin
          </h2>
          <p className="mt-3 text-base leading-relaxed text-muted-foreground">
            Aşağıdaki senaryolar tamamen kurgusal CV ve ilan metinlerinden oluşur. Beklenen bant,
            senaryonun tasarım amacını anlatır; önceden hesaplanmış bir sonuç değildir. Her demo,
            yüklediğiniz bir belgeyle aynı işlem hattından geçer.
          </p>
        </div>

        <div className="mt-10 space-y-6">
          {startDemo.error && (
            <AnalysisErrorCard error={startDemo.error} onRetry={() => startDemo.reset()} />
          )}

          {scenariosQuery.isPending && (
            <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
              {[0, 1, 2].map((index) => (
                <Card key={index} className="p-6">
                  <Skeleton className="h-5 w-32" />
                  <Skeleton className="mt-4 h-6 w-3/4" />
                  <Skeleton className="mt-3 h-4 w-full" />
                  <Skeleton className="mt-2 h-4 w-5/6" />
                  <Skeleton className="mt-6 h-10 w-full" />
                </Card>
              ))}
              <span className="sr-only" role="status">
                Demo senaryoları yükleniyor…
              </span>
            </div>
          )}

          {scenariosQuery.isError && (
            <Alert variant="danger" title="Demo senaryoları yüklenemedi">
              <p>{scenariosQuery.error.message}</p>
              <div className="mt-3">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  loading={scenariosQuery.isFetching}
                  onClick={() => void scenariosQuery.refetch()}
                >
                  {!scenariosQuery.isFetching && <RotateCcw aria-hidden="true" />}
                  Yeniden dene
                </Button>
              </div>
            </Alert>
          )}

          {scenariosQuery.isSuccess && scenarios.length === 0 && (
            <Alert variant="muted" title="Şu anda tanımlı demo senaryosu yok">
              <p>
                Sunucu bu kurulumda demo senaryosu döndürmedi. Kendi CV&apos;niz ve bir iş ilanıyla
                analiz başlatabilirsiniz.
              </p>
            </Alert>
          )}

          {scenarios.length > 0 && (
            <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
              {scenarios.map((scenario) => (
                <DemoScenarioCard
                  key={scenario.id}
                  scenario={scenario}
                  isRunning={startDemo.isPending && startDemo.variables === scenario.id}
                  disabled={startDemo.isPending}
                  onRun={runScenario}
                />
              ))}
            </div>
          )}
        </div>
      </section>

      {/* --------------------------------------------------------- privacy */}
      <section className="border-y border-border bg-muted/40" aria-labelledby="privacy-heading">
        <div className="container grid gap-8 py-14 sm:py-20 lg:grid-cols-2 lg:gap-14">
          <div>
            <h2 id="privacy-heading" className="text-2xl font-semibold tracking-tight sm:text-3xl">
              Belgeleriniz sizde kalır
            </h2>
            <p className="mt-3 text-base leading-relaxed text-muted-foreground">
              CV bir kişisel veri yığınıdır. Bu yüzden analiz, veriyi mümkün olan en kısa süre
              tutacak biçimde tasarlandı.
            </p>
            <PrivacyNotice className="mt-6" />
          </div>

          <ul className="space-y-3">
            {PRIVACY_POINTS.map((point) => (
              <li key={point} className="surface-card flex gap-3 p-4 text-sm leading-relaxed">
                <ShieldCheck className="mt-0.5 size-5 shrink-0 text-success" aria-hidden="true" />
                <span>{point}</span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      {/* ----------------------------------------------------- methodology */}
      <section className="container py-14 sm:py-20" aria-labelledby="methodology-heading">
        <div className="surface-card flex flex-col gap-6 p-6 sm:p-10 lg:flex-row lg:items-center lg:justify-between">
          <div className="max-w-2xl">
            <h2
              id="methodology-heading"
              className="text-xl font-semibold tracking-tight sm:text-2xl"
            >
              Yöntemi ve sınırlarını okumadan sonuca güvenmeyin
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-muted-foreground sm:text-base">
              Kullanılan modeller, ağırlıklar, kalibrasyon, güven sistemi ve bilinen sınırlamalar
              metodoloji sayfasında açıkça yazılıdır. Bu araç bir işe alım kararı vermez; adayı
              elemez, sıralamaz ve bir insanın değerlendirmesinin yerine geçmez.
            </p>
          </div>
          <div className="flex shrink-0 flex-col gap-3 sm:flex-row lg:flex-col xl:flex-row">
            <Button asChild variant="outline">
              <Link to={ROUTES.methodology}>Metodoloji ve sınırlamalar</Link>
            </Button>
            <Button asChild>
              <Link to={ROUTES.analysis}>
                Analize Başla
                <ArrowRight aria-hidden="true" />
              </Link>
            </Button>
          </div>
        </div>
      </section>
    </>
  )
}

export { HomePage }
