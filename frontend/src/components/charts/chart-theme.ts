/**
 * Single source of colour for every chart.
 *
 * Recharts cannot use Tailwind classes, so the charts read the very same CSS
 * custom properties that `tailwind.config.ts` reads. Nothing here hard-codes a
 * colour that also lives in `globals.css`: the literals below are only used as
 * a fallback for environments where `getComputedStyle` cannot resolve the
 * variable (jsdom in unit tests, or a render before the stylesheet is applied).
 */
import { useEffect, useState, type CSSProperties } from 'react'

import { readCssVariable } from '@/lib/formatters'

export interface ChartPalette {
  /** `--chart-1` … `--chart-6`, in the colour-blind safe order defined in globals.css. */
  series: string[]
  grid: string
  axis: string
  tooltipBg: string
  tooltipFg: string
}

/**
 * Status colours used by the charts that encode meaning rather than series
 * identity (skill coverage, score tone, confidence buckets). Colour is never
 * the only signal — every chart that uses these also renders a text label.
 */
export interface SemanticChartColors {
  success: string
  warning: string
  danger: string
  info: string
  neutral: string
}

/**
 * The subset of the Recharts tooltip payload our custom tooltips rely on.
 * Declaring it explicitly keeps the tooltip components free of `any`.
 */
export interface ChartTooltipPayloadItem<TDatum> {
  payload?: TDatum
  value?: number | string
  name?: string | number
  dataKey?: string | number
  color?: string
}

/** Props Recharts clones onto a custom `<Tooltip content={…} />` element. */
export interface ChartTooltipContentProps<TDatum> {
  active?: boolean
  payload?: ChartTooltipPayloadItem<TDatum>[]
  label?: string | number
}

const SERIES_FALLBACKS = [
  'hsl(214 95% 48%)',
  'hsl(174 62% 36%)',
  'hsl(32 92% 48%)',
  'hsl(262 62% 55%)',
  'hsl(340 68% 52%)',
  'hsl(215 18% 46%)',
]

/**
 * The chart tooltip mirrors the Radix tooltip surface (navy background, white
 * text). `--card-foreground` *is* navy-800 and `--card` *is* white in
 * globals.css, so reading them keeps the two tooltip styles in lock-step.
 */
function readPalette(): ChartPalette {
  return {
    series: SERIES_FALLBACKS.map((fallback, index) =>
      readCssVariable(`--chart-${index + 1}`, fallback),
    ),
    grid: readCssVariable('--border', 'hsl(215 24% 89%)'),
    axis: readCssVariable('--muted-foreground', 'hsl(215 18% 42%)'),
    tooltipBg: readCssVariable('--card-foreground', 'hsl(222 60% 13%)'),
    tooltipFg: readCssVariable('--card', 'hsl(0 0% 100%)'),
  }
}

function isSamePalette(a: ChartPalette, b: ChartPalette): boolean {
  return (
    a.grid === b.grid &&
    a.axis === b.axis &&
    a.tooltipBg === b.tooltipBg &&
    a.tooltipFg === b.tooltipFg &&
    a.series.length === b.series.length &&
    a.series.every((colour, index) => colour === b.series[index])
  )
}

/**
 * Reads the palette during render and re-reads it once after mount, so a chart
 * that rendered before the stylesheet was applied still picks up the real
 * tokens. The equality guard keeps this to a single extra render at most.
 */
export function useChartPalette(): ChartPalette {
  const [palette, setPalette] = useState<ChartPalette>(readPalette)

  useEffect(() => {
    const next = readPalette()
    setPalette((current) => (isSamePalette(current, next) ? current : next))
  }, [])

  return palette
}

function readSemanticColors(): SemanticChartColors {
  return {
    success: readCssVariable('--success', 'hsl(152 62% 34%)'),
    warning: readCssVariable('--warning', 'hsl(28 92% 46%)'),
    danger: readCssVariable('--danger', 'hsl(0 72% 48%)'),
    info: readCssVariable('--info', 'hsl(214 95% 48%)'),
    neutral: readCssVariable('--muted-foreground', 'hsl(215 18% 42%)'),
  }
}

function isSameSemantic(a: SemanticChartColors, b: SemanticChartColors): boolean {
  return (
    a.success === b.success &&
    a.warning === b.warning &&
    a.danger === b.danger &&
    a.info === b.info &&
    a.neutral === b.neutral
  )
}

export function useSemanticChartColors(): SemanticChartColors {
  const [colors, setColors] = useState<SemanticChartColors>(readSemanticColors)

  useEffect(() => {
    const next = readSemanticColors()
    setColors((current) => (isSameSemantic(current, next) ? current : next))
  }, [])

  return colors
}

/** Shared plot margin. Kept tight because every chart lives inside a card. */
export const CHART_MARGIN: { top: number; right: number; bottom: number; left: number } = {
  top: 8,
  right: 16,
  bottom: 8,
  left: 8,
}

export function chartTooltipStyle(palette: ChartPalette): CSSProperties {
  return {
    background: palette.tooltipBg,
    color: palette.tooltipFg,
    border: 'none',
    borderRadius: '0.5rem',
    padding: '0.5rem 0.75rem',
    fontSize: '0.75rem',
    lineHeight: 1.6,
    maxWidth: '17rem',
    boxShadow: '0 8px 24px -12px hsl(220 45% 10% / 0.45)',
  }
}
