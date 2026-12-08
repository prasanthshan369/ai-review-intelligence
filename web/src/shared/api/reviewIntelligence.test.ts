import { afterEach, describe, expect, it, vi } from 'vitest'
import { createExcelJob, downloadJobExcel, extractFilename } from '@/shared/api/reviewIntelligence'
import { apiClient } from '@/shared/api/client'

describe('extractFilename', () => {
  it('parses RFC 5987 filename* UTF-8 headers', () => {
    expect(
      extractFilename("attachment; filename*=UTF-8''review%20intelligence%20report.xlsx", 'fallback.xlsx'),
    ).toBe('review intelligence report.xlsx')
  })

  it('parses quoted and unquoted filename= headers', () => {
    expect(
      extractFilename('attachment; filename="review_intelligence_job-123.xlsx"', 'fallback.xlsx'),
    ).toBe('review_intelligence_job-123.xlsx')
    expect(
      extractFilename('attachment; filename=plain_export.xlsx', 'fallback.xlsx'),
    ).toBe('plain_export.xlsx')
  })

  it('falls back when Content-Disposition is missing or lacks a filename', () => {
    expect(extractFilename(undefined, 'review_intelligence_abc.xlsx')).toBe(
      'review_intelligence_abc.xlsx',
    )
    expect(extractFilename('attachment', 'review_intelligence_abc.xlsx')).toBe(
      'review_intelligence_abc.xlsx',
    )
  })
})

describe('downloadJobExcel', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('uses Content-Disposition filename and falls back to review_intelligence_<jobId>.xlsx', async () => {
    const blob = new Blob(['xlsx-bytes'])
    const spy = vi.spyOn(apiClient, 'get').mockResolvedValueOnce({
      data: blob,
      headers: { 'content-disposition': 'attachment; filename="custom_out.xlsx"' },
    })

    const withHeader = await downloadJobExcel('job-1')
    expect(spy).toHaveBeenCalledWith('/review-intelligence/jobs/job-1/excel', {
      responseType: 'blob',
    })
    expect(withHeader).toEqual({ blob, filename: 'custom_out.xlsx' })

    spy.mockResolvedValueOnce({
      data: blob,
      headers: {},
    })
    const withoutHeader = await downloadJobExcel('job-2')
    expect(spy).toHaveBeenLastCalledWith('/review-intelligence/jobs/job-2/excel', {
      responseType: 'blob',
    })
    expect(withoutHeader).toEqual({ blob, filename: 'review_intelligence_job-2.xlsx' })
  })
})

describe('createExcelJob', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('adds demo=true only for sample-data uploads', async () => {
    const spy = vi.spyOn(apiClient, 'post').mockResolvedValue({ data: { job_id: 'j' } })
    const file = new File(['x'], 'r.xlsx')
    await createExcelJob(file)
    let form = spy.mock.calls[0][1] as FormData
    expect(form.get('demo')).toBeNull()
    await createExcelJob(file, undefined, { demo: true })
    form = spy.mock.calls[1][1] as FormData
    expect(form.get('demo')).toBe('true')
  })
})
