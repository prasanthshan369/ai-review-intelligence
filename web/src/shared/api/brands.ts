import { apiClient, request } from '@/shared/api/client'
import type {
  AttributeCreate,
  AttributeDefinition,
  BrandAttributeItem,
} from '@/shared/api/types'

export function listBrandAttributes(
  brandName: string,
  category?: string,
): Promise<BrandAttributeItem[]> {
  return request(async () => {
    const trimmedCategory = category?.trim()
    const { data } = await apiClient.get<BrandAttributeItem[]>(
      `/brands/${encodeURIComponent(brandName)}/attributes`,
      {
        params: trimmedCategory ? { category: trimmedCategory } : undefined,
      },
    )
    return data
  })
}

export function createBrandAttribute(
  brandName: string,
  payload: AttributeCreate,
): Promise<AttributeDefinition> {
  return request(async () => {
    const { data } = await apiClient.post<AttributeDefinition>(
      `/brands/${encodeURIComponent(brandName)}/attributes`,
      payload,
    )
    return data
  })
}
