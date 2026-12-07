import type { ApiError } from '@/shared/api/errors'

// Mirrored from AttributeCreate in api/schemas.py; the server remains authoritative.
export const ATTRIBUTE_ID_MAX = 128
export const NAME_MAX = 255
export const CATEGORY_MAX = 255
export const ATTRIBUTE_ID_PATTERN = /^[a-z0-9_]+$/

export function validateAttributeInput(fields: {
  brandName: string
  name: string
  attributeId: string
  category: string
  parentId: string
}): ApiError | null {
  if (!fields.brandName.trim()) {
    return { message: 'Enter a brand name before adding an attribute.' }
  }
  const cleanName = fields.name.trim()
  if (!cleanName) {
    return { message: 'Attribute name is required.' }
  }
  if (cleanName.length > NAME_MAX) {
    return { message: `Attribute name must be at most ${NAME_MAX} characters.` }
  }

  const cleanId = fields.attributeId.trim()
  if (!cleanId) {
    return { message: 'attribute_id is required.' }
  }
  if (cleanId.length > ATTRIBUTE_ID_MAX) {
    return { message: `attribute_id must be at most ${ATTRIBUTE_ID_MAX} characters.` }
  }
  if (!ATTRIBUTE_ID_PATTERN.test(cleanId)) {
    return {
      message:
        'attribute_id must use lowercase letters, digits, and underscores only (^[a-z0-9_]+$).',
    }
  }

  const cleanCategory = fields.category.trim()
  if (!cleanCategory) {
    return { message: 'Category is required.' }
  }
  if (cleanCategory.length > CATEGORY_MAX) {
    return { message: `Category must be at most ${CATEGORY_MAX} characters.` }
  }

  if (fields.parentId.trim().length > ATTRIBUTE_ID_MAX) {
    return { message: `parent_id must be at most ${ATTRIBUTE_ID_MAX} characters.` }
  }
  return null
}

export function formatServerError(error: ApiError): ApiError {
  if (error.status === 409) {
    return {
      status: 409,
      message: 'This attribute_id already exists in this category',
    }
  }
  return error
}
