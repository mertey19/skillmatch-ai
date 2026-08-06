import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { ScoreHeroCard } from '@/components/analysis/ScoreHeroCard'
import { buildAnalysisResult, buildScoreBreakdown } from '@/test/fixtures'
import { renderWithProviders } from '@/test/test-utils'

describe('ScoreHeroCard', () => {
  it('shows the overall score, the band label and the summary', () => {
    renderWithProviders(<ScoreHeroCard result={buildAnalysisResult()} />)

    const card = screen.getByTestId('score-hero-card')
    expect(card).toHaveTextContent('72')
    expect(card).toHaveTextContent('Orta uyum')
    expect(card).toHaveTextContent('Genel uyum puanınız 72')
  })

  it('does not warn about a degraded model when a transformer produced the result', () => {
    renderWithProviders(<ScoreHeroCard result={buildAnalysisResult()} />)

    expect(screen.queryByTestId('degraded-model-warning')).not.toBeInTheDocument()
  })

  it('warns explicitly when the lexical fallback produced the result', () => {
    const result = buildAnalysisResult()
    const degraded = {
      ...result,
      metadata: {
        ...result.metadata,
        model_info: {
          ...result.metadata.model_info,
          embedding_backend: 'lexical_tfidf' as const,
          is_degraded: true,
          degradation_reason: 'Model indirilemedi; sözlüksel yedek kullanıldı.',
        },
      },
    }

    renderWithProviders(<ScoreHeroCard result={degraded} />)

    expect(screen.getByTestId('degraded-model-warning')).toBeInTheDocument()
  })

  it('reflects a different band when the score changes', () => {
    const result = buildAnalysisResult({
      score: buildScoreBreakdown({ overall_score: 91.2, match_level: 'excellent' }),
    })

    renderWithProviders(<ScoreHeroCard result={{ ...result, overall_score: 91.2 }} />)

    const card = screen.getByTestId('score-hero-card')
    expect(card).toHaveTextContent('91')
    expect(card).toHaveTextContent('Çok güçlü uyum')
  })
})
