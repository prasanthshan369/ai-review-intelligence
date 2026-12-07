import type { ApiError } from '@/shared/api/errors'

// Mirrored from MAX_EXCEL_BYTES in api/services/review_intelligence_uploads.py; the server stays the authority.
export const MAX_EXCEL_BYTES = 5 * 1024 * 1024

export function validateExcelFile(file: Pick<File, 'name' | 'size'>): ApiError | null {
  if (!file.name.toLowerCase().endsWith('.xlsx')) {
    return { message: 'Only .xlsx files are supported' }
  }
  if (file.size === 0) {
    return { message: 'Selected Excel file is empty' }
  }
  if (file.size > MAX_EXCEL_BYTES) {
    return { message: 'Excel file exceeds 5 MB limit' }
  }
  return null
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} B`
  }
  const kb = bytes / 1024
  if (kb < 1024) {
    return `${kb.toFixed(1)} KB`
  }
  return `${(kb / 1024).toFixed(2)} MB`
}
