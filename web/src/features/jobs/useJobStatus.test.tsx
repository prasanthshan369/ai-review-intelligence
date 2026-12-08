import { act, renderHook } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useJobStatus } from '@/features/jobs/useJobStatus'
import * as reviewIntelligenceApi from '@/shared/api/reviewIntelligence'
import type { JobStatusResponse } from '@/shared/api/types'
import { createQueryWrapper, createTestQueryClient } from '@/test/renderWithProviders'

vi.mock('@/shared/api/reviewIntelligence', () => ({
  getJob: vi.fn(),
}))

function makeJob(status: JobStatusResponse['status']): JobStatusResponse {
  return {
    job_id: 'job-1',
    type: 'agent3',
    status,
    total: 5,
    succeeded: status === 'completed' ? 5 : 0,
    failed: 0,
    error: null,
    created_at: '2026-12-07T00:00:00Z',
    finished_at: status === 'completed' ? '2026-12-07T00:00:10Z' : null,
    is_demo: false,
  }
}

describe('useJobStatus', () => {
  afterEach(() => {
    vi.useRealTimers()
    vi.resetAllMocks()
  })

  it('polls every 2s while running and stops once completed', async () => {
    vi.useFakeTimers()
    const mockedGetJob = vi.mocked(reviewIntelligenceApi.getJob)
    mockedGetJob
      .mockResolvedValueOnce(makeJob('running'))
      .mockResolvedValueOnce(makeJob('running'))
      .mockResolvedValueOnce(makeJob('completed'))

    const wrapper = createQueryWrapper(createTestQueryClient())
    const { result } = renderHook(() => useJobStatus('job-1'), { wrapper })

    await act(async () => {
      await vi.advanceTimersByTimeAsync(0)
    })
    expect(mockedGetJob).toHaveBeenCalledTimes(1)
    expect(result.current.data?.status).toBe('running')

    // @sinonjs/fake-timers schedules setTimeout(0) at now + 1 when created during a tick,
    // so advance 1 ms after each poll to flush TanStack Query's notifyManager batch.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2_000)
      await vi.advanceTimersByTimeAsync(1)
    })
    expect(mockedGetJob).toHaveBeenCalledTimes(2)
    expect(result.current.data?.status).toBe('running')

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1_999)
      await vi.advanceTimersByTimeAsync(1)
    })
    expect(mockedGetJob).toHaveBeenCalledTimes(3)
    expect(result.current.data?.status).toBe('completed')

    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_000)
    })
    expect(mockedGetJob).toHaveBeenCalledTimes(3)
  })

  it('stops polling immediately when getJob errors', async () => {
    vi.useFakeTimers()
    const mockedGetJob = vi.mocked(reviewIntelligenceApi.getJob)
    mockedGetJob.mockRejectedValueOnce({ status: 404, message: 'Job not found' })

    const wrapper = createQueryWrapper(createTestQueryClient())
    const { result } = renderHook(() => useJobStatus('missing-job'), { wrapper })

    await act(async () => {
      await vi.advanceTimersByTimeAsync(0)
    })
    expect(mockedGetJob).toHaveBeenCalledTimes(1)
    expect(result.current.isError).toBe(true)

    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_000)
    })
    expect(mockedGetJob).toHaveBeenCalledTimes(1)
  })
})