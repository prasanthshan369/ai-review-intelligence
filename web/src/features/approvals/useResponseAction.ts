import { useMutation, useQueryClient } from '@tanstack/react-query'
import { replaceResponse } from '@/features/approvals/responseSelectors'
import { responseKeys } from '@/shared/api/queryKeys'
import {
  approveResponse,
  editResponse,
  publishResponse,
  regenerateResponse,
  rejectResponse,
} from '@/shared/api/responses'
import type { ResponseItem } from '@/shared/api/types'

export type ResponseAction =
  | { type: 'approve' }
  | { type: 'reject'; reason?: string }
  | { type: 'edit'; text: string }
  | { type: 'publish' }
  | { type: 'regenerate' }

function runAction(responseId: string, action: ResponseAction): Promise<ResponseItem> {
  switch (action.type) {
    case 'approve':
      return approveResponse(responseId)
    case 'reject':
      return rejectResponse(responseId, action.reason)
    case 'edit':
      return editResponse(responseId, action.text)
    case 'publish':
      return publishResponse(responseId)
    case 'regenerate':
      return regenerateResponse(responseId)
  }
}

/** One mutation for all approval actions; the server's updated item replaces the cached one. */
export function useResponseAction(responseId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (action: ResponseAction) => runAction(responseId, action),
    onSuccess: (updated, action) => {
      const listKey = [...responseKeys.all, 'list']
      queryClient.setQueriesData<ResponseItem[]>({ queryKey: listKey }, (old) => {
        if (action.type === 'regenerate') {
          return old?.map((item) =>
            item.id === responseId || item.id === updated.id ? updated : item,
          )
        }
        return replaceResponse(old, updated)
      })
      if (action.type === 'regenerate') {
        void queryClient.invalidateQueries({ queryKey: responseKeys.history(responseId) })
        void queryClient.invalidateQueries({ queryKey: responseKeys.history(updated.id) })
      }
      // Publishing history is derived from the same list; refetch so it matches the server.
      if (action.type === 'publish') {
        void queryClient.invalidateQueries({ queryKey: listKey })
      }
    },
  })
}
