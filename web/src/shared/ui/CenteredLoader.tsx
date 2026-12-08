import type { ReactNode } from 'react'
import { Loader2 } from 'lucide-react'

interface CenteredLoaderProps {
  label: string
  hint?: string
  ariaLabel?: string
  icon?: ReactNode
  iconClassName?: string
  /** Set true when rendered inside an existing Card instead of as the main page state. */
  contained?: boolean
  className?: string
}

export function CenteredLoader({
  label,
  hint,
  ariaLabel,
  icon,
  iconClassName = 'bg-brand/10 text-brand',
  contained = false,
  className = '',
}: CenteredLoaderProps) {
  const card = (
    <div
      className={[
        contained
          ? 'flex w-full flex-col items-center justify-center gap-3 rounded-xl border border-brand/15 bg-brand/5 px-6 py-10 text-center'
          : 'flex w-full max-w-sm flex-col items-center gap-3 rounded-2xl border border-brand/15 bg-brand/5 px-6 py-8 text-center backdrop-blur-sm',
        className,
      ]
        .filter(Boolean)
        .join(' ')}
      role={contained ? 'status' : undefined}
      aria-label={contained ? ariaLabel : undefined}
    >
      <div className={`flex h-11 w-11 items-center justify-center rounded-full ${iconClassName}`}>
        {icon ?? <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />}
      </div>
      <div className="space-y-1">
        <p className="text-sm font-medium text-text">{label}</p>
        {hint ? <p className="text-xs text-muted">{hint}</p> : null}
      </div>
    </div>
  )

  if (contained) {
    return card
  }

  return (
    <div
      className="flex min-h-[55vh] items-center justify-center px-4"
      role="status"
      aria-label={ariaLabel}
    >
      {card}
    </div>
  )
}

