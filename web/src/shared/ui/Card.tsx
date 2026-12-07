import type { HTMLAttributes } from 'react'

type CardPadding = 'none' | 'sm' | 'md'

interface CardProps extends HTMLAttributes<HTMLDivElement> {
  padding?: CardPadding
}

const PADDING_CLASSES: Record<CardPadding, string> = {
  none: '',
  sm: 'p-4',
  md: 'p-6',
}

export function Card({ padding = 'md', className = '', ...props }: CardProps) {
  return (
    <div
      className={[
        'rounded-xl border border-border bg-surface text-text shadow-sm',
        PADDING_CLASSES[padding],
        className,
      ]
        .filter(Boolean)
        .join(' ')}
      {...props}
    />
  )
}
