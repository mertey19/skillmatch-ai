import { Paperclip, TriangleAlert, UploadCloud, X } from 'lucide-react'
import * as React from 'react'

import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/primitives'
import { formatFileSize } from '@/lib/formatters'
import { cn } from '@/lib/utils'

export interface FileDropzoneProps {
  id: string
  label: string
  description: string
  /** Accepted extensions, lower case and dot-prefixed, e.g. `['.pdf', '.docx']`. */
  accept: readonly string[]
  maxBytes: number
  file: File | null
  onFileChange: (file: File | null) => void
  error?: string
  disabled?: boolean
}

/** `['.pdf', '.docx']` → `'PDF, DOCX'` for human-facing copy. */
function extensionList(accept: readonly string[]): string {
  return accept.map((extension) => extension.replace('.', '').toUpperCase()).join(', ')
}

/**
 * Client-side gate. The server stays authoritative — this only spares the user
 * a round trip and an upload they cannot use.
 */
function rejectionReason(file: File, accept: readonly string[], maxBytes: number): string | null {
  const name = file.name.toLowerCase()
  if (!accept.some((extension) => name.endsWith(extension.toLowerCase()))) {
    return `Bu dosya türü desteklenmiyor. Yalnızca ${extensionList(accept)} dosyası yükleyebilirsiniz.`
  }
  if (file.size === 0) {
    return 'Dosya boş görünüyor. Lütfen içeriği olan bir dosya seçin.'
  }
  if (file.size > maxBytes) {
    return `Dosya çok büyük (${formatFileSize(file.size)}). En fazla ${formatFileSize(maxBytes)} yükleyebilirsiniz.`
  }
  return null
}

/**
 * Drag-and-drop file field.
 *
 * Accessibility notes:
 * - the real `<input type="file">` is always in the DOM and always labelled, so
 *   assistive technology and Playwright's `setInputFiles` both reach it;
 * - the drop area is an additional `role="button"` affordance driven by
 *   Enter/Space, not a replacement for the input;
 * - the input is a sibling of the drop area, never a child, so the programmatic
 *   `.click()` cannot bubble back into the drop area and re-open the picker.
 */
export function FileDropzone({
  id,
  label,
  description,
  accept,
  maxBytes,
  file,
  onFileChange,
  error,
  disabled = false,
}: FileDropzoneProps) {
  const inputRef = React.useRef<HTMLInputElement>(null)
  const dropzoneRef = React.useRef<HTMLDivElement>(null)
  /** Nested children fire dragleave too; count enter/leave pairs instead. */
  const dragDepth = React.useRef(0)
  const restoreFocus = React.useRef(false)
  const [isDragActive, setIsDragActive] = React.useState(false)
  const [rejection, setRejection] = React.useState<string | null>(null)

  const descriptionId = `${id}-description`
  const errorId = `${id}-error`
  const message = rejection ?? error ?? null
  const describedBy = message ? `${descriptionId} ${errorId}` : descriptionId
  const limitText = `${extensionList(accept)} · en fazla ${formatFileSize(maxBytes)}`

  // Removing a file destroys the button that had focus; hand it to the drop area.
  React.useEffect(() => {
    if (file === null && restoreFocus.current) {
      restoreFocus.current = false
      dropzoneRef.current?.focus()
    }
  }, [file])

  function selectFile(candidate: File): void {
    const problem = rejectionReason(candidate, accept, maxBytes)
    if (problem !== null) {
      // Rejected files never reach the form; the previous selection stands.
      setRejection(problem)
      return
    }
    setRejection(null)
    onFileChange(candidate)
  }

  function handleInputChange(event: React.ChangeEvent<HTMLInputElement>): void {
    const selected = event.target.files?.[0]
    // Reset so picking the same file twice in a row still fires `change`.
    event.target.value = ''
    // A cancelled dialog must not clear an already valid selection.
    if (!selected) return
    selectFile(selected)
  }

  function openPicker(): void {
    if (disabled) return
    inputRef.current?.click()
  }

  function handleKeyDown(event: React.KeyboardEvent<HTMLDivElement>): void {
    if (event.key !== 'Enter' && event.key !== ' ' && event.key !== 'Spacebar') return
    // Space would scroll the page and Enter would submit the surrounding form.
    event.preventDefault()
    openPicker()
  }

  function handleRemove(): void {
    restoreFocus.current = true
    setRejection(null)
    if (inputRef.current) inputRef.current.value = ''
    onFileChange(null)
  }

  function handleDragEnter(event: React.DragEvent<HTMLDivElement>): void {
    if (disabled) return
    event.preventDefault()
    dragDepth.current += 1
    setIsDragActive(true)
  }

  function handleDragOver(event: React.DragEvent<HTMLDivElement>): void {
    if (disabled) return
    // Without this the browser opens the file instead of firing `drop`.
    event.preventDefault()
    if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy'
  }

  function handleDragLeave(event: React.DragEvent<HTMLDivElement>): void {
    if (disabled) return
    event.preventDefault()
    dragDepth.current = Math.max(0, dragDepth.current - 1)
    if (dragDepth.current === 0) setIsDragActive(false)
  }

  function handleDrop(event: React.DragEvent<HTMLDivElement>): void {
    if (disabled) return
    event.preventDefault()
    dragDepth.current = 0
    setIsDragActive(false)
    const dropped = event.dataTransfer?.files
    if (!dropped || dropped.length === 0) return
    if (dropped.length > 1) {
      setRejection('Aynı anda yalnızca bir dosya yükleyebilirsiniz.')
      return
    }
    const first = dropped[0]
    if (first) selectFile(first)
  }

  return (
    <div className="space-y-2" data-testid={`${id}-field`}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <Label htmlFor={id}>{label}</Label>
        <span className="text-xs text-muted-foreground">{limitText}</span>
      </div>

      <input
        ref={inputRef}
        id={id}
        type="file"
        className="sr-only"
        accept={accept.join(',')}
        disabled={disabled}
        aria-describedby={describedBy}
        aria-invalid={message !== null || undefined}
        onChange={handleInputChange}
        data-testid={`${id}-input`}
      />

      {file ? (
        <div
          className="flex items-start gap-3 rounded-lg border border-border bg-muted/50 p-3"
          data-testid={`${id}-selected`}
        >
          <span className="mt-0.5 grid size-9 shrink-0 place-items-center rounded-md bg-card text-primary">
            <Paperclip className="size-4" aria-hidden="true" />
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-foreground" title={file.name}>
              {file.name}
            </p>
            <p className="text-xs text-muted-foreground">{formatFileSize(file.size)}</p>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            aria-label="Dosyayı kaldır"
            disabled={disabled}
            onClick={handleRemove}
          >
            <X aria-hidden="true" />
          </Button>
        </div>
      ) : (
        <div
          ref={dropzoneRef}
          role="button"
          tabIndex={disabled ? -1 : 0}
          aria-label={`${label} — dosya seçmek için tıklayın veya dosyayı buraya sürükleyin`}
          aria-describedby={describedBy}
          aria-disabled={disabled || undefined}
          onClick={openPicker}
          onKeyDown={handleKeyDown}
          onDragEnter={handleDragEnter}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          data-testid={`${id}-dropzone`}
          data-drag-active={isDragActive || undefined}
          className={cn(
            'flex flex-col items-center justify-center gap-2 rounded-lg border-2 border-dashed ' +
              'px-4 py-8 text-center transition-colors duration-200',
            disabled
              ? 'cursor-not-allowed border-border bg-muted/40 opacity-60'
              : 'cursor-pointer hover:border-primary/60 hover:bg-accent/50',
            isDragActive ? 'border-primary bg-accent' : 'border-input bg-card',
            message !== null && !isDragActive && 'border-danger/60',
          )}
        >
          <UploadCloud
            className={cn('size-7', isDragActive ? 'text-primary' : 'text-muted-foreground')}
            aria-hidden="true"
          />
          <p className="text-sm font-medium text-foreground">
            {isDragActive
              ? 'Dosyayı bırakın'
              : 'Dosyayı sürükleyip bırakın veya seçmek için tıklayın'}
          </p>
          <p className="text-xs text-muted-foreground">{limitText}</p>
        </div>
      )}

      <p id={descriptionId} className="text-xs leading-relaxed text-muted-foreground">
        {description}
      </p>

      {message !== null && (
        <p
          id={errorId}
          role="alert"
          data-testid={`${id}-error`}
          className="flex items-start gap-1.5 text-sm font-medium text-danger"
        >
          <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <span>{message}</span>
        </p>
      )}
    </div>
  )
}
