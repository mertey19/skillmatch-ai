import {
  useMutation,
  useQuery,
  type UseMutationResult,
  type UseQueryResult,
} from '@tanstack/react-query'
import { useCallback, useState } from 'react'

import {
  createAnalysis,
  deleteAnalysis,
  downloadJsonReport,
  downloadPdfReport,
  fetchAnalysisResult,
  fetchAnalysisStatus,
  fetchDemoScenarios,
  fetchReadiness,
  startDemoAnalysis,
  type CreateAnalysisPayload,
} from '@/features/analysis/api/analysis-api'
import type { ApiError } from '@/lib/api-client'
import { STATUS_POLL_INTERVAL_MS } from '@/lib/constants'
import { downloadBlob } from '@/lib/formatters'
import { queryKeys } from '@/lib/query-client'
import type {
  AnalysisCreatedResponse,
  AnalysisResult,
  AnalysisStatusResponse,
  DemoScenarioList,
  ReadinessResponse,
} from '@/types/api'

/**
 * Poll the real pipeline stage.
 *
 * The interval stops as soon as the backend reports a terminal stage — there
 * is no simulated progress anywhere in this app.
 */
export function useAnalysisStatus(
  analysisId: string | undefined,
  options: { enabled?: boolean } = {},
): UseQueryResult<AnalysisStatusResponse, ApiError> {
  const enabled = Boolean(analysisId) && (options.enabled ?? true)
  return useQuery<AnalysisStatusResponse, ApiError>({
    queryKey: queryKeys.analysisStatus(analysisId ?? 'unknown'),
    queryFn: ({ signal }) => fetchAnalysisStatus(analysisId as string, { signal }),
    enabled,
    refetchInterval: (query) => {
      const data = query.state.data
      if (!data || data.is_terminal) return false
      return STATUS_POLL_INTERVAL_MS
    },
    staleTime: 0,
    gcTime: 60_000,
  })
}

export function useAnalysisResult(
  analysisId: string | undefined,
  options: { enabled?: boolean } = {},
): UseQueryResult<AnalysisResult, ApiError> {
  return useQuery<AnalysisResult, ApiError>({
    queryKey: queryKeys.analysisResult(analysisId ?? 'unknown'),
    queryFn: ({ signal }) => fetchAnalysisResult(analysisId as string, { signal }),
    enabled: Boolean(analysisId) && (options.enabled ?? true),
    staleTime: 5 * 60_000,
  })
}

export function useDemoScenarios(): UseQueryResult<DemoScenarioList, ApiError> {
  return useQuery<DemoScenarioList, ApiError>({
    queryKey: queryKeys.demoScenarios,
    queryFn: ({ signal }) => fetchDemoScenarios({ signal }),
    staleTime: 10 * 60_000,
  })
}

export function useReadiness(): UseQueryResult<ReadinessResponse, ApiError> {
  return useQuery<ReadinessResponse, ApiError>({
    queryKey: queryKeys.readiness,
    queryFn: ({ signal }) => fetchReadiness({ signal }),
    staleTime: 60_000,
    retry: 1,
  })
}

export interface CreateAnalysisState {
  uploadPercent: number
  mutation: UseMutationResult<AnalysisCreatedResponse, ApiError, CreateAnalysisPayload>
}

export function useCreateAnalysis(): CreateAnalysisState {
  const [uploadPercent, setUploadPercent] = useState(0)

  const mutation = useMutation<AnalysisCreatedResponse, ApiError, CreateAnalysisPayload>({
    mutationFn: (payload) => {
      setUploadPercent(0)
      return createAnalysis(payload, { onUploadProgress: setUploadPercent })
    },
  })

  return { uploadPercent, mutation }
}

export function useStartDemoAnalysis(): UseMutationResult<
  AnalysisCreatedResponse,
  ApiError,
  string
> {
  return useMutation<AnalysisCreatedResponse, ApiError, string>({
    mutationFn: (scenarioId) => startDemoAnalysis(scenarioId),
  })
}

export function useDeleteAnalysis(): UseMutationResult<void, ApiError, string> {
  return useMutation<void, ApiError, string>({
    mutationFn: (analysisId) => deleteAnalysis(analysisId),
  })
}

export type ReportFormat = 'json' | 'pdf'

export interface DownloadReportState {
  download: (format: ReportFormat) => Promise<void>
  pending: ReportFormat | null
  error: ApiError | null
}

/** Fetch a report as a blob and hand it to the browser's download flow. */
export function useDownloadReport(analysisId: string | undefined): DownloadReportState {
  const [pending, setPending] = useState<ReportFormat | null>(null)
  const [error, setError] = useState<ApiError | null>(null)

  const download = useCallback(
    async (format: ReportFormat) => {
      if (!analysisId) return
      setPending(format)
      setError(null)
      try {
        const file =
          format === 'pdf'
            ? await downloadPdfReport(analysisId)
            : await downloadJsonReport(analysisId)
        downloadBlob(file.blob, file.filename)
      } catch (caught) {
        setError(caught as ApiError)
      } finally {
        setPending(null)
      }
    },
    [analysisId],
  )

  return { download, pending, error }
}
