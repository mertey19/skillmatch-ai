import { describe, expect, it } from 'vitest'

import {
  formatConfidence,
  formatDuration,
  formatFileSize,
  formatPercent,
  formatScore,
  formatYears,
  matchLevelLabel,
  scoreToneClass,
  scoreToneVariable,
  truncate,
} from '@/lib/formatters'

describe('formatDuration', () => {
  it('reports an undetermined duration instead of inventing zero', () => {
    expect(formatDuration(null)).toBe('Tespit edilemedi')
  })

  it('omits the year part below twelve months', () => {
    expect(formatDuration(8)).toBe('8 ay')
  })

  it('omits the month part on whole years', () => {
    expect(formatDuration(24)).toBe('2 yıl')
  })

  it('combines years and months', () => {
    expect(formatDuration(20)).toBe('1 yıl 8 ay')
  })

  it('treats a genuine zero as zero months', () => {
    expect(formatDuration(0)).toBe('0 ay')
  })
})

describe('formatScore / formatPercent / formatConfidence', () => {
  it('rounds the score to a whole number', () => {
    expect(formatScore(72.4)).toBe('72')
    expect(formatScore(72.6)).toBe('73')
  })

  it('formats ratios as Turkish percentages', () => {
    expect(formatPercent(0.667)).toBe('%67')
    expect(formatPercent(0.667, 1)).toBe('%66.7')
  })

  it('formats a 0..1 confidence as a percentage', () => {
    expect(formatConfidence(0.86)).toBe('%86')
  })
})

describe('formatFileSize', () => {
  it.each([
    [512, '512 B'],
    [2048, '2 KB'],
    [10 * 1024 * 1024, '10.0 MB'],
  ])('formats %i bytes as %s', (bytes, expected) => {
    expect(formatFileSize(bytes)).toBe(expected)
  })
})

describe('formatYears', () => {
  it('drops a trailing .0', () => {
    expect(formatYears(2)).toBe('2 yıl')
  })

  it('keeps one decimal when meaningful', () => {
    expect(formatYears(1.67)).toBe('1.7 yıl')
  })

  it('never claims zero years for unknown data', () => {
    expect(formatYears(null)).toBe('Tespit edilemedi')
  })
})

describe('scoreToneClass / scoreToneVariable', () => {
  it.each([
    [95, 'text-success'],
    [75, 'text-success'],
    [74, 'text-info'],
    [60, 'text-info'],
    [59, 'text-warning'],
    [40, 'text-warning'],
    [39, 'text-danger'],
    [0, 'text-danger'],
  ])('maps %i to %s', (score, expected) => {
    expect(scoreToneClass(score)).toBe(expected)
  })

  it('returns a CSS colour that charts can consume', () => {
    expect(scoreToneVariable(80)).toBe('hsl(var(--success))')
    expect(scoreToneVariable(10)).toBe('hsl(var(--danger))')
  })
})

describe('matchLevelLabel', () => {
  it('uses the documented Turkish band names', () => {
    expect(matchLevelLabel('low')).toBe('Düşük uyum')
    expect(matchLevelLabel('moderate')).toBe('Orta uyum')
    expect(matchLevelLabel('excellent')).toBe('Çok güçlü uyum')
  })
})

describe('truncate', () => {
  it('leaves short strings untouched', () => {
    expect(truncate('kısa', 10)).toBe('kısa')
  })

  it('adds an ellipsis when cutting', () => {
    expect(truncate('abcdefghij', 5)).toBe('abcd…')
  })
})
