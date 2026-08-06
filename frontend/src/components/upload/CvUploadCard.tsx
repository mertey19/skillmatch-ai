import { FileText } from 'lucide-react'

import { FileDropzone } from '@/components/upload/FileDropzone'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Alert } from '@/components/ui/primitives'
import { CV_ACCEPTED_EXTENSIONS, MAX_CV_FILE_BYTES } from '@/lib/constants'
import { formatFileSize } from '@/lib/formatters'

export interface CvUploadCardProps {
  file: File | null
  onFileChange: (file: File | null) => void
  error?: string
  disabled?: boolean
}

export function CvUploadCard({ file, onFileChange, error, disabled }: CvUploadCardProps) {
  return (
    <Card data-testid="cv-upload-card">
      <CardHeader>
        <div className="flex items-center gap-2">
          <FileText className="size-5 shrink-0 text-primary" aria-hidden="true" />
          <CardTitle as="h2">CV dosyanız</CardTitle>
        </div>
        <CardDescription>
          PDF veya DOCX biçiminde, en fazla {formatFileSize(MAX_CV_FILE_BYTES)}. Dosyanız yalnızca
          analiz süresince işlenir.
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-4">
        <FileDropzone
          id="cv-file"
          label="CV dosyası"
          description="Metin katmanı içeren bir PDF ya da DOCX seçin. Kişisel bilgileriniz uyum puanına dahil edilmez."
          accept={CV_ACCEPTED_EXTENSIONS}
          maxBytes={MAX_CV_FILE_BYTES}
          file={file}
          onFileChange={onFileChange}
          error={error}
          disabled={disabled}
        />

        <Alert variant="muted" title="Taranmış PDF'ler desteklenmiyor">
          <p>
            Sayfaları görüntü olarak taranmış PDF'lerde metin katmanı bulunmadığı için içerik
            okunamaz. Böyle bir dosyanız varsa CV'yi metin olarak dışa aktarın veya DOCX sürümünü
            yükleyin.
          </p>
        </Alert>
      </CardContent>
    </Card>
  )
}
