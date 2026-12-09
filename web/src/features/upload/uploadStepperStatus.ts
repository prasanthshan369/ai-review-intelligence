import type { UploadStepperStatuses } from '@/features/upload/UploadProgressStepper'
import type { ApiError } from '@/shared/api/errors'
import type { ResponseUploadCreated } from '@/shared/api/types'

/** Maps upload/inspection state to the three upload stepper steps (upload, detect, validate). */
export function getUploadStepperStatuses({
  isUploading,
  uploadPercent,
  inspected,
  visualStage,
  uploadError,
}: {
  isUploading: boolean
  uploadPercent: number | null
  inspected: ResponseUploadCreated | null
  visualStage: 2 | 3 | 4
  uploadError: ApiError | null
}): UploadStepperStatuses {
  if (inspected && !isUploading) {
    if (visualStage === 2) {
      return { upload: 'completed', detect: 'active', validate: 'pending' }
    }
    if (visualStage === 3) {
      return { upload: 'completed', detect: 'completed', validate: 'active' }
    }
    return { upload: 'completed', detect: 'completed', validate: 'completed' }
  }
  if (uploadError) {
    if (uploadError.missingColumns?.length || uploadError.status === 422) {
      return { upload: 'completed', detect: 'completed', validate: 'failed' }
    }
    if ((uploadPercent ?? 0) >= 100) {
      return { upload: 'completed', detect: 'failed', validate: 'pending' }
    }
    return { upload: 'failed', detect: 'pending', validate: 'pending' }
  }
  if (isUploading && (uploadPercent ?? 0) >= 100) {
    return { upload: 'completed', detect: 'active', validate: 'pending' }
  }
  return { upload: 'active', detect: 'pending', validate: 'pending' }
}
