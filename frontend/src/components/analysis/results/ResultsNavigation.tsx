import { Sparkles } from 'lucide-react'
import { Link } from 'react-router-dom'

import { Button } from '@/components/ui/button'
import { ROUTES } from '@/lib/constants'

export interface ResultsNavigationProps {
  analysisId: string
}

/**
 * The "Sonraki adımlar" footer of the results page: recommendations, the skill
 * comparison and starting a new analysis.
 *
 * It is its own file so the set of onward routes is defined in one place and
 * cannot drift from the routes the page actually links to elsewhere.
 */
export function ResultsNavigation({ analysisId }: ResultsNavigationProps) {
  return (
    <section
      className="flex flex-wrap items-center gap-3 border-t border-border pt-8"
      aria-label="Sonraki adımlar"
    >
      <Button asChild>
        <Link to={ROUTES.recommendations(analysisId)}>
          <Sparkles aria-hidden="true" />
          Önerileri görüntüle
        </Link>
      </Button>
      <Button asChild variant="outline">
        <Link to={ROUTES.comparison(analysisId)}>Yetkinlik karşılaştırması</Link>
      </Button>
      <Button asChild variant="ghost">
        <Link to={ROUTES.analysis}>Yeni analiz</Link>
      </Button>
    </section>
  )
}
