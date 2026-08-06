import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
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
import { scoreToneVariable } from '@/lib/formatters'
import { cn } from '@/lib/utils'
import type { SkillMatch } from '@/types/api'

export interface ConfidenceDistributionChartProps {
  matches: SkillMatch[]
  height?: number
  className?: string
}

interface ConfidenceBucket {
  key: string
  label: string
  /** Inclusive lower bound and exclusive upper bound, on the 0..1 scale. */
  min: number
  max: number
}

interface ConfidenceDatum extends ConfidenceBucket {
  count: number
  tone: string
}

const BUCKETS: ConfidenceBucket[] = [
  { key: '0-20', label: '%0–20', min: 0, max: 0.2 },
  { key: '20-40', label: '%20–40', min: 0.2, max: 0.4 },
  { key: '40-60', label: '%40–60', min: 0.4, max: 0.6 },
  { key: '60-80', label: '%60–80', min: 0.6, max: 0.8 },
  { key: '80-100', label: '%80–100', min: 0.8, max: 1 },
]

const DEFAULT_HEIGHT = 220

/** Index of the bucket a confidence value falls into; the last one is closed. */
function bucketIndexOf(confidence: number): number {
  const clamped = Math.min(1, Math.max(0, confidence))
  return Math.min(BUCKETS.length - 1, Math.floor(clamped * BUCKETS.length))
}

function ConfidenceTooltip({ active, payload }: ChartTooltipContentProps<ConfidenceDatum>) {
  const palette = useChartPalette()
  const datum = active ? payload?.[0]?.payload : undefined
  if (!datum) return null

  return (
    <div style={chartTooltipStyle(palette)}>
      <p className="font-semibold">{`Güven aralığı ${datum.label}`}</p>
      <p>{`${datum.count} eşleşme`}</p>
    </div>
  )
}

/**
 * How confident the matcher was across all skill matches. A low-confidence
 * heavy distribution is a signal the reader should weigh the score carefully,
 * so the numbers are also written out under the chart.
 */
export function ConfidenceDistributionChart({
  matches,
  height,
  className,
}: ConfidenceDistributionChartProps) {
  const palette = useChartPalette()

  if (matches.length === 0) {
    return (
      <div className={cn('space-y-3', className)} data-testid="confidence-distribution-chart">
        <Alert variant="muted" title="Güven dağılımı oluşturulamadı">
          <p>Dağılımı hesaplayacak bir yetkinlik eşleşmesi bulunamadı.</p>
        </Alert>
      </div>
    )
  }

  const counts = new Array<number>(BUCKETS.length).fill(0)
  for (const match of matches) {
    counts[bucketIndexOf(match.confidence)] += 1
  }

  const data: ConfidenceDatum[] = BUCKETS.map((bucket, index) => ({
    ...bucket,
    count: counts[index],
    // Mid-point of the bucket on the 0..100 scale, so the colour carries the
    // same meaning as everywhere else in the app.
    tone: scoreToneVariable(((bucket.min + bucket.max) / 2) * 100),
  }))

  const ariaLabel =
    `${matches.length} yetkinlik eşleşmesinin güven dağılımı. ` +
    data.map((item) => `${item.label}: ${item.count}`).join(', ')

  return (
    <figure className={cn('space-y-2', className)} data-testid="confidence-distribution-chart">
      <div role="img" aria-label={ariaLabel} style={{ height: height ?? DEFAULT_HEIGHT }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ ...CHART_MARGIN, top: 20 }}>
            <CartesianGrid vertical={false} stroke={palette.grid} strokeDasharray="3 3" />
            <XAxis
              dataKey="label"
              tickLine={false}
              stroke={palette.grid}
              tick={{ fill: palette.axis, fontSize: 11 }}
            />
            <YAxis
              allowDecimals={false}
              width={32}
              tickLine={false}
              axisLine={false}
              tick={{ fill: palette.axis, fontSize: 11 }}
            />
            <Tooltip
              content={<ConfidenceTooltip />}
              cursor={{ fill: palette.grid, fillOpacity: 0.35 }}
            />
            <Bar dataKey="count" radius={[4, 4, 0, 0]} isAnimationActive={false} maxBarSize={56}>
              {data.map((item) => (
                <Cell key={item.key} fill={item.tone} />
              ))}
              <LabelList dataKey="count" position="top" fill={palette.axis} fontSize={11} />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      <figcaption className="text-xs leading-relaxed text-muted-foreground">
        {`Toplam ${matches.length} eşleşme · ` +
          data.map((item) => `${item.label}: ${item.count}`).join(' · ')}
      </figcaption>
    </figure>
  )
}
