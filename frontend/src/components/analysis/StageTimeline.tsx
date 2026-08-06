import { CheckCircle2, Circle, Loader2, type LucideIcon } from 'lucide-react'

import { STAGE_ORDER } from '@/lib/constants'
import { formatPercent, stageLabel } from '@/lib/formatters'
import { cn } from '@/lib/utils'
import type { AnalysisStage } from '@/types/api'

export interface StageTimelineProps {
  stage: AnalysisStage
  /** Ratio in `0..1`, exactly as the backend reports it. */
  progress: number
}

type StepState = 'done' | 'active' | 'pending'

const STEP_STATE_LABELS: Record<StepState, string> = {
  done: 'Tamamlandı',
  active: 'Sürüyor',
  pending: 'Bekliyor',
}

const STEP_ICONS: Record<StepState, LucideIcon> = {
  done: CheckCircle2,
  active: Loader2,
  pending: Circle,
}

/**
 * Index of the stage the backend says we are on.
 *
 * `completed` is past the last step; `failed` (and anything unknown) yields
 * `-1`, which leaves every step pending instead of inventing a position.
 */
function currentStepIndex(stage: AnalysisStage): number {
  if (stage === 'completed') return STAGE_ORDER.length
  return STAGE_ORDER.indexOf(stage)
}

function stepStateFor(index: number, current: number): StepState {
  if (current < 0) return 'pending'
  if (index < current) return 'done'
  if (index === current) return 'active'
  return 'pending'
}

function liveStatusText(stage: AnalysisStage, progress: number): string {
  if (stage === 'completed') return 'Analiz tamamlandı.'
  if (stage === 'failed') return 'Analiz başarısız oldu.'
  const ratio = Math.min(1, Math.max(0, progress))
  return `${stageLabel(stage)} · ${formatPercent(ratio)} tamamlandı`
}

/**
 * Pipeline timeline.
 *
 * Every step's state is derived from the `stage` prop on each render. There is
 * no interval, timeout or animation that could move a step forward on its own:
 * if the backend does not report a new stage, nothing here changes.
 */
export function StageTimeline({ stage, progress }: StageTimelineProps) {
  const current = currentStepIndex(stage)

  return (
    <div data-testid="stage-timeline">
      <ol className="flex flex-col md:flex-row" aria-label="Analiz aşamaları">
        {STAGE_ORDER.map((step, index) => {
          const state = stepStateFor(index, current)
          const Icon = STEP_ICONS[state]
          const isLast = index === STAGE_ORDER.length - 1

          return (
            <li
              key={step}
              data-testid={`stage-step-${step}`}
              data-state={state}
              aria-current={state === 'active' ? 'step' : undefined}
              className={cn(
                'relative flex gap-3 pb-6 last:pb-0',
                'md:flex-1 md:flex-col md:items-center md:gap-2 md:px-1 md:pb-0 md:text-center',
              )}
            >
              {!isLast && (
                <span
                  aria-hidden="true"
                  className={cn(
                    'absolute left-[15px] top-9 h-[calc(100%-2.25rem)] w-px',
                    'md:left-1/2 md:top-4 md:h-px md:w-full',
                    state === 'done' ? 'bg-success' : 'bg-border',
                  )}
                />
              )}

              <span
                className={cn(
                  'relative z-10 grid size-8 shrink-0 place-items-center rounded-full border bg-card',
                  state === 'done' && 'border-success/40 text-success',
                  state === 'active' && 'border-primary text-primary',
                  state === 'pending' && 'border-border text-muted-foreground',
                )}
              >
                <Icon
                  className={cn('size-4', state === 'active' && 'animate-spin')}
                  aria-hidden="true"
                />
              </span>

              <span className="min-w-0">
                <span
                  className={cn(
                    'block text-sm font-medium',
                    state === 'pending' ? 'text-muted-foreground' : 'text-foreground',
                  )}
                >
                  {stageLabel(step)}
                </span>
                <span
                  className={cn(
                    'block text-xs',
                    state === 'done' && 'text-success',
                    state === 'active' && 'text-primary',
                    state === 'pending' && 'text-muted-foreground',
                  )}
                >
                  {STEP_STATE_LABELS[state]}
                </span>
              </span>
            </li>
          )
        })}
      </ol>

      <p
        role="status"
        aria-live="polite"
        data-testid="stage-timeline-status"
        className="mt-5 text-sm font-medium text-foreground md:mt-6"
      >
        {liveStatusText(stage, progress)}
      </p>
    </div>
  )
}
