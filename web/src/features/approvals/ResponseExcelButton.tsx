import { useMutation } from '@tanstack/react-query'
import { Download, Loader2 } from 'lucide-react'
import { downloadResponseExcel } from '@/shared/api/responses'
import { Button } from '@/shared/ui/Button'
import { ErrorMessage } from '@/shared/ui/ErrorMessage'
import { saveBlob } from '@/shared/utils/saveBlob'

export function ResponseExcelButton({ jobId }: { jobId: string }) {
  const mutation = useMutation({
    mutationFn: () => downloadResponseExcel(jobId),
    onSuccess: ({ blob, filename }) => saveBlob(blob, filename),
  })
  return (
    <div className="space-y-2">
      <Button onClick={() => mutation.mutate()} disabled={mutation.isPending}>
        {mutation.isPending ? (
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
        ) : (
          <Download className="h-4 w-4" aria-hidden="true" />
        )}
        Download Excel
      </Button>
      {mutation.isError ? <ErrorMessage error={mutation.error} /> : null}
    </div>
  )
}
