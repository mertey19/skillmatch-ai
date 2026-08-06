import { ArrowRight } from 'lucide-react'
import { Link } from 'react-router-dom'

import { SkillCoverageChart } from '@/components/charts/SkillCoverageChart'
import { SubScoreBars } from '@/components/charts/SubScoreBars'
import { SubScoreRadar } from '@/components/charts/SubScoreRadar'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { ROUTES } from '@/lib/constants'
import type { SkillMatchReport, SubScore } from '@/types/api'

export interface ResultsChartsProps {
  analysisId: string
  subScores: SubScore[]
  skills: SkillMatchReport
}

/**
 * The visual half of the results page: the sub-score radar, the sub-score bar
 * chart and the skill coverage chart with its link to the full comparison.
 *
 * The three charts share one file because they read the same score payload and
 * are always rendered together, directly below the score breakdown.
 */
export function ResultsCharts({ analysisId, subScores, skills }: ResultsChartsProps) {
  return (
    <>
      <section className="grid gap-6 lg:grid-cols-2" aria-labelledby="score-charts-title">
        <h2 id="score-charts-title" className="sr-only">
          Bileşen skorlarının grafikleri
        </h2>
        <Card>
          <CardHeader>
            <CardTitle as="h3">Bileşen dengesi</CardTitle>
            <CardDescription>
              Her eksen bir puan bileşenini, uzaklık ise o bileşenin 100 üzerinden skorunu gösterir.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <SubScoreRadar subScores={subScores} />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle as="h3">Bileşen skorları</CardTitle>
            <CardDescription>
              Kesikli çizgi, “orta uyum” bandının başladığı 60 puanlık eşiktir.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <SubScoreBars subScores={subScores} />
          </CardContent>
        </Card>
      </section>

      <section aria-labelledby="skill-coverage-title">
        <Card>
          <CardHeader>
            <CardTitle as="h2" id="skill-coverage-title">
              Yetkinlik kapsamı
            </CardTitle>
            <CardDescription>
              İlanın zorunlu ve tercih edilen yetkinliklerinin CV’deki karşılanma durumu.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <SkillCoverageChart report={skills} />
            <Button asChild variant="outline" size="sm">
              <Link to={ROUTES.comparison(analysisId)}>
                Yetkinlik karşılaştırmasının tamamı
                <ArrowRight aria-hidden="true" />
              </Link>
            </Button>
          </CardContent>
        </Card>
      </section>
    </>
  )
}
