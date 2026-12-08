import { describe, expect, it } from 'vitest'
import { publishBlockedReason } from '@/features/approvals/actionRules'
import { nextStep, uniquenessExplanation } from '@/features/approvals/guidance'
import { formatDateTime } from '@/features/approvals/responseSelectors'
import { makeResponse } from '@/test/responseFixtures'

describe('nextStep', () => {
  it('routine pending reply', () => {
    expect(nextStep(makeResponse())).toEqual({
      tone: 'info',
      text: 'Routine reply. Approve it, or edit it first if you want to change the wording.',
    })
  })

  it('flagged reply names the categories', () => {
    const step = nextStep(
      makeResponse({
        guardrail_status: 'Flagged',
        guardrail_findings: [
          { source: 'rule', category: 'Legal Complaint', reason: 'court' },
          { source: 'rule', category: 'Legal Complaint', reason: 'lawyer' },
          { source: 'llm', category: 'Unsupported Claim', reason: 'x' },
        ],
        approval_required: true,
        manual_review_reasons: ['Legal Complaint: court'],
      }),
    )
    expect(step.tone).toBe('warning')
    expect(step.text).toContain('Flagged (Legal Complaint, Unsupported Claim)')
  })

  it('low uniqueness and plain approval-required replies', () => {
    expect(nextStep(makeResponse({ low_uniqueness: true, approval_required: true, manual_review_reasons: ['Low uniqueness'] })).text).toContain('Too similar')
    expect(
      nextStep(makeResponse({ approval_required: true, manual_review_reasons: ['Negative review requires human approval'] })).text,
    ).toBe('Needs your approval (Negative review requires human approval). Approve, edit or reject.')
  })

  it('approved, publish failed, published, rejected and generation failure', () => {
    expect(nextStep(makeResponse({ approval_status: 'Approved' })).text).toContain('Publish (Mock)')
    const failed = nextStep(
      makeResponse({ approval_status: 'Approved', publishing_status: 'Failed', error_details: 'no location' }),
    )
    expect(failed).toEqual({
      tone: 'danger',
      text: 'Mock publish failed: no location. Fix the cause, then Retry publish.',
    })
    const published = nextStep(
      makeResponse({ approval_status: 'Approved', publishing_status: 'Published', published_at: '2026-12-08T09:05:00Z' }),
    )
    expect(published.text).toBe(`Published (Mock) on ${formatDateTime('2026-12-08T09:05:00Z')}. No action needed.`)
    expect(nextStep(makeResponse({ approval_status: 'Rejected', rejection_reason: 'tone' })).text).toBe(
      'Rejected: tone. No action needed.',
    )
    expect(nextStep(makeResponse({ status: 'Failed', reply: null, error_details: 'boom' })).tone).toBe('danger')
  })
})

describe('uniquenessExplanation', () => {
  it('explains the score with the threshold', () => {
    expect(uniquenessExplanation(makeResponse())).toContain('above 0.85 (uniqueness below 0.15)')
    expect(uniquenessExplanation(makeResponse({ uniqueness: null }))).toBeNull()
  })
})

describe('publishBlockedReason', () => {
  it('explains why Publish is disabled', () => {
    expect(publishBlockedReason(makeResponse())).toBe(
      'Publish becomes available after you approve the reply.',
    )
    expect(publishBlockedReason(makeResponse({ approval_status: 'Approved' }))).toBeNull()
    expect(publishBlockedReason(makeResponse({ approval_status: 'Rejected' }))).toBe(
      'Rejected replies are not published.',
    )
    expect(
      publishBlockedReason(makeResponse({ approval_status: 'Approved', publishing_status: 'Published', published_at: 'x' })),
    ).toBe('Already published (Mock).')
  })
})

describe('formatDateTime', () => {
  it('drops seconds and handles empty values', () => {
    expect(formatDateTime(null)).toBe('—')
    expect(formatDateTime('2026-12-08T09:05:30Z')).not.toMatch(/:30\b/)
  })
})
