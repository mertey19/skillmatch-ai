import { fireEvent, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { FileDropzone } from '@/components/upload/FileDropzone'
import { makeFile, renderWithProviders } from '@/test/test-utils'

const BASE_PROPS = {
  id: 'cv',
  label: 'CV dosyanız',
  description: 'PDF veya DOCX yükleyin.',
  accept: ['.pdf', '.docx'] as const,
  maxBytes: 1024 * 1024,
  file: null,
}

describe('FileDropzone', () => {
  it('accepts a file with an allowed extension and size', async () => {
    const user = userEvent.setup()
    const onFileChange = vi.fn()
    renderWithProviders(<FileDropzone {...BASE_PROPS} onFileChange={onFileChange} />)

    const valid = makeFile('ozgecmis.pdf', 2048)
    await user.upload(screen.getByTestId('cv-input'), valid)

    expect(onFileChange).toHaveBeenCalledTimes(1)
    expect(onFileChange.mock.calls[0][0]).toBe(valid)
    expect(screen.queryByTestId('cv-error')).not.toBeInTheDocument()
  })

  it('rejects a disallowed extension and does not propagate the file', () => {
    const onFileChange = vi.fn()
    renderWithProviders(<FileDropzone {...BASE_PROPS} onFileChange={onFileChange} />)

    // `fireEvent` rather than `userEvent.upload`: userEvent honours the input's
    // own `accept` attribute, which would filter the file out before the
    // component's validation - the very thing under test here - could run.
    const input = screen.getByTestId('cv-input')
    fireEvent.change(input, {
      target: { files: [makeFile('zararli.exe', 512, 'application/octet-stream')] },
    })

    expect(onFileChange).not.toHaveBeenCalledWith(expect.any(File))
    expect(screen.getByTestId('cv-error')).toHaveTextContent(/desteklenmiyor/i)
  })

  it('rejects a file above the size limit', async () => {
    const user = userEvent.setup()
    const onFileChange = vi.fn()
    renderWithProviders(
      <FileDropzone {...BASE_PROPS} maxBytes={1024} onFileChange={onFileChange} />,
    )

    await user.upload(screen.getByTestId('cv-input'), makeFile('buyuk.pdf', 4096))

    expect(onFileChange).not.toHaveBeenCalledWith(expect.any(File))
    expect(screen.getByTestId('cv-error')).toBeInTheDocument()
  })

  it('shows the selected file and clears it through the remove button', async () => {
    const user = userEvent.setup()
    const onFileChange = vi.fn()
    const selected = makeFile('ozgecmis.pdf', 3072)
    renderWithProviders(
      <FileDropzone {...BASE_PROPS} file={selected} onFileChange={onFileChange} />,
    )

    expect(screen.getByTestId('cv-selected')).toHaveTextContent('ozgecmis.pdf')

    await user.click(screen.getByRole('button', { name: 'Dosyayı kaldır' }))
    expect(onFileChange).toHaveBeenCalledWith(null)
  })

  it('exposes the external error to assistive technology', () => {
    renderWithProviders(
      <FileDropzone {...BASE_PROPS} onFileChange={vi.fn()} error="Sunucu bu dosyayı reddetti." />,
    )

    expect(screen.getByTestId('cv-error')).toHaveTextContent('Sunucu bu dosyayı reddetti.')
    expect(screen.getByTestId('cv-input')).toHaveAttribute('aria-invalid', 'true')
  })
})
