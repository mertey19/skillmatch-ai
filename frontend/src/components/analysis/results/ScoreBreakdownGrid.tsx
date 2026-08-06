import { SubScoreCard } from '@/components/analysis/SubScoreCard'
import { Alert } from '@/components/ui/primitives'
import { componentLabel } from '@/lib/formatters'
import type { ScoreComponent, SubScore } from '@/types/api'

export interface ScoreBreakdownGridProps {
  subScores: SubScore[]
  /** Components the engine could not score; their weight was redistributed. */
  missingComponents: ScoreComponent[]
}

/**
 * The "Puanı oluşturan bileşenler" section: the note about components that had
 * no data, followed by the grid of `SubScoreCard`s.
 *
 * It is its own file because the caveat and the grid are one unit — the grid
 * must never be shown without the explanation of the redistributed weights.
 */
export function ScoreBreakdownGrid({ subScores, missingComponents }: ScoreBreakdownGridProps) {
  return (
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
        {subScores.map((subScore) => (
          <SubScoreCard key={subScore.component} subScore={subScore} />
        ))}
      </div>
    </section>
  )
}
