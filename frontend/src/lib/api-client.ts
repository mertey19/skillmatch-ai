/**
 * The single HTTP entry point of the application.
 *
 * Components never call `fetch`/`axios` directly: every request goes through
 * here so that timeouts, abort signals, error translation and upload progress
 * behave identically everywhere.
 */
import axios, { AxiosError, type AxiosInstance, type AxiosProgressEvent } from 'axios'

import { API_BASE_URL, REQUEST_TIMEOUT_MS, UPLOAD_TIMEOUT_MS } from '@/lib/constants'
import type { ErrorResponse } from '@/types/api'

/** A normalised, always-displayable error. */
export class ApiError extends Error {
  readonly code: string
  readonly status: number | null
  readonly requestId: string | null
  readonly details: Record<string, unknown> | null

  constructor(params: {
    message: string
    code: string
    status: number | null
    requestId?: string | null
    details?: Record<string, unknown> | null
  }) {
    super(params.message)
    this.name = 'ApiError'
    this.code = params.code
    this.status = params.status
    this.requestId = params.requestId ?? null
    this.details = params.details ?? null
  }

  /** True when retrying the exact same request could plausibly succeed. */
  get isRetryable(): boolean {
    if (this.code === 'NETWORK_ERROR' || this.code === 'TIMEOUT') return true
    return this.status !== null && this.status >= 500
  }
}

const FALLBACK_MESSAGES: Record<string, string> = {
  NETWORK_ERROR: 'Sunucuya ulaşılamadı. İnternet bağlantınızı kontrol edip tekrar deneyin.',
  TIMEOUT: 'İstek zaman aşımına uğradı. Lütfen tekrar deneyin.',
  CANCELLED: 'İstek iptal edildi.',
  UNKNOWN: 'Beklenmeyen bir hata oluştu.',
}

function isErrorResponse(value: unknown): value is ErrorResponse {
  if (typeof value !== 'object' || value === null || !('error' in value)) return false
  const candidate: unknown = value.error
  return (
    typeof candidate === 'object' &&
    candidate !== null &&
    'code' in candidate &&
    'message' in candidate
  )
}

/** Convert anything thrown by axios into an {@link ApiError}. */
export function toApiError(error: unknown): ApiError {
  if (error instanceof ApiError) return error

  if (axios.isCancel(error)) {
    return new ApiError({ message: FALLBACK_MESSAGES.CANCELLED, code: 'CANCELLED', status: null })
  }

  if (error instanceof AxiosError) {
    if (error.code === 'ECONNABORTED') {
      return new ApiError({ message: FALLBACK_MESSAGES.TIMEOUT, code: 'TIMEOUT', status: null })
    }
    const response = error.response
    if (!response) {
      return new ApiError({
        message: FALLBACK_MESSAGES.NETWORK_ERROR,
        code: 'NETWORK_ERROR',
        status: null,
      })
    }
    if (isErrorResponse(response.data)) {
      const detail = response.data.error
      return new ApiError({
        message: detail.message,
        code: detail.code,
        status: response.status,
        requestId: detail.request_id,
        details: detail.details,
      })
    }
    return new ApiError({
      message: FALLBACK_MESSAGES.UNKNOWN,
      code: 'UNKNOWN',
      status: response.status,
    })
  }

  const message = error instanceof Error ? error.message : FALLBACK_MESSAGES.UNKNOWN
  return new ApiError({ message, code: 'UNKNOWN', status: null })
}

function createInstance(): AxiosInstance {
  const instance = axios.create({
    baseURL: API_BASE_URL,
    timeout: REQUEST_TIMEOUT_MS,
    headers: { Accept: 'application/json' },
  })

  instance.interceptors.response.use(
    (response) => response,
    (error: unknown) => Promise.reject(toApiError(error)),
  )

  return instance
}

export const http = createInstance()

export interface RequestOptions {
  signal?: AbortSignal
}

export interface UploadOptions extends RequestOptions {
  onUploadProgress?: (percent: number) => void
}

/** Typed GET. Retries are handled by TanStack Query, not here. */
export async function apiGet<T>(url: string, options: RequestOptions = {}): Promise<T> {
  const response = await http.get<T>(url, { signal: options.signal })
  return response.data
}

/** Typed POST of a multipart form, with real upload progress. */
export async function apiPostForm<T>(
  url: string,
  form: FormData,
  options: UploadOptions = {},
): Promise<T> {
  const response = await http.post<T>(url, form, {
    signal: options.signal,
    timeout: UPLOAD_TIMEOUT_MS,
    onUploadProgress: (event: AxiosProgressEvent) => {
      if (!options.onUploadProgress || !event.total) return
      options.onUploadProgress(Math.min(100, Math.round((event.loaded / event.total) * 100)))
    },
  })
  return response.data
}

/** Typed POST with no body (used by the demo endpoints). */
export async function apiPostEmpty<T>(url: string, options: RequestOptions = {}): Promise<T> {
  const response = await http.post<T>(url, undefined, { signal: options.signal })
  return response.data
}

export async function apiDelete(url: string, options: RequestOptions = {}): Promise<void> {
  await http.delete(url, { signal: options.signal })
}

export interface DownloadedFile {
  blob: Blob
  filename: string
}

const FILENAME_RE = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i

/** Download a binary/JSON report, honouring the server's Content-Disposition. */
export async function apiDownload(
  url: string,
  fallbackFilename: string,
  options: RequestOptions = {},
): Promise<DownloadedFile> {
  const response = await http.get<Blob>(url, {
    responseType: 'blob',
    signal: options.signal,
  })
  const disposition: unknown = response.headers['content-disposition']
  let filename = fallbackFilename
  if (typeof disposition === 'string') {
    const match = FILENAME_RE.exec(disposition)
    if (match?.[1]) filename = decodeURIComponent(match[1])
  }
  return { blob: response.data, filename }
}
