import { describe, expect, it } from 'vitest'
import { formatCreatedAt, formatElapsed } from '@/features/jobs/formatJobTime'

describe('formatCreatedAt', () => {
  it('returns original value when ISO string is invalid and formatted string when valid', () => {
    expect(formatCreatedAt('not-a-date')).toBe('not-a-date')
    expect(formatCreatedAt('2026-12-07T00:00:00Z')).not.toBe('')
  })
})

describe('formatElapsed', () => {
  it('formats seconds, minutes, hours, and handles invalid dates', () => {
    const start = '2026-12-07T00:00:00Z'
    const startMs = Date.parse(start)

    expect(formatElapsed(start, '2026-12-07T00:00:42Z', startMs)).toBe('42s')
    expect(formatElapsed(start, '2026-12-07T00:03:05Z', startMs)).toBe('3m 5s')
    expect(formatElapsed(start, '2026-12-07T02:04:09Z', startMs)).toBe('2h 4m 9s')
    expect(formatElapsed(start, null, startMs + 15_000)).toBe('15s')
    expect(formatElapsed(start, null, startMs - 5_000)).toBe('0s')
    expect(formatElapsed('bad', null, startMs)).toBe('—')
    expect(formatElapsed(start, 'bad', startMs)).toBe('—')
  })
})
