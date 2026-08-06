import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { StageTimeline } from '@/components/analysis/StageTimeline'
import { STAGE_LABELS, STAGE_ORDER } from '@/lib/constants'
import { renderWithProviders } from '@/test/test-utils'

describe('StageTimeline', () => {
  it('renders every pipeline stage in order', () => {
    renderWithProviders(<StageTimeline stage="queued" progress={0} />)

    for (const stage of STAGE_ORDER) {
      expect(screen.getAllByText(STAGE_LABELS[stage]).length).toBeGreaterThan(0)
    }
  })

  it('marks the current stage as active and earlier stages as done', () => {
    renderWithProviders(<StageTimeline stage="matching" progress={0.5714} />)

    const active = screen.getByTestId('stage-step-matching')
    expect(active).toHaveAttribute('data-state', 'active')
    expect(active).toHaveAttribute('aria-current', 'step')

    expect(screen.getByTestId('stage-step-extracting_text')).toHaveAttribute('data-state', 'done')
    expect(screen.getByTestId('stage-step-generating_report')).toHaveAttribute(
      'data-state',
      'pending',
    )
  })

  it('announces the current stage politely', () => {
    renderWithProviders(<StageTimeline stage="parsing_documents" progress={0.28} />)

    const live = screen.getByTestId('stage-timeline-status')
    expect(live).toHaveAttribute('aria-live', 'polite')
    expect(within(live).getByText(/Belgeler ayrıştırılıyor/)).toBeInTheDocument()
  })

  it('treats every working stage as done once the analysis completes', () => {
    renderWithProviders(<StageTimeline stage="completed" progress={1} />)

    for (const stage of STAGE_ORDER) {
      expect(screen.getByTestId(`stage-step-${stage}`)).toHaveAttribute('data-state', 'done')
    }
  })
})
