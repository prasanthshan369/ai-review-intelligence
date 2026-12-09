import { fireEvent, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes, useLocation } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { getLastAnalysisJobId, setLastAnalysisJobId } from '@/features/jobs/lastJobStorage'
import { getAutoGenerateRepliesPreference } from '@/features/upload/autoRepliesStorage'
import { UploadPage } from '@/features/upload/UploadPage'
import * as responsesApi from '@/shared/api/responses'
import { renderWithProviders } from '@/test/renderWithProviders'

vi.mock('@/shared/api/responses', () => ({
  uploadResponseWorkbook: vi.fn(),
  startResponseUpload: vi.fn(),
  getResponseUploadStatus: vi.fn(),
  downloadResponseTemplate: vi.fn(),
}))

vi.mock('@/shared/api/reviewIntelligence', () => ({
  getJob: vi.fn(),
}))

function LocationSpy() {
  const location = useLocation()
  return (
    <p>
      navigated to {location.pathname}
      {location.search}
    </p>
  )
}

function makeXlsxFile(name = 'reviews.xlsx'): File {
  return new File(['dummy-xlsx-content'], name, {
    type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  })
}

describe('Unified upload flow via UploadPage', () => {
  afterEach(() => {
    window.localStorage.clear()
    vi.resetAllMocks()
  })

  it('rejects .csv and >5 MB files without calling uploadResponseWorkbook', async () => {
    const user = userEvent.setup({ applyAccept: false })
    renderWithProviders(<UploadPage />)

    const input = document.getElementById('excel-upload-input') as HTMLInputElement

    const csvFile = new File(['review_id,review_text\n1,hi'], 'reviews.csv', { type: 'text/csv' })
    await user.upload(input, csvFile)

    expect(await screen.findByText('Only .xlsx files are supported')).toBeInTheDocument()
    expect(responsesApi.uploadResponseWorkbook).not.toHaveBeenCalled()

    const oversizedBytes = new Uint8Array(5 * 1024 * 1024 + 1)
    const bigFile = new File([oversizedBytes], 'huge.xlsx', {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    })
    await user.upload(input, bigFile)

    expect(await screen.findByText('Excel file exceeds 5 MB limit')).toBeInTheDocument()
    expect(responsesApi.uploadResponseWorkbook).not.toHaveBeenCalled()
  })

  it('Case A: transitions upload steps from progress events to success and View Analysis navigates to /results/<id>', async () => {
    const user = userEvent.setup()
    let progressCallback: ((percent: number) => void) | undefined
    let resolveUpload!: (value: Awaited<ReturnType<typeof responsesApi.uploadResponseWorkbook>>) => void
    vi.mocked(responsesApi.uploadResponseWorkbook).mockImplementation((_file, onProgress) => {
      progressCallback = onProgress
      onProgress?.(45)
      return new Promise((resolve) => {
        resolveUpload = resolve
      })
    })
    vi.mocked(responsesApi.startResponseUpload).mockResolvedValue({
      upload_id: 'up-a1',
      detected_kind: 'agent3_export',
      review_intelligence_job_id: 'a3-import-1',
      response_job_id: null,
    })

    renderWithProviders(
      <Routes>
        <Route path="/" element={<UploadPage />} />
        <Route path="/results/:jobId" element={<LocationSpy />} />
      </Routes>,
      { initialEntries: ['/'] },
    )

    const input = document.getElementById('excel-upload-input') as HTMLInputElement
    await user.upload(input, makeXlsxFile('agent3_export.xlsx'))

    expect(await screen.findByText('Preparing your workbook…')).toBeInTheDocument()
    expect(
      screen.getByText('Checking your Excel file. This usually takes a few seconds.'),
    ).toBeInTheDocument()
    expect(screen.getByText(/1\. Uploading Excel file/)).toBeInTheDocument()
    expect(screen.getByText('45%')).toBeInTheDocument()
    expect(screen.getByText(/2\. Detecting Excel format/)).toBeInTheDocument()
    expect(screen.getByText(/3\. Validating sheets and columns/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Remove selected file/i })).toBeDisabled()
    expect(input).toBeDisabled()

    // Duplicate file selection while upload is in-flight is ignored.
    await user.upload(input, makeXlsxFile('duplicate.xlsx'))
    expect(responsesApi.uploadResponseWorkbook).toHaveBeenCalledTimes(1)

    // Once upload reaches 100%, Step 1 completes and Step 2 becomes active.
    progressCallback?.(100)
    await waitFor(() => {
      expect(screen.queryByText('45%')).not.toBeInTheDocument()
    })

    resolveUpload({
      upload_id: 'up-a1',
      detected_kind: 'agent3_export',
      format_version: '2',
      review_count: 6,
      valid_count: 5,
      row_errors: [{ row_number: 3, review_id: 'R3', reason: 'Blank review text' }],
      warnings: [],
    })

    expect(
      await screen.findByText(
        /Workbook uploaded and validated successfully · Format detected/,
        {},
        { timeout: 4000 },
      ),
    ).toBeInTheDocument()
    expect(screen.queryByText('Preparing your workbook…')).not.toBeInTheDocument()
    expect(screen.getByText('Analysis Export Detected')).toBeInTheDocument()
    expect(screen.queryByText('Choose Your Processing Workflow')).not.toBeInTheDocument()
    expect(screen.getByText('Total').parentElement).toHaveTextContent('Total6')
    expect(screen.getByText('Valid').parentElement).toHaveTextContent('Valid5')
    expect(screen.getByText('Invalid').parentElement).toHaveTextContent('Invalid1')

    await user.click(screen.getByRole('button', { name: /View Analysis/i }))

    await waitFor(() => {
      expect(responsesApi.startResponseUpload).toHaveBeenCalledWith('up-a1', { mode: 'view' })
    })
    expect(await screen.findByText('navigated to /results/a3-import-1')).toBeInTheDocument()
    expect(getLastAnalysisJobId()).toBe('a3-import-1')
  })

  it('Case A: Generate Replies navigates directly to /responses?job=<id> without visiting results', async () => {
    const user = userEvent.setup()
    vi.mocked(responsesApi.uploadResponseWorkbook).mockResolvedValue({
      upload_id: 'up-a2',
      detected_kind: 'agent3_export',
      format_version: '2',
      review_count: 4,
      valid_count: 4,
      row_errors: [],
      warnings: [],
    })
    vi.mocked(responsesApi.startResponseUpload).mockResolvedValue({
      upload_id: 'up-a2',
      detected_kind: 'agent3_export',
      review_intelligence_job_id: 'a3-import-2',
      response_job_id: 'resp-2',
    })

    renderWithProviders(
      <Routes>
        <Route path="/" element={<UploadPage />} />
        <Route path="/responses" element={<LocationSpy />} />
      </Routes>,
      { initialEntries: ['/'] },
    )

    const input = document.getElementById('excel-upload-input') as HTMLInputElement
    await user.upload(input, makeXlsxFile('agent3_export.xlsx'))
    await screen.findByText('Analysis Export Detected', {}, { timeout: 4000 })

    await user.click(screen.getByRole('button', { name: /Generate Replies/i }))

    await waitFor(() => {
      expect(responsesApi.startResponseUpload).toHaveBeenCalledWith('up-a2', { mode: 'replies' })
    })
    expect(await screen.findByText('navigated to /responses?job=resp-2')).toBeInTheDocument()
  })

  it('Case B: toggle defaults OFF, persists in localStorage, OFF Start Analysis navigates to /results/<id>', async () => {
    const user = userEvent.setup()
    vi.mocked(responsesApi.uploadResponseWorkbook).mockResolvedValue({
      upload_id: 'up-b1',
      detected_kind: 'raw_reviews',
      format_version: null,
      review_count: 3,
      valid_count: 3,
      row_errors: [],
      warnings: ['Brand Name column is missing; using Business Name as the fallback brand.'],
    })
    vi.mocked(responsesApi.startResponseUpload).mockResolvedValue({
      upload_id: 'up-b1',
      detected_kind: 'raw_reviews',
      review_intelligence_job_id: 'a3-raw-1',
      response_job_id: null,
    })

    renderWithProviders(
      <Routes>
        <Route path="/" element={<UploadPage />} />
        <Route path="/results/:jobId" element={<LocationSpy />} />
      </Routes>,
      { initialEntries: ['/'] },
    )

    const input = document.getElementById('excel-upload-input') as HTMLInputElement
    await user.upload(input, makeXlsxFile('raw.xlsx'))

    expect(
      await screen.findByText('Raw Review Excel Detected', {}, { timeout: 4000 }),
    ).toBeInTheDocument()
    expect(screen.getByText('Choose Your Processing Workflow')).toBeInTheDocument()
    expect(
      screen.getByText('Select how you want to process your customer reviews.'),
    ).toBeInTheDocument()
    expect(screen.getByText('Review Analysis (Default)')).toBeInTheDocument()
    expect(
      screen.getByText(
        'When enabled, AI replies will be generated automatically after review analysis is complete.',
      ),
    ).toBeInTheDocument()
    expect(screen.getByLabelText('Selected processing workflow')).toHaveTextContent(
      'Flow:UploadReview AnalysisResults',
    )
    const toggle = screen.getByRole('switch', {
      name: /Automatically Generate AI Replies/i,
    })
    expect(toggle).not.toBeChecked()
    expect(getAutoGenerateRepliesPreference()).toBe(false)

    // Clicking Option 2 card selects Automatically Generate AI Replies; clicking Option 1 card restores Default.
    await user.click(
      screen.getByText('When enabled, AI replies will be generated automatically after review analysis is complete.'),
    )
    expect(toggle).toBeChecked()
    expect(getAutoGenerateRepliesPreference()).toBe(true)

    await user.click(screen.getByRole('button', { name: /Review Analysis \(Default\)/i }))
    expect(toggle).not.toBeChecked()
    expect(getAutoGenerateRepliesPreference()).toBe(false)

    await user.click(screen.getByRole('button', { name: /Start Analysis/i }))

    await waitFor(() => {
      expect(responsesApi.startResponseUpload).toHaveBeenCalledWith('up-b1', {
        auto_generate_replies: false,
      })
    })
    expect(await screen.findByText('navigated to /results/a3-raw-1')).toBeInTheDocument()
  })

  it('Case B: toggle ON shows both phases + View analysis link then navigates to /responses?job=<id>', async () => {
    const user = userEvent.setup()
    vi.mocked(responsesApi.uploadResponseWorkbook).mockResolvedValue({
      upload_id: 'up-b2',
      detected_kind: 'raw_reviews',
      format_version: null,
      review_count: 2,
      valid_count: 2,
      row_errors: [],
      warnings: [],
    })
    vi.mocked(responsesApi.startResponseUpload).mockResolvedValue({
      upload_id: 'up-b2',
      detected_kind: 'raw_reviews',
      review_intelligence_job_id: 'a3-raw-2',
      response_job_id: null,
    })
    vi.mocked(responsesApi.getResponseUploadStatus)
      .mockResolvedValueOnce({
        upload_id: 'up-b2',
        detected_kind: 'raw_reviews',
        status: 'generating',
        review_intelligence_job_id: 'a3-raw-2',
        response_job_id: null,
        error: null,
        warnings: [],
      })
      .mockResolvedValue({
        upload_id: 'up-b2',
        detected_kind: 'raw_reviews',
        status: 'completed',
        review_intelligence_job_id: 'a3-raw-2',
        response_job_id: 'resp-chain-2',
        error: null,
        warnings: [],
      })

    renderWithProviders(
      <Routes>
        <Route path="/" element={<UploadPage />} />
        <Route path="/responses" element={<LocationSpy />} />
      </Routes>,
      { initialEntries: ['/'] },
    )

    const input = document.getElementById('excel-upload-input') as HTMLInputElement
    await user.upload(input, makeXlsxFile('raw.xlsx'))

    const toggle = await screen.findByRole(
      'switch',
      {
        name: /Automatically Generate AI Replies/i,
      },
      { timeout: 4000 },
    )
    await user.click(toggle)
    expect(toggle).toBeChecked()
    expect(getAutoGenerateRepliesPreference()).toBe(true)
    expect(screen.getByLabelText('Selected processing workflow')).toHaveTextContent(
      'Flow:UploadReview AnalysisAI Reply GenerationReplies & Approvals',
    )

    await user.click(screen.getByRole('button', { name: /Start Analysis/i }))

    expect(await screen.findByText(/Generating personalised AI replies…/)).toBeInTheDocument()
    const viewAnalysisLink = screen.getByRole('link', { name: /View analysis/i })
    expect(viewAnalysisLink).toHaveAttribute('href', '/results/a3-raw-2')

    expect(
      await screen.findByText('All done! Opening Replies & Approvals…', {}, { timeout: 5000 }),
    ).toBeInTheDocument()
    expect(
      await screen.findByText('navigated to /responses?job=resp-chain-2', {}, { timeout: 5000 }),
    ).toBeInTheDocument()
  }, 12_000)

  it('shows missing columns list and template link on invalid file error', async () => {
    vi.mocked(responsesApi.uploadResponseWorkbook).mockRejectedValue({
      status: 422,
      message: 'Missing required column(s): Business Category, Star Rating',
      missingColumns: ['Business Category', 'Star Rating'],
      templateUrl: '/response/template',
    })

    const user = userEvent.setup()
    renderWithProviders(<UploadPage />)

    const input = document.getElementById('excel-upload-input') as HTMLInputElement
    await user.upload(input, makeXlsxFile('invalid.xlsx'))

    expect(await screen.findByText('Missing required columns:')).toBeInTheDocument()
    expect(screen.getByText('Failed')).toBeInTheDocument()
    expect(screen.getByText('Business Category')).toBeInTheDocument()
    expect(screen.getByText('Star Rating')).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: /Download sample template/i }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: /Download sample workbook/i }),
    ).toBeInTheDocument()
  })

  it('shows previous analysis banner with one-click navigation and dismiss without creating a duplicate job', async () => {
    setLastAnalysisJobId('job-prev-42')
    const user = userEvent.setup()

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
    expect(responsesApi.uploadResponseWorkbook).not.toHaveBeenCalled()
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

  it('accepts a dragged-and-dropped .xlsx file, validates dropped files, and resets via Remove / Choose another file', async () => {
    const user = userEvent.setup()
    vi.mocked(responsesApi.uploadResponseWorkbook).mockResolvedValue({
      upload_id: 'up-drop',
      detected_kind: 'raw_reviews',
      format_version: null,
      review_count: 1,
      valid_count: 1,
      row_errors: [],
      warnings: [],
    })
    renderWithProviders(<UploadPage />)
    const dropZone = document.querySelector('label[for="excel-upload-input"]') as HTMLLabelElement

    const csvFile = new File(['a'], 'reviews.csv', { type: 'text/csv' })
    fireEvent.dragOver(dropZone, { dataTransfer: { files: [csvFile] } })
    fireEvent.drop(dropZone, { dataTransfer: { files: [csvFile] } })
    expect(await screen.findByText('Only .xlsx files are supported')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Remove selected file/i }))
    const restoredDropZone = document.querySelector(
      'label[for="excel-upload-input"]',
    ) as HTMLLabelElement

    const xlsx = makeXlsxFile('dropped.xlsx')
    fireEvent.drop(restoredDropZone, { dataTransfer: { files: [xlsx] } })
    expect(await screen.findByText(/dropped\.xlsx/)).toBeInTheDocument()
    await waitFor(() => expect(responsesApi.uploadResponseWorkbook).toHaveBeenCalled())
    expect(vi.mocked(responsesApi.uploadResponseWorkbook).mock.calls[0][0]).toBe(xlsx)

    await user.click(
      await screen.findByRole('button', { name: /Choose another file/i }, { timeout: 4000 }),
    )
    expect(screen.getByText(/Drop an Excel \(\.xlsx\) file here, or click to browse/i)).toBeInTheDocument()
  })

  it('"Try with sample data" downloads the shared sample workbook and starts demo Agent 3', async () => {
    vi.mocked(responsesApi.downloadResponseTemplate).mockResolvedValue({
      blob: new Blob(['xlsx-bytes']),
      filename: 'response_sample_input.xlsx',
    })
    vi.mocked(responsesApi.uploadResponseWorkbook).mockResolvedValue({
      upload_id: 'up-sample',
      detected_kind: 'raw_reviews',
      format_version: null,
      review_count: 9,
      valid_count: 9,
      row_errors: [],
      warnings: [],
    })
    vi.mocked(responsesApi.startResponseUpload).mockResolvedValue({
      upload_id: 'up-sample',
      detected_kind: 'raw_reviews',
      review_intelligence_job_id: 'job-sample',
      response_job_id: null,
    })

    renderWithProviders(
      <Routes>
        <Route path="/" element={<UploadPage />} />
        <Route path="/results/:jobId" element={<LocationSpy />} />
      </Routes>,
      { initialEntries: ['/'] },
    )

    await userEvent.setup().click(screen.getByRole('button', { name: /Try with sample data/ }))

    await waitFor(() => expect(responsesApi.uploadResponseWorkbook).toHaveBeenCalled())
    expect(responsesApi.downloadResponseTemplate).toHaveBeenCalledTimes(1)
    expect(vi.mocked(responsesApi.uploadResponseWorkbook).mock.calls[0][0].name).toBe(
      'response_sample_input.xlsx',
    )
    await waitFor(() => {
      expect(responsesApi.startResponseUpload).toHaveBeenCalledWith('up-sample', {
        auto_generate_replies: false,
        demo: true,
      })
    })
    expect(await screen.findByText('navigated to /results/job-sample')).toBeInTheDocument()
  })

  it('shows a readable error when the sample workbook cannot be loaded', async () => {
    vi.mocked(responsesApi.downloadResponseTemplate).mockRejectedValue(
      new Error('Sample data could not be loaded (HTTP 404)'),
    )
    renderWithProviders(<UploadPage />)
    await userEvent.setup().click(screen.getByRole('button', { name: /Try with sample data/ }))
    expect(await screen.findByText('Sample data could not be loaded (HTTP 404)')).toBeInTheDocument()
    expect(responsesApi.uploadResponseWorkbook).not.toHaveBeenCalled()
  })
})
