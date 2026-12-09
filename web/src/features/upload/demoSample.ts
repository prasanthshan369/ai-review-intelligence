import {
  downloadResponseTemplate,
  startResponseUpload,
  uploadResponseWorkbook,
} from '@/shared/api/responses'
import { getJob } from '@/shared/api/reviewIntelligence'

const XLSX_TYPE = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
const DEMO_POLL_INTERVAL_MS = 500
const DEMO_POLL_TIMEOUT_MS = 60_000

/** Fetch the shared backend sample workbook as a File. */
export async function loadDemoWorkbook(): Promise<File> {
  const { blob, filename } = await downloadResponseTemplate()
  return new File([blob], filename, { type: XLSX_TYPE })
}

function waitForPollDelay(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException('Demo preparation cancelled', 'AbortError'))
      return
    }
    const timerId = window.setTimeout(() => {
      signal?.removeEventListener('abort', onAbort)
      resolve()
    }, ms)
    function onAbort() {
      window.clearTimeout(timerId)
      reject(new DOMException('Demo preparation cancelled', 'AbortError'))
    }
    signal?.addEventListener('abort', onAbort, { once: true })
  })
}

async function waitForDemoJobCompletion(jobId: string, signal?: AbortSignal): Promise<void> {
  const deadline = Date.now() + DEMO_POLL_TIMEOUT_MS
  while (Date.now() < deadline) {
    if (signal?.aborted) {
      throw new DOMException('Demo preparation cancelled', 'AbortError')
    }
    const job = await getJob(jobId)
    if (job.status === 'completed') {
      return
    }
    if (job.status === 'failed') {
      throw new Error(job.error ?? 'Sample analysis failed. Please try again.')
    }
    await waitForPollDelay(DEMO_POLL_INTERVAL_MS, signal)
  }
  throw new Error('Sample analysis timed out. Please check the Jobs page.')
}

/**
 * Download the shared sample workbook, upload it, start a simulated-AI demo job,
 * and wait until the job completes so navigation opens directly to ready results.
 */
export async function runDemoSample(signal?: AbortSignal): Promise<string> {
  const file = await loadDemoWorkbook()
  if (signal?.aborted) {
    throw new DOMException('Demo preparation cancelled', 'AbortError')
  }

  const uploaded = await uploadResponseWorkbook(file)
  if (signal?.aborted) {
    throw new DOMException('Demo preparation cancelled', 'AbortError')
  }

  const started = await startResponseUpload(uploaded.upload_id, {
    auto_generate_replies: false,
    demo: true,
  })
  const jobId = started.review_intelligence_job_id
  if (!jobId) {
    throw new Error('Sample analysis job could not be started.')
  }

  await waitForDemoJobCompletion(jobId, signal)
  return jobId
}
