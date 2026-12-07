import type { HTMLAttributes } from 'react'

const DEFAULT_MAX_HEIGHT = 'min(60vh, 560px)'

interface ScrollAreaProps extends HTMLAttributes<HTMLDivElement> {
  maxHeight?: string
}

export function ScrollArea({
  maxHeight = DEFAULT_MAX_HEIGHT,
  className = '',
  style,
  tabIndex = 0,
  'aria-label': ariaLabel,
  ...props
}: ScrollAreaProps) {
  const resolvedAriaLabel =
    ariaLabel ?? (props['aria-labelledby'] ? undefined : 'Scrollable content')

  return (
    <div
      tabIndex={tabIndex}
      aria-label={resolvedAriaLabel}
      style={{ maxHeight, ...style }}
      className={[
        'overflow-auto rounded-xl border border-border bg-surface text-text',
        'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring',
        className,
      ]
        .filter(Boolean)
        .join(' ')}
      {...props}
    />
  )
}
