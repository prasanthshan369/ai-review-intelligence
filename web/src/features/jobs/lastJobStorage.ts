const LAST_ANALYSIS_JOB_KEY = 'review_intelligence:last_job_id'

/** Reads the most recently created or viewed analysis job ID from localStorage. */
export function getLastAnalysisJobId(): string | null {
  try {
    const value = window.localStorage.getItem(LAST_ANALYSIS_JOB_KEY)?.trim()
    return value ? value : null
  } catch {
    return null
  }
}

/** Persists the most recently created or viewed analysis job ID in localStorage. */
export function setLastAnalysisJobId(jobId: string): void {
  const trimmed = jobId.trim()
  if (!trimmed) {
    return
  }
  try {
    window.localStorage.setItem(LAST_ANALYSIS_JOB_KEY, trimmed)
  } catch {
    // Ignore storage quota or private-browsing errors so navigation never breaks.
  }
}

/** Clears the stored analysis job ID when the user dismisses the recent-job banner. */
export function clearLastAnalysisJobId(): void {
  try {
    window.localStorage.removeItem(LAST_ANALYSIS_JOB_KEY)
  } catch {
    // Ignore storage access errors.
  }
}

