import { useEffect } from 'react'
import { CheckCircle2 } from 'lucide-react'

interface ToastProps {
  message: string
  onDismiss: () => void
  durationMs?: number
}

/** Small bottom-right success toast that dismisses itself. */
export function Toast({ message, onDismiss, durationMs = 3000 }: ToastProps) {
  useEffect(() => {
    const timerId = window.setTimeout(onDismiss, durationMs)
    return () => window.clearTimeout(timerId)
  }, [onDismiss, durationMs])

  return (
    <div
      role="status"
      className="bg-surface fixed bottom-6 right-6 z-50 flex items-center gap-2 rounded-lg border border-border px-4 py-2.5 text-sm font-medium text-text shadow-lg"
    >
      <CheckCircle2 className="h-4 w-4 shrink-0 text-success" aria-hidden="true" />
      {message}
    </div>
  )
}
