import { describe, expect, it } from 'vitest'
import {
  computeResponseCounts,
  filterResponses,
  filterPublishingHistory,
  formatUniqueness,
  replaceResponse,
} from '@/features/approvals/responseSelectors'
import { makeResponse } from '@/test/responseFixtures'

const items = [
  makeResponse({ id: '1', review_id: 'R1' }),
  makeResponse({
    id: '2',
    review_id: 'B1',
    guardrail_status: 'Flagged',
    guardrail_findings: [{ source: 'rule', category: 'Legal Complaint', reason: 'court' }],
  }),
  makeResponse({ id: '3', review_id: 'R3', approval_status: 'Approved', publishing_status: 'Published', published_at: '2026-12-08T09:05:00Z' }),
  makeResponse({ id: '4', review_id: 'R4', approval_status: 'Approved', publishing_status: 'Failed', error_details: 'no location' }),
  makeResponse({ id: '5', review_id: 'R5', approval_status: 'Rejected' }),
  makeResponse({ id: '6', review_id: 'R6', status: 'Failed', reply: null, uniqueness: null, guardrail_status: null, error_details: 'Agent 3 analysis failed' }),
]

describe('computeResponseCounts', () => {
  it('counts approval, guardrail and publishing states', () => {
    expect(computeResponseCounts(items)).toEqual({
      total: 6,
      pending: 2,
      flagged: 1,
      approved: 2,
      rejected: 1,
      published: 1,
      publishFailed: 1,
      generationFailed: 1,
    })
  })

  it('handles an empty list', () => {
    expect(computeResponseCounts([]).total).toBe(0)
  })
})

describe('filterResponses', () => {
  it('filters by approval status and by flagged guardrail status', () => {
    expect(filterResponses(items, 'All')).toHaveLength(6)
    expect(filterResponses(items, 'Pending').map((i) => i.id)).toEqual(['1', '2'])
    expect(filterResponses(items, 'Flagged').map((i) => i.id)).toEqual(['2'])
    expect(filterResponses(items, 'Approved').map((i) => i.id)).toEqual(['3', '4'])
    expect(filterResponses(items, 'Rejected').map((i) => i.id)).toEqual(['5'])
  })

  it('keeps generation failures out of the Pending queue', () => {
    expect(filterResponses(items, 'Pending').some((i) => i.status === 'Failed')).toBe(false)
  })
})

describe('helpers', () => {
  it('formats uniqueness and replaces an updated item', () => {
    expect(formatUniqueness(items[0])).toBe('0.80')
    expect(formatUniqueness(items[5])).toBe('—')
    const updated = { ...items[0], approval_status: 'Approved' as const }
    expect(replaceResponse(items, updated)?.[0].approval_status).toBe('Approved')
    expect(replaceResponse(undefined, updated)).toBeUndefined()
  })
})

describe('filterPublishingHistory', () => {
  const history = [
    makeResponse({ id: 'p1', approval_status: 'Approved', publishing_status: 'Published', published_at: '2026-12-08T09:00:00Z' }),
    makeResponse({ id: 'p2', approval_status: 'Approved', publishing_status: 'Published', published_at: '2026-12-08T10:00:00Z' }),
    makeResponse({ id: 'f1', approval_status: 'Approved', publishing_status: 'Failed', error_details: 'no location' }),
    makeResponse({ id: 'a1', approval_status: 'Approved' }),
    makeResponse({ id: 'q1' }),
    makeResponse({ id: 'g1', status: 'Failed', reply: null, error_details: 'Agent 3 analysis failed' }),
  ]

  it('keeps only real publish attempts, newest first, failed (undated) last', () => {
    expect(filterPublishingHistory(history, 'All').map((i) => i.id)).toEqual(['p2', 'p1', 'f1'])
  })

  it('filters Published and Failed', () => {
    expect(filterPublishingHistory(history, 'Published').map((i) => i.id)).toEqual(['p2', 'p1'])
    expect(filterPublishingHistory(history, 'Failed').map((i) => i.id)).toEqual(['f1'])
  })

  it('returns an empty list when nothing was published', () => {
    expect(filterPublishingHistory([makeResponse()], 'All')).toEqual([])
  })
})
