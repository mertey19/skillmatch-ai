import {
  Activity,
  Ban,
  BookOpenCheck,
  Boxes,
  Calculator,
  CheckCircle2,
  CircleHelp,
  FlaskConical,
  Layers,
  Scale,
  Scan,
  ShieldCheck,
  TriangleAlert,
  type LucideIcon,
} from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Alert, Skeleton } from '@/components/ui/primitives'
import { useReadiness } from '@/features/analysis/hooks/use-analysis'
import {
  EVALUATION_COMMAND,
  EVALUATION_OUTPUT_PATH,
  EVALUATION_RESULTS,
  PLANNED_EVALUATION_METRICS,
  formatMetricValue,
  metricDirectionLabel,
} from '@/features/analysis/utils/evaluation-summary'
import { usePageTitle } from '@/hooks/use-page-title'
import { MATCH_LEVEL_RANGES, PRIVACY_NOTICE, ROUTES } from '@/lib/constants'
import {
  componentLabel,
  formatPercent,
  matchLevelLabel,
  matchTypeLabel,
  formatConfidence,
} from '@/lib/formatters'
import type { MatchLevel, MatchType, ScoreComponent } from '@/types/api'

/* -------------------------------------------------------------- constants */

interface TocEntry {
  id: string
  label: string
}

const TOC: TocEntry[] = [
  { id: 'formul', label: 'Skor formülü' },
  { id: 'modeller', label: 'Dil modelleri ve gömme katmanı' },
  { id: 'taksonomi', label: 'Yetkinlik taksonomisi ve eşleştirme' },
  { id: 'agirliklar', label: 'Ağırlık tablosu' },
  { id: 'alt-skorlar', label: 'Alt skorların hesabı' },
  { id: 'kalibrasyon', label: 'Semantik kalibrasyon' },
  { id: 'eksik-veri', label: 'Eksik veri politikası' },
  { id: 'guven', label: 'Güven sistemi' },
  { id: 'bantlar', label: 'Skor bantları' },
  { id: 'gizlilik', label: 'Gizlilik yaklaşımı' },
  { id: 'etik', label: 'Etik ilkeler' },
  { id: 'karar-vermez', label: 'Sistemin karar vermediği şeyler' },
  { id: 'sinirlamalar', label: 'Bilinen sınırlamalar' },
  { id: 'degerlendirme', label: 'Değerlendirme sonuçları' },
  { id: 'servis-durumu', label: 'Servis durumu' },
]

/** Default weights and their source module, mirrored from `docs/scoring.md` §1. */
interface WeightRow {
  component: ScoreComponent
  weight: number
  module: string
}

const DEFAULT_WEIGHTS: WeightRow[] = [
  { component: 'semantic_similarity', weight: 0.25, module: 'matching/semantic_matcher.py' },
  { component: 'required_skills', weight: 0.25, module: 'matching/skill_matcher.py' },
  { component: 'preferred_skills', weight: 0.1, module: 'matching/skill_matcher.py' },
  { component: 'experience', weight: 0.15, module: 'matching/experience_matcher.py' },
  { component: 'education', weight: 0.08, module: 'matching/education_matcher.py' },
  { component: 'keyword_coverage', weight: 0.07, module: 'matching/keyword_matcher.py' },
  { component: 'project_relevance', weight: 0.1, module: 'matching/project_matcher.py' },
]

const WEIGHT_TOTAL = DEFAULT_WEIGHTS.reduce((sum, row) => sum + row.weight, 0)

/** Semantic comparison pairs and their internal weights, `docs/scoring.md` §2.3. */
const SEMANTIC_PAIRS: { label: string; weight: number }[] = [
  { label: 'CV özeti ↔ ilanın görev tanımı', weight: 0.25 },
  { label: 'Deneyim maddeleri ↔ sorumluluklar (en iyi eşleşmelerin ortalaması)', weight: 0.35 },
  { label: 'Proje açıklamaları ↔ sorumluluklar', weight: 0.25 },
  { label: 'Beceri bağlamı ↔ ilanın teknik gövdesi', weight: 0.15 },
]

/** Embedding backends in the order `ModelManager` tries them. */
const BACKENDS: { priority: number; name: string; label: string; condition: string }[] = [
  {
    priority: 1,
    name: 'sentence_transformers',
    label: 'Sentence-Transformers (cümle gömme)',
    condition: 'Paket kurulu ve model indirilebiliyor.',
  },
  {
    priority: 2,
    name: 'transformers_mean_pooling',
    label: 'Transformers — ortalama havuzlama',
    condition: '`transformers` + `torch` var, `sentence-transformers` yok.',
  },
  {
    priority: 3,
    name: 'lexical_tfidf',
    label: 'Sözcüksel TF-IDF (yedek yöntem)',
    condition:
      'Model yok/indirilemiyor ya da transformer gömmeleri yapılandırmayla kapatılmış. ' +
      'Karakter n-gram + kelime TF-IDF; tamamen deterministik ve çevrimdışı.',
  },
]

/** Confidence ceiling per matching technique, `docs/scoring.md` §6. */
const MATCH_TYPE_CEILINGS: { type: MatchType; ceiling: number }[] = [
  { type: 'exact', ceiling: 1.0 },
  { type: 'normalized', ceiling: 0.99 },
  { type: 'alias', ceiling: 0.98 },
  { type: 'token', ceiling: 0.92 },
  { type: 'fuzzy', ceiling: 0.88 },
  { type: 'semantic', ceiling: 0.82 },
]

const SKILL_MATCH_THRESHOLD = 0.72
const PARTIAL_MATCH_THRESHOLD = 0.55

/** Education scoring table, `docs/scoring.md` §2.5. */
const EDUCATION_RULES: { situation: string; score: string }[] = [
  { situation: 'Derece seviyesi isteneni karşılıyor ve alan eşleşiyor', score: '100' },
  { situation: 'Derece seviyesi isteneni karşılıyor, alan eşleşmiyor', score: '75' },
  { situation: 'Öğrenim sürüyor ve ilan öğrenci / yeni mezun kabul ediyor', score: '85' },
  { situation: 'Öğrenim sürüyor, ilan tamamlanmış derece istiyor', score: '55' },
  { situation: 'Derece seviyesi bir kademe altında', score: '45' },
  { situation: 'Derece seviyesi iki veya daha fazla kademe altında', score: '20' },
  { situation: 'İlan eğitim şartı koymuyor', score: 'Veri dışı' },
  { situation: 'CV’de eğitim tespit edilemedi', score: 'Veri dışı (düşük güven notu)' },
]

const BAND_ORDER: MatchLevel[] = ['low', 'improvable', 'moderate', 'strong', 'excellent']

/** Fields masked before parsing, `docs/privacy.md` §2. */
const MASKED_FIELDS: { field: string; mask: string }[] = [
  { field: 'E-posta', mask: '[e-posta]' },
  { field: 'Telefon', mask: '[telefon]' },
  { field: 'URL / LinkedIn / GitHub profili', mask: '[bağlantı]' },
  { field: 'Adres, posta kodu', mask: '[adres]' },
  { field: 'T.C. kimlik numarası', mask: '[kimlik-no]' },
  { field: 'Doğum tarihi, yaş', mask: '[doğum-tarihi]' },
  { field: 'Cinsiyet, medeni durum, uyruk, din, askerlik, engellilik', mask: '[kişisel-bilgi]' },
  { field: 'Fotoğraf', mask: 'Hiçbir zaman çıkarılmaz — yalnızca metin katmanı okunur' },
  { field: 'İsim', mask: 'Skorlamada kullanılmaz; ad-soyad tespiti yapılmaz' },
]

const ETHICAL_PRINCIPLES: string[] = [
  'Sistem bir işe alım karar aracı değildir; bir adayı “uygun” veya “uygun değil” diye sınıflandırmaz.',
  'Öneri motoru, adayın sahip olmadığı bir beceriyi CV’ye eklemesini asla önermez; eksik beceriler için öğrenme ve gerçek projeyle kanıtlama önerir.',
  'Üniversite adı, prestiji ve sıralaması bilinçli olarak puanlamanın dışında tutulur.',
  'Kişisel bilgiler ayrıştırmadan önce maskelenir ve hiçbir alt skora girmez.',
  'Her sonuç bir güven seviyesiyle sunulur; düşük güvenli alanlar açıkça listelenir.',
  'Yedek sözcüksel model devredeyse sonuç “yedek model” işaretiyle döner; sessizce düşük kaliteli sonuç üretilmez.',
]

const NOT_DECIDED: string[] = [
  'İşe alınıp alınmayacağınıza karar vermez, aday sıralaması üretmez.',
  'Adayları birbiriyle kıyaslamaz; skor yalnızca tek bir CV ile tek bir ilan arasındaki uyumu anlatır.',
  'Yaş, cinsiyet, uyruk, medeni durum, fotoğraf ve isim gibi kişisel özellikleri değerlendirmez.',
  'Mezun olunan okulun itibarına dair bir yargı üretmez.',
  'Maaş, kariyer yolu veya iş değiştirme tavsiyesi vermez.',
  'CV’nizde olmayan bir deneyimi “ekleyin” demez.',
]

const KNOWN_LIMITATIONS: { title: string; detail: string }[] = [
  {
    title: 'Taranmış PDF’ler okunamaz',
    detail:
      'Metin katmanı olmayan belgelerde OCR uygulanmaz; analiz başlatılmadan açık bir hata ile ' +
      'reddedilir.',
  },
  {
    title: 'Deneyim süresi her zaman çıkarılamaz',
    detail:
      'Tarih biçimi belirsiz veya eksikse süre “tespit edilemedi” olarak işaretlenir ve bileşen ' +
      'puanlamanın dışında bırakılır. Böyle bir durumda “0 yıl” varsayılmaz.',
  },
  {
    title: 'Taksonomi sonludur',
    detail:
      'Yetkinlik sözlüğünde bulunmayan bir teknoloji yalnızca yaklaşık veya anlamsal eşleştirmeyle ' +
      'yakalanabilir; çok yeni veya çok niş araçlar gözden kaçabilir.',
  },
  {
    title: 'Semantik benzerlik modele bağımlıdır',
    detail:
      'Çok dilli gömme modeli alan bilgisine sahip değildir; Türkçe-İngilizce karışık yazılmış ' +
      'belgelerde ölçüm daha gürültülü olur.',
  },
  {
    title: 'Yedek sözcüksel model anlam taşımaz',
    detail:
      'TF-IDF yedeği devredeyken eş anlamlı ifadeler yakalanamaz; bu nedenle sonuç “yedek model” ' +
      'olarak işaretlenir ve semantik bileşenin güveni 0,45 ile sınırlanır.',
  },
  {
    title: 'Kalibrasyon sabitleri öğrenilmiş değildir',
    detail:
      'Semantik taban ve tavan değerleri modelin gözlenen dağılımına bakılarak seçilmiş sabitlerdir; ' +
      'etiketli bir veri kümesi üzerinde optimize edilmemiştir.',
  },
  {
    title: 'Ağırlıklar uzman kararıdır',
    detail:
      'Bileşen ağırlıkları etiketli veriyle öğrenilmedi; yapılandırmayla değiştirilebilir ve ' +
      'sektöre göre farklı bir dağılım daha doğru olabilir.',
  },
  {
    title: 'İlan metninin kalitesi sonucu belirler',
    detail:
      'Kısa, maddesiz veya pazarlama diliyle yazılmış ilanlarda gereksinim çıkarımı zayıflar; ' +
      'bu durum düşük güven notu olarak raporlanır.',
  },
]

const BACKEND_LABELS: Record<string, string> = {
  sentence_transformers: 'Sentence-Transformers (cümle gömme)',
  transformers_mean_pooling: 'Transformers — ortalama havuzlama',
  lexical_tfidf: 'Sözcüksel TF-IDF (yedek yöntem)',
}

function backendLabel(kind: string): string {
  return BACKEND_LABELS[kind] ?? kind
}

/* ------------------------------------------------------------- primitives */

function Section({
  id,
  title,
  description,
  Icon,
  children,
}: {
  id: string
  title: string
  description?: string
  Icon: LucideIcon
  children: ReactNode
}) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="scroll-mt-24">
      <Card>
        <CardHeader>
          <CardTitle as="h2" id={`${id}-title`} className="flex items-center gap-2 text-lg">
            <Icon className="size-5 shrink-0 text-primary" aria-hidden="true" />
            {title}
          </CardTitle>
          {description && <CardDescription>{description}</CardDescription>}
        </CardHeader>
        <CardContent className="space-y-5 text-sm leading-relaxed">{children}</CardContent>
      </Card>
    </section>
  )
}

function Formula({ children }: { children: string }) {
  return (
    <div className="overflow-x-auto">
      <pre className="w-max min-w-full rounded-md bg-muted p-3 font-mono text-xs leading-relaxed text-foreground">
        {children}
      </pre>
    </div>
  )
}

function DataTable({
  caption,
  columns,
  children,
}: {
  caption: string
  columns: string[]
  children: ReactNode
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[34rem] text-left text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="border-b border-border text-xs uppercase tracking-wide text-muted-foreground">
            {columns.map((column) => (
              <th key={column} scope="col" className="px-3 py-2 font-medium">
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  )
}

function BulletList({ items }: { items: string[] }) {
  return (
    <ul className="space-y-2">
      {items.map((item) => (
        <li key={item} className="flex items-start gap-2">
          <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-success" aria-hidden="true" />
          <span>{item}</span>
        </li>
      ))}
    </ul>
  )
}

/* --------------------------------------------------------- readiness panel */

function ReadinessPanel() {
  const query = useReadiness()

  if (query.isPending) {
    return (
      <div className="space-y-3" role="status" aria-label="Servis durumu yükleniyor">
        <Skeleton className="h-5 w-48" />
        <Skeleton className="h-24 w-full" />
        <span className="sr-only">Servis durumu yükleniyor…</span>
      </div>
    )
  }

  if (query.isError) {
    return (
      <Alert variant="warning" title="Servis durumu alınamadı">
        <p>{query.error.message}</p>
        <p>
          Bu panel canlı bir uç noktadan beslenir; sunucu kapalıyken sayfanın geri kalanı yine de
          geçerlidir.
        </p>
      </Alert>
    )
  }

  const readiness = query.data
  const isDegraded = readiness.embedding_backend === 'lexical_tfidf'

  return (
    <div className="space-y-4" data-testid="readiness-panel">
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant={readiness.model_loaded ? 'success' : 'warning'}>
          {readiness.model_loaded ? (
            <CheckCircle2 aria-hidden="true" />
          ) : (
            <TriangleAlert aria-hidden="true" />
          )}
          {readiness.model_loaded ? 'Model yüklü' : 'Model henüz yüklenmedi'}
        </Badge>
        <Badge variant={isDegraded ? 'warning' : 'info'}>
          <Layers aria-hidden="true" />
          {backendLabel(readiness.embedding_backend)}
        </Badge>
      </div>

      <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
        <div className="min-w-0">
          <dt className="text-xs uppercase tracking-wide text-muted-foreground">Servis durumu</dt>
          <dd className="font-mono text-sm">{readiness.status}</dd>
        </div>
        <div className="min-w-0">
          <dt className="text-xs uppercase tracking-wide text-muted-foreground">Aktif model</dt>
          <dd className="break-all font-mono text-sm">{readiness.model_name}</dd>
        </div>
        <div className="min-w-0">
          <dt className="text-xs uppercase tracking-wide text-muted-foreground">
            Taksonomideki yetkinlik sayısı
          </dt>
          <dd className="text-sm tabular-nums">{readiness.taxonomy_skills}</dd>
        </div>
        <div className="min-w-0">
          <dt className="text-xs uppercase tracking-wide text-muted-foreground">
            Süren analiz sayısı
          </dt>
          <dd className="text-sm tabular-nums">{readiness.active_analyses}</dd>
        </div>
      </dl>

      {readiness.detail && (
        <Alert variant="muted" title="Sunucu notu">
          <p>{readiness.detail}</p>
        </Alert>
      )}

      {isDegraded && (
        <Alert variant="warning" title="Şu anda yedek sözcüksel model devrede">
          <p>
            Transformer tabanlı gömme yüklenemediği için semantik bileşen TF-IDF ile hesaplanıyor.
            Bu modda üretilen analizler “yedek model” işaretiyle döner ve semantik güven 0,45 ile
            sınırlanır.
          </p>
        </Alert>
      )}
    </div>
  )
}

/* ------------------------------------------------------ evaluation section */

function EvaluationSection() {
  if (EVALUATION_RESULTS === null) {
    return (
      <div className="space-y-4">
        <Alert variant="muted" title="Değerlendirme sonuçları henüz üretilmedi">
          <p>
            Bu kurulumda değerlendirme çalıştırılmadığı için raporlanabilecek bir metrik yok.
            Uydurma bir doğruluk oranı göstermek yerine bu alan boş bırakılır.
          </p>
          <p>
            Metrikler <code className="font-mono">{EVALUATION_COMMAND}</code> komutuyla üretilir ve{' '}
            <code className="font-mono">{EVALUATION_OUTPUT_PATH}</code> dizinine yazılır.
          </p>
        </Alert>

        <div>
          <h3 className="text-sm font-semibold">Çalıştırıldığında ölçülecek metrikler</h3>
          <ul className="mt-2 space-y-3">
            {PLANNED_EVALUATION_METRICS.map((metric) => (
              <li key={metric.key} className="rounded-lg border border-border p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-sm font-medium">{metric.label}</p>
                  <Badge variant="muted" size="sm">
                    {metricDirectionLabel(metric.direction)}
                  </Badge>
                </div>
                <p className="mt-1 text-sm text-muted-foreground">{metric.description}</p>
              </li>
            ))}
          </ul>
        </div>
      </div>
    )
  }

  const summary = EVALUATION_RESULTS

  return (
    <div className="space-y-4">
      <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-3">
        <div>
          <dt className="text-xs uppercase tracking-wide text-muted-foreground">Veri kümesi</dt>
          <dd className="text-sm font-medium">{summary.dataset_name}</dd>
        </div>
        <div>
          <dt className="text-xs uppercase tracking-wide text-muted-foreground">Örnek sayısı</dt>
          <dd className="text-sm font-medium tabular-nums">{summary.sample_count}</dd>
        </div>
        <div>
          <dt className="text-xs uppercase tracking-wide text-muted-foreground">Skorlama sürümü</dt>
          <dd className="font-mono text-sm">{summary.scoring_version}</dd>
        </div>
      </dl>

      <DataTable
        caption="Değerlendirme metrikleri, değerleri ve yorumlama yönleri."
        columns={['Metrik', 'Değer', 'Yorum', 'Açıklama']}
      >
        {summary.metrics.map((metric) => (
          <tr key={metric.key} className="border-b border-border/70 align-top last:border-b-0">
            <th scope="row" className="px-3 py-3 text-left font-medium">
              {metric.label}
            </th>
            <td className="px-3 py-3 tabular-nums">{formatMetricValue(metric)}</td>
            <td className="px-3 py-3 text-muted-foreground">
              {metricDirectionLabel(metric.direction)}
            </td>
            <td className="px-3 py-3 text-muted-foreground">{metric.description}</td>
          </tr>
        ))}
      </DataTable>

      {summary.notes.length > 0 && (
        <Alert variant="muted" title="Değerlendirme notları">
          <ul className="list-disc space-y-1 pl-4">
            {summary.notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        </Alert>
      )}
    </div>
  )
}

/* -------------------------------------------------------------------- page */

export function MethodologyPage() {
  usePageTitle('Metodoloji')

  return (
    <div className="container space-y-8 py-10 sm:py-14">
      <header className="max-w-3xl space-y-3">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">
          Metodoloji
        </p>
        <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">
          Skor nasıl hesaplanıyor, neyi ölçmüyor?
        </h1>
        <p className="text-sm leading-relaxed text-muted-foreground">
          Bu sayfa, arayüzde gördüğünüz her sayının nereden geldiğini anlatır: hangi model, hangi
          ağırlık, hangi eşik ve hangi belirsizlik. Sistem bir işe alım karar aracı değildir; tek
          bir CV ile tek bir ilan arasındaki teknik uyumu ölçer.
        </p>
        <div className="flex flex-wrap gap-3">
          <Button asChild>
            <Link to={ROUTES.analysis}>Analize başla</Link>
          </Button>
        </div>
      </header>

      <nav aria-label="Sayfa içeriği" className="surface-card p-5">
        <h2 className="text-sm font-semibold">İçindekiler</h2>
        <ol className="mt-3 grid gap-x-6 gap-y-1.5 text-sm sm:grid-cols-2 lg:grid-cols-3">
          {TOC.map((entry, index) => (
            <li key={entry.id} className="flex gap-2">
              <span className="tabular-nums text-muted-foreground">{index + 1}.</span>
              <a
                href={`#${entry.id}`}
                className="rounded text-primary underline-offset-4 hover:underline"
              >
                {entry.label}
              </a>
            </li>
          ))}
        </ol>
      </nav>

      <div className="animate-fade-up space-y-6">
        <Section
          id="formul"
          Icon={Calculator}
          title="1. Skor formülü"
          description="Genel skor, yedi bileşenin ağırlıklı toplamıdır — başka hiçbir düzeltme uygulanmaz."
        >
          <Formula>{'overall = Σ ( sub_score_i × weight_i ),   Σ weight_i = 1.0'}</Formula>
          <p>
            Ağırlıklar sunucu yapılandırmasından gelir. Toplamları 1,0 değilse uygulama açılışta
            hata verip durur; yani bozuk bir ağırlık kümesiyle skor üretilmesi mümkün değildir.
            Arayüz skoru asla yeniden hesaplamaz: her sayı motorun raporladığı değerdir.
          </p>
        </Section>

        <Section
          id="modeller"
          Icon={Boxes}
          title="2. Dil modelleri ve gömme katmanı"
          description="Üç gömme arka ucu tek bir protokolün arkasında, öncelik sırasıyla denenir."
        >
          <p>
            Modeller yerelde, süreç başına bir kez yüklenir; hiçbir belge dışarıdaki bir servise
            gönderilmez. Yükleme sırası şudur:
          </p>
          <DataTable
            caption="Gömme arka uçları, öncelik sırası ve devreye girme koşulları."
            columns={['Öncelik', 'Arka uç', 'Koşul']}
          >
            {BACKENDS.map((backend) => (
              <tr
                key={backend.name}
                className="border-b border-border/70 align-top last:border-b-0"
              >
                <th scope="row" className="px-3 py-3 text-left font-medium tabular-nums">
                  {backend.priority}
                </th>
                <td className="px-3 py-3">
                  <span className="block font-medium">{backend.label}</span>
                  <span className="font-mono text-xs text-muted-foreground">{backend.name}</span>
                </td>
                <td className="px-3 py-3 text-muted-foreground">{backend.condition}</td>
              </tr>
            ))}
          </DataTable>
          <Alert variant="warning" title="Kademeli düşüş politikası">
            <p>
              Üçüncü seçenek devreye girdiğinde sonuçtaki “yedek model” işareti açılır ve arayüzde
              açıkça gösterilir. Semantik bileşenin güveni 0,45 ile sınırlanır. Sessizce düşük
              kaliteli sonuç üretilmez.
            </p>
          </Alert>
        </Section>

        <Section
          id="taksonomi"
          Icon={Layers}
          title="3. Yetkinlik taksonomisi ve eşleştirme"
          description="Her yetkinlik, kanonik bir ada, eş anlamlılara ve bir kategoriye sahiptir."
        >
          <p>
            Taksonomi; programlama dilleri, backend, frontend, veri bilimi, veritabanları, DevOps,
            bulut, makine öğrenmesi, derin öğrenme, doğal dil işleme, bilgisayarlı görü, mobil,
            gömülü sistemler, test, sürüm kontrolü, işletim sistemleri, proje yönetimi ve iletişim
            becerileri gibi kategorilere ayrılmıştır. Yürürlükteki sürüm ve içerdiği yetkinlik
            sayısı hem analiz künyesinde hem de bu sayfanın sonundaki servis durumu panelinde
            raporlanır.
          </p>
          <p>
            İlandaki bir gereksinim ile CV’deki bir ifade altı teknikle eşleştirilir. Her tekniğin
            üretebileceği en yüksek güven sabittir; böylece yaklaşık bir eşleşme hiçbir zaman
            birebir eşleşme kadar kesin sayılmaz.
          </p>
          <DataTable
            caption="Eşleştirme teknikleri ve üretebilecekleri en yüksek güven değeri."
            columns={['Teknik', 'Güven tavanı']}
          >
            {MATCH_TYPE_CEILINGS.map((row) => (
              <tr key={row.type} className="border-b border-border/70 last:border-b-0">
                <th scope="row" className="px-3 py-3 text-left font-medium">
                  {matchTypeLabel(row.type)}
                  <span className="ml-2 font-mono text-xs font-normal text-muted-foreground">
                    {row.type}
                  </span>
                </th>
                <td className="px-3 py-3 tabular-nums">{formatConfidence(row.ceiling)}</td>
              </tr>
            ))}
          </DataTable>
          <p>
            Güveni {formatConfidence(SKILL_MATCH_THRESHOLD)} eşiğinin altında kalan aday “eşleşti”
            sayılmaz; {formatConfidence(PARTIAL_MATCH_THRESHOLD)} ile bu eşik arasındakiler “kısmi
            eşleşme” olarak raporlanır ve yarım ağırlıkla puanlanır.
          </p>
        </Section>

        <Section
          id="agirliklar"
          Icon={Scale}
          title="4. Ağırlık tablosu"
          description="Varsayılan ağırlıklar ve hangi modülün ürettiği."
        >
          <DataTable
            caption="Puan bileşenleri, varsayılan ağırlıkları ve kaynak modülleri."
            columns={['Bileşen', 'Ağırlık', 'Kaynak modül']}
          >
            {DEFAULT_WEIGHTS.map((row) => (
              <tr key={row.component} className="border-b border-border/70 last:border-b-0">
                <th scope="row" className="px-3 py-3 text-left font-medium">
                  {componentLabel(row.component)}
                </th>
                <td className="px-3 py-3 tabular-nums">{formatPercent(row.weight)}</td>
                <td className="px-3 py-3 font-mono text-xs text-muted-foreground">{row.module}</td>
              </tr>
            ))}
            <tr className="border-t-2 border-border font-semibold">
              <th scope="row" className="px-3 py-3 text-left">
                Toplam
              </th>
              <td className="px-3 py-3 tabular-nums">{formatPercent(WEIGHT_TOTAL)}</td>
              <td className="px-3 py-3" />
            </tr>
          </DataTable>
          <p className="text-muted-foreground">
            Bu değerler uzman kararıyla belirlenmiş varsayılanlardır, etiketli veriyle
            öğrenilmemiştir. Sunucu yapılandırmasıyla değiştirilebilirler; bir analizde fiilen
            kullanılan etkin ağırlıklar her alt skor kartında ayrıca gösterilir.
          </p>
        </Section>

        <Section
          id="alt-skorlar"
          Icon={BookOpenCheck}
          title="5. Alt skorların hesabı"
          description="Her bileşenin 0–100 arası puanı nasıl oluşuyor."
        >
          <div className="space-y-2">
            <h3 className="text-base font-semibold">Zorunlu ve tercih edilen yetkinlikler</h3>
            <Formula>
              {[
                'score          = 100 × ( Σ w(match) ) / ( Σ w(requirement) )',
                'w(requirement) = 1.0',
                'w(match)       = confidence × status_factor',
                'status_factor  = 1.0 (eşleşti) | 0.5 (kısmi) | 0.0 (eksik)',
              ].join('\n')}
            </Formula>
            <p className="text-muted-foreground">
              İlanda hiç zorunlu (ya da tercih edilen) beceri tespit edilemediyse bileşen veri dışı
              sayılır; sıfır puan verilmez.
            </p>
          </div>

          <div className="space-y-2">
            <h3 className="text-base font-semibold">Semantik uyum</h3>
            <p>
              Tek bir “tüm CV ↔ tüm ilan” karşılaştırması yapılmaz. Dört ayrı karşılaştırmanın
              ağırlıklı ortalaması alınır:
            </p>
            <DataTable
              caption="Semantik uyumu oluşturan dört karşılaştırma ve iç ağırlıkları."
              columns={['Karşılaştırma', 'Ağırlık']}
            >
              {SEMANTIC_PAIRS.map((pair) => (
                <tr key={pair.label} className="border-b border-border/70 last:border-b-0">
                  <th scope="row" className="px-3 py-3 text-left font-medium">
                    {pair.label}
                  </th>
                  <td className="px-3 py-3 tabular-nums">{formatPercent(pair.weight)}</td>
                </tr>
              ))}
            </DataTable>
          </div>

          <div className="space-y-2">
            <h3 className="text-base font-semibold">Deneyim uyumu</h3>
            <Formula>
              {[
                'ratio = detected_years / required_years',
                'score = 100                          , ratio ≥ 1.0',
                '      = 55 + 45 × (ratio − 0.5)/0.5  , 0.5 ≤ ratio < 1.0',
                '      = 110 × ratio                  , ratio < 0.5',
              ].join('\n')}
            </Formula>
            <ul className="list-disc space-y-1 pl-5 text-muted-foreground">
              <li>İlan süre belirtmiyorsa bileşen veri dışıdır.</li>
              <li>
                CV’den güvenilir süre çıkarılamazsa bileşen veri dışıdır — “0 yıl” varsayılmaz.
              </li>
              <li>
                Örtüşen dönemler birleştirilir; staj süresi ayrı tutulur ve profesyonel deneyimin
                yarısı ağırlığıyla sayılır.
              </li>
              <li>
                Deneyim metinleriyle ilan sorumlulukları arasındaki benzerlik ±10 puanlık bir alan
                uyumu düzeltmesi uygular.
              </li>
            </ul>
          </div>

          <div className="space-y-2">
            <h3 className="text-base font-semibold">Eğitim uyumu</h3>
            <p className="text-muted-foreground">
              Yalnızca ilanın gereksinimi üzerinden puanlanır. Üniversite adı, prestiji veya
              sıralaması hiçbir şekilde kullanılmaz.
            </p>
            <DataTable caption="Eğitim uyumu puan tablosu." columns={['Durum', 'Puan']}>
              {EDUCATION_RULES.map((rule) => (
                <tr key={rule.situation} className="border-b border-border/70 last:border-b-0">
                  <th scope="row" className="px-3 py-3 text-left font-medium">
                    {rule.situation}
                  </th>
                  <td className="px-3 py-3 tabular-nums">{rule.score}</td>
                </tr>
              ))}
            </DataTable>
          </div>

          <div className="space-y-2">
            <h3 className="text-base font-semibold">Anahtar kelime kapsamı ve proje uygunluğu</h3>
            <Formula>
              {[
                'keyword_coverage = 100 × covered / total        (total < 3 ise veri dışı)',
                'project_relevance = 100 × ( 0.6 × calibrated_best_similarity',
                '                          + 0.4 × technology_overlap )',
              ].join('\n')}
            </Formula>
            <p className="text-muted-foreground">
              Anahtar kelimeler ilandan çıkarılan, beceri sayılmayan alan terimleridir. CV’de proje
              bölümü yoksa proje bileşeni veri dışıdır; sıfır puan verilmez.
            </p>
          </div>
        </Section>

        <Section
          id="kalibrasyon"
          Icon={Scan}
          title="6. Semantik kalibrasyon"
          description="Ham kosinüs benzerliği neden doğrudan yüzdeye çevrilmiyor."
        >
          <Formula>
            {[
              'calibrated = clamp( (raw − FLOOR) / (CEILING − FLOOR), 0, 1 )',
              'score      = 100 × calibrated',
              'FLOOR = 0.15      CEILING = 0.78',
            ].join('\n')}
          </Formula>
          <p>
            Çok dilli gömme modellerinde birbiriyle ilgisiz iki teknik metin bile yaklaşık 0,15–0,30
            bandında kosinüs üretir. Ham değeri doğrudan yüzdeye çevirmek her CV’ye hak edilmemiş
            bir taban puan verirdi; bu yüzden 0,15 taban kabul edilir. Tavan 0,78’dir: aynı rol için
            yazılmış iki farklı metin pratikte 0,75–0,85 aralığında doyuma ulaşır, dolayısıyla bu
            noktadan sonrasını ödüllendirmek ayırt edici değildir.
          </p>
          <p className="text-muted-foreground">
            Aynı kalibrasyon sözcüksel yedek arka uçta da uygulanır; ancak o modda bileşen güveni
            0,45 ile sınırlandırılır. Bu iki sabit gözleme dayalı seçimlerdir, etiketli veriyle
            öğrenilmiş değildir.
          </p>
        </Section>

        <Section
          id="eksik-veri"
          Icon={CircleHelp}
          title="7. Eksik veri politikası"
          description="Ölçülemeyen bir bileşen sıfır puan olarak sayılmaz."
        >
          <Formula>{'effective_weight_i = weight_i / Σ_{j ∈ veri bulunan} weight_j'}</Formula>
          <p>
            Bir bileşen için yeterli veri yoksa (“ilan eğitim istemiyor”, “CV’de proje bölümü yok”,
            “deneyim süresi çıkarılamadı” gibi) o bileşen puanlamanın dışında bırakılır ve ağırlığı,
            veri bulunan bileşenlere kendi ağırlıkları oranında dağıtılır. Böylece eksik veri skoru
            aşağı çekmez.
          </p>
          <p className="text-muted-foreground">
            Dağıtım sonrası fiilen kullanılan ağırlıklar ve dışarıda kalan bileşenlerin listesi
            sonuç yanıtında raporlanır; arayüzde hem alt skor kartlarında hem de sonuç sayfasının
            uyarı kutusunda görünür.
          </p>
        </Section>

        <Section
          id="guven"
          Icon={Activity}
          title="8. Güven sistemi"
          description="Her alt skorun kendi güveni vardır; genel güven bunların ağırlıklı ortalamasıdır."
        >
          <Formula>{'overall_confidence = Σ ( confidence_i × effective_weight_i )'}</Formula>
          <p>Güveni düşüren etkenler:</p>
          <ul className="list-disc space-y-1 pl-5 text-muted-foreground">
            <li>sözcüksel yedek arka ucun devrede olması,</li>
            <li>CV’de tespit edilemeyen bölümler,</li>
            <li>tarih ayrıştırmasındaki belirsizlik,</li>
            <li>ilanda çok az sayıda zorunlu beceri bulunması,</li>
            <li>çok kısa CV veya ilan metni.</li>
          </ul>
          <p>
            Düşük güvenle ölçülen alanlar sonuç sayfasında ayrı bir uyarı olarak listelenir; skorun
            yanında güven düzeyi görünmeden hiçbir sayı sunulmaz.
          </p>
        </Section>

        <Section
          id="bantlar"
          Icon={Scale}
          title="9. Skor bantları"
          description="Sayısal skorun sözel karşılığı."
        >
          <DataTable
            caption="Skor aralıkları ve karşılık gelen bantlar."
            columns={['Aralık', 'Bant']}
          >
            {BAND_ORDER.map((level) => {
              const [min, max] = MATCH_LEVEL_RANGES[level]
              return (
                <tr key={level} className="border-b border-border/70 last:border-b-0">
                  <th scope="row" className="px-3 py-3 text-left font-medium tabular-nums">
                    {min}–{max}
                  </th>
                  <td className="px-3 py-3">{matchLevelLabel(level)}</td>
                </tr>
              )
            })}
          </DataTable>
          <p className="text-muted-foreground">
            Bantlar yalnızca okumayı kolaylaştırmak içindir. Skor, tek bir CV ile tek bir ilan
            arasındaki uyumu anlatır; farklı ilanlar arasında ya da adaylar arasında
            karşılaştırılabilir bir ölçü değildir.
          </p>
        </Section>

        <Section
          id="gizlilik"
          Icon={ShieldCheck}
          title="10. Gizlilik yaklaşımı"
          description="Belgeler saklanmaz, kişisel bilgiler ayrıştırmadan önce maskelenir."
        >
          <Alert variant="success" title="Kısaca">
            <p>{PRIVACY_NOTICE}</p>
          </Alert>

          <DataTable
            caption="Puanlamaya dahil edilmeyen alanlar ve uygulanan maskeleme."
            columns={['Alan', 'Maskeleme']}
          >
            {MASKED_FIELDS.map((row) => (
              <tr key={row.field} className="border-b border-border/70 align-top last:border-b-0">
                <th scope="row" className="px-3 py-3 text-left font-medium">
                  {row.field}
                </th>
                <td className="px-3 py-3 font-mono text-xs text-muted-foreground">{row.mask}</td>
              </tr>
            ))}
          </DataTable>

          <div className="space-y-2">
            <h3 className="text-base font-semibold">Veri yaşam döngüsü</h3>
            <Formula>
              {[
                'Yükleme  →  bellek içi bayt dizisi',
                '         →  geçici dosya (rastgele ad, yalnızca sahibine açık)',
                '         →  metin çıkarma',
                '         →  kişisel veri maskeleme',
                '         →  ayrıştırma / skorlama',
                '         →  geçici dosya SİLİNİR',
                '         →  sonuç bellekte, yaşam süresi kadar',
                '         →  süre dolunca otomatik silinir',
              ].join('\n')}
            </Formula>
            <ul className="list-disc space-y-1 pl-5 text-muted-foreground">
              <li>Varsayılan saklama süresi 30 dakikadır; sonuç bu sürenin sonunda silinir.</li>
              <li>Analizi istediğiniz an silmek için sonuç kaydının silinmesi yeterlidir.</li>
              <li>Diskte kalıcı depolama, veritabanı veya nesne deposu yoktur.</li>
              <li>
                Ham CV metni sonuç şemasında bir alan olarak bulunmaz; bu bir politika değil, tip
                düzeyinde bir kısıttır.
              </li>
              <li>
                Loglara belge metni, dosya adı içeriği, isim, e-posta, telefon veya kanıt alıntısı
                yazılmaz; yalnızca istek kimliği, uç nokta, süre, hata kodu, dosya boyutu, sayfa
                sayısı, dil ve aşama adı loglanır.
              </li>
              <li>
                Tarayıcı tarafında CV içeriği yerel depolamaya yazılmaz, adres çubuğunda yalnızca
                rastgele üretilmiş analiz kimliği bulunur, üçüncü taraf analitik veya izleyici
                yoktur.
              </li>
              <li>
                İlan metni React içinde düz metin olarak render edilir; HTML olarak yorumlanmaz.
              </li>
            </ul>
          </div>

          <div className="space-y-2">
            <h3 className="text-base font-semibold">Dosya güvenliği</h3>
            <p className="text-muted-foreground">
              Uzantıya tek başına güvenilmez: PDF ve DOCX dosyalarının imzası doğrulanır, arşiv
              içeriği yol ve sıkıştırma oranı açısından denetlenir, dosya adındaki yol ayırıcıları
              ve kontrol karakterleri reddedilir. CV için 10 MB, ilan dosyası için 5 MB sınırı
              geçerlidir.
            </p>
          </div>
        </Section>

        <Section
          id="etik"
          Icon={ShieldCheck}
          title="11. Etik ilkeler"
          description="Ürünün kendine koyduğu sınırlar."
        >
          <BulletList items={ETHICAL_PRINCIPLES} />
        </Section>

        <Section
          id="karar-vermez"
          Icon={Ban}
          title="12. Sistemin karar vermediği şeyler"
          description="Skorun kapsamı dışında kalan her şey."
        >
          <ul className="space-y-2">
            {NOT_DECIDED.map((item) => (
              <li key={item} className="flex items-start gap-2">
                <Ban className="mt-0.5 size-4 shrink-0 text-danger" aria-hidden="true" />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </Section>

        <Section
          id="sinirlamalar"
          Icon={TriangleAlert}
          title="13. Bilinen sınırlamalar"
          description="Sonucu yorumlarken bilmeniz gerekenler."
        >
          <ul className="space-y-3">
            {KNOWN_LIMITATIONS.map((limitation) => (
              <li key={limitation.title} className="rounded-lg border border-border p-4">
                <div className="flex items-start gap-2">
                  <TriangleAlert
                    className="mt-0.5 size-4 shrink-0 text-warning"
                    aria-hidden="true"
                  />
                  <div>
                    <h3 className="text-sm font-semibold">{limitation.title}</h3>
                    <p className="mt-1 text-sm text-muted-foreground">{limitation.detail}</p>
                  </div>
                </div>
              </li>
            ))}
          </ul>
        </Section>

        <Section
          id="degerlendirme"
          Icon={FlaskConical}
          title="14. Değerlendirme sonuçları"
          description="Motorun ölçülmüş başarımı — varsa."
        >
          <EvaluationSection />
        </Section>

        <Section
          id="servis-durumu"
          Icon={Activity}
          title="15. Servis durumu"
          description="Şu anda hangi model ve arka uç devrede."
        >
          <ReadinessPanel />
        </Section>
      </div>
    </div>
  )
}

export default MethodologyPage
