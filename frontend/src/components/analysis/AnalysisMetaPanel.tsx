import { ShieldCheck, TriangleAlert } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { PRIVACY_NOTICE } from '@/lib/constants'
import { formatDateTime, formatDuration_ms } from '@/lib/formatters'
import type { AnalysisMetadata, EmbeddingBackendKind, LanguagePreference } from '@/types/api'

export interface AnalysisMetaPanelProps {
  metadata: AnalysisMetadata
}

const BACKEND_LABELS: Record<EmbeddingBackendKind, string> = {
  sentence_transformers: 'Sentence-Transformers (cümle gömme)',
  transformers_mean_pooling: 'Transformers — ortalama havuzlama',
  lexical_tfidf: 'Sözcüksel TF-IDF (yedek yöntem)',
}

const LANGUAGE_PREFERENCE_LABELS: Record<LanguagePreference, string> = {
  auto: 'Otomatik algıla',
  tr: 'Türkçe',
  en: 'İngilizce',
}

const NOT_DETECTED = 'Tespit edilemedi'

interface MetaRow {
  key: string
  term: string
  value: string
  mono?: boolean
}

function buildRows(metadata: AnalysisMetadata): MetaRow[] {
  const model = metadata.model_info
  const rows: MetaRow[] = [
    { key: 'model', term: 'Model', value: model.model_name, mono: true },
    { key: 'backend', term: 'Gömme yöntemi', value: BACKEND_LABELS[model.embedding_backend] },
    {
      key: 'dimension',
      term: 'Vektör boyutu',
      value: model.embedding_dimension === null ? NOT_DETECTED : `${model.embedding_dimension}`,
    },
    { key: 'taxonomy', term: 'Taksonomi sürümü', value: model.taxonomy_version, mono: true },
    { key: 'scoring', term: 'Skorlama sürümü', value: model.scoring_version, mono: true },
    { key: 'duration', term: 'Analiz süresi', value: formatDuration_ms(metadata.duration_ms) },
    { key: 'created', term: 'Başlangıç', value: formatDateTime(metadata.created_at) },
    {
      key: 'completed',
      term: 'Tamamlanma',
      value:
        metadata.completed_at === null ? 'Tamamlanmadı' : formatDateTime(metadata.completed_at),
    },
    { key: 'expires', term: 'Otomatik silinme', value: formatDateTime(metadata.expires_at) },
    {
      key: 'language',
      term: 'Dil tercihi',
      value: LANGUAGE_PREFERENCE_LABELS[metadata.options.language_preference],
    },
    {
      key: 'optional-skills',
      term: 'Tercih edilen yetkinlikler',
      value: metadata.options.include_optional_skills ? 'Puanlamaya dahil' : 'Puanlama dışı',
    },
    { key: 'analysis-id', term: 'Analiz kimliği', value: metadata.analysis_id, mono: true },
  ]

  if (metadata.demo_scenario_id !== null) {
    rows.push({
      key: 'demo',
      term: 'Demo senaryosu',
      value: metadata.demo_scenario_id,
      mono: true,
    })
  }

  return rows
}

/** Which model produced this result, how long it took and when it disappears. */
export function AnalysisMetaPanel({ metadata }: AnalysisMetaPanelProps) {
  const rows = buildRows(metadata)
  const model = metadata.model_info

  return (
    <Card data-testid="analysis-meta-panel">
      <CardHeader>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1.5">
            <CardTitle as="h2">Analiz künyesi</CardTitle>
            <CardDescription>
              Sonucun hangi model ve sürümlerle üretildiği — tekrarlanabilirlik için kayıt altında.
            </CardDescription>
          </div>
          {model.is_degraded && (
            <Badge variant="warning">
              <TriangleAlert aria-hidden="true" />
              Yedek model
            </Badge>
          )}
        </div>
      </CardHeader>
      <CardContent className="space-y-5">
        {model.is_degraded && (
          <p className="text-sm leading-relaxed text-muted-foreground">
            {model.degradation_reason ?? 'Birincil gömme modeli yüklenemedi; gerekçe bildirilmedi.'}
          </p>
        )}

        <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
          {rows.map((row) => (
            <div key={row.key} className="min-w-0">
              <dt className="text-xs uppercase tracking-wide text-muted-foreground">{row.term}</dt>
              <dd className={row.mono ? 'break-all font-mono text-sm' : 'text-sm'}>{row.value}</dd>
            </div>
          ))}
        </dl>

        <div className="flex items-start gap-2.5 rounded-lg border border-success/25 bg-success-soft p-3">
          <ShieldCheck className="mt-0.5 size-5 shrink-0 text-success" aria-hidden="true" />
          <p className="text-xs leading-relaxed text-navy-700">
            {PRIVACY_NOTICE} Bu analiz {formatDateTime(metadata.expires_at)} tarihinde sunucudan
            otomatik olarak silinir.
          </p>
        </div>
      </CardContent>
    </Card>
  )
}
