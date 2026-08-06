import {
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
} from 'recharts'

import {
  chartTooltipStyle,
  useChartPalette,
  type ChartTooltipContentProps,
} from '@/components/charts/chart-theme'
import { Alert } from '@/components/ui/primitives'
import { componentLabel, componentShortLabel, formatPercent, formatScore } from '@/lib/formatters'
import { cn } from '@/lib/utils'
import type { ScoreComponent, SubScore } from '@/types/api'

export interface SubScoreRadarProps {
  subScores: SubScore[]
  height?: number
  className?: string
}

interface RadarDatum {
  component: ScoreComponent
  label: string
  fullLabel: string
  score: number
  weight: number
}

/** A radar with fewer than three axes is a line or a dot — not a radar. */
const MIN_RADAR_AXES = 3

const DEFAULT_HEIGHT = 300

function RadarTooltip({ active, payload }: ChartTooltipContentProps<RadarDatum>) {
  const palette = useChartPalette()
  const datum = active ? payload?.[0]?.payload : undefined
  if (!datum) return null

  return (
    <div style={chartTooltipStyle(palette)}>
      <p className="font-semibold">{datum.fullLabel}</p>
      <p>{`Skor: ${formatScore(datum.score)} / 100`}</p>
      <p>{`Ağırlık: ${formatPercent(datum.weight)}`}</p>
    </div>
  )
}

function excludedSentence(excluded: SubScore[]): string {
  const names = excluded.map((item) => componentLabel(item.component)).join(', ')
  return `Veri bulunmadığı için hariç tutulan bileşenler: ${names}`
}

/**
 * Component-score radar. Components the backend marked as `data_available:
 * false` carry no score at all, so they are excluded from the geometry and
 * named underneath the chart instead of being plotted as a zero.
 */
export function SubScoreRadar({ subScores, height, className }: SubScoreRadarProps) {
  const palette = useChartPalette()

  const available = subScores.filter((item) => item.data_available)
  const excluded = subScores.filter((item) => !item.data_available)

  const data: RadarDatum[] = available.map((item) => ({
    component: item.component,
    label: componentShortLabel(item.component),
    fullLabel: componentLabel(item.component),
    score: item.score,
    weight: item.weight,
  }))

  if (data.length < MIN_RADAR_AXES) {
    return (
      <div className={cn('space-y-3', className)} data-testid="sub-score-radar">
        <Alert variant="muted" title="Radar grafiği oluşturulamadı">
          <p>
            {data.length === 0
              ? 'Hiçbir puan bileşeni için veri tespit edilemedi.'
              : `Radar grafiği için en az ${MIN_RADAR_AXES} bileşen gerekiyor; şu anda ` +
                `${data.length} bileşende veri var.`}
          </p>
          {data.length > 0 && (
            <dl className="mt-2 space-y-1">
              {data.map((item) => (
                <div key={item.component} className="flex flex-wrap gap-x-2">
                  <dt className="font-medium">{item.fullLabel}</dt>
                  <dd>{`${formatScore(item.score)} / 100`}</dd>
                </div>
              ))}
            </dl>
          )}
          {excluded.length > 0 && <p className="mt-2">{excludedSentence(excluded)}</p>}
        </Alert>
      </div>
    )
  }

  return (
    <figure className={cn('space-y-2', className)} data-testid="sub-score-radar">
      <div
        role="img"
        aria-label="Puan bileşenlerinin radar grafiği"
        style={{ height: height ?? DEFAULT_HEIGHT }}
      >
        <ResponsiveContainer width="100%" height="100%">
          <RadarChart data={data} outerRadius="72%">
            <PolarGrid stroke={palette.grid} />
            <PolarAngleAxis dataKey="label" tick={{ fill: palette.axis, fontSize: 12 }} />
            <PolarRadiusAxis
              angle={90}
              domain={[0, 100]}
              tickCount={5}
              axisLine={false}
              tick={{ fill: palette.axis, fontSize: 10 }}
            />
            <Radar
              name="Bileşen skoru"
              dataKey="score"
              stroke={palette.series[0]}
              fill={palette.series[0]}
              fillOpacity={0.28}
              isAnimationActive={false}
            />
            <Tooltip content={<RadarTooltip />} />
          </RadarChart>
        </ResponsiveContainer>
      </div>

      {/* The same numbers as text, for screen readers and for copy/paste. */}
      <ul className="sr-only">
        {data.map((item) => (
          <li key={item.component}>
            {`${item.fullLabel}: ${formatScore(item.score)} / 100, ağırlık ${formatPercent(item.weight)}`}
          </li>
        ))}
      </ul>

      {excluded.length > 0 && (
        <figcaption className="text-xs leading-relaxed text-muted-foreground">
          {excludedSentence(excluded)}
        </figcaption>
      )}
    </figure>
  )
}
