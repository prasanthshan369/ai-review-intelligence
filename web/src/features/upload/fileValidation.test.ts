import { describe, expect, it } from 'vitest'
import {
  formatFileSize,
  MAX_EXCEL_BYTES,
  validateExcelFile,
} from '@/features/upload/fileValidation'

describe('validateExcelFile', () => {
  it('accepts non-empty .xlsx files up to MAX_EXCEL_BYTES (case-insensitive extension)', () => {
    expect(validateExcelFile({ name: 'reviews.xlsx', size: 1024 })).toBeNull()
    expect(validateExcelFile({ name: 'REVIEWS.XLSX', size: MAX_EXCEL_BYTES })).toBeNull()
  })

  it('rejects non-xlsx, empty, and oversized files', () => {
    expect(validateExcelFile({ name: 'reviews.csv', size: 500 })?.message).toBe(
      'Only .xlsx files are supported',
    )
    expect(validateExcelFile({ name: 'empty.xlsx', size: 0 })?.message).toBe(
      'Selected Excel file is empty',
    )
    expect(validateExcelFile({ name: 'huge.xlsx', size: MAX_EXCEL_BYTES + 1 })?.message).toBe(
      'Excel file exceeds 5 MB limit',
    )
  })
})

describe('formatFileSize', () => {
  it('formats bytes, kilobytes, and megabytes cleanly', () => {
    expect(formatFileSize(512)).toBe('512 B')
    expect(formatFileSize(1536)).toBe('1.5 KB')
    expect(formatFileSize(2 * 1024 * 1024)).toBe('2.00 MB')
  })
})
