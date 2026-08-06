import { confidenceLabel } from '@/lib/formatters'
import type { ConfidenceLevel } from '@/types/api'

export interface ResultsHeaderProps {
  /** Reported by the analysis engine; never derived in the browser. */
  confidenceLevel: ConfidenceLevel
}

/**
 * Kicker, page title and the intro sentence of the results route, including
 * the measured confidence level.
 *
 * It is its own file so `ResultsPage` can stay a composition of sections
 * instead of carrying the page chrome as inline markup.
 */
export function ResultsHeader({ confidenceLevel }: ResultsHeaderProps) {
  return (
    <header className="space-y-2">
      <p className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">
        Analiz sonucu
      </p>
      <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">CV – ilan uyum raporu</h1>
      <p className="max-w-3xl text-sm leading-relaxed text-muted-foreground">
        Aşağıdaki her sayı, analiz motorunun raporladığı değerdir; tarayıcıda yeniden hesaplanmaz.
        Güven düzeyi{' '}
        <span className="font-medium text-foreground">{confidenceLabel(confidenceLevel)}</span>{' '}
        olarak ölçüldü.
      </p>
    </header>
  )
}
