import type { AxiosProgressEvent } from 'axios'
import { apiClient, request } from '@/shared/api/client'
import { extractFilename, type DownloadedExcel } from '@/shared/api/reviewIntelligence'
import type {
  ApprovalStatus,
  BrandVoice,
  JobStatusResponse,
  ResponseItem,
  ResponseJobCreated,
  ResponseUploadCreated,
  ResponseUploadStartRequest,
  ResponseUploadStartResponse,
  ResponseUploadStatusResponse,
} from '@/shared/api/types'

/** Backend cap for one `/response/responses` page. */
export const RESPONSE_LIST_LIMIT = 500

export interface ListResponsesParams {
  jobId?: string | null
  approvalStatus?: ApprovalStatus
}

function responsePath(responseId: string, suffix = ''): string {
  return `/response/responses/${encodeURIComponent(responseId)}${suffix}`
}

export function createResponseJob(reviewIntelligenceJobId: string): Promise<ResponseJobCreated> {
  return request(async () => {
    const { data } = await apiClient.post<ResponseJobCreated>('/response/jobs', {
      review_intelligence_job_id: reviewIntelligenceJobId,
    })
    return data
  })
}

export function getResponseJob(jobId: string): Promise<JobStatusResponse> {
  return request(async () => {
    const { data } = await apiClient.get<JobStatusResponse>(
      `/response/jobs/${encodeURIComponent(jobId)}`,
    )
    return data
  })
}

export function listResponses({ jobId, approvalStatus }: ListResponsesParams = {}): Promise<
  ResponseItem[]
> {
  return request(async () => {
    const { data } = await apiClient.get<ResponseItem[]>('/response/responses', {
      params: {
        limit: RESPONSE_LIST_LIMIT,
        ...(jobId ? { job_id: jobId } : {}),
        ...(approvalStatus ? { approval_status: approvalStatus } : {}),
      },
    })
    return data
  })
}

export function approveResponse(responseId: string): Promise<ResponseItem> {
  return request(async () => {
    const { data } = await apiClient.post<ResponseItem>(responsePath(responseId, '/approve'))
    return data
  })
}

export function rejectResponse(responseId: string, reason?: string): Promise<ResponseItem> {
  return request(async () => {
    const trimmed = reason?.trim()
    const { data } = await apiClient.post<ResponseItem>(
      responsePath(responseId, '/reject'),
      trimmed ? { reason: trimmed } : {},
    )
    return data
  })
}

export function editResponse(responseId: string, generatedResponse: string): Promise<ResponseItem> {
  return request(async () => {
    const { data } = await apiClient.patch<ResponseItem>(responsePath(responseId), {
      generated_response: generatedResponse,
    })
    return data
  })
}

export function publishResponse(responseId: string): Promise<ResponseItem> {
  return request(async () => {
    const { data } = await apiClient.post<ResponseItem>(responsePath(responseId, '/publish'))
    return data
  })
}

export function regenerateResponse(responseId: string): Promise<ResponseItem> {
  return request(async () => {
    const { data } = await apiClient.post<ResponseItem>(responsePath(responseId, '/regenerate'))
    return data
  })
}

export function getResponseHistory(responseId: string): Promise<ResponseItem[]> {
  return request(async () => {
    const { data } = await apiClient.get<ResponseItem[]>(responsePath(responseId, '/history'))
    return data
  })
}

export function downloadResponseExcel(jobId: string): Promise<DownloadedExcel> {
  return request(async () => {
    const response = await apiClient.get<Blob>(
      `/response/jobs/${encodeURIComponent(jobId)}/excel`,
      { responseType: 'blob' },
    )
    const fallback = `responses_${jobId}.xlsx`
    return {
      blob: response.data,
      filename: extractFilename(response.headers['content-disposition'], fallback),
    }
  })
}

export function getBrandVoice(brandName: string): Promise<BrandVoice> {
  return request(async () => {
    const { data } = await apiClient.get<BrandVoice>(
      `/response/brand-voices/${encodeURIComponent(brandName)}`,
    )
    return data
  })
}

export function saveBrandVoice(voice: BrandVoice): Promise<BrandVoice> {
  return request(async () => {
    const { data } = await apiClient.put<BrandVoice>('/response/brand-voices', voice)
    return data
  })
}

export function uploadResponseWorkbook(
  file: File,
  onUploadProgress?: (percent: number) => void,
): Promise<ResponseUploadCreated> {
  return request(async () => {
    const formData = new FormData()
    formData.append('file', file)
    const { data } = await apiClient.post<ResponseUploadCreated>('/response/uploads', formData, {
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

export function startResponseUpload(
  uploadId: string,
  options?: Partial<ResponseUploadStartRequest>,
): Promise<ResponseUploadStartResponse> {
  return request(async () => {
    const { data } = await apiClient.post<ResponseUploadStartResponse>(
      `/response/uploads/${encodeURIComponent(uploadId)}/start`,
      options ?? {},
    )
    return data
  })
}

export function getResponseUploadStatus(uploadId: string): Promise<ResponseUploadStatusResponse> {
  return request(async () => {
    const { data } = await apiClient.get<ResponseUploadStatusResponse>(
      `/response/uploads/${encodeURIComponent(uploadId)}`,
    )
    return data
  })
}

export function downloadResponseTemplate(): Promise<DownloadedExcel> {
  return request(async () => {
    const response = await apiClient.get<Blob>('/response/template', {
      responseType: 'blob',
    })
    return {
      blob: response.data,
      filename: extractFilename(response.headers['content-disposition'], 'response_sample_input.xlsx'),
    }
  })
}
