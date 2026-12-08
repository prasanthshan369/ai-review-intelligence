import { afterEach, describe, expect, it } from 'vitest'
import {
  clearLastAnalysisJobId,
  getLastAnalysisJobId,
  setLastAnalysisJobId,
} from '@/features/jobs/lastJobStorage'

describe('lastJobStorage', () => {
  afterEach(() => {
    window.localStorage.clear()
  })

  it('returns null when nothing is stored', () => {
    expect(getLastAnalysisJobId()).toBeNull()
  })

  it('persists, trims, and clears the last analysis job ID', () => {
    setLastAnalysisJobId('  job-abc-123  ')
    expect(getLastAnalysisJobId()).toBe('job-abc-123')

    clearLastAnalysisJobId()
    expect(getLastAnalysisJobId()).toBeNull()
  })

  it('ignores blank job IDs', () => {
    setLastAnalysisJobId('   ')
    expect(getLastAnalysisJobId()).toBeNull()
  })
})

