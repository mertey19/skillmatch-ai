import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { JobInputCard } from '@/components/upload/JobInputCard'
import { SAMPLE_JOB_POSTING } from '@/features/analysis/utils/sample-job-posting'
import { renderWithProviders } from '@/test/test-utils'

describe('JobInputCard', () => {
  it('reflects the current character count', () => {
    renderWithProviders(
      <JobInputCard
        text={'a'.repeat(120)}
        onTextChange={vi.fn()}
        file={null}
        onFileChange={vi.fn()}
      />,
    )

    expect(screen.getByTestId('job-text-counter')).toHaveTextContent('120')
  })

  it('propagates typed text to the parent', async () => {
    const user = userEvent.setup()
    const onTextChange = vi.fn()
    renderWithProviders(
      <JobInputCard text="" onTextChange={onTextChange} file={null} onFileChange={vi.fn()} />,
    )

    await user.type(screen.getByTestId('job-text-input'), 'Python')

    expect(onTextChange).toHaveBeenCalled()
    const lastCall = onTextChange.mock.calls.at(-1)
    expect(typeof lastCall?.[0]).toBe('string')
  })

  it('fills the textarea with the bundled sample posting', async () => {
    const user = userEvent.setup()
    const onTextChange = vi.fn()
    renderWithProviders(
      <JobInputCard text="" onTextChange={onTextChange} file={null} onFileChange={vi.fn()} />,
    )

    await user.click(screen.getByRole('button', { name: /örnek ilan yükle/i }))

    expect(onTextChange).toHaveBeenCalledWith(SAMPLE_JOB_POSTING)
  })

  it('surfaces a text validation error', () => {
    renderWithProviders(
      <JobInputCard
        text="kısa"
        onTextChange={vi.fn()}
        file={null}
        onFileChange={vi.fn()}
        textError="Anlamlı bir analiz için ilan metni en az 80 karakter olmalı."
      />,
    )

    expect(screen.getByTestId('job-text-error')).toHaveTextContent('en az 80 karakter')
  })
})
