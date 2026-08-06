import { AlertCircle, RotateCcw } from 'lucide-react'

import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Alert } from '@/components/ui/primitives'
import type { ApiError } from '@/lib/api-client'
import {
  CV_ACCEPTED_EXTENSIONS,
  JOB_ACCEPTED_EXTENSIONS,
  MAX_CV_FILE_BYTES,
  MAX_JOB_FILE_BYTES,
} from '@/lib/constants'
import { formatFileSize } from '@/lib/formatters'
import type { ErrorDetail } from '@/types/api'

function extensionList(accept: readonly string[]): string {
  return accept.map((extension) => extension.replace('.', '').toUpperCase()).join(', ')
}

/**
 * Actionable Turkish hints per backend error code.
 *
 * The server message is always shown as well — this map only adds the "what do
 * I do about it" half, which the API cannot know.
 */
const ERROR_HINTS: Record<string, string> = {
  UNSUPPORTED_FILE_TYPE:
    `Bu dosya biçimi desteklenmiyor. CV için ${extensionList(CV_ACCEPTED_EXTENSIONS)}, ` +
    `iş ilanı için ${extensionList(JOB_ACCEPTED_EXTENSIONS)} dosyası yükleyebilirsiniz.`,
  FILE_TOO_LARGE:
    `Dosya boyutu sınırı aşıyor. CV için en fazla ${formatFileSize(MAX_CV_FILE_BYTES)}, ` +
    `iş ilanı dosyası için en fazla ${formatFileSize(MAX_JOB_FILE_BYTES)} kabul ediliyor. ` +
    'Dosyayı sıkıştırıp yeniden deneyin.',
  SCANNED_PDF_UNSUPPORTED:
    'PDF taranmış bir görüntü gibi görünüyor ve metin katmanı içermiyor. Belgeyi metin olarak ' +
    'dışa aktarın veya DOCX sürümünü yükleyin.',
  CV_TEXT_EXTRACTION_FAILED:
    'CV dosyasından metin çıkarılamadı. Dosya parola korumalı ya da bozuk olabilir; ' +
    'DOCX sürümünü ya da yeniden kaydedilmiş bir PDF deneyin.',
  EMPTY_CV:
    'CV dosyasında okunabilir metin bulunamadı. İçeriği dolu, metin tabanlı bir dosya yükleyin.',
  EMPTY_JOB_DESCRIPTION:
    'İş ilanı metni boş görünüyor. İlanın başlık, sorumluluk ve nitelik bölümlerini eksiksiz ' +
    'yapıştırın veya ilan dosyasını yükleyin.',
  JOB_INPUT_REQUIRED:
    'İş ilanı bilgisi eksik. Metni yapıştırın ya da ilanın dosyasını yükleyip yeniden gönderin.',
  MODEL_LOAD_FAILED:
    'Dil modeli yüklenemedi. Sunucu modelleri hazırlıyor olabilir; kısa bir süre bekleyip ' +
    'yeniden deneyin.',
  ANALYSIS_NOT_FOUND:
    'Bu analiz bulunamadı. Sonuçlar belirli bir süre sonra otomatik olarak silinir; ' +
    'yeni bir analiz başlatmanız gerekiyor.',
  ANALYSIS_NOT_READY:
    'Analiz hâlâ sürüyor. Durum sayfasına dönüp aşamaların tamamlanmasını bekleyin.',
  ANALYSIS_TIMEOUT:
    'Analiz beklenenden uzun sürdüğü için durduruldu. Daha kısa bir CV veya ilan metniyle ' +
    'yeniden deneyebilirsiniz.',
  NETWORK_ERROR:
    'Sunucuya ulaşılamadı. İnternet bağlantınızı kontrol edip yeniden deneyin; sorun sürerse ' +
    'servis geçici olarak kapalı olabilir.',
  TIMEOUT:
    'İstek zaman aşımına uğradı. Bağlantınız yavaşsa birkaç saniye bekleyip yeniden deneyin.',
}

const DEFAULT_HINT =
  'Beklenmeyen bir hata oluştu. Sayfayı yenileyip yeniden deneyin; sorun sürerse birkaç dakika ' +
  'sonra tekrar deneyin.'

interface NormalisedError {
  code: string
  message: string
  requestId: string | null
}

function isErrorDetail(error: ApiError | ErrorDetail): error is ErrorDetail {
  return 'request_id' in error
}

function normalise(error: ApiError | ErrorDetail): NormalisedError {
  if (isErrorDetail(error)) {
    return {
      code: error.code,
      message: error.message,
      requestId: error.request_id.length > 0 ? error.request_id : null,
    }
  }
  return { code: error.code, message: error.message, requestId: error.requestId }
}

export interface AnalysisErrorCardProps {
  error: ApiError | ErrorDetail
  onRetry?: () => void
}

/**
 * Error surface for every failed analysis path. It renders the server message,
 * a mapped hint, the error code and the request id — never a stack trace.
 */
export function AnalysisErrorCard({ error, onRetry }: AnalysisErrorCardProps) {
  const { code, message, requestId } = normalise(error)
  const hint = ERROR_HINTS[code] ?? DEFAULT_HINT

  return (
    <Card role="alert" data-testid="analysis-error-card" className="border-danger/30">
      <CardHeader>
        <div className="flex items-center gap-2">
          <AlertCircle className="size-5 shrink-0 text-danger" aria-hidden="true" />
          <CardTitle as="h2">Analiz tamamlanamadı</CardTitle>
        </div>
        <CardDescription data-testid="analysis-error-message">{message}</CardDescription>
      </CardHeader>

      <CardContent className="space-y-3">
        <Alert variant="danger" title="Ne yapabilirsiniz?">
          <p data-testid="analysis-error-hint">{hint}</p>
        </Alert>

        <dl className="flex flex-wrap gap-x-6 gap-y-1 text-xs text-muted-foreground">
          <div className="flex gap-1.5">
            <dt>Hata kodu:</dt>
            <dd className="font-mono" data-testid="analysis-error-code">
              {code}
            </dd>
          </div>
          {requestId !== null && (
            <div className="flex gap-1.5">
              <dt>İstek kimliği:</dt>
              <dd className="font-mono" data-testid="analysis-error-request-id">
                {requestId}
              </dd>
            </div>
          )}
        </dl>
      </CardContent>

      {onRetry && (
        <CardFooter>
          <Button type="button" variant="outline" onClick={onRetry}>
            <RotateCcw aria-hidden="true" />
            Yeniden dene
          </Button>
        </CardFooter>
      )}
    </Card>
  )
}
