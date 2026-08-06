import { Briefcase, FileUp, ClipboardPaste, Eraser, Sparkles, TriangleAlert } from 'lucide-react'
import * as React from 'react'

import { FileDropzone } from '@/components/upload/FileDropzone'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import {
  Label,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
  Textarea,
} from '@/components/ui/primitives'
import {
  SAMPLE_JOB_POSTING,
  SAMPLE_JOB_POSTING_TITLE,
} from '@/features/analysis/utils/sample-job-posting'
import {
  JOB_ACCEPTED_EXTENSIONS,
  MAX_JOB_FILE_BYTES,
  MAX_JOB_TEXT_CHARS,
  MIN_JOB_TEXT_CHARS,
} from '@/lib/constants'

type JobInputTab = 'text' | 'file'

const TEXT_FIELD_ID = 'job-text'
const COUNTER_ID = 'job-text-counter'
const HINT_ID = 'job-text-hint'
const ERROR_ID = 'job-text-error'

export interface JobInputCardProps {
  text: string
  onTextChange: (value: string) => void
  file: File | null
  onFileChange: (file: File | null) => void
  textError?: string
  fileError?: string
  disabled?: boolean
}

/**
 * Job posting input. Fully controlled: the parent form owns both the pasted
 * text and the uploaded file, this component only owns which tab is open.
 */
export function JobInputCard({
  text,
  onTextChange,
  file,
  onFileChange,
  textError,
  fileError,
  disabled,
}: JobInputCardProps) {
  const [tab, setTab] = React.useState<JobInputTab>(file ? 'file' : 'text')

  const characterCount = text.length
  const isOverLimit = characterCount > MAX_JOB_TEXT_CHARS
  const counterText = `${characterCount.toLocaleString('tr-TR')} / ${MAX_JOB_TEXT_CHARS.toLocaleString('tr-TR')}`
  const describedBy = [HINT_ID, COUNTER_ID, textError ? ERROR_ID : null].filter(Boolean).join(' ')

  return (
    <Card data-testid="job-input-card">
      <CardHeader>
        <div className="flex items-center gap-2">
          <Briefcase className="size-5 shrink-0 text-primary" aria-hidden="true" />
          <CardTitle as="h2">İş ilanı</CardTitle>
        </div>
        <CardDescription>
          İlan metnini yapıştırın ya da ilanın dosyasını yükleyin. İlanın tamamını vermeniz, aranan
          yetkinliklerin doğru çıkarılmasına yardımcı olur.
        </CardDescription>
      </CardHeader>

      <CardContent>
        <Tabs value={tab} onValueChange={(value) => setTab(value === 'file' ? 'file' : 'text')}>
          <TabsList aria-label="İş ilanı giriş yöntemi">
            <TabsTrigger value="text">
              <ClipboardPaste className="size-4" aria-hidden="true" />
              Metin yapıştır
            </TabsTrigger>
            <TabsTrigger value="file">
              <FileUp className="size-4" aria-hidden="true" />
              Dosya yükle
            </TabsTrigger>
          </TabsList>

          <TabsContent value="text" className="space-y-2">
            <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
              <Label htmlFor={TEXT_FIELD_ID}>İlan metni</Label>
              <span
                id={COUNTER_ID}
                className={
                  isOverLimit
                    ? 'inline-flex items-center gap-1 text-xs font-medium tabular-nums text-danger'
                    : 'inline-flex items-center gap-1 text-xs tabular-nums text-muted-foreground'
                }
              >
                {isOverLimit && <TriangleAlert className="size-3.5" aria-hidden="true" />}
                <span data-testid="job-text-counter">{counterText}</span>
                <span className="sr-only">karakter</span>
                {isOverLimit && <span>· sınır aşıldı</span>}
              </span>
            </div>

            <Textarea
              id={TEXT_FIELD_ID}
              data-testid="job-text-input"
              value={text}
              onChange={(event) => onTextChange(event.target.value)}
              disabled={disabled}
              aria-describedby={describedBy}
              aria-invalid={Boolean(textError) || undefined}
              placeholder="İlan başlığını, sorumlulukları ve aranan nitelikleri buraya yapıştırın."
              className="min-h-[220px]"
            />

            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={disabled}
                onClick={() => {
                  setTab('text')
                  onTextChange(SAMPLE_JOB_POSTING)
                }}
              >
                <Sparkles aria-hidden="true" />
                Örnek ilan yükle
              </Button>
              {characterCount > 0 && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  disabled={disabled}
                  onClick={() => onTextChange('')}
                >
                  <Eraser aria-hidden="true" />
                  Metni temizle
                </Button>
              )}
            </div>

            <p id={HINT_ID} className="text-xs leading-relaxed text-muted-foreground">
              Anlamlı bir analiz için en az {MIN_JOB_TEXT_CHARS} karakter gerekir. Örnek ilan,{' '}
              {SAMPLE_JOB_POSTING_TITLE} pozisyonu için hazırlanmış kurgusal bir metindir; gerçek
              bir şirkete ya da açık pozisyona ait değildir.
            </p>

            {textError && (
              <p
                id={ERROR_ID}
                role="alert"
                data-testid="job-text-error"
                className="flex items-start gap-1.5 text-sm font-medium text-danger"
              >
                <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                <span>{textError}</span>
              </p>
            )}
          </TabsContent>

          <TabsContent value="file">
            <FileDropzone
              id="job-file"
              label="İlan dosyası"
              description="İlan metnini içeren PDF, DOCX veya TXT dosyasını yükleyebilirsiniz."
              accept={JOB_ACCEPTED_EXTENSIONS}
              maxBytes={MAX_JOB_FILE_BYTES}
              file={file}
              onFileChange={onFileChange}
              error={fileError}
              disabled={disabled}
            />
          </TabsContent>
        </Tabs>
      </CardContent>
    </Card>
  )
}
