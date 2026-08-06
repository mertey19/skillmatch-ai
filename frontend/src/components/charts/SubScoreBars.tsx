import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import {
  CHART_MARGIN,
  chartTooltipStyle,
  useChartPalette,
  type ChartTooltipContentProps,
} from '@/components/charts/chart-theme'
import { Alert } from '@/components/ui/primitives'
import { MATCH_LEVEL_RANGES } from '@/lib/constants'
import {
  componentLabel,
  componentShortLabel,
  formatPercent,
  formatScore,
  scoreToneVariable,
} from '@/lib/formatters'
import { cn } from '@/lib/utils'
import type { ScoreComponent, SubScore } from '@/types/api'

export interface SubScoreBarsProps {
  subScores: SubScore[]
  height?: number
  className?: string
}

interface BarDatum {
  component: ScoreComponent
  label: string
  fullLabel: string
  score: number
  weight: number
  weightedPoints: number
  tone: string
}

/** "Orta uyum" starts here — the same band boundary the backend documents. */
const TARGET_SCORE = MATCH_LEVEL_RANGES.moderate[0]

const ROW_HEIGHT = 42
const CHART_CHROME_HEIGHT = 56

function barLabel(value: number): string {
  return formatScore(value)
}

function BarsTooltip({ active, payload }: ChartTooltipContentProps<BarDatum>) {
  const palette = useChartPalette()
  const datum = active ? payload?.[0]?.payload : undefined
  if (!datum) return null

  return (
    <div style={chartTooltipStyle(palette)}>
      <p className="font-semibold">{datum.fullLabel}</p>
      <p>{`Skor: ${formatScore(datum.score)} / 100`}</p>
      <p>{`Etkin ağırlık: ${formatPercent(datum.weight)}`}</p>
      <p>{`Genel skora katkısı: ${formatScore(datum.weightedPoints)} puan`}</p>
    </div>
  )
}

/**
 * Horizontal bars for the component scores, with the band threshold drawn as a
 * reference line. Components without data are listed as text instead of being
 * drawn as a zero-length bar.
 */
export function SubScoreBars({ subScores, height, className }: SubScoreBarsProps) {
  const palette = useChartPalette()

  const available = subScores.filter((item) => item.data_available)
  const excluded = subScores.filter((item) => !item.data_available)

  const data: BarDatum[] = available.map((item) => ({
    component: item.component,
    label: componentShortLabel(item.component),
    fullLabel: componentLabel(item.component),
    score: item.score,
    weight: item.weight,
    weightedPoints: item.weighted_points,
    tone: scoreToneVariable(item.score),
  }))

  const excludedSentence =
    excluded.length > 0
      ? `Veri bulunmadığı için çizilmeyen bileşenler: ${excluded
          .map((item) => componentLabel(item.component))
          .join(', ')}`
      : null

  if (data.length === 0) {
    return (
      <div className={cn('space-y-3', className)} data-testid="sub-score-bars">
        <Alert variant="muted" title="Bileşen skorları çizilemedi">
          <p>Hiçbir puan bileşeni için veri tespit edilemedi.</p>
          {excludedSentence && <p className="mt-2">{excludedSentence}</p>}
        </Alert>
      </div>
    )
  }

  const chartHeight = height ?? data.length * ROW_HEIGHT + CHART_CHROME_HEIGHT

  return (
    <figure className={cn('space-y-2', className)} data-testid="sub-score-bars">
      <div
        role="img"
        aria-label={`Puan bileşenlerinin skorları, ${TARGET_SCORE} puanlık eşik çizgisiyle`}
        style={{ height: chartHeight }}
      >
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={{ ...CHART_MARGIN, right: 40 }}>
            <CartesianGrid horizontal={false} stroke={palette.grid} strokeDasharray="3 3" />
            <XAxis
              type="number"
              domain={[0, 100]}
              ticks={[0, 20, 40, 60, 80, 100]}
              tickLine={false}
              stroke={palette.grid}
              tick={{ fill: palette.axis, fontSize: 11 }}
            />
            <YAxis
              type="category"
              dataKey="label"
              width={96}
              tickLine={false}
              axisLine={false}
              tick={{ fill: palette.axis, fontSize: 12 }}
            />
            <ReferenceLine
              x={TARGET_SCORE}
              stroke={palette.axis}
              strokeDasharray="4 4"
              label={{
                value: `${TARGET_SCORE} eşiği`,
                position: 'top',
                fill: palette.axis,
                fontSize: 11,
              }}
            />
            <Tooltip content={<BarsTooltip />} cursor={{ fill: palette.grid, fillOpacity: 0.35 }} />
            <Bar dataKey="score" radius={[0, 4, 4, 0]} isAnimationActive={false} barSize={18}>
              {data.map((item) => (
                <Cell key={item.component} fill={item.tone} />
              ))}
              <LabelList
                dataKey="score"
                position="right"
                formatter={barLabel}
                fill={palette.axis}
                fontSize={11}
              />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      <ul className="sr-only">
        {data.map((item) => (
          <li key={item.component}>
            {`${item.fullLabel}: ${formatScore(item.score)} / 100, etkin ağırlık ` +
              `${formatPercent(item.weight)}, genel skora katkısı ` +
              `${formatScore(item.weightedPoints)} puan`}
          </li>
        ))}
      </ul>

      {excludedSentence && (
        <figcaption className="text-xs leading-relaxed text-muted-foreground">
          {excludedSentence}
        </figcaption>
      )}
    </figure>
  )
}
