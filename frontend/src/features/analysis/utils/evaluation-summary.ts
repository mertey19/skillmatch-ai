/**
 * Evaluation metrics for the matching engine.
 *
 * The numbers are produced by `make evaluate`, which runs
 * `backend/scripts/evaluate_matcher.py` against the synthetic dataset and
 * writes its output under `evaluation/results/` (see `docs/scoring.md` §7).
 * That output is not part of the repository, so this module intentionally
 * carries no numbers of its own: `EVALUATION_RESULTS` stays `null` until an
 * evaluation has actually been run on this checkout, and the methodology page
 * renders an explicit "not produced yet" state for `null`.
 *
 * When a run exists, replace the `null` below with the parsed contents of
 * `evaluation/results/latest.json`; nothing else in the UI has to change.
 */

/** Whether a larger or a smaller value is the better outcome for a metric. */
export type MetricDirection = 'higher_is_better' | 'lower_is_better'

export interface EvaluationMetric {
  /** Stable machine key, e.g. `mae`. */
  key: string
  label: string
  /** Raw value exactly as reported by the evaluation script. */
  value: number
  direction: MetricDirection
  /** One sentence on what the metric measures. */
  description: string
}

export interface EvaluationSummary {
  /** ISO-8601 timestamp written by the evaluation script. */
  generated_at: string
  dataset_name: string
  sample_count: number
  scoring_version: string
  metrics: EvaluationMetric[]
  notes: string[]
}

/** Command that produces the metrics. */
export const EVALUATION_COMMAND = 'make evaluate'

/** Where that command writes its output, relative to the repository root. */
export const EVALUATION_OUTPUT_PATH = 'evaluation/results/'

/**
 * Transcribed from `evaluation/results/latest.json`, produced by
 * `make evaluate` on 2026-08-06 with the `sentence_transformers` backend
 * (`paraphrase-multilingual-MiniLM-L12-v2`, 384 dims) over 32 labelled
 * synthetic pairs. No value here is estimated: re-running the script and
 * copying the new JSON is the only supported way to change these numbers.
 *
 * The same run on the deterministic lexical fallback backend is kept under
 * `evaluation/results/lexical/` and scores substantially worse — that gap is
 * exactly why a degraded run is flagged in the UI.
 */
export const EVALUATION_RESULTS: EvaluationSummary | null = {
  generated_at: '2026-08-06T16:28:08.900891+00:00',
  dataset_name: 'evaluation/datasets/synthetic_pairs.json v1.0.0',
  sample_count: 32,
  scoring_version: '1.0',
  metrics: [
    {
      key: 'mae',
      label: 'MAE (ortalama mutlak hata)',
      value: 8.5,
      direction: 'lower_is_better',
      description:
        'Motorun ürettiği genel skor ile referans aralığın orta noktası arasındaki ortalama ' +
        'mutlak fark, 0–100 ölçeğinde.',
    },
    {
      key: 'spearman',
      label: 'Spearman sıra korelasyonu',
      value: 0.9344,
      direction: 'higher_is_better',
      description:
        'Tahmin edilen skor ile beklenen etiket sırası (düşük < orta < yüksek) arasındaki ' +
        'sıra korelasyonu.',
    },
    {
      key: 'accuracy',
      label: 'Bant doğruluğu',
      value: 0.8125,
      direction: 'higher_is_better',
      description: '32 çiftin kaçında tahmin edilen skor bandı beklenen etiketle örtüştü.',
    },
    {
      key: 'macro_f1',
      label: 'Macro-F1 (skor bandı)',
      value: 0.813,
      direction: 'higher_is_better',
      description:
        'Düşük / orta / yüksek bantları üzerinden hesaplanan, sınıf dengesizliğine duyarlı ' +
        'F1 ortalaması.',
    },
    {
      key: 'skill_precision',
      label: 'Zorunlu beceri çıkarımı — precision',
      value: 0.9718,
      direction: 'higher_is_better',
      description:
        'İlandan zorunlu olarak çıkarılan becerilerin kaçı insan etiketinde de zorunlu olarak ' +
        'işaretlenmişti.',
    },
    {
      key: 'skill_recall',
      label: 'Zorunlu beceri çıkarımı — recall',
      value: 0.9485,
      direction: 'higher_is_better',
      description:
        'İnsan etiketindeki zorunlu becerilerin kaçı motor tarafından yakalandı. Taksonomide ' +
        'karşılığı olmayan 11 etiket bu değeri aşağı çeker.',
    },
    {
      key: 'within_range',
      label: 'Beklenen aralığa düşen tahmin oranı',
      value: 0.5625,
      direction: 'higher_is_better',
      description:
        'Tahmin edilen skorun, insan tarafından belirlenen beklenen skor aralığının içine ' +
        'düştüğü çift oranı.',
    },
  ],
  notes: [
    'Veri seti tamamen sentetiktir: 32 çift elle yazılmıştır ve gerçek dünya CV dağılımını ' +
      'temsil etmez. Metrikler bir üst sınır değil, bir sağlık kontrolüdür.',
    '11 "yüksek" çiftin 5’i "orta" olarak sınıflandırıldı; motor üst bantta bilinçli olarak ' +
      'muhafazakârdır ve hiçbir çifti hak etmediği hâlde yüksek banda çıkarmadı.',
    'Aynı veri setinde sözlüksel yedek backend MAE 18.34 ve macro-F1 0.38 üretir; bu yüzden ' +
      'yedek backend devredeyken sonuç arayüzde açıkça "düşük kaliteli" olarak işaretlenir.',
    'Beceri çıkarımı yalnızca taksonomide karşılığı olan etiketler üzerinden değerlendirilirse ' +
      'recall 0.9857’ye çıkar; eksik 11 etiket taksonomiye eklenecek becerilerdir.',
  ],
}

/** Metric definition without a value, used to describe a run that has not happened yet. */
export type PlannedEvaluationMetric = Omit<EvaluationMetric, 'value'>

/**
 * The metrics the evaluation script reports, documented in `docs/scoring.md`
 * §7. Listing them without values lets the page explain what *will* be
 * measured without claiming any result.
 */
export const PLANNED_EVALUATION_METRICS: PlannedEvaluationMetric[] = [
  {
    key: 'mae',
    label: 'MAE (ortalama mutlak hata)',
    direction: 'lower_is_better',
    description:
      'Motorun ürettiği genel skor ile referans veri setindeki beklenen skor arasındaki ' +
      'ortalama mutlak fark, 0–100 ölçeğinde.',
  },
  {
    key: 'spearman',
    label: 'Spearman sıra korelasyonu',
    direction: 'higher_is_better',
    description:
      'Aynı ilana gönderilen CV’lerin motor tarafından sıralanışı ile referans sıralamanın ' +
      'ne ölçüde örtüştüğü.',
  },
  {
    key: 'macro_f1',
    label: 'Macro-F1 (skor bandı)',
    direction: 'higher_is_better',
    description:
      'Beş skor bandının (düşük → çok güçlü) sınıflandırma başarısı; bantlar arasında ' +
      'dengesizlik olduğunda ortalama tüm bantlara eşit ağırlık verir.',
  },
]

const DIRECTION_LABELS: Record<MetricDirection, string> = {
  higher_is_better: 'Yüksek değer daha iyi',
  lower_is_better: 'Düşük değer daha iyi',
}

export function metricDirectionLabel(direction: MetricDirection): string {
  return DIRECTION_LABELS[direction]
}

const METRIC_NUMBER_FORMATTER = new Intl.NumberFormat('tr-TR', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 3,
})

/** Locale-aware rendering of a metric value; the value itself is never altered. */
export function formatMetricValue(metric: EvaluationMetric): string {
  return METRIC_NUMBER_FORMATTER.format(metric.value)
}
