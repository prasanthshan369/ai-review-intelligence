import { useCallback, useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { createExcelJob } from '@/shared/api/reviewIntelligence'

export function useCreateExcelJob() {
  const [uploadPercent, setUploadPercent] = useState<number | null>(null)

  const mutation = useMutation({
    mutationFn: (file: File) => createExcelJob(file, (percent) => setUploadPercent(percent)),
    onMutate: () => {
      setUploadPercent(0)
    },
    onError: () => {
      setUploadPercent(null)
    },
  })

  const { reset: resetMutation } = mutation
  const reset = useCallback(() => {
    resetMutation()
    setUploadPercent(null)
  }, [resetMutation])

  return {
    ...mutation,
    uploadPercent,
    reset,
  }
}
