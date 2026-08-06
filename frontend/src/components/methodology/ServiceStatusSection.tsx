import type { UseQueryResult } from '@tanstack/react-query'
import { Activity, CheckCircle2, Layers, TriangleAlert } from 'lucide-react'

import { DEGRADED_BACKEND, embeddingBackendLabel } from '@/components/methodology/methodology-data'
import { MethodologySection } from '@/components/methodology/MethodologySection'
import { Badge } from '@/components/ui/badge'
import { Alert, Skeleton } from '@/components/ui/primitives'
import type { ApiError } from '@/lib/api-client'
import type { ReadinessResponse } from '@/types/api'

export interface ServiceStatusSectionProps {
  /**
   * The live readiness query. The page owns it so this section stays a pure
   * rendering of whatever state the query is in.
   */
  query: UseQueryResult<ReadinessResponse, ApiError>
}

/** Loading, error and loaded states of the readiness endpoint. */
function ReadinessPanel({ query }: ServiceStatusSectionProps) {
  if (query.isPending) {
    return (
      <div className="space-y-3" role="status" aria-label="Servis durumu yükleniyor">
        <Skeleton className="h-5 w-48" />
        <Skeleton className="h-24 w-full" />
        <span className="sr-only">Servis durumu yükleniyor…</span>
      </div>
    )
  }

  if (query.isError) {
    return (
      <Alert variant="warning" title="Servis durumu alınamadı">
        <p>{query.error.message}</p>
        <p>
          Bu panel canlı bir uç noktadan beslenir; sunucu kapalıyken sayfanın geri kalanı yine de
          geçerlidir.
        </p>
      </Alert>
    )
  }

  const readiness = query.data
  const isDegraded = readiness.embedding_backend === DEGRADED_BACKEND

  return (
    <div className="space-y-4" data-testid="readiness-panel">
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant={readiness.model_loaded ? 'success' : 'warning'}>
          {readiness.model_loaded ? (
            <CheckCircle2 aria-hidden="true" />
          ) : (
            <TriangleAlert aria-hidden="true" />
          )}
          {readiness.model_loaded ? 'Model yüklü' : 'Model henüz yüklenmedi'}
        </Badge>
        <Badge variant={isDegraded ? 'warning' : 'info'}>
          <Layers aria-hidden="true" />
          {embeddingBackendLabel(readiness.embedding_backend)}
        </Badge>
      </div>

      <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
        <div className="min-w-0">
          <dt className="text-xs uppercase tracking-wide text-muted-foreground">Servis durumu</dt>
          <dd className="font-mono text-sm">{readiness.status}</dd>
        </div>
        <div className="min-w-0">
          <dt className="text-xs uppercase tracking-wide text-muted-foreground">Aktif model</dt>
          <dd className="break-all font-mono text-sm">{readiness.model_name}</dd>
        </div>
        <div className="min-w-0">
          <dt className="text-xs uppercase tracking-wide text-muted-foreground">
            Taksonomideki yetkinlik sayısı
          </dt>
          <dd className="text-sm tabular-nums">{readiness.taxonomy_skills}</dd>
        </div>
        <div className="min-w-0">
          <dt className="text-xs uppercase tracking-wide text-muted-foreground">
            Süren analiz sayısı
          </dt>
          <dd className="text-sm tabular-nums">{readiness.active_analyses}</dd>
        </div>
      </dl>

      {readiness.detail && (
        <Alert variant="muted" title="Sunucu notu">
          <p>{readiness.detail}</p>
        </Alert>
      )}

      {isDegraded && (
        <Alert variant="warning" title="Şu anda yedek sözcüksel model devrede">
          <p>
            Transformer tabanlı gömme yüklenemediği için semantik bileşen TF-IDF ile hesaplanıyor.
            Bu modda üretilen analizler “yedek model” işaretiyle döner ve semantik güven 0,45 ile
            sınırlanır.
          </p>
        </Alert>
      )}
    </div>
  )
}

/**
 * Section 15: which model and which embedding backend are running right now.
 *
 * Its own file because it is the only part of the page that talks to the API;
 * everything above it is static documentation.
 */
export function ServiceStatusSection({ query }: ServiceStatusSectionProps) {
  return (
    <MethodologySection id="servis-durumu" icon={Activity}>
      <ReadinessPanel query={query} />
    </MethodologySection>
  )
}
