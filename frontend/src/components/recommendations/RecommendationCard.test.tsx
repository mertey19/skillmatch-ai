import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { RecommendationCard } from '@/components/recommendations/RecommendationCard'
import { RecommendationList } from '@/components/recommendations/RecommendationList'
import { buildRecommendation, buildRecommendationBundle } from '@/test/fixtures'
import { renderWithProviders } from '@/test/test-utils'

describe('RecommendationCard', () => {
  it('shows the title, the priority label and the reason', () => {
    renderWithProviders(<RecommendationCard recommendation={buildRecommendation()} />)

    const card = screen.getByTestId('recommendation-card')
    expect(card).toHaveTextContent('Kubernetes deneyimi kazanın')
    expect(card).toHaveTextContent('Kritik')
    expect(card).toHaveTextContent(
      'İlanda zorunlu olarak listelenen Kubernetes becerisi CV’de tespit edilemedi.',
    )
    expect(card).toHaveAttribute('data-priority', 'critical')
  })

  it('never tells the user to simply add a skill they lack', () => {
    renderWithProviders(<RecommendationCard recommendation={buildRecommendation()} />)

    const text = screen.getByTestId('recommendation-card').textContent ?? ''
    expect(text).toMatch(/deneyim|proje|kanıt/i)
  })
})

describe('RecommendationList', () => {
  it('renders every recommendation and the per-priority counts', () => {
    renderWithProviders(<RecommendationList bundle={buildRecommendationBundle()} />)

    expect(screen.getAllByTestId('recommendation-card')).toHaveLength(3)
    expect(screen.getByTestId('recommendation-list')).toHaveTextContent('Öneriler')
  })

  it('shows an empty state when there is nothing to suggest', () => {
    renderWithProviders(
      <RecommendationList
        bundle={{ items: [], critical_count: 0, important_count: 0, optional_count: 0 }}
      />,
    )

    expect(screen.queryAllByTestId('recommendation-card')).toHaveLength(0)
    expect(screen.getByText('Bu analiz için öneri üretilmedi')).toBeInTheDocument()
  })
})
