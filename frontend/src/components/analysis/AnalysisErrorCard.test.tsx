import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { AnalysisErrorCard } from '@/components/analysis/AnalysisErrorCard'
import { ApiError } from '@/lib/api-client'
import { renderWithProviders } from '@/test/test-utils'

describe('AnalysisErrorCard', () => {
  it('shows a specific hint for a known error code', () => {
    renderWithProviders(
      <AnalysisErrorCard
        error={
          new ApiError({
            message: 'Bu PDF görüntü tabanlı görünüyor.',
            code: 'SCANNED_PDF_UNSUPPORTED',
            status: 400,
            requestId: 'req-abc123',
          })
        }
      />,
    )

    expect(screen.getByTestId('analysis-error-message')).toHaveTextContent(
      'Bu PDF görüntü tabanlı görünüyor.',
    )
    expect(screen.getByTestId('analysis-error-code')).toHaveTextContent('SCANNED_PDF_UNSUPPORTED')
    expect(screen.getByTestId('analysis-error-hint')).not.toBeEmptyDOMElement()
    expect(screen.getByTestId('analysis-error-request-id')).toHaveTextContent('req-abc123')
  })

  it('still renders usefully for an unmapped code', () => {
    renderWithProviders(
      <AnalysisErrorCard
        error={{
          code: 'SOMETHING_NEW',
          message: 'Bilinmeyen bir sorun oluştu.',
          details: null,
          request_id: 'req-zzz',
        }}
      />,
    )

    expect(screen.getByTestId('analysis-error-card')).toHaveAttribute('role', 'alert')
    expect(screen.getByTestId('analysis-error-message')).toHaveTextContent(
      'Bilinmeyen bir sorun oluştu.',
    )
  })

  it('never leaks a stack trace', () => {
    renderWithProviders(
      <AnalysisErrorCard
        error={
          new ApiError({
            message: 'Beklenmeyen bir sunucu hatası oluştu.',
            code: 'INTERNAL_ERROR',
            status: 500,
          })
        }
      />,
    )

    expect(screen.getByTestId('analysis-error-card').textContent).not.toMatch(
      /Traceback|at .*\.py:/,
    )
  })

  it('calls the retry handler', async () => {
    const user = userEvent.setup()
    const onRetry = vi.fn()
    renderWithProviders(
      <AnalysisErrorCard
        error={
          new ApiError({ message: 'Sunucuya ulaşılamadı.', code: 'NETWORK_ERROR', status: null })
        }
        onRetry={onRetry}
      />,
    )

    await user.click(screen.getByRole('button', { name: /yeniden dene/i }))
    expect(onRetry).toHaveBeenCalledTimes(1)
  })
})
