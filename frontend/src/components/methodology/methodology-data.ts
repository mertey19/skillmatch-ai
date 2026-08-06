/**
 * Static content of the methodology page: the section index, every constant
 * table and every formula block the page renders.
 *
 * The numbers mirror `docs/scoring.md` and `docs/privacy.md`; they are copied,
 * never computed from a response. Live content (readiness, evaluation results)
 * comes from its own modules and is deliberately absent here.
 */
import type { MatchLevel, MatchType, ScoreComponent } from '@/types/api'

/* ------------------------------------------------------------- section index */

/** Anchor ids of the numbered sections, in render order. */
export type MethodologySectionId =
  | 'formul'
  | 'modeller'
  | 'taksonomi'
  | 'agirliklar'
  | 'alt-skorlar'
  | 'kalibrasyon'
  | 'eksik-veri'
  | 'guven'
  | 'bantlar'
  | 'gizlilik'
  | 'etik'
  | 'karar-vermez'
  | 'sinirlamalar'
  | 'degerlendirme'
  | 'servis-durumu'

export interface MethodologySectionMeta {
  id: MethodologySectionId
  /** Position in the page; shown in the table of contents. */
  number: number
  /** Table-of-contents label, without the leading number. */
  label: string
  /** Card heading: the number and the label. */
  heading: string
  /** One-line summary rendered under the heading. */
  description: string
}

/** A section before its number and heading are derived from the order. */
interface MethodologySectionSource {
  id: MethodologySectionId
  label: string
  description: string
}

const SECTION_SOURCES: MethodologySectionSource[] = [
  {
    id: 'formul',
    label: 'Skor formülü',
    description:
      'Genel skor, yedi bileşenin ağırlıklı toplamıdır — başka hiçbir düzeltme uygulanmaz.',
  },
  {
    id: 'modeller',
    label: 'Dil modelleri ve gömme katmanı',
    description: 'Üç gömme arka ucu tek bir protokolün arkasında, öncelik sırasıyla denenir.',
  },
  {
    id: 'taksonomi',
    label: 'Yetkinlik taksonomisi ve eşleştirme',
    description: 'Her yetkinlik, kanonik bir ada, eş anlamlılara ve bir kategoriye sahiptir.',
  },
  {
    id: 'agirliklar',
    label: 'Ağırlık tablosu',
    description: 'Varsayılan ağırlıklar ve hangi modülün ürettiği.',
  },
  {
    id: 'alt-skorlar',
    label: 'Alt skorların hesabı',
    description: 'Her bileşenin 0–100 arası puanı nasıl oluşuyor.',
  },
  {
    id: 'kalibrasyon',
    label: 'Semantik kalibrasyon',
    description: 'Ham kosinüs benzerliği neden doğrudan yüzdeye çevrilmiyor.',
  },
  {
    id: 'eksik-veri',
    label: 'Eksik veri politikası',
    description: 'Ölçülemeyen bir bileşen sıfır puan olarak sayılmaz.',
  },
  {
    id: 'guven',
    label: 'Güven sistemi',
    description:
      'Her alt skorun kendi güveni vardır; genel güven bunların ağırlıklı ortalamasıdır.',
  },
  {
    id: 'bantlar',
    label: 'Skor bantları',
    description: 'Sayısal skorun sözel karşılığı.',
  },
  {
    id: 'gizlilik',
    label: 'Gizlilik yaklaşımı',
    description: 'Belgeler saklanmaz, kişisel bilgiler ayrıştırmadan önce maskelenir.',
  },
  {
    id: 'etik',
    label: 'Etik ilkeler',
    description: 'Ürünün kendine koyduğu sınırlar.',
  },
  {
    id: 'karar-vermez',
    label: 'Sistemin karar vermediği şeyler',
    description: 'Skorun kapsamı dışında kalan her şey.',
  },
  {
    id: 'sinirlamalar',
    label: 'Bilinen sınırlamalar',
    description: 'Sonucu yorumlarken bilmeniz gerekenler.',
  },
  {
    id: 'degerlendirme',
    label: 'Değerlendirme sonuçları',
    description: 'Motorun ölçülmüş başarımı — varsa.',
  },
  {
    id: 'servis-durumu',
    label: 'Servis durumu',
    description: 'Şu anda hangi model ve arka uç devrede.',
  },
]

/**
 * Sections in render order. The list position is the single source of the
 * numbering, so the table of contents and the card headings cannot drift apart.
 */
export const METHODOLOGY_SECTIONS: MethodologySectionMeta[] = SECTION_SOURCES.map(
  (source, index) => ({
    ...source,
    number: index + 1,
    heading: `${index + 1}. ${source.label}`,
  }),
)

const SECTIONS_BY_ID = new Map<MethodologySectionId, MethodologySectionMeta>(
  METHODOLOGY_SECTIONS.map((section): [MethodologySectionId, MethodologySectionMeta] => [
    section.id,
    section,
  ]),
)

/** Heading and description of one section. The id union keeps this total. */
export function methodologySection(id: MethodologySectionId): MethodologySectionMeta {
  const section = SECTIONS_BY_ID.get(id)
  if (section === undefined) throw new Error(`Bilinmeyen metodoloji bölümü: ${id}`)
  return section
}

/* ------------------------------------------------------------------ weights */

/** Default weights and their source module, mirrored from `docs/scoring.md` §1. */
export interface WeightRow {
  component: ScoreComponent
  weight: number
  /** Backend module that produces the sub-score. */
  module: string
}

export const DEFAULT_WEIGHTS: WeightRow[] = [
  { component: 'semantic_similarity', weight: 0.25, module: 'matching/semantic_matcher.py' },
  { component: 'required_skills', weight: 0.25, module: 'matching/skill_matcher.py' },
  { component: 'preferred_skills', weight: 0.1, module: 'matching/skill_matcher.py' },
  { component: 'experience', weight: 0.15, module: 'matching/experience_matcher.py' },
  { component: 'education', weight: 0.08, module: 'matching/education_matcher.py' },
  { component: 'keyword_coverage', weight: 0.07, module: 'matching/keyword_matcher.py' },
  { component: 'project_relevance', weight: 0.1, module: 'matching/project_matcher.py' },
]

/** Sum of the default weights; the engine refuses to start unless it is 1.0. */
export const WEIGHT_TOTAL: number = DEFAULT_WEIGHTS.reduce((sum, row) => sum + row.weight, 0)

/** Semantic comparison pairs and their internal weights, `docs/scoring.md` §2.3. */
export interface SemanticPair {
  label: string
  weight: number
}

export const SEMANTIC_PAIRS: SemanticPair[] = [
  { label: 'CV özeti ↔ ilanın görev tanımı', weight: 0.25 },
  { label: 'Deneyim maddeleri ↔ sorumluluklar (en iyi eşleşmelerin ortalaması)', weight: 0.35 },
  { label: 'Proje açıklamaları ↔ sorumluluklar', weight: 0.25 },
  { label: 'Beceri bağlamı ↔ ilanın teknik gövdesi', weight: 0.15 },
]

/* ----------------------------------------------------------------- backends */

/** Embedding backends in the order `ModelManager` tries them. */
export interface EmbeddingBackend {
  priority: number
  /** Backend id exactly as the API reports it. */
  name: string
  label: string
  /** What has to hold for this backend to be the one that runs. */
  condition: string
}

export const EMBEDDING_BACKENDS: EmbeddingBackend[] = [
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

const EMBEDDING_BACKEND_LABELS: Record<string, string> = {
  sentence_transformers: 'Sentence-Transformers (cümle gömme)',
  transformers_mean_pooling: 'Transformers — ortalama havuzlama',
  lexical_tfidf: 'Sözcüksel TF-IDF (yedek yöntem)',
}

/**
 * Label for a backend id. The readiness endpoint types this field as a plain
 * string, so an unknown id falls back to the raw value instead of an empty cell.
 */
export function embeddingBackendLabel(kind: string): string {
  return EMBEDDING_BACKEND_LABELS[kind] ?? kind
}

/** Backend id that means the deterministic lexical fallback is running. */
export const DEGRADED_BACKEND = 'lexical_tfidf'

/* ----------------------------------------------------------------- matching */

/** Confidence ceiling per matching technique, `docs/scoring.md` §6. */
export interface MatchTypeCeiling {
  type: MatchType
  ceiling: number
}

export const MATCH_TYPE_CEILINGS: MatchTypeCeiling[] = [
  { type: 'exact', ceiling: 1.0 },
  { type: 'normalized', ceiling: 0.99 },
  { type: 'alias', ceiling: 0.98 },
  { type: 'token', ceiling: 0.92 },
  { type: 'fuzzy', ceiling: 0.88 },
  { type: 'semantic', ceiling: 0.82 },
]

/** Below this confidence a candidate is not counted as a match. */
export const SKILL_MATCH_THRESHOLD = 0.72

/** Between this and `SKILL_MATCH_THRESHOLD` a match counts as partial. */
export const PARTIAL_MATCH_THRESHOLD = 0.55

/* ---------------------------------------------------------------- education */

/** Education scoring table, `docs/scoring.md` §2.5. */
export interface EducationRule {
  situation: string
  /** Rendered verbatim: some rows are a number, others "Veri dışı". */
  score: string
}

export const EDUCATION_RULES: EducationRule[] = [
  { situation: 'Derece seviyesi isteneni karşılıyor ve alan eşleşiyor', score: '100' },
  { situation: 'Derece seviyesi isteneni karşılıyor, alan eşleşmiyor', score: '75' },
  { situation: 'Öğrenim sürüyor ve ilan öğrenci / yeni mezun kabul ediyor', score: '85' },
  { situation: 'Öğrenim sürüyor, ilan tamamlanmış derece istiyor', score: '55' },
  { situation: 'Derece seviyesi bir kademe altında', score: '45' },
  { situation: 'Derece seviyesi iki veya daha fazla kademe altında', score: '20' },
  { situation: 'İlan eğitim şartı koymuyor', score: 'Veri dışı' },
  { situation: 'CV’de eğitim tespit edilemedi', score: 'Veri dışı (düşük güven notu)' },
]

/* -------------------------------------------------------------------- bands */

/** Score bands from weakest to strongest; ranges live in `@/lib/constants`. */
export const BAND_ORDER: MatchLevel[] = ['low', 'improvable', 'moderate', 'strong', 'excellent']

/* ------------------------------------------------------------- calibration */

/** Fixed endpoints that map a raw cosine similarity onto the 0–100 scale. */
export interface CalibrationAnchor {
  /** Symbol used inside the calibration formula. */
  symbol: string
  value: number
}

export const SEMANTIC_CALIBRATION_ANCHORS: CalibrationAnchor[] = [
  { symbol: 'FLOOR', value: 0.15 },
  { symbol: 'CEILING', value: 0.78 },
]

const CALIBRATION_ANCHOR_LINE = SEMANTIC_CALIBRATION_ANCHORS.map(
  (anchor) => `${anchor.symbol} = ${anchor.value.toFixed(2)}`,
).join('      ')

/* ----------------------------------------------------------------- formulas */

/** How the overall score is assembled, `docs/scoring.md` §1. */
export const OVERALL_SCORE_FORMULA = 'overall = Σ ( sub_score_i × weight_i ),   Σ weight_i = 1.0'

/** Required and preferred skill coverage, `docs/scoring.md` §2.1. */
export const SKILL_COVERAGE_FORMULA: string = [
  'score          = 100 × ( Σ w(match) ) / ( Σ w(requirement) )',
  'w(requirement) = 1.0',
  'w(match)       = confidence × status_factor',
  'status_factor  = 1.0 (eşleşti) | 0.5 (kısmi) | 0.0 (eksik)',
].join('\n')

/** Experience fit, `docs/scoring.md` §2.4. */
export const EXPERIENCE_SCORE_FORMULA: string = [
  'ratio = detected_years / required_years',
  'score = 100                          , ratio ≥ 1.0',
  '      = 55 + 45 × (ratio − 0.5)/0.5  , 0.5 ≤ ratio < 1.0',
  '      = 110 × ratio                  , ratio < 0.5',
].join('\n')

/** Keyword coverage and project relevance, `docs/scoring.md` §2.6–§2.7. */
export const KEYWORD_PROJECT_FORMULA: string = [
  'keyword_coverage = 100 × covered / total        (total < 3 ise veri dışı)',
  'project_relevance = 100 × ( 0.6 × calibrated_best_similarity',
  '                          + 0.4 × technology_overlap )',
].join('\n')

/** Cosine calibration, built from the anchors above so the two cannot diverge. */
export const SEMANTIC_CALIBRATION_FORMULA: string = [
  'calibrated = clamp( (raw − FLOOR) / (CEILING − FLOOR), 0, 1 )',
  'score      = 100 × calibrated',
  CALIBRATION_ANCHOR_LINE,
].join('\n')

/** Weight redistribution when a component has no data, `docs/scoring.md` §3. */
export const EFFECTIVE_WEIGHT_FORMULA =
  'effective_weight_i = weight_i / Σ_{j ∈ veri bulunan} weight_j'

/** Overall confidence, `docs/scoring.md` §6. */
export const OVERALL_CONFIDENCE_FORMULA =
  'overall_confidence = Σ ( confidence_i × effective_weight_i )'

/** Document lifecycle, `docs/privacy.md` §3. */
export const DATA_LIFECYCLE_FLOW: string = [
  'Yükleme  →  bellek içi bayt dizisi',
  '         →  geçici dosya (rastgele ad, yalnızca sahibine açık)',
  '         →  metin çıkarma',
  '         →  kişisel veri maskeleme',
  '         →  ayrıştırma / skorlama',
  '         →  geçici dosya SİLİNİR',
  '         →  sonuç bellekte, yaşam süresi kadar',
  '         →  süre dolunca otomatik silinir',
].join('\n')

/* --------------------------------------------------------------- prose lists */

/** Caveats printed under the experience formula. */
export const EXPERIENCE_NOTES: string[] = [
  'İlan süre belirtmiyorsa bileşen veri dışıdır.',
  'CV’den güvenilir süre çıkarılamazsa bileşen veri dışıdır — “0 yıl” varsayılmaz.',
  'Örtüşen dönemler birleştirilir; staj süresi ayrı tutulur ve profesyonel deneyimin ' +
    'yarısı ağırlığıyla sayılır.',
  'Deneyim metinleriyle ilan sorumlulukları arasındaki benzerlik ±10 puanlık bir alan ' +
    'uyumu düzeltmesi uygular.',
]

/** What pushes the reported confidence down. */
export const CONFIDENCE_FACTORS: string[] = [
  'sözcüksel yedek arka ucun devrede olması,',
  'CV’de tespit edilemeyen bölümler,',
  'tarih ayrıştırmasındaki belirsizlik,',
  'ilanda çok az sayıda zorunlu beceri bulunması,',
  'çok kısa CV veya ilan metni.',
]

/* ------------------------------------------------------------------ privacy */

/** Fields masked before parsing, `docs/privacy.md` §2. */
export interface MaskedField {
  field: string
  /** Replacement token, or a sentence when the field is never extracted. */
  mask: string
}

export const MASKED_FIELDS: MaskedField[] = [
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

/** Guarantees listed under the data lifecycle diagram. */
export const PRIVACY_LIFECYCLE_NOTES: string[] = [
  'Varsayılan saklama süresi 30 dakikadır; sonuç bu sürenin sonunda silinir.',
  'Analizi istediğiniz an silmek için sonuç kaydının silinmesi yeterlidir.',
  'Diskte kalıcı depolama, veritabanı veya nesne deposu yoktur.',
  'Ham CV metni sonuç şemasında bir alan olarak bulunmaz; bu bir politika değil, tip ' +
    'düzeyinde bir kısıttır.',
  'Loglara belge metni, dosya adı içeriği, isim, e-posta, telefon veya kanıt alıntısı ' +
    'yazılmaz; yalnızca istek kimliği, uç nokta, süre, hata kodu, dosya boyutu, sayfa ' +
    'sayısı, dil ve aşama adı loglanır.',
  'Tarayıcı tarafında CV içeriği yerel depolamaya yazılmaz, adres çubuğunda yalnızca ' +
    'rastgele üretilmiş analiz kimliği bulunur, üçüncü taraf analitik veya izleyici ' +
    'yoktur.',
  'İlan metni React içinde düz metin olarak render edilir; HTML olarak yorumlanmaz.',
]

/* ------------------------------------------------------- ethics and limits */

export const ETHICAL_PRINCIPLES: string[] = [
  'Sistem bir işe alım karar aracı değildir; bir adayı “uygun” veya “uygun değil” diye sınıflandırmaz.',
  'Öneri motoru, adayın sahip olmadığı bir beceriyi CV’ye eklemesini asla önermez; eksik beceriler için öğrenme ve gerçek projeyle kanıtlama önerir.',
  'Üniversite adı, prestiji ve sıralaması bilinçli olarak puanlamanın dışında tutulur.',
  'Kişisel bilgiler ayrıştırmadan önce maskelenir ve hiçbir alt skora girmez.',
  'Her sonuç bir güven seviyesiyle sunulur; düşük güvenli alanlar açıkça listelenir.',
  'Yedek sözcüksel model devredeyse sonuç “yedek model” işaretiyle döner; sessizce düşük kaliteli sonuç üretilmez.',
]

/** Decisions the score explicitly stays out of. */
export const NOT_DECIDED: string[] = [
  'İşe alınıp alınmayacağınıza karar vermez, aday sıralaması üretmez.',
  'Adayları birbiriyle kıyaslamaz; skor yalnızca tek bir CV ile tek bir ilan arasındaki uyumu anlatır.',
  'Yaş, cinsiyet, uyruk, medeni durum, fotoğraf ve isim gibi kişisel özellikleri değerlendirmez.',
  'Mezun olunan okulun itibarına dair bir yargı üretmez.',
  'Maaş, kariyer yolu veya iş değiştirme tavsiyesi vermez.',
  'CV’nizde olmayan bir deneyimi “ekleyin” demez.',
]

export interface KnownLimitation {
  title: string
  detail: string
}

export const KNOWN_LIMITATIONS: KnownLimitation[] = [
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
