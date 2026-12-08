import { describe, expect, it } from 'vitest'
import { allowedActions } from '@/features/approvals/actionRules'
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
