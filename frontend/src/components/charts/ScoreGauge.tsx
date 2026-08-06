import { PolarAngleAxis, RadialBar, RadialBarChart, ResponsiveContainer, Tooltip } from 'recharts'

import {
  chartTooltipStyle,
  useChartPalette,
  type ChartTooltipContentProps,
} from '@/components/charts/chart-theme'
import { formatScore, matchLevelLabel, scoreToneVariable } from '@/lib/formatters'
import { cn } from '@/lib/utils'
import type { MatchLevel } from '@/types/api'

export interface ScoreGaugeProps {
  score: number
  level: MatchLevel
  size?: 'sm' | 'lg'
  /** Explicit chart height in pixels; derived from `size` when omitted. */
  height?: number
  className?: string
}

interface GaugeDatum {
  label: string
  value: number
  levelLabel: string
}

const SIZE_TOKENS = {
  sm: {
    height: 168,
    innerRadius: '68%',
    outerRadius: '98%',
    scoreClass: 'text-3xl',
    unitClass: 'text-xs',
    labelClass: 'text-[11px]',
  },
  lg: {
    height: 252,
    innerRadius: '72%',
    outerRadius: '98%',
    scoreClass: 'text-5xl sm:text-6xl',
    unitClass: 'text-sm',
    labelClass: 'text-sm',
  },
} as const

function GaugeTooltip({ active, payload }: ChartTooltipContentProps<GaugeDatum>) {
  const palette = useChartPalette()
  const datum = active ? payload?.[0]?.payload : undefined
  if (!datum) return null

  return (
    <div style={chartTooltipStyle(palette)}>
      <p className="font-semibold">{datum.label}</p>
      <p>{`${formatScore(datum.value)} / 100 · ${datum.levelLabel}`}</p>
    </div>
  )
}

/**
 * Radial gauge for the overall match score. The number itself is rendered as
 * HTML on top of the arc (not as SVG text) so it scales with the type system
 * and stays selectable.
 */
export function ScoreGauge({ score, level, size = 'lg', height, className }: ScoreGaugeProps) {
  const palette = useChartPalette()
  const tokens = SIZE_TOKENS[size]

  // Purely defensive: the API already returns a 0..100 score.
  const value = Math.min(100, Math.max(0, score))
  const levelLabel = matchLevelLabel(level)
  const tone = scoreToneVariable(value)
  const data: GaugeDatum[] = [{ label: 'Genel uyum skoru', value, levelLabel }]

  const ariaLabel =
    `Genel uyum skoru ${formatScore(value)} / 100, ` + levelLabel.toLocaleLowerCase('tr-TR')

  return (
    <div className={cn('relative w-full', className)} data-testid="score-gauge">
      <div role="img" aria-label={ariaLabel} style={{ height: height ?? tokens.height }}>
        <ResponsiveContainer width="100%" height="100%">
          <RadialBarChart
            data={data}
            startAngle={210}
            endAngle={-30}
            innerRadius={tokens.innerRadius}
            outerRadius={tokens.outerRadius}
          >
            <PolarAngleAxis type="number" domain={[0, 100]} angleAxisId={0} tick={false} />
            <RadialBar
              dataKey="value"
              fill={tone}
              cornerRadius={999}
              background={{ fill: palette.grid }}
              isAnimationActive={false}
            />
            <Tooltip content={<GaugeTooltip />} cursor={false} />
          </RadialBarChart>
        </ResponsiveContainer>
      </div>

      {/*
        The centred readout inherits its colour from the surrounding surface so
        the gauge stays legible both on a white card and on the navy score hero.
        The score band is carried by the arc colour *and* by the label below it.
      */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center gap-1"
      >
        <p className="flex items-baseline gap-1">
          <span
            data-testid="overall-score-value"
            className={cn('font-semibold leading-none', tokens.scoreClass)}
          >
            {formatScore(value)}
          </span>
          <span className={cn('font-medium opacity-70', tokens.unitClass)}>/ 100</span>
        </p>
        <p className={cn('font-medium opacity-80', tokens.labelClass)}>{levelLabel}</p>
      </div>
    </div>
  )
}
