import { useMutation } from '@tanstack/react-query'
import { Loader2, MessageSquareReply } from 'lucide-react'
import { useNavigate } from 'react-router'
import { createResponseJob } from '@/shared/api/responses'
import { Button } from '@/shared/ui/Button'
import { ErrorMessage } from '@/shared/ui/ErrorMessage'

interface GenerateRepliesButtonProps {
  reviewIntelligenceJobId: string
  className?: string
  buttonClassName?: string
}

/** Starts the Review Response Intelligence Agent on a completed analysis job. */
export function GenerateRepliesButton({
  reviewIntelligenceJobId,
  className,
  buttonClassName,
}: GenerateRepliesButtonProps) {
  const navigate = useNavigate()
  const mutation = useMutation({
    mutationFn: () => createResponseJob(reviewIntelligenceJobId),
    onSuccess: (created) => {
      if (created.job_id && created.accepted > 0) {
        void navigate(`/responses?job=${encodeURIComponent(created.job_id)}`)
        return
      }
      void navigate('/responses?alreadyResponded=1')
    },
  })

  return (
    <div className={['space-y-2', className].filter(Boolean).join(' ')}>
      <Button
        variant="primary"
        onClick={() => mutation.mutate()}
        disabled={mutation.isPending}
        className={buttonClassName}
      >
        {mutation.isPending ? (
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
        ) : (
          <MessageSquareReply className="h-4 w-4" aria-hidden="true" />
        )}
        Generate replies
      </Button>
      {mutation.isError ? (
        <ErrorMessage title="Could not start reply generation" error={mutation.error} />
      ) : null}
    </div>
  )
}
