import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import {
  CHART_MARGIN,
  chartTooltipStyle,
  useChartPalette,
  useSemanticChartColors,
  type ChartTooltipContentProps,
  type SemanticChartColors,
} from '@/components/charts/chart-theme'
import { Alert } from '@/components/ui/primitives'
import { cn } from '@/lib/utils'
import type { SkillMatchReport } from '@/types/api'

export interface SkillCoverageChartProps {
  report: SkillMatchReport
  height?: number
  className?: string
}

type CoverageStatusKey = 'matched' | 'partial' | 'missing'

interface CoverageDatum {
  key: 'required' | 'preferred'
  label: string
  matched: number
  partial: number
  missing: number
  total: number
}

const STATUS_LABELS: Record<CoverageStatusKey, string> = {
  matched: 'Eşleşen',
  partial: 'Kısmi',
  missing: 'Eksik',
}

const STATUS_ORDER: CoverageStatusKey[] = ['matched', 'partial', 'missing']

const DEFAULT_HEIGHT = 176

function statusColor(status: CoverageStatusKey, colors: SemanticChartColors): string {
  if (status === 'matched') return colors.success
  if (status === 'partial') return colors.warning
  return colors.danger
}

function CoverageTooltip({ active, payload, label }: ChartTooltipContentProps<CoverageDatum>) {
  const palette = useChartPalette()
  const datum = active ? payload?.[0]?.payload : undefined
  if (!datum) return null

  return (
    <div style={chartTooltipStyle(palette)}>
      <p className="font-semibold">{typeof label === 'string' ? label : datum.label}</p>
      {STATUS_ORDER.map((status) => (
        <p key={status}>{`${STATUS_LABELS[status]}: ${datum[status]}`}</p>
      ))}
      <p>{`Toplam: ${datum.total} yetkinlik`}</p>
    </div>
  )
}

/**
 * Stacked coverage of the job's skill requirements. Counts come straight from
 * the match report — a group with no requirements at all is a true zero and is
 * reported as such in the caption rather than being hidden.
 */
export function SkillCoverageChart({ report, height, className }: SkillCoverageChartProps) {
  const palette = useChartPalette()
  const colors = useSemanticChartColors()

  const data: CoverageDatum[] = [
    {
      key: 'required',
      label: 'Zorunlu',
      matched: report.matched_required.length,
      partial: report.partial_required.length,
      missing: report.missing_required.length,
      total:
        report.matched_required.length +
        report.partial_required.length +
        report.missing_required.length,
    },
    {
      key: 'preferred',
      label: 'Tercih edilen',
      matched: report.matched_preferred.length,
      partial: report.partial_preferred.length,
      missing: report.missing_preferred.length,
      total:
        report.matched_preferred.length +
        report.partial_preferred.length +
        report.missing_preferred.length,
    },
  ]

  const grandTotal = data.reduce((sum, row) => sum + row.total, 0)

  if (grandTotal === 0) {
    return (
      <div className={cn('space-y-3', className)} data-testid="skill-coverage-chart">
        <Alert variant="muted" title="Yetkinlik kapsamı çizilemedi">
          <p>
            İlan metninde zorunlu veya tercih edilen bir yetkinlik tespit edilemediği için kapsam
            grafiği oluşturulamadı.
          </p>
        </Alert>
      </div>
    )
  }

  const ariaLabel = data
    .map(
      (row) =>
        `${row.label}: ${row.matched} eşleşen, ${row.partial} kısmi, ${row.missing} eksik, ` +
        `toplam ${row.total}`,
    )
    .join('. ')

  return (
    <figure className={cn('space-y-3', className)} data-testid="skill-coverage-chart">
      <div
        role="img"
        aria-label={`Yetkinlik kapsamı. ${ariaLabel}`}
        style={{ height: height ?? DEFAULT_HEIGHT }}
      >
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={CHART_MARGIN}>
            <CartesianGrid horizontal={false} stroke={palette.grid} strokeDasharray="3 3" />
            <XAxis
              type="number"
              allowDecimals={false}
              tickLine={false}
              stroke={palette.grid}
              tick={{ fill: palette.axis, fontSize: 11 }}
            />
            <YAxis
              type="category"
              dataKey="label"
              width={104}
              tickLine={false}
              axisLine={false}
              tick={{ fill: palette.axis, fontSize: 12 }}
            />
            <Tooltip
              content={<CoverageTooltip />}
              cursor={{ fill: palette.grid, fillOpacity: 0.35 }}
            />
            {STATUS_ORDER.map((status) => (
              <Bar
                key={status}
                dataKey={status}
                stackId="coverage"
                name={STATUS_LABELS[status]}
                fill={statusColor(status, colors)}
                isAnimationActive={false}
                barSize={26}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>

      {/* Legend: a colour swatch is always paired with its written label. */}
      <ul className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
        {STATUS_ORDER.map((status) => (
          <li key={status} className="flex items-center gap-1.5">
            <span
              aria-hidden="true"
              className="size-2.5 shrink-0 rounded-full"
              style={{ background: statusColor(status, colors) }}
            />
            {STATUS_LABELS[status]}
          </li>
        ))}
      </ul>

      <figcaption className="space-y-1 text-xs leading-relaxed text-muted-foreground">
        {data.map((row) => (
          <p key={row.key}>
            <span className="font-medium text-foreground">{row.label}</span>
            {STATUS_ORDER.map((status) => ` · ${STATUS_LABELS[status]} ${row[status]}`).join('')}
            {` · Toplam ${row.total}`}
          </p>
        ))}
      </figcaption>
    </figure>
  )
}
