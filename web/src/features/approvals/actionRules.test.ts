import { describe, expect, it } from 'vitest'
import { allowedActions, canRegenerate } from '@/features/approvals/actionRules'
import { makeResponse } from '@/test/responseFixtures'

describe('allowedActions', () => {
  it('Pending: approve, edit, reject; no publish', () => {
    expect(allowedActions(makeResponse())).toEqual({
      approve: true,
      edit: true,
      reject: true,
      publish: false,
    })
  })

  it('Approved and unpublished (or publish Failed): publish, edit, reject', () => {
    const approved = makeResponse({ approval_status: 'Approved' })
    expect(allowedActions(approved)).toEqual({ approve: false, edit: true, reject: true, publish: true })
    const failed = makeResponse({ approval_status: 'Approved', publishing_status: 'Failed', error_details: 'x' })
    expect(allowedActions(failed).publish).toBe(true)
  })

  it('Published, Rejected and generation-failed rows are locked', () => {
    const none = { approve: false, edit: false, reject: false, publish: false }
    expect(
      allowedActions(makeResponse({ approval_status: 'Approved', publishing_status: 'Published' })),
    ).toEqual(none)
    expect(allowedActions(makeResponse({ approval_status: 'Rejected' }))).toEqual(none)
    expect(allowedActions(makeResponse({ status: 'Failed', reply: null }))).toEqual(none)
  })
})

describe('canRegenerate', () => {
  it('allows current Rejected, edited Pending, unedited Pending, and Failed responses', () => {
    expect(canRegenerate(makeResponse({ approval_status: 'Rejected' }))).toBe(true)
    expect(canRegenerate(makeResponse({ approval_status: 'Pending', edited: true }))).toBe(true)
    expect(canRegenerate(makeResponse({ approval_status: 'Pending', edited: false }))).toBe(true)
    expect(canRegenerate(makeResponse({ status: 'Failed', reply: null }))).toBe(true)
  })

  it('disables regeneration for Approved, Published, and historical versions', () => {
    expect(canRegenerate(makeResponse({ approval_status: 'Approved' }))).toBe(false)
    expect(
      canRegenerate(makeResponse({ approval_status: 'Approved', publishing_status: 'Published' })),
    ).toBe(false)
    expect(canRegenerate(makeResponse({ approval_status: 'Rejected', is_current: false }))).toBe(
      false,
    )
  })
})
