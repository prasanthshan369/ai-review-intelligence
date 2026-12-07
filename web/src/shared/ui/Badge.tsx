import type { HTMLAttributes } from 'react'

export type BadgeVariant =
  | 'positive'
  | 'negative'
  | 'neutral'
  | 'mixed'
  | 'success'
  | 'warning'
  | 'danger'
  | 'info'

interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant: BadgeVariant
}

const VARIANT_CLASSES: Record<BadgeVariant, string> = {
  positive: 'border-positive/35 bg-positive/12 text-positive',
  negative: 'border-negative/35 bg-negative/12 text-negative',
  neutral: 'border-neutral/35 bg-neutral/12 text-neutral',
  mixed: 'border-mixed/35 bg-mixed/12 text-mixed',
  success: 'border-success/35 bg-success/12 text-success',
  warning: 'border-warning/35 bg-warning/12 text-warning',
  danger: 'border-danger/35 bg-danger/12 text-danger',
  info: 'border-info/35 bg-info/12 text-info',
}

export function Badge({ variant, className = '', ...props }: BadgeProps) {
  return (
    <span
      className={[
        'inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium',
        VARIANT_CLASSES[variant],
        className,
      ]
        .filter(Boolean)
        .join(' ')}
      {...props}
    />
  )
}
