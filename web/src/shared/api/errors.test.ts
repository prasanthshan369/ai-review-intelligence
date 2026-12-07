import { AxiosError, AxiosHeaders, type AxiosResponse, type InternalAxiosRequestConfig } from 'axios'
import { describe, expect, it } from 'vitest'
import { isRetryableError, toApiError, type ApiError } from '@/shared/api/errors'

const DUMMY_CONFIG: InternalAxiosRequestConfig = {
  headers: new AxiosHeaders(),
}

function makeHttpError(status: number, data: unknown): AxiosError {
  const response: AxiosResponse = {
    status,
    statusText: 'Error',
    headers: {},
    config: DUMMY_CONFIG,
    data,
  }
  return new AxiosError('Request failed', 'ERR_BAD_RESPONSE', DUMMY_CONFIG, undefined, response)
}

function makeNetworkError(): AxiosError {
  return new AxiosError('Network Error', 'ERR_NETWORK', DUMMY_CONFIG)
}

describe('toApiError', () => {
  it('extracts string detail from FastAPI error responses', async () => {
    const err = makeHttpError(400, { detail: 'Missing required column(s): Star Rating' })
    await expect(toApiError(err)).resolves.toEqual({
      status: 400,
      message: 'Missing required column(s): Star Rating',
    })
  })

  it('extracts Excel 422 message and row_errors', async () => {
    const err = makeHttpError(422, {
      detail: {
        message: 'No valid reviews found in Excel file',
        row_errors: [{ row_number: 2, review_id: 'R1', reason: 'star_rating is required' }],
      },
    })
    await expect(toApiError(err)).resolves.toEqual({
      status: 422,
      message: 'No valid reviews found in Excel file',
      rowErrors: [{ row_number: 2, review_id: 'R1', reason: 'star_rating is required' }],
    })
  })

  it('joins FastAPI 422 validation array loc and msg entries', async () => {
    const err = makeHttpError(422, {
      detail: [
        { loc: ['body', 'attribute_id'], msg: 'Field required', type: 'missing' },
        { loc: ['path', 'job_id'], msg: 'Input should be a valid UUID', type: 'uuid_parsing' },
      ],
    })
    await expect(toApiError(err)).resolves.toEqual({
      status: 422,
      message: 'body.attribute_id: Field required; path.job_id: Input should be a valid UUID',
    })
  })

  it('parses JSON detail inside a Blob error body', async () => {
    const blob = new Blob([JSON.stringify({ detail: 'Job is running, not completed' })], {
      type: 'application/json',
    })
    const err = makeHttpError(409, blob)
    await expect(toApiError(err)).resolves.toEqual({
      status: 409,
      message: 'Job is running, not completed',
    })
  })

  it('returns "Backend not reachable" when Axios has no response', async () => {
    await expect(toApiError(makeNetworkError())).resolves.toEqual({
      message: 'Backend not reachable',
    })
  })

  it.each([
    [400, 'Bad Excel format'],
    [404, 'Job not found'],
    [409, 'Job not finished yet'],
    [413, 'File too large'],
    [415, 'Only .xlsx allowed'],
    [422, 'Invalid input'],
    [500, 'Server error'],
    [503, 'Server error'],
  ])('maps HTTP %i without detail to readable default "%s"', async (status, expected) => {
    const err = makeHttpError(status, null)
    await expect(toApiError(err)).resolves.toEqual({ status, message: expected })
  })

  it('passes through an already-normalized ApiError', async () => {
    const existing: ApiError = { status: 409, message: 'Already normalized' }
    await expect(toApiError(existing)).resolves.toEqual(existing)
  })
})

describe('isRetryableError', () => {
  it('returns true only for network or 5xx errors', () => {
    expect(isRetryableError({ message: 'Backend not reachable' })).toBe(true)
    expect(isRetryableError({ status: 500, message: 'Server error' })).toBe(true)
    expect(isRetryableError({ status: 503, message: 'Service unavailable' })).toBe(true)
    expect(isRetryableError({ status: 404, message: 'Job not found' })).toBe(false)
    expect(isRetryableError({ status: 422, message: 'Invalid input' })).toBe(false)
  })
})
