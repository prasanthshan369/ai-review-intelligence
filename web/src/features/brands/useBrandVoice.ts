import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { isApiError, type ApiError } from '@/shared/api/errors'
import { getBrandVoice, saveBrandVoice } from '@/shared/api/responses'
import type { BrandVoice } from '@/shared/api/types'

export function brandVoiceQueryKey(brandName: string) {
  return ['brand-voice', brandName] as const
}

/**
 * Fetches saved BrandVoice for a brand. A 404 is returned as `null` because
 * brands without a saved voice simply use the backend defaults until saved.
 */
export function useBrandVoice(brandName: string) {
  const cleanBrand = brandName.trim()

  return useQuery<BrandVoice | null, ApiError>({
    queryKey: brandVoiceQueryKey(cleanBrand),
    queryFn: async () => {
      try {
        return await getBrandVoice(cleanBrand)
      } catch (err) {
        if (isApiError(err) && err.status === 404) {
          return null
        }
        throw err
      }
    },
    enabled: Boolean(cleanBrand),
    retry: (failureCount, error) => error.status !== 404 && failureCount < 1,
  })
}

export function useSaveBrandVoice() {
  const queryClient = useQueryClient()

  return useMutation<BrandVoice, ApiError, BrandVoice>({
    mutationFn: saveBrandVoice,
    onSuccess: (saved) => {
      queryClient.setQueryData(brandVoiceQueryKey(saved.brand_name), saved)
    },
  })
}

