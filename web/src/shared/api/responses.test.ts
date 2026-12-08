import { AxiosError, AxiosHeaders } from 'axios'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiClient } from '@/shared/api/client'
import {
  approveResponse,
  createResponseJob,
  downloadResponseExcel,
  editResponse,
  listResponses,
  publishResponse,
  rejectResponse,
  RESPONSE_LIST_LIMIT,
} from '@/shared/api/responses'

function axiosError(status: number, detail: unknown): AxiosError {
  const headers = new AxiosHeaders()
  return new AxiosError('Request failed', 'ERR_BAD_RESPONSE', undefined, undefined, {
    status,
    statusText: '',
    headers,
    config: { headers },
    data: { detail },
  })
}

describe('response API', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('starts a response job from a review-intelligence job', async () => {
    const spy = vi.spyOn(apiClient, 'post').mockResolvedValueOnce({
      data: { job_id: 'r-1', accepted: 2, skipped_published: [] },
    })
    await expect(createResponseJob('ri-1')).resolves.toEqual({
      job_id: 'r-1',
      accepted: 2,
      skipped_published: [],
    })
    expect(spy).toHaveBeenCalledWith('/response/jobs', { review_intelligence_job_id: 'ri-1' })
  })

  it('lists responses with the backend limit and optional filters', async () => {
    const spy = vi.spyOn(apiClient, 'get').mockResolvedValue({ data: [] })
    await listResponses()
    expect(spy).toHaveBeenLastCalledWith('/response/responses', {
      params: { limit: RESPONSE_LIST_LIMIT },
    })
    await listResponses({ jobId: 'job-9', approvalStatus: 'Pending' })
    expect(spy).toHaveBeenLastCalledWith('/response/responses', {
      params: { limit: RESPONSE_LIST_LIMIT, job_id: 'job-9', approval_status: 'Pending' },
    })
  })

  it('calls the action endpoints with encoded ids', async () => {
    const post = vi.spyOn(apiClient, 'post').mockResolvedValue({ data: {} })
    const patch = vi.spyOn(apiClient, 'patch').mockResolvedValue({ data: {} })
    await approveResponse('a/b')
    expect(post).toHaveBeenLastCalledWith('/response/responses/a%2Fb/approve')
    await rejectResponse('id-1', '  too generic ')
    expect(post).toHaveBeenLastCalledWith('/response/responses/id-1/reject', {
      reason: 'too generic',
    })
    await rejectResponse('id-1', '   ')
    expect(post).toHaveBeenLastCalledWith('/response/responses/id-1/reject', {})
    await publishResponse('id-1')
    expect(post).toHaveBeenLastCalledWith('/response/responses/id-1/publish')
    await editResponse('id-1', 'New reply')
    expect(patch).toHaveBeenCalledWith('/response/responses/id-1', {
      generated_response: 'New reply',
    })
  })

  it('turns a 409 into a readable ApiError with the backend detail', async () => {
    vi.spyOn(apiClient, 'post').mockRejectedValueOnce(
      axiosError(409, 'Only a Pending response can be approved (current: Approved)'),
    )
    await expect(approveResponse('id-1')).rejects.toEqual({
      status: 409,
      message: 'Only a Pending response can be approved (current: Approved)',
    })
  })

  it('downloads the response Excel with a fallback filename', async () => {
    const blob = new Blob(['x'])
    vi.spyOn(apiClient, 'get').mockResolvedValueOnce({ data: blob, headers: {} })
    await expect(downloadResponseExcel('job-3')).resolves.toEqual({
      blob,
      filename: 'responses_job-3.xlsx',
    })
  })
})
