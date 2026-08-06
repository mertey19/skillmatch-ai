import { FlaskConical } from 'lucide-react'

import { MethodologySection } from '@/components/methodology/MethodologySection'
import { DataTable } from '@/components/methodology/methodology-primitives'
import { Badge } from '@/components/ui/badge'
import { Alert } from '@/components/ui/primitives'
import {
  EVALUATION_COMMAND,
  EVALUATION_OUTPUT_PATH,
  EVALUATION_RESULTS,
  PLANNED_EVALUATION_METRICS,
  formatMetricValue,
  metricDirectionLabel,
} from '@/features/analysis/utils/evaluation-summary'

/**
 * Body of the evaluation section: either the measured run or an explicit
 * "not produced yet" state. Local to this file because the branch only makes
 * sense inside the section card above it.
 */
function EvaluationBody() {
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

/**
 * Section 14: the measured performance of the matching engine.
 *
 * Its own file because it is the only section whose content depends on whether
 * `make evaluate` has been run on this checkout — and the empty case has to
 * stay an explicit statement rather than an invented number.
 */
export function EvaluationMetricsSection() {
  return (
    <MethodologySection id="degerlendirme" icon={FlaskConical}>
      <EvaluationBody />
    </MethodologySection>
  )
}
