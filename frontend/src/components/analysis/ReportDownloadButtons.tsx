import { FileDown, FileJson } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Alert } from '@/components/ui/primitives'
import { useDownloadReport } from '@/features/analysis/hooks/use-analysis'

export interface ReportDownloadButtonsProps {
  analysisId: string
}

/** PDF and JSON exports of the current analysis, each with its own busy state. */
export function ReportDownloadButtons({ analysisId }: ReportDownloadButtonsProps) {
  const { download, pending, error } = useDownloadReport(analysisId)

  return (
    <div className="space-y-3" data-testid="report-download-buttons">
      <div className="flex flex-wrap gap-3">
        <Button
          type="button"
          loading={pending === 'pdf'}
          disabled={pending !== null}
          onClick={() => {
            void download('pdf')
          }}
        >
          {pending === 'pdf' ? (
            'PDF hazırlanıyor…'
          ) : (
            <>
              <FileDown aria-hidden="true" />
              PDF raporu indir
            </>
          )}
        </Button>

        <Button
          type="button"
          variant="outline"
          loading={pending === 'json'}
          disabled={pending !== null}
          onClick={() => {
            void download('json')
          }}
        >
          {pending === 'json' ? (
            'JSON hazırlanıyor…'
          ) : (
            <>
              <FileJson aria-hidden="true" />
              JSON raporu indir
            </>
          )}
        </Button>
      </div>

      {error && (
        <Alert variant="danger" title="Rapor indirilemedi">
          <p>{error.message}</p>
          {error.requestId && (
            <p className="font-mono text-xs opacity-80">İstek kimliği: {error.requestId}</p>
          )}
        </Alert>
      )}
    </div>
  )
}
