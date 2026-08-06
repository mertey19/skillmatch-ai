import { QueryClient } from '@tanstack/react-query'

import { ApiError } from '@/lib/api-client'

/**
 * Retries are limited to safe, idempotent reads and to errors that could
 * plausibly succeed on a second attempt — a 415 for an unsupported file will
 * never be retried, a 503 while the model loads will.
 */
export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        gcTime: 5 * 60_000,
        refetchOnWindowFocus: false,
        retry: (failureCount, error) => {
          if (failureCount >= 2) return false
          return error instanceof ApiError ? error.isRetryable : false
        },
        retryDelay: (attempt) => Math.min(1_000 * 2 ** attempt, 4_000),
      },
      mutations: {
        retry: false,
      },
    },
  })
}

export const queryKeys = {
  health: ['health'] as const,
  readiness: ['readiness'] as const,
  demoScenarios: ['demo-scenarios'] as const,
  analysisStatus: (id: string) => ['analysis', id, 'status'] as const,
  analysisResult: (id: string) => ['analysis', id, 'result'] as const,
} as const
