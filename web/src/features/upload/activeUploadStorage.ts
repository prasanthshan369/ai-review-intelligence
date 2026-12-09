const ACTIVE_UPLOAD_KEY = 'ari.activeUpload'

export interface ActiveUploadRecord {
  uploadId: string
  filename: string
  fileSize: number
  reviewIntelligenceJobId?: string | null
  startedAt: string
}

/** Reads the currently active Auto-reply upload session from localStorage, if any. */
export function getActiveUpload(): ActiveUploadRecord | null {
  try {
    const raw = window.localStorage.getItem(ACTIVE_UPLOAD_KEY)
    if (!raw) {
      return null
    }
    const parsed = JSON.parse(raw) as Partial<ActiveUploadRecord> | null
    if (
      !parsed ||
      typeof parsed.uploadId !== 'string' ||
      !parsed.uploadId.trim() ||
      typeof parsed.filename !== 'string' ||
      typeof parsed.fileSize !== 'number'
    ) {
      return null
    }
    return {
      uploadId: parsed.uploadId.trim(),
      filename: parsed.filename,
      fileSize: parsed.fileSize,
      reviewIntelligenceJobId:
        typeof parsed.reviewIntelligenceJobId === 'string'
          ? parsed.reviewIntelligenceJobId
          : null,
      startedAt:
        typeof parsed.startedAt === 'string' ? parsed.startedAt : new Date().toISOString(),
    }
  } catch {
    return null
  }
}

/** Persists the active Auto-reply upload session in localStorage so navigation can resume it. */
export function setActiveUpload(record: ActiveUploadRecord): void {
  try {
    window.localStorage.setItem(ACTIVE_UPLOAD_KEY, JSON.stringify(record))
  } catch {
    // Ignore storage quota or private-browsing errors so navigation never breaks.
  }
}

/** Clears the active upload session when the workflow finishes, fails, or is dismissed. */
export function clearActiveUpload(): void {
  try {
    window.localStorage.removeItem(ACTIVE_UPLOAD_KEY)
  } catch {
    // Ignore storage access errors.
  }
}

