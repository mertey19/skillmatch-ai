/**
 * Static copy of the landing page: the hero bullet list, the trust points, the
 * score band table, the feature cards, the three steps and the privacy points.
 *
 * It lives next to the section components so the marketing copy can be edited
 * without touching JSX, and so every list is typed instead of being an ad-hoc
 * array literal inside a component.
 */
import {
  BrainCircuit,
  ClipboardPaste,
  Cpu,
  FileDown,
  FileSearch,
  Gauge,
  GraduationCap,
  Lightbulb,
  ListChecks,
  Scale,
  ShieldCheck,
  UploadCloud,
  type LucideIcon,
} from 'lucide-react'

import { MATCH_LEVEL_RANGES } from '@/lib/constants'
import { matchLevelLabel, scoreToneVariable } from '@/lib/formatters'
import type { MatchLevel } from '@/types/api'

/** A feature card or a numbered step: one icon, one title, one paragraph. */
export interface IconItem {
  icon: LucideIcon
  title: string
  description: string
}

export interface TrustPoint {
  icon: LucideIcon
  label: string
}

/** One row of the hero's score band legend, precomputed so the UI only reads. */
export interface ScoreBandRow {
  level: MatchLevel
  label: string
  min: number
  max: number
  /** Width share of the band inside the gradient bar. */
  span: number
  /** CSS colour of the band, taken from the shared score tone scale. */
  tone: string
}

/** Score bands in ascending order, mirrored from `docs/scoring.md` §5. */
const SCORE_BANDS: MatchLevel[] = ['low', 'improvable', 'moderate', 'strong', 'excellent']

function bandMidpoint(level: MatchLevel): number {
  const [min, max] = MATCH_LEVEL_RANGES[level]
  return (min + max) / 2
}

export const SCORE_BAND_ROWS: ScoreBandRow[] = SCORE_BANDS.map((level) => {
  const [min, max] = MATCH_LEVEL_RANGES[level]
  return {
    level,
    label: matchLevelLabel(level),
    min,
    max,
    span: max - min + 1,
    tone: scoreToneVariable(bandMidpoint(level)),
  }
})

export const TRUST_POINTS: TrustPoint[] = [
  { icon: Cpu, label: 'Yerel modeller' },
  { icon: ShieldCheck, label: 'Veri saklanmaz' },
  { icon: Scale, label: 'Açıklanabilir skor' },
]

/** What the report actually contains — every line maps to a rendered section. */
export const HERO_OUTPUTS: string[] = [
  '0–100 arası genel uyum skoru ve uyum bandı',
  'Yedi bileşene ayrılmış, ağırlıklı alt skorlar',
  'Eşleşen, kısmi ve eksik yetkinlik listeleri',
  'Deneyim, eğitim ve anahtar kelime karşılaştırması',
  'Önceliklendirilmiş CV geliştirme önerileri',
]

export const FEATURES: IconItem[] = [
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

export const STEPS: IconItem[] = [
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

export const PRIVACY_POINTS: string[] = [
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
export const DEMO_BAND_LABELS: Record<string, string> = {
  strong: 'Güçlü uyum',
  moderate: 'Orta uyum',
  weak: 'Düşük uyum',
}

export function demoBandLabel(band: string): string {
  return DEMO_BAND_LABELS[band] ?? band
}
