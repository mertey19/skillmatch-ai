import { Check, PlayCircle, RotateCcw } from 'lucide-react'
import { useNavigate } from 'react-router-dom'

import { AnalysisErrorCard } from '@/components/analysis/AnalysisErrorCard'
import { demoBandLabel } from '@/components/home/home-data'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'
import { Alert, Skeleton } from '@/components/ui/primitives'
import { useDemoScenarios, useStartDemoAnalysis } from '@/features/analysis/hooks/use-analysis'
import { ROUTES } from '@/lib/constants'
import type { DemoScenario } from '@/types/api'

export interface DemoScenarioCardProps {
  scenario: DemoScenario
  /** True only for the scenario whose analysis is currently being created. */
  isRunning: boolean
  disabled: boolean
  onRun: (scenarioId: string) => void
}

/**
 * One bundled demo scenario. The `data-testid`, the `data-scenario-id`
 * attribute and the button label are part of the end-to-end contract.
 */
export function DemoScenarioCard({ scenario, isRunning, disabled, onRun }: DemoScenarioCardProps) {
  return (
    <Card
      className="flex h-full flex-col"
      data-testid="demo-scenario-card"
      data-scenario-id={scenario.id}
    >
      <CardHeader>
        <Badge variant="muted" className="self-start">
          Senaryo tasarımı · {demoBandLabel(scenario.expected_band)}
        </Badge>
        <CardTitle as="h3" className="mt-1 text-lg">
          {scenario.title_tr}
        </CardTitle>
        <p className="text-sm font-medium text-primary">{scenario.role}</p>
      </CardHeader>

      <CardContent className="flex-1 space-y-4">
        <p className="text-sm leading-relaxed text-muted-foreground">{scenario.description_tr}</p>
        {scenario.highlights.length > 0 && (
          <ul className="space-y-2">
            {scenario.highlights.map((highlight) => (
              <li key={highlight} className="flex gap-2 text-sm leading-relaxed">
                <Check className="mt-0.5 size-4 shrink-0 text-success" aria-hidden="true" />
                <span>{highlight}</span>
              </li>
            ))}
          </ul>
        )}
      </CardContent>

      <CardFooter>
        <Button
          type="button"
          className="w-full"
          loading={isRunning}
          disabled={disabled}
          onClick={() => onRun(scenario.id)}
        >
          {!isRunning && <PlayCircle aria-hidden="true" />}
          {isRunning ? 'Analiz başlatılıyor…' : 'Bu senaryoyu çalıştır'}
        </Button>
      </CardFooter>
    </Card>
  )
}

/** The section owns its own data fetching, so it needs nothing from the page. */
export type DemoScenarioSectionProps = Record<string, never>

/**
 * "Kendi CV'niz olmadan deneyin": the bundled demo catalogue plus the mutation
 * that starts a real analysis and routes to the progress page.
 *
 * It is its own file because it is the only stateful part of the landing page —
 * it owns the scenarios query, the start-demo mutation and every loading,
 * error and empty branch that goes with them.
 */
export function DemoScenarioSection(_props: DemoScenarioSectionProps) {
  const navigate = useNavigate()
  const scenariosQuery = useDemoScenarios()
  const startDemo = useStartDemoAnalysis()

  const runScenario = (scenarioId: string) => {
    startDemo.mutate(scenarioId, {
      onSuccess: (created) => {
        void navigate(ROUTES.progress(created.analysis_id))
      },
    })
  }

  const scenarios = scenariosQuery.data?.scenarios ?? []

  return (
    <section
      id="demo-senaryolari"
      className="container scroll-mt-20 py-14 sm:py-20"
      aria-labelledby="demo-heading"
    >
      <div className="max-w-2xl">
        <h2 id="demo-heading" className="text-2xl font-semibold tracking-tight sm:text-3xl">
          Kendi CV&apos;niz olmadan deneyin
        </h2>
        <p className="mt-3 text-base leading-relaxed text-muted-foreground">
          Aşağıdaki senaryolar tamamen kurgusal CV ve ilan metinlerinden oluşur. Beklenen bant,
          senaryonun tasarım amacını anlatır; önceden hesaplanmış bir sonuç değildir. Her demo,
          yüklediğiniz bir belgeyle aynı işlem hattından geçer.
        </p>
      </div>

      <div className="mt-10 space-y-6">
        {startDemo.error && (
          <AnalysisErrorCard error={startDemo.error} onRetry={() => startDemo.reset()} />
        )}

        {scenariosQuery.isPending && (
          <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
            {[0, 1, 2].map((index) => (
              <Card key={index} className="p-6">
                <Skeleton className="h-5 w-32" />
                <Skeleton className="mt-4 h-6 w-3/4" />
                <Skeleton className="mt-3 h-4 w-full" />
                <Skeleton className="mt-2 h-4 w-5/6" />
                <Skeleton className="mt-6 h-10 w-full" />
              </Card>
            ))}
            <span className="sr-only" role="status">
              Demo senaryoları yükleniyor…
            </span>
          </div>
        )}

        {scenariosQuery.isError && (
          <Alert variant="danger" title="Demo senaryoları yüklenemedi">
            <p>{scenariosQuery.error.message}</p>
            <div className="mt-3">
              <Button
                type="button"
                variant="outline"
                size="sm"
                loading={scenariosQuery.isFetching}
                onClick={() => void scenariosQuery.refetch()}
              >
                {!scenariosQuery.isFetching && <RotateCcw aria-hidden="true" />}
                Yeniden dene
              </Button>
            </div>
          </Alert>
        )}

        {scenariosQuery.isSuccess && scenarios.length === 0 && (
          <Alert variant="muted" title="Şu anda tanımlı demo senaryosu yok">
            <p>
              Sunucu bu kurulumda demo senaryosu döndürmedi. Kendi CV&apos;niz ve bir iş ilanıyla
              analiz başlatabilirsiniz.
            </p>
          </Alert>
        )}

        {scenarios.length > 0 && (
          <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
            {scenarios.map((scenario) => (
              <DemoScenarioCard
                key={scenario.id}
                scenario={scenario}
                isRunning={startDemo.isPending && startDemo.variables === scenario.id}
                disabled={startDemo.isPending}
                onRun={runScenario}
              />
            ))}
          </div>
        )}
      </div>
    </section>
  )
}
