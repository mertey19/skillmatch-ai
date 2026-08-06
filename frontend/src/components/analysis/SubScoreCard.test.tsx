import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { SubScoreCard } from '@/components/analysis/SubScoreCard'
import { buildSubScore } from '@/test/fixtures'
import { renderWithProviders } from '@/test/test-utils'

describe('SubScoreCard', () => {
  it('shows the label, the rounded score and the explanation', () => {
    renderWithProviders(
      <SubScoreCard
        subScore={buildSubScore({
          score: 84.6,
          explanation: '8 zorunlu beceriden 7 tanesi CV’de bulundu.',
        })}
      />,
    )

    const card = screen.getByTestId('sub-score-card')
    expect(card).toHaveAttribute('data-available', 'true')
    expect(card).toHaveTextContent('Zorunlu yetkinlikler')
    expect(card).toHaveTextContent('85')
    expect(card).toHaveTextContent('8 zorunlu beceriden 7 tanesi CV’de bulundu.')
  })

  it('renders the no-data state instead of a zero score', () => {
    renderWithProviders(
      <SubScoreCard
        subScore={buildSubScore({
          component: 'education',
          label_tr: 'Eğitim uyumu',
          label_en: 'Education',
          score: 0,
          confidence: 0,
          data_available: false,
          explanation: 'İlan eğitim gereksinimi belirtmemiş.',
        })}
      />,
    )

    const card = screen.getByTestId('sub-score-card')
    expect(card).toHaveAttribute('data-available', 'false')
    expect(card).toHaveTextContent('Veri bulunamadı')
    expect(card).toHaveTextContent('Eğitim uyumu')
  })
})
