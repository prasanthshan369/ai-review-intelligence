import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { UploadPage } from '@/features/upload/UploadPage'
import * as reviewIntelligenceApi from '@/shared/api/reviewIntelligence'
import { renderWithProviders } from '@/test/renderWithProviders'

vi.mock('@/shared/api/reviewIntelligence', () => ({
  createExcelJob: vi.fn(),
  getJob: vi.fn(),
}))

describe('UploadForm via UploadPage', () => {
  afterEach(() => {
    vi.resetAllMocks()
  })

  it('rejects .csv and >5 MB files without calling createExcelJob', async () => {
    const user = userEvent.setup({ applyAccept: false })
    renderWithProviders(<UploadPage />)

    const input = document.getElementById('excel-upload-input') as HTMLInputElement

    const csvFile = new File(['review_id,review_text\n1,hi'], 'reviews.csv', { type: 'text/csv' })
    await user.upload(input, csvFile)

    expect(await screen.findByText('Only .xlsx files are supported')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Upload & Analyze/i })).toBeDisabled()
    expect(reviewIntelligenceApi.createExcelJob).not.toHaveBeenCalled()

    const oversizedBytes = new Uint8Array(5 * 1024 * 1024 + 1)
    const bigFile = new File([oversizedBytes], 'huge.xlsx', {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    })
    await user.upload(input, bigFile)

    expect(await screen.findByText('Excel file exceeds 5 MB limit')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Upload & Analyze/i })).toBeDisabled()
    expect(reviewIntelligenceApi.createExcelJob).not.toHaveBeenCalled()
  })

  it('submits valid .xlsx files to createExcelJob', async () => {
    const user = userEvent.setup()
    vi.mocked(reviewIntelligenceApi.createExcelJob).mockResolvedValueOnce({
      job_id: 'job-999',
      accepted: 2,
      row_errors: [],
    })
    vi.mocked(reviewIntelligenceApi.getJob).mockResolvedValue({
      job_id: 'job-999',
      type: 'agent3',
      status: 'completed',
      total: 2,
      succeeded: 2,
      failed: 0,
      error: null,
      created_at: '2026-12-07T00:00:00Z',
      finished_at: '2026-12-07T00:00:05Z',
    })

    renderWithProviders(<UploadPage />)

    const input = document.getElementById('excel-upload-input') as HTMLInputElement
    const validFile = new File(['dummy-xlsx-content'], 'reviews.xlsx', {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    })
    await user.upload(input, validFile)

    const submitButton = screen.getByRole('button', { name: /Upload & Analyze/i })
    expect(submitButton).toBeEnabled()
    await user.click(submitButton)

    await waitFor(() => {
      expect(reviewIntelligenceApi.createExcelJob).toHaveBeenCalledTimes(1)
    })
    expect(vi.mocked(reviewIntelligenceApi.createExcelJob).mock.calls[0][0]).toBe(validFile)
    expect(await screen.findByText('Accepted 2 reviews')).toBeInTheDocument()
  })
})
