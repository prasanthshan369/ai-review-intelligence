import { fireEvent, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes, useLocation } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { getLastAnalysisJobId, setLastAnalysisJobId } from '@/features/jobs/lastJobStorage'
import { UploadPage } from '@/features/upload/UploadPage'
import * as reviewIntelligenceApi from '@/shared/api/reviewIntelligence'
import { renderWithProviders } from '@/test/renderWithProviders'

vi.mock('@/shared/api/reviewIntelligence', () => ({
  createExcelJob: vi.fn(),
  getJob: vi.fn(),
}))

describe('UploadForm via UploadPage', () => {
  afterEach(() => {
    window.localStorage.clear()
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
      is_demo: false,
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
    expect(getLastAnalysisJobId()).toBe('job-999')
  })

  it('shows previous analysis banner with one-click navigation and dismiss without creating a duplicate job', async () => {
    setLastAnalysisJobId('job-prev-42')
    const user = userEvent.setup()

    function LocationSpy() {
      const location = useLocation()
      return <p>navigated to {location.pathname}</p>
    }

    renderWithProviders(
      <Routes>
        <Route path="/" element={<UploadPage />} />
        <Route path="/results/:jobId" element={<LocationSpy />} />
      </Routes>,
      { initialEntries: ['/'] },
    )

    expect(screen.getByText('Previous analysis available')).toBeInTheDocument()
    expect(screen.getByText('Upload Reviews Workbook')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'How it works' })).toBeInTheDocument()

    const resultsLink = screen.getByRole('link', { name: /View previous results/i })
    expect(resultsLink).toHaveAttribute('href', '/results/job-prev-42')

    await user.click(resultsLink)
    expect(await screen.findByText('navigated to /results/job-prev-42')).toBeInTheDocument()
    expect(reviewIntelligenceApi.createExcelJob).not.toHaveBeenCalled()
  })

  it('dismisses previous analysis banner and clears stored job ID', async () => {
    setLastAnalysisJobId('job-prev-99')
    const user = userEvent.setup()

    renderWithProviders(<UploadPage />)
    expect(screen.getByText('Previous analysis available')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Dismiss previous analysis/i }))

    expect(screen.queryByText('Previous analysis available')).not.toBeInTheDocument()
    expect(getLastAnalysisJobId()).toBeNull()
  })

  it('accepts a dragged-and-dropped .xlsx file and validates dropped files like picked ones', async () => {
    vi.mocked(reviewIntelligenceApi.createExcelJob).mockResolvedValue({
      job_id: 'job-drop',
      accepted: 1,
      row_errors: [],
    })
    renderWithProviders(<UploadPage />)
    const dropZone = document.querySelector('label[for="excel-upload-input"]') as HTMLLabelElement

    const csvFile = new File(['a'], 'reviews.csv', { type: 'text/csv' })
    fireEvent.dragOver(dropZone, { dataTransfer: { files: [csvFile] } })
    fireEvent.drop(dropZone, { dataTransfer: { files: [csvFile] } })
    expect(await screen.findByText('Only .xlsx files are supported')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Upload & Analyze/i })).toBeDisabled()

    const xlsx = new File(['x'], 'dropped.xlsx', {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    })
    fireEvent.drop(dropZone, { dataTransfer: { files: [xlsx] } })
    expect(await screen.findByText(/dropped\.xlsx/)).toBeInTheDocument()
    const submit = screen.getByRole('button', { name: /Upload & Analyze/i })
    expect(submit).toBeEnabled()
    await userEvent.setup().click(submit)
    await waitFor(() => expect(reviewIntelligenceApi.createExcelJob).toHaveBeenCalled())
    expect(vi.mocked(reviewIntelligenceApi.createExcelJob).mock.calls[0][0]).toBe(xlsx)
    expect(vi.mocked(reviewIntelligenceApi.createExcelJob).mock.calls[0][2]).toEqual({ demo: false })
  })

  it('"Try with sample data" uploads the bundled sample workbook through the normal flow', async () => {
    const blob = new Blob(['xlsx-bytes'])
    const fetchSpy = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(new Response(blob, { status: 200 }))
    vi.mocked(reviewIntelligenceApi.createExcelJob).mockResolvedValue({
      job_id: 'job-sample',
      accepted: 10,
      row_errors: [],
    })
    renderWithProviders(<UploadPage />)

    await userEvent.setup().click(screen.getByRole('button', { name: /Try with sample data/ }))

    await waitFor(() => expect(reviewIntelligenceApi.createExcelJob).toHaveBeenCalled())
    expect(fetchSpy).toHaveBeenCalledWith('/samples/sample_reviews.xlsx')
    const [uploaded, , options] = vi.mocked(reviewIntelligenceApi.createExcelJob).mock.calls[0]
    expect(uploaded.name).toBe('sample_reviews.xlsx')
    // Sample data always runs on simulated AI; normal uploads do not send the flag.
    expect(options).toEqual({ demo: true })
    fetchSpy.mockRestore()
  })

  it('shows a readable error when the sample workbook cannot be loaded', async () => {
    const fetchSpy = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(new Response(null, { status: 404 }))
    renderWithProviders(<UploadPage />)
    await userEvent.setup().click(screen.getByRole('button', { name: /Try with sample data/ }))
    expect(await screen.findByText('Sample data could not be loaded (HTTP 404)')).toBeInTheDocument()
    expect(reviewIntelligenceApi.createExcelJob).not.toHaveBeenCalled()
    fetchSpy.mockRestore()
  })
})
