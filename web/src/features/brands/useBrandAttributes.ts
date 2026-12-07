import { useQuery } from '@tanstack/react-query'
import { listBrandAttributes } from '@/shared/api/brands'
import { brandKeys } from '@/shared/api/queryKeys'

export function useBrandAttributes(brandName: string, category?: string) {
  const cleanBrand = brandName.trim()
  const cleanCategory = category?.trim() || undefined

  return useQuery({
    queryKey: brandKeys.attributes(cleanBrand, cleanCategory),
    queryFn: () => listBrandAttributes(cleanBrand, cleanCategory),
    enabled: cleanBrand.length > 0,
  })
}
