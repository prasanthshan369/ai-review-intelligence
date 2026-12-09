import { useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'
import { listResponses } from '@/shared/api/responses'
import { responseKeys } from '@/shared/api/queryKeys'

/**
 * Brands already known to the backend. There is no dedicated brand-list endpoint, so names
 * are collected from stored reply records (capped at the backend page limit).
 */
export function useKnownBrands() {
  const query = useQuery({
    queryKey: responseKeys.list(null),
    queryFn: () => listResponses(),
  })
  const brands = useMemo(
    () =>
      [...new Set((query.data ?? []).map((item) => item.business_name.trim()).filter(Boolean))].sort(
        (a, b) => a.localeCompare(b),
      ),
    [query.data],
  )
  // The list is ordered oldest first, so the last record belongs to the most recently used brand.
  const mostRecentBrand = query.data?.at(-1)?.business_name.trim() ?? ''
  return { brands, mostRecentBrand, isPending: query.isPending, isError: query.isError }
}
