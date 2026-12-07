import { useMutation, useQueryClient } from '@tanstack/react-query'
import { createBrandAttribute } from '@/shared/api/brands'
import { brandKeys } from '@/shared/api/queryKeys'
import type { AttributeCreate } from '@/shared/api/types'

export function useCreateBrandAttribute(brandName: string) {
  const queryClient = useQueryClient()
  const cleanBrand = brandName.trim()

  return useMutation({
    mutationFn: (payload: AttributeCreate) => createBrandAttribute(cleanBrand, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: brandKeys.all(cleanBrand),
      })
    },
  })
}
