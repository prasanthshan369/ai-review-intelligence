import { useMutation } from '@tanstack/react-query'
import { Download, Loader2 } from 'lucide-react'
import { downloadJobExcel } from '@/shared/api/reviewIntelligence'
import { Button } from '@/shared/ui/Button'
import { ErrorMessage } from '@/shared/ui/ErrorMessage'
import { saveBlob } from '@/shared/utils/saveBlob'

interface DownloadExcelButtonProps {
  jobId: string
}

export function DownloadExcelButton({ jobId }: DownloadExcelButtonProps) {
  const mutation = useMutation({
    mutationFn: () => downloadJobExcel(jobId),
    onSuccess: ({ blob, filename }) => saveBlob(blob, filename),
  })

  return (
    <div className="space-y-2">
      <Button
        variant="secondary"
        onClick={() => mutation.mutate()}
        disabled={mutation.isPending}
      >
        {mutation.isPending ? (
          <>
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            Downloading…
          </>
        ) : (
          <>
            <Download className="h-4 w-4" aria-hidden="true" />
            Download Excel
          </>
        )}
      </Button>
      {mutation.isError ? <ErrorMessage error={mutation.error} /> : null}
    </div>
  )
}
