import type { AxiosProgressEvent } from 'axios'
import { apiClient, request } from '@/shared/api/client'
import type {
  JobCreated,
  JobResultsResponse,
  JobStatusResponse,
} from '@/shared/api/types'

export interface DownloadedExcel {
  blob: Blob
  filename: string
}

export function extractFilename(contentDisposition: unknown, fallback: string): string {
  if (typeof contentDisposition !== 'string') {
    return fallback
  }
  const utf8Match = /filename\*=UTF-8''([^;]+)/i.exec(contentDisposition)
  if (utf8Match?.[1]) {
    try {
      const decoded = decodeURIComponent(utf8Match[1].trim())
      if (decoded) {
        return decoded
      }
    } catch {
      // Fall back to standard filename parameter when UTF-8 percent-decoding fails.
    }
  }
  const match = /filename="?([^";]+)"?/i.exec(contentDisposition)
  const filename = match?.[1]?.trim()
  return filename || fallback
}

export interface CreateExcelJobOptions {
  /** "Try with sample data": the backend runs the job on simulated AI, never Gemini. */
  demo?: boolean
}

export function createExcelJob(
  file: File,
  onUploadProgress?: (percent: number) => void,
  options: CreateExcelJobOptions = {},
): Promise<JobCreated> {
  return request(async () => {
    const formData = new FormData()
    formData.append('file', file)
    if (options.demo) {
      formData.append('demo', 'true')
    }

    const { data } = await apiClient.post<JobCreated>('/review-intelligence/jobs/excel', formData, {
      onUploadProgress: onUploadProgress
        ? (event: AxiosProgressEvent) => {
            const percent =
              event.total && event.total > 0
                ? Math.min(100, Math.round((event.loaded * 100) / event.total))
                : event.progress !== undefined
                  ? Math.min(100, Math.round(event.progress * 100))
                  : undefined
            if (percent !== undefined) {
              onUploadProgress(percent)
            }
          }
        : undefined,
    })
    return data
  })
}

/** Most recent completed Agent 3 job; rejects with a 404 `ApiError` when none exists. */
export function getLatestCompletedJob(): Promise<JobStatusResponse> {
  return request(async () => {
    const { data } = await apiClient.get<JobStatusResponse>('/review-intelligence/jobs/latest')
    return data
  })
}

export function getJob(jobId: string): Promise<JobStatusResponse> {
  return request(async () => {
    const { data } = await apiClient.get<JobStatusResponse>(
      `/review-intelligence/jobs/${encodeURIComponent(jobId)}`,
    )
    return data
  })
}

export function getJobResults(jobId: string): Promise<JobResultsResponse> {
  return request(async () => {
    const { data } = await apiClient.get<JobResultsResponse>(
      `/review-intelligence/jobs/${encodeURIComponent(jobId)}/results`,
    )
    return data
  })
}

export function downloadJobExcel(jobId: string): Promise<DownloadedExcel> {
  return request(async () => {
    const response = await apiClient.get<Blob>(
      `/review-intelligence/jobs/${encodeURIComponent(jobId)}/excel`,
      { responseType: 'blob' },
    )
    const fallback = `review_intelligence_${jobId}.xlsx`
    const filename = extractFilename(response.headers['content-disposition'], fallback)
    return { blob: response.data, filename }
  })
}
