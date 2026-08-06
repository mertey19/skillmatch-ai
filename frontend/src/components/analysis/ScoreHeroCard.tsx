import { CheckCircle2, GaugeCircle, ShieldQuestion, XCircle, type LucideIcon } from 'lucide-react'

import { ScoreGauge } from '@/components/charts/ScoreGauge'
import { Alert } from '@/components/ui/primitives'
import {
  confidenceLabel,
  experienceVerdictLabel,
  formatScore,
  matchLevelLabel,
} from '@/lib/formatters'
import type { AnalysisResult } from '@/types/api'

export interface ScoreHeroCardProps {
  result: AnalysisResult
}

interface HeroStat {
  key: string
  label: string
  value: string
  Icon: LucideIcon
}

function buildStats(result: AnalysisResult): HeroStat[] {
  return [
    {
      key: 'matched-required',
      label: 'Eşleşen zorunlu',
      value: `${result.skills.matched_required.length} / ${result.skills.required_total}`,
      Icon: CheckCircle2,
    },
    {
      key: 'missing-required',
      label: 'Eksik zorunlu',
      value: `${result.skills.missing_required.length}`,
      Icon: XCircle,
    },
    {
      key: 'experience',
      label: 'Deneyim uyumu',
      value: experienceVerdictLabel(result.experience.verdict),
      Icon: GaugeCircle,
    },
    {
      key: 'confidence',
      label: 'Güven seviyesi',
      value: confidenceLabel(result.confidence_level),
      Icon: ShieldQuestion,
    },
  ]
}

/**
 * The headline of the results page: the gauge, the band it falls into and the
 * four numbers a candidate looks at first. Every value comes from the API —
 * nothing here is recomputed in the browser.
 */
export function ScoreHeroCard({ result }: ScoreHeroCardProps) {
  const { model_info: modelInfo } = result.metadata
  const stats = buildStats(result)

  return (
    <section
      className="hero-gradient rounded-lg p-6 text-white shadow-card sm:p-8"
      aria-labelledby="score-hero-title"
      data-testid="score-hero-card"
    >
      <div className="grid gap-8 lg:grid-cols-[auto_1fr] lg:items-center">
        {/* The gauge's readout inherits `currentColor`, so it stays white here. */}
        <div className="mx-auto w-full max-w-[18rem] lg:mx-0 lg:w-72">
          <ScoreGauge score={result.overall_score} level={result.score.match_level} size="lg" />
        </div>

        <div className="space-y-4">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-white/60">
            Genel uyum skoru
          </p>
          <div className="space-y-1">
            <h2 id="score-hero-title" className="text-2xl font-semibold sm:text-3xl">
              {matchLevelLabel(result.score.match_level)}
            </h2>
            <p className="text-sm text-white/70">
              <span className="tabular-nums">{formatScore(result.overall_score)}</span> / 100 puan
            </p>
          </div>

          <p className="max-w-2xl text-sm leading-relaxed text-white/80">
            {result.explanation.summary}
          </p>

          <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {stats.map(({ key, label, value, Icon }) => (
              <div key={key} className="rounded-lg bg-white/10 p-3">
                <dt className="flex items-center gap-1.5 text-xs text-white/70">
                  <Icon className="size-3.5 shrink-0" aria-hidden="true" />
                  {label}
                </dt>
                <dd className="mt-1 text-base font-semibold leading-snug">{value}</dd>
              </div>
            ))}
          </dl>
        </div>
      </div>

      {modelInfo.is_degraded && (
        <Alert
          variant="warning"
          title="Analiz yedek model moduyla üretildi"
          className="mt-6"
          data-testid="degraded-model-warning"
        >
          <p>
            {modelInfo.degradation_reason ??
              'Birincil gömme modeli yüklenemedi; gerekçe bildirilmedi.'}
          </p>
          <p>
            Semantik uyum alt skoru ve güven değerleri bu nedenle daha temkinli yorumlanmalıdır.
          </p>
        </Alert>
      )}
    </section>
  )
}
