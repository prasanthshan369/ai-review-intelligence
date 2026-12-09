import axios from 'axios'
import type { RowError } from '@/shared/api/types'

export interface ApiError {
  status?: number
  message: string
  rowErrors?: RowError[]
  missingColumns?: string[]
  templateUrl?: string
}

declare module '@tanstack/react-query' {
  interface Register {
    defaultError: ApiError
  }
}

const STATUS_DEFAULT_MESSAGES: Record<number, string> = {
  400: 'Bad Excel format',
  404: 'Job not found',
  409: 'Job not finished yet',
  413: 'File too large',
  415: 'Only .xlsx allowed',
  422: 'Invalid input',
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

export function isApiError(value: unknown): value is ApiError {
  return (
    isRecord(value) &&
    !(value instanceof Error) &&
    typeof value.message === 'string' &&
    (value.status === undefined || typeof value.status === 'number')
  )
}

export function isRetryableError(error: ApiError): boolean {
  return error.status === undefined || error.status >= 500
}

function defaultMessageForStatus(status: number): string | undefined {
  if (status in STATUS_DEFAULT_MESSAGES) {
    return STATUS_DEFAULT_MESSAGES[status]
  }
  if (status >= 500) {
    return 'Server error'
  }
  return undefined
}

async function normalizeResponseData(data: unknown): Promise<unknown> {
  if (!(data instanceof Blob)) {
    return data
  }
  try {
    const text = await data.text()
    return text ? (JSON.parse(text) as unknown) : null
  } catch {
    return null
  }
}

function parseRowErrors(raw: unknown): RowError[] | undefined {
  if (!Array.isArray(raw)) {
    return undefined
  }
  const parsed: RowError[] = []
  for (const item of raw) {
    if (!isRecord(item)) {
      continue
    }
    if (typeof item.row_number !== 'number' || typeof item.reason !== 'string') {
      continue
    }
    parsed.push({
      row_number: item.row_number,
      review_id: typeof item.review_id === 'string' || item.review_id === null ? item.review_id : undefined,
      reason: item.reason,
    })
  }
  return parsed.length > 0 ? parsed : undefined
}

function formatValidationArray(detail: unknown[]): string | undefined {
  const parts: string[] = []
  for (const item of detail) {
    if (!isRecord(item) || typeof item.msg !== 'string') {
      continue
    }
    const loc = Array.isArray(item.loc) ? item.loc.map(String).join('.') : ''
    parts.push(loc ? `${loc}: ${item.msg}` : item.msg)
  }
  return parts.length > 0 ? parts.join('; ') : undefined
}

function parseStringList(raw: unknown): string[] | undefined {
  if (!Array.isArray(raw)) {
    return undefined
  }
  const items = raw.filter(
    (item): item is string => typeof item === 'string' && item.trim().length > 0,
  )
  return items.length > 0 ? items : undefined
}

function extractDetail(data: unknown): {
  message?: string
  rowErrors?: RowError[]
  missingColumns?: string[]
  templateUrl?: string
} {
  if (!isRecord(data) || data.detail === undefined) {
    return {}
  }
  const { detail } = data

  if (typeof detail === 'string') {
    const trimmed = detail.trim()
    return trimmed ? { message: trimmed } : {}
  }

  if (Array.isArray(detail)) {
    return { message: formatValidationArray(detail) }
  }

  if (isRecord(detail)) {
    const message =
      typeof detail.message === 'string' && detail.message.trim()
        ? detail.message.trim()
        : undefined
    const rowErrors = parseRowErrors(detail.row_errors)
    const missingColumns = parseStringList(detail.missing_columns)
    const templateUrl =
      typeof detail.template_url === 'string' && detail.template_url.trim()
        ? detail.template_url.trim()
        : undefined
    return { message, rowErrors, missingColumns, templateUrl }
  }

  return {}
}

/** Normalize Axios, FastAPI, Blob, and network/timeout errors into a uniform ApiError. */
export async function toApiError(err: unknown): Promise<ApiError> {
  if (axios.isAxiosError(err)) {
    if (!err.response) {
      return { message: 'Backend not reachable' }
    }

    const { status } = err.response
    const data = await normalizeResponseData(err.response.data)
    const { message: detailMessage, rowErrors, missingColumns, templateUrl } = extractDetail(data)
    const fallback = defaultMessageForStatus(status) ?? (err.message || 'Request failed')

    return {
      status,
      message: detailMessage ?? fallback,
      ...(rowErrors ? { rowErrors } : {}),
      ...(missingColumns ? { missingColumns } : {}),
      ...(templateUrl ? { templateUrl } : {}),
    }
  }

  if (isApiError(err)) {
    return err
  }

  const message = err instanceof Error && err.message ? err.message : 'Unexpected error'
  return { message }
}
