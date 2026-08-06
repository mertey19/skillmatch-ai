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
import {
  experienceVerdictLabel,
  formatDuration,
  formatYears,
  scoreToneVariable,
} from '@/lib/formatters'
import { cn } from '@/lib/utils'
import type { ExperienceMatchResult } from '@/types/api'

export interface ExperienceComparisonChartProps {
  experience: ExperienceMatchResult
  height?: number
  className?: string
}

interface ExperienceDatum {
  key: 'required' | 'detected'
  label: string
  years: number
  tone: string
}

const DEFAULT_HEIGHT = 168

function yearsLabel(value: number): string {
  return formatYears(value)
}

function ExperienceTooltip({ active, payload }: ChartTooltipContentProps<ExperienceDatum>) {
  const palette = useChartPalette()
  const datum = active ? payload?.[0]?.payload : undefined
  if (!datum) return null

  return (
    <div style={chartTooltipStyle(palette)}>
      <p className="font-semibold">{datum.label}</p>
      <p>{formatYears(datum.years)}</p>
    </div>
  )
}

/**
 * Side-by-side comparison of the years the posting asks for and the years
 * detected in the CV. A missing value is never drawn as a zero-length bar —
 * an undetermined or unspecified figure is stated in words instead.
 */
export function ExperienceComparisonChart({
  experience,
  height,
  className,
}: ExperienceComparisonChartProps) {
  const palette = useChartPalette()

  const { verdict, required_years: requiredYears, detected_years: detectedYears } = experience
  const verdictLabel = experienceVerdictLabel(verdict)

  if (verdict === 'undetermined' || detectedYears === null) {
    return (
      <div className={cn('space-y-3', className)} data-testid="experience-comparison-chart">
        <Alert variant="muted" title="Deneyim süresi tespit edilemedi">
          <p>
            CV&apos;deki tarih bilgileri deneyim süresini hesaplamaya yetmediği için karşılaştırma
            grafiği çizilmedi.
          </p>
          <p className="mt-2">{`Değerlendirme: ${verdictLabel}`}</p>
          {requiredYears !== null && <p>{`İlan beklentisi: ${formatYears(requiredYears)}`}</p>}
          {experience.explanation && <p className="mt-2">{experience.explanation}</p>}
        </Alert>
      </div>
    )
  }

  if (requiredYears === null) {
    return (
      <div className={cn('space-y-3', className)} data-testid="experience-comparison-chart">
        <Alert variant="muted" title="İlanda deneyim süresi belirtilmemiş">
          <p>
            Karşılaştırma yapılabilmesi için ilanda sayısal bir deneyim beklentisi bulunması
            gerekiyor.
          </p>
          <p className="mt-2">{`CV'de tespit edilen: ${formatYears(detectedYears)}`}</p>
          <p>{`Toplam süre: ${formatDuration(experience.detected_months)}`}</p>
          <p>{`Değerlendirme: ${verdictLabel}`}</p>
        </Alert>
      </div>
    )
  }

  const data: ExperienceDatum[] = [
    {
      key: 'required',
      label: 'İlan beklentisi',
      years: requiredYears,
      tone: palette.series[5],
    },
    {
      key: 'detected',
      label: "CV'de tespit edilen",
      years: detectedYears,
      tone: scoreToneVariable(experience.score),
    },
  ]

  const ariaLabel =
    `Deneyim karşılaştırması. İlan beklentisi ${formatYears(requiredYears)}, ` +
    `CV'de tespit edilen ${formatYears(detectedYears)}. Değerlendirme: ` +
    verdictLabel.toLocaleLowerCase('tr-TR')

  return (
    <figure className={cn('space-y-2', className)} data-testid="experience-comparison-chart">
      <div role="img" aria-label={ariaLabel} style={{ height: height ?? DEFAULT_HEIGHT }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={{ ...CHART_MARGIN, right: 64 }}>
            <CartesianGrid horizontal={false} stroke={palette.grid} strokeDasharray="3 3" />
            <XAxis
              type="number"
              domain={[0, 'dataMax + 1']}
              allowDecimals={false}
              tickLine={false}
              stroke={palette.grid}
              tick={{ fill: palette.axis, fontSize: 11 }}
            />
            <YAxis
              type="category"
              dataKey="label"
              width={128}
              tickLine={false}
              axisLine={false}
              tick={{ fill: palette.axis, fontSize: 12 }}
            />
            <Tooltip
              content={<ExperienceTooltip />}
              cursor={{ fill: palette.grid, fillOpacity: 0.35 }}
            />
            <Bar dataKey="years" radius={[0, 4, 4, 0]} isAnimationActive={false} barSize={22}>
              {data.map((item) => (
                <Cell key={item.key} fill={item.tone} />
              ))}
              <LabelList
                dataKey="years"
                position="right"
                formatter={yearsLabel}
                fill={palette.axis}
                fontSize={11}
              />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      <figcaption className="text-xs leading-relaxed text-muted-foreground">
        {`Değerlendirme: ${verdictLabel} · CV'de toplam ` +
          `${formatDuration(experience.detected_months)}`}
      </figcaption>
    </figure>
  )
}
