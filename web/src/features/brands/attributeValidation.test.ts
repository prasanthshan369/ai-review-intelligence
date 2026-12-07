import { describe, expect, it } from 'vitest'
import {
  ATTRIBUTE_ID_MAX,
  CATEGORY_MAX,
  formatServerError,
  NAME_MAX,
  validateAttributeInput,
} from '@/features/brands/attributeValidation'

const VALID_INPUT = {
  brandName: 'Spice Garden',
  name: 'Valet Parking',
  attributeId: 'valet_parking',
  category: 'Restaurant / Hotel',
  parentId: 'ambience',
}

describe('validateAttributeInput', () => {
  it('returns null for valid input', () => {
    expect(validateAttributeInput(VALID_INPUT)).toBeNull()
  })

  it('validates required and max-length fields cleanly', () => {
    expect(validateAttributeInput({ ...VALID_INPUT, brandName: '  ' })?.message).toMatch(
      /Enter a brand name/i,
    )
    expect(validateAttributeInput({ ...VALID_INPUT, name: ' ' })?.message).toBe(
      'Attribute name is required.',
    )
    expect(validateAttributeInput({ ...VALID_INPUT, name: 'a'.repeat(NAME_MAX + 1) })?.message).toMatch(
      /Attribute name must be at most/,
    )
    expect(validateAttributeInput({ ...VALID_INPUT, attributeId: 'Bad-ID' })?.message).toMatch(
      /lowercase letters, digits, and underscores only/i,
    )
    expect(validateAttributeInput({ ...VALID_INPUT, category: '' })?.message).toBe(
      'Category is required.',
    )
    expect(
      validateAttributeInput({ ...VALID_INPUT, category: 'c'.repeat(CATEGORY_MAX + 1) })?.message,
    ).toMatch(/Category must be at most/)
    expect(
      validateAttributeInput({ ...VALID_INPUT, parentId: 'p'.repeat(ATTRIBUTE_ID_MAX + 1) })
        ?.message,
    ).toMatch(/parent_id must be at most/)
  })
})

describe('formatServerError', () => {
  it('maps 409 conflict to readable message and passes through other errors', () => {
    expect(formatServerError({ status: 409, message: 'Duplicate attribute_id' })).toEqual({
      status: 409,
      message: 'This attribute_id already exists in this category',
    })
    const serverErr = { status: 500, message: 'Server error' }
    expect(formatServerError(serverErr)).toBe(serverErr)
  })
})
